"""
Vector storage integration using ChromaDB for document retrieval.

This module handles document ingestion, embedding generation, and semantic search
for the FAQ system using ChromaDB as the vector database.
"""

import logging
import os
import hashlib
import json
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import asyncio
from pathlib import Path

import chromadb
from chromadb.config import Settings
from openai import AsyncOpenAI
import tiktoken

logger = logging.getLogger(__name__)


class DocumentChunk:
    """Represents a chunk of a document with metadata."""
    
    def __init__(self, content: str, metadata: Dict[str, Any]):
        self.content = content
        self.metadata = metadata
        self.chunk_id = self._generate_chunk_id()
    
    def _generate_chunk_id(self) -> str:
        """Generate a unique ID for this chunk."""
        content_hash = hashlib.md5(self.content.encode()).hexdigest()
        source = self.metadata.get('source', 'unknown')
        return f"{source}_{content_hash[:8]}"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert chunk to dictionary."""
        return {
            'chunk_id': self.chunk_id,
            'content': self.content,
            'metadata': self.metadata
        }


class VectorStore:
    """ChromaDB-based vector store for document retrieval."""
    
    def __init__(
        self, 
        client_id: str,
        chroma_host: str = "localhost",
        chroma_port: int = 8001,
        openai_api_key: Optional[str] = None,
        embedding_model: str = "text-embedding-3-small"
    ):
        self.client_id = client_id
        self.embedding_model = embedding_model
        self.openai_client = AsyncOpenAI(api_key=openai_api_key or os.getenv("OPENAI_API_KEY"))
        
        # Initialize ChromaDB client
        try:
            self.chroma_client = chromadb.HttpClient(
                host=chroma_host,
                port=chroma_port,
                settings=Settings(allow_reset=True)
            )
        except Exception as e:
            logger.warning(f"Could not connect to ChromaDB server, using persistent client: {e}")
            # Fallback to persistent client
            self.chroma_client = chromadb.PersistentClient(
                path=f"./chroma_db_{client_id}"
            )
        
        # Collection name for this client
        self.collection_name = f"documents_{client_id}"
        self.collection = None
        
        # Document processing settings
        self.chunk_size = 1000  # characters
        self.chunk_overlap = 200  # characters
        self.max_chunks_per_doc = 50
        
        # Initialize tokenizer for token counting
        try:
            self.tokenizer = tiktoken.encoding_for_model("gpt-4")
        except:
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
    
    async def initialize_collection(self) -> bool:
        """Initialize or get the document collection."""
        try:
            # Try to get existing collection
            try:
                self.collection = self.chroma_client.get_collection(
                    name=self.collection_name
                )
                logger.info(f"Retrieved existing collection: {self.collection_name}")
            except Exception:
                # Create new collection
                self.collection = self.chroma_client.create_collection(
                    name=self.collection_name,
                    metadata={"client_id": self.client_id, "created_at": datetime.now().isoformat()}
                )
                logger.info(f"Created new collection: {self.collection_name}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize collection: {e}")
            return False
    
    async def ingest_document(
        self, 
        content: str, 
        source: str, 
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Ingest a document into the vector store.
        
        Args:
            content: The document content
            source: Source identifier (filename, URL, etc.)
            metadata: Additional metadata for the document
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.collection:
                await self.initialize_collection()
            
            # Prepare metadata
            doc_metadata = {
                "source": source,
                "ingested_at": datetime.now().isoformat(),
                "client_id": self.client_id,
                **(metadata or {})
            }
            
            # Split document into chunks
            chunks = self._split_document(content, doc_metadata)
            
            if not chunks:
                logger.warning(f"No chunks created for document: {source}")
                return False
            
            # Generate embeddings for chunks
            chunk_contents = [chunk.content for chunk in chunks]
            embeddings = await self._generate_embeddings(chunk_contents)
            
            if not embeddings:
                logger.error(f"Failed to generate embeddings for document: {source}")
                return False
            
            # Prepare data for ChromaDB
            chunk_ids = [chunk.chunk_id for chunk in chunks]
            chunk_metadatas = [chunk.metadata for chunk in chunks]
            
            # Add to collection
            self.collection.add(
                ids=chunk_ids,
                embeddings=embeddings,
                documents=chunk_contents,
                metadatas=chunk_metadatas
            )
            
            logger.info(f"Successfully ingested document '{source}' with {len(chunks)} chunks")
            return True
            
        except Exception as e:
            logger.error(f"Failed to ingest document '{source}': {e}")
            return False
    
    async def ingest_documents_from_directory(self, directory_path: str) -> Dict[str, bool]:
        """
        Ingest all documents from a directory.
        
        Args:
            directory_path: Path to directory containing documents
            
        Returns:
            Dictionary mapping filenames to ingestion success status
        """
        directory = Path(directory_path)
        if not directory.exists():
            logger.error(f"Directory does not exist: {directory_path}")
            return {}
        
        results = {}
        supported_extensions = {'.txt', '.md', '.json'}
        
        for file_path in directory.rglob('*'):
            if file_path.is_file() and file_path.suffix.lower() in supported_extensions:
                try:
                    content = self._read_file(file_path)
                    if content:
                        success = await self.ingest_document(
                            content=content,
                            source=file_path.name,
                            metadata={
                                "file_path": str(file_path),
                                "file_extension": file_path.suffix,
                                "file_size": file_path.stat().st_size
                            }
                        )
                        results[file_path.name] = success
                    else:
                        results[file_path.name] = False
                        
                except Exception as e:
                    logger.error(f"Error processing file {file_path}: {e}")
                    results[file_path.name] = False
        
        logger.info(f"Ingested {sum(results.values())}/{len(results)} documents from {directory_path}")
        return results
    
    async def search_documents(
        self, 
        query: str, 
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        metadata_filter: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for relevant documents using semantic similarity.
        
        Args:
            query: Search query
            top_k: Number of results to return
            similarity_threshold: Minimum similarity score
            metadata_filter: Optional metadata filters
            
        Returns:
            List of relevant document chunks with metadata and scores
        """
        try:
            if not self.collection:
                await self.initialize_collection()
            
            # Generate embedding for query
            query_embeddings = await self._generate_embeddings([query])
            if not query_embeddings:
                logger.error("Failed to generate query embedding")
                return []
            
            # Search in ChromaDB
            results = self.collection.query(
                query_embeddings=query_embeddings,
                n_results=top_k,
                where=metadata_filter,
                include=["documents", "metadatas", "distances"]
            )
            
            # Process results
            search_results = []
            
            if results['documents'] and results['documents'][0]:
                for i, (doc, metadata, distance) in enumerate(zip(
                    results['documents'][0],
                    results['metadatas'][0],
                    results['distances'][0]
                )):
                    # Convert distance to similarity score (ChromaDB uses cosine distance)
                    similarity_score = 1 - distance
                    
                    if similarity_score >= similarity_threshold:
                        search_results.append({
                            'content': doc,
                            'metadata': metadata,
                            'similarity_score': similarity_score,
                            'rank': i + 1
                        })
            
            logger.info(f"Found {len(search_results)} relevant documents for query: '{query[:50]}...'")
            return search_results
            
        except Exception as e:
            logger.error(f"Search failed for query '{query}': {e}")
            return []
    
    def _split_document(self, content: str, metadata: Dict[str, Any]) -> List[DocumentChunk]:
        """Split document into chunks for processing."""
        chunks = []
        
        # Simple text splitting by paragraphs and sentences
        paragraphs = content.split('\n\n')
        current_chunk = ""
        
        for paragraph in paragraphs:
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            
            # If adding this paragraph would exceed chunk size, save current chunk
            if len(current_chunk) + len(paragraph) > self.chunk_size and current_chunk:
                chunks.append(DocumentChunk(
                    content=current_chunk.strip(),
                    metadata={**metadata, "chunk_index": len(chunks)}
                ))
                
                # Start new chunk with overlap
                if self.chunk_overlap > 0:
                    overlap_text = current_chunk[-self.chunk_overlap:]
                    current_chunk = overlap_text + " " + paragraph
                else:
                    current_chunk = paragraph
            else:
                current_chunk += "\n\n" + paragraph if current_chunk else paragraph
        
        # Add final chunk
        if current_chunk.strip():
            chunks.append(DocumentChunk(
                content=current_chunk.strip(),
                metadata={**metadata, "chunk_index": len(chunks)}
            ))
        
        # Limit chunks per document
        if len(chunks) > self.max_chunks_per_doc:
            logger.warning(f"Document has {len(chunks)} chunks, limiting to {self.max_chunks_per_doc}")
            chunks = chunks[:self.max_chunks_per_doc]
        
        return chunks
    
    async def _generate_embeddings(self, texts: List[str]) -> Optional[List[List[float]]]:
        """Generate embeddings for a list of texts."""
        try:
            # Filter out empty texts
            non_empty_texts = [text for text in texts if text.strip()]
            if not non_empty_texts:
                return None
            
            # Generate embeddings using OpenAI
            response = await self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=non_empty_texts
            )
            
            embeddings = [embedding.embedding for embedding in response.data]
            logger.debug(f"Generated {len(embeddings)} embeddings")
            
            return embeddings
            
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            return None
    
    def _read_file(self, file_path: Path) -> Optional[str]:
        """Read content from a file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Basic content validation
            if len(content.strip()) < 10:
                logger.warning(f"File {file_path} has very little content")
                return None
            
            return content
            
        except Exception as e:
            logger.error(f"Failed to read file {file_path}: {e}")
            return None
    
    async def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the document collection."""
        try:
            if not self.collection:
                await self.initialize_collection()
            
            count = self.collection.count()
            
            # Get sample of metadata to analyze
            sample_results = self.collection.get(limit=100, include=["metadatas"])
            
            sources = set()
            file_types = set()
            
            if sample_results['metadatas']:
                for metadata in sample_results['metadatas']:
                    if 'source' in metadata:
                        sources.add(metadata['source'])
                    if 'file_extension' in metadata:
                        file_types.add(metadata['file_extension'])
            
            return {
                "total_chunks": count,
                "unique_sources": len(sources),
                "file_types": list(file_types),
                "collection_name": self.collection_name,
                "client_id": self.client_id
            }
            
        except Exception as e:
            logger.error(f"Failed to get collection stats: {e}")
            return {"error": str(e)}
    
    async def delete_document(self, source: str) -> bool:
        """Delete all chunks from a specific document source."""
        try:
            if not self.collection:
                await self.initialize_collection()
            
            # Find all chunks from this source
            results = self.collection.get(
                where={"source": source},
                include=["metadatas"]
            )
            
            if results['ids']:
                self.collection.delete(ids=results['ids'])
                logger.info(f"Deleted {len(results['ids'])} chunks from source: {source}")
                return True
            else:
                logger.warning(f"No chunks found for source: {source}")
                return False
                
        except Exception as e:
            logger.error(f"Failed to delete document {source}: {e}")
            return False
    
    async def clear_collection(self) -> bool:
        """Clear all documents from the collection."""
        try:
            if self.collection:
                # Delete the collection and recreate it
                self.chroma_client.delete_collection(name=self.collection_name)
                await self.initialize_collection()
                logger.info(f"Cleared collection: {self.collection_name}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to clear collection: {e}")
            return False