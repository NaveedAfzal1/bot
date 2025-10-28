"""
Document ingestion service for processing various file formats.

This service handles the ingestion of documents from different sources and formats,
preparing them for vector storage and retrieval.
"""

import logging
import json
import re
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
from datetime import datetime
import asyncio

from app.integrations.vectorstore import VectorStore

logger = logging.getLogger(__name__)


class DocumentProcessor:
    """Processes documents for ingestion into the vector store."""
    
    def __init__(self):
        self.supported_formats = {'.txt', '.md', '.json'}
        self.max_file_size = 10 * 1024 * 1024  # 10MB
    
    def process_markdown(self, content: str, source: str) -> List[Dict[str, Any]]:
        """Process markdown content into structured sections."""
        sections = []
        
        # Split by headers
        header_pattern = r'^(#{1,6})\s+(.+)$'
        lines = content.split('\n')
        
        current_section = {
            'title': 'Introduction',
            'content': '',
            'level': 0
        }
        
        for line in lines:
            header_match = re.match(header_pattern, line, re.MULTILINE)
            
            if header_match:
                # Save previous section if it has content
                if current_section['content'].strip():
                    sections.append({
                        'content': current_section['content'].strip(),
                        'metadata': {
                            'source': source,
                            'section_title': current_section['title'],
                            'section_level': current_section['level'],
                            'content_type': 'markdown_section'
                        }
                    })
                
                # Start new section
                level = len(header_match.group(1))
                title = header_match.group(2).strip()
                current_section = {
                    'title': title,
                    'content': '',
                    'level': level
                }
            else:
                current_section['content'] += line + '\n'
        
        # Add final section
        if current_section['content'].strip():
            sections.append({
                'content': current_section['content'].strip(),
                'metadata': {
                    'source': source,
                    'section_title': current_section['title'],
                    'section_level': current_section['level'],
                    'content_type': 'markdown_section'
                }
            })
        
        return sections
    
    def process_json(self, content: str, source: str) -> List[Dict[str, Any]]:
        """Process JSON content into searchable text."""
        try:
            data = json.loads(content)
            sections = []
            
            def extract_text_from_json(obj, path="", level=0):
                """Recursively extract text from JSON structure."""
                if isinstance(obj, dict):
                    for key, value in obj.items():
                        new_path = f"{path}.{key}" if path else key
                        extract_text_from_json(value, new_path, level + 1)
                
                elif isinstance(obj, list):
                    for i, item in enumerate(obj):
                        new_path = f"{path}[{i}]"
                        extract_text_from_json(item, new_path, level + 1)
                
                elif isinstance(obj, (str, int, float, bool)):
                    if isinstance(obj, str) and len(obj.strip()) > 10:
                        sections.append({
                            'content': str(obj),
                            'metadata': {
                                'source': source,
                                'json_path': path,
                                'content_type': 'json_field',
                                'field_name': path.split('.')[-1] if '.' in path else path
                            }
                        })
            
            extract_text_from_json(data)
            
            # Also create a summary section
            if sections:
                summary_content = f"JSON document with {len(sections)} text fields"
                if isinstance(data, dict):
                    top_level_keys = list(data.keys())[:5]
                    summary_content += f". Main sections: {', '.join(top_level_keys)}"
                
                sections.insert(0, {
                    'content': summary_content,
                    'metadata': {
                        'source': source,
                        'content_type': 'json_summary',
                        'total_fields': len(sections)
                    }
                })
            
            return sections
            
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in {source}: {e}")
            return []
    
    def process_text(self, content: str, source: str) -> List[Dict[str, Any]]:
        """Process plain text content."""
        # Simple paragraph-based splitting
        paragraphs = [p.strip() for p in content.split('\n\n') if p.strip()]
        
        sections = []
        for i, paragraph in enumerate(paragraphs):
            if len(paragraph) > 20:  # Skip very short paragraphs
                sections.append({
                    'content': paragraph,
                    'metadata': {
                        'source': source,
                        'paragraph_index': i,
                        'content_type': 'text_paragraph'
                    }
                })
        
        return sections
    
    def extract_metadata_from_content(self, content: str, source: str) -> Dict[str, Any]:
        """Extract metadata from document content."""
        metadata = {
            'source': source,
            'processed_at': datetime.now().isoformat(),
            'word_count': len(content.split()),
            'char_count': len(content),
            'line_count': len(content.split('\n'))
        }
        
        # Extract common patterns
        if 'hours' in content.lower() or 'time' in content.lower():
            metadata['contains_hours'] = True
        
        if 'price' in content.lower() or '$' in content or '₹' in content:
            metadata['contains_pricing'] = True
        
        if 'policy' in content.lower() or 'rule' in content.lower():
            metadata['contains_policy'] = True
        
        if 'contact' in content.lower() or 'phone' in content.lower() or 'email' in content.lower():
            metadata['contains_contact'] = True
        
        return metadata


class DocumentIngestionService:
    """Service for ingesting documents into the vector store."""
    
    def __init__(self, client_id: str):
        self.client_id = client_id
        self.vector_store = VectorStore(client_id)
        self.processor = DocumentProcessor()
        self.ingestion_stats = {
            'total_files': 0,
            'successful_files': 0,
            'failed_files': 0,
            'total_chunks': 0,
            'start_time': None,
            'end_time': None
        }
    
    async def initialize(self) -> bool:
        """Initialize the ingestion service."""
        try:
            success = await self.vector_store.initialize_collection()
            if success:
                logger.info(f"Document ingestion service initialized for client: {self.client_id}")
            return success
        except Exception as e:
            logger.error(f"Failed to initialize ingestion service: {e}")
            return False
    
    async def ingest_file(self, file_path: str) -> bool:
        """Ingest a single file."""
        try:
            path = Path(file_path)
            
            if not path.exists():
                logger.error(f"File does not exist: {file_path}")
                return False
            
            if path.suffix.lower() not in self.processor.supported_formats:
                logger.warning(f"Unsupported file format: {path.suffix}")
                return False
            
            if path.stat().st_size > self.processor.max_file_size:
                logger.warning(f"File too large: {file_path}")
                return False
            
            # Read file content
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            if not content.strip():
                logger.warning(f"Empty file: {file_path}")
                return False
            
            # Process based on file type
            sections = []
            if path.suffix.lower() == '.md':
                sections = self.processor.process_markdown(content, path.name)
            elif path.suffix.lower() == '.json':
                sections = self.processor.process_json(content, path.name)
            else:  # .txt
                sections = self.processor.process_text(content, path.name)
            
            if not sections:
                logger.warning(f"No processable sections found in: {file_path}")
                return False
            
            # Ingest each section
            success_count = 0
            for section in sections:
                success = await self.vector_store.ingest_document(
                    content=section['content'],
                    source=section['metadata']['source'],
                    metadata=section['metadata']
                )
                if success:
                    success_count += 1
            
            self.ingestion_stats['total_chunks'] += success_count
            
            if success_count > 0:
                logger.info(f"Successfully ingested {success_count}/{len(sections)} sections from {path.name}")
                return True
            else:
                logger.error(f"Failed to ingest any sections from {path.name}")
                return False
                
        except Exception as e:
            logger.error(f"Error ingesting file {file_path}: {e}")
            return False
    
    async def ingest_directory(self, directory_path: str) -> Dict[str, Any]:
        """Ingest all supported files from a directory."""
        try:
            self.ingestion_stats['start_time'] = datetime.now()
            
            directory = Path(directory_path)
            if not directory.exists():
                logger.error(f"Directory does not exist: {directory_path}")
                return self.ingestion_stats
            
            # Find all supported files
            files_to_process = []
            for ext in self.processor.supported_formats:
                files_to_process.extend(directory.rglob(f"*{ext}"))
            
            logger.info(f"Found {len(files_to_process)} files to process in {directory_path}")
            
            # Process files
            for file_path in files_to_process:
                self.ingestion_stats['total_files'] += 1
                
                success = await self.ingest_file(str(file_path))
                if success:
                    self.ingestion_stats['successful_files'] += 1
                else:
                    self.ingestion_stats['failed_files'] += 1
            
            self.ingestion_stats['end_time'] = datetime.now()
            
            # Log summary
            duration = (self.ingestion_stats['end_time'] - self.ingestion_stats['start_time']).total_seconds()
            logger.info(
                f"Ingestion completed: {self.ingestion_stats['successful_files']}/{self.ingestion_stats['total_files']} "
                f"files successful, {self.ingestion_stats['total_chunks']} chunks created in {duration:.1f}s"
            )
            
            return self.ingestion_stats
            
        except Exception as e:
            logger.error(f"Error during directory ingestion: {e}")
            self.ingestion_stats['end_time'] = datetime.now()
            return self.ingestion_stats
    
    async def ingest_text_content(self, content: str, source_name: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """Ingest text content directly."""
        try:
            if not content.strip():
                logger.warning("Empty content provided")
                return False
            
            # Add basic metadata
            doc_metadata = {
                'source': source_name,
                'content_type': 'direct_text',
                'ingested_at': datetime.now().isoformat(),
                **(metadata or {})
            }
            
            # Extract additional metadata from content
            extracted_metadata = self.processor.extract_metadata_from_content(content, source_name)
            doc_metadata.update(extracted_metadata)
            
            # Ingest the content
            success = await self.vector_store.ingest_document(
                content=content,
                source=source_name,
                metadata=doc_metadata
            )
            
            if success:
                logger.info(f"Successfully ingested text content: {source_name}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error ingesting text content '{source_name}': {e}")
            return False
    
    async def search_documents(
        self, 
        query: str, 
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        content_type_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Search for relevant documents."""
        try:
            # Build metadata filter
            metadata_filter = {}
            if content_type_filter:
                metadata_filter['content_type'] = content_type_filter
            
            results = await self.vector_store.search_documents(
                query=query,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                metadata_filter=metadata_filter if metadata_filter else None
            )
            
            return results
            
        except Exception as e:
            logger.error(f"Error searching documents: {e}")
            return []
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get ingestion and collection statistics."""
        try:
            collection_stats = await self.vector_store.get_collection_stats()
            
            return {
                'ingestion_stats': self.ingestion_stats,
                'collection_stats': collection_stats,
                'client_id': self.client_id
            }
            
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return {'error': str(e)}
    
    async def delete_document(self, source: str) -> bool:
        """Delete a document from the vector store."""
        try:
            return await self.vector_store.delete_document(source)
        except Exception as e:
            logger.error(f"Error deleting document {source}: {e}")
            return False
    
    async def clear_all_documents(self) -> bool:
        """Clear all documents from the vector store."""
        try:
            success = await self.vector_store.clear_collection()
            if success:
                # Reset ingestion stats
                self.ingestion_stats = {
                    'total_files': 0,
                    'successful_files': 0,
                    'failed_files': 0,
                    'total_chunks': 0,
                    'start_time': None,
                    'end_time': None
                }
            return success
        except Exception as e:
            logger.error(f"Error clearing documents: {e}")
            return False