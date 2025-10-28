"""
RAG (Retrieval-Augmented Generation) system for question answering.

This module implements the RAG pipeline that retrieves relevant documents
and generates contextual answers using OpenAI GPT models.
"""

import logging
import json
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import asyncio

from openai import AsyncOpenAI
import tiktoken

from app.services.document_ingestion import DocumentIngestionService
from app.services.config import ClientConfig

logger = logging.getLogger(__name__)


class Citation:
    """Represents a citation from a source document."""
    
    def __init__(self, source: str, content: str, relevance_score: float, metadata: Dict[str, Any]):
        self.source = source
        self.content = content
        self.relevance_score = relevance_score
        self.metadata = metadata
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'source': self.source,
            'content_preview': self.content[:200] + "..." if len(self.content) > 200 else self.content,
            'relevance_score': round(self.relevance_score, 3),
            'metadata': self.metadata
        }


class RAGResponse:
    """Represents a complete RAG response with answer and citations."""
    
    def __init__(self, answer: str, citations: List[Citation], confidence: float, reasoning: str):
        self.answer = answer
        self.citations = citations
        self.confidence = confidence
        self.reasoning = reasoning
        self.generated_at = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'answer': self.answer,
            'citations': [citation.to_dict() for citation in self.citations],
            'confidence': round(self.confidence, 3),
            'reasoning': self.reasoning,
            'generated_at': self.generated_at.isoformat(),
            'num_citations': len(self.citations)
        }


class RAGSystem:
    """RAG system for retrieving documents and generating answers."""
    
    def __init__(
        self, 
        client_id: str,
        client_config: ClientConfig,
        openai_api_key: Optional[str] = None,
        model: str = "gpt-4o-mini"
    ):
        self.client_id = client_id
        self.client_config = client_config
        self.model = model
        self.openai_client = AsyncOpenAI(api_key=openai_api_key)
        
        # Initialize document ingestion service
        self.doc_service = DocumentIngestionService(client_id)
        
        # RAG configuration from client config
        faq_config = client_config.faq_config
        self.max_documents = faq_config.max_documents
        self.similarity_threshold = faq_config.similarity_threshold
        self.max_citations = faq_config.max_citations
        self.fallback_message = faq_config.fallback_message
        self.max_context_length = faq_config.max_context_length
        self.rerank_results = faq_config.rerank_results
        
        # Initialize tokenizer for context management
        try:
            self.tokenizer = tiktoken.encoding_for_model("gpt-4")
        except:
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        # System prompt for answer generation
        self.system_prompt = self._build_system_prompt()
    
    def _build_system_prompt(self) -> str:
        """Build the system prompt for answer generation."""
        business_name = self.client_config.business_name
        business_type = self.client_config.business_type
        tone = self.client_config.tone
        
        tone_instructions = {
            "professional": "Maintain a professional and formal tone. Be precise and authoritative.",
            "casual": "Use a casual and friendly tone. Be conversational and approachable.",
            "friendly": "Be warm and helpful. Show empathy and enthusiasm in your responses."
        }
        
        return f"""You are a helpful customer service assistant for {business_name}, a {business_type} business.

Your role is to answer customer questions using the provided context documents. Follow these guidelines:

1. **Answer Style**: {tone_instructions.get(tone, tone_instructions['friendly'])}

2. **Use Context**: Base your answers primarily on the provided context documents. If the context doesn't contain enough information, acknowledge this limitation.

3. **Citations**: Always cite your sources by referencing the document name in brackets, like [menu.md] or [policy.txt].

4. **Accuracy**: Only provide information that you can verify from the context. Don't make assumptions or provide information not supported by the documents.

5. **Completeness**: Provide comprehensive answers when possible, but keep them concise and relevant to the question.

6. **Business Context**: Remember you're representing {business_name}. Use "we", "our", and "us" when referring to the business.

7. **Fallback**: If you cannot answer based on the provided context, politely explain this and offer to connect them with human support.

Format your response as JSON with this structure:
{{
    "answer": "Your detailed answer here",
    "confidence": 0.85,
    "reasoning": "Brief explanation of how you arrived at this answer",
    "sources_used": ["source1.md", "source2.txt"]
}}

Confidence should be between 0.0 and 1.0 based on how well the context supports your answer."""
    
    async def initialize(self) -> bool:
        """Initialize the RAG system."""
        try:
            success = await self.doc_service.initialize()
            if success:
                logger.info(f"RAG system initialized for client: {self.client_id}")
            return success
        except Exception as e:
            logger.error(f"Failed to initialize RAG system: {e}")
            return False
    
    async def answer_question(
        self, 
        question: str, 
        conversation_context: Optional[str] = None,
        max_context_tokens: Optional[int] = None
    ) -> RAGResponse:
        """
        Answer a question using RAG approach.
        
        Args:
            question: The user's question
            conversation_context: Previous conversation context
            max_context_tokens: Maximum tokens to use for context
            
        Returns:
            RAGResponse with answer and citations
        """
        try:
            # Set context limit
            context_limit = max_context_tokens or self.max_context_length
            
            # Step 1: Retrieve relevant documents
            retrieved_docs = await self._retrieve_documents(question, conversation_context)
            
            if not retrieved_docs:
                return self._create_fallback_response(question)
            
            # Step 2: Rerank documents if enabled
            if self.rerank_results and len(retrieved_docs) > 1:
                retrieved_docs = await self._rerank_documents(question, retrieved_docs)
            
            # Step 3: Prepare context for generation
            context, citations = self._prepare_context(retrieved_docs, context_limit)
            
            if not context:
                return self._create_fallback_response(question)
            
            # Step 4: Generate answer
            answer_data = await self._generate_answer(question, context, conversation_context)
            
            if not answer_data:
                return self._create_fallback_response(question)
            
            # Step 5: Create response with citations
            response = RAGResponse(
                answer=answer_data['answer'],
                citations=citations[:self.max_citations],
                confidence=answer_data.get('confidence', 0.5),
                reasoning=answer_data.get('reasoning', 'Generated from retrieved documents')
            )
            
            logger.info(f"Generated RAG response for question: '{question[:50]}...' with {len(citations)} citations")
            return response
            
        except Exception as e:
            logger.error(f"Error in RAG question answering: {e}")
            return self._create_fallback_response(question, error=str(e))
    
    async def _retrieve_documents(
        self, 
        question: str, 
        conversation_context: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Retrieve relevant documents for the question."""
        try:
            # Enhance query with conversation context
            enhanced_query = question
            if conversation_context:
                # Extract key terms from context
                context_terms = self._extract_key_terms(conversation_context)
                if context_terms:
                    enhanced_query = f"{question} {' '.join(context_terms[:3])}"
            
            # Search for documents
            results = await self.doc_service.search_documents(
                query=enhanced_query,
                top_k=min(10, self.max_documents),  # Retrieve more initially for reranking
                similarity_threshold=self.similarity_threshold
            )
            
            logger.debug(f"Retrieved {len(results)} documents for question: '{question[:50]}...'")
            return results
            
        except Exception as e:
            logger.error(f"Error retrieving documents: {e}")
            return []
    
    async def _rerank_documents(self, question: str, documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Rerank documents based on relevance to the specific question."""
        try:
            # Simple reranking based on keyword overlap and similarity scores
            # In production, could use a dedicated reranking model
            
            question_words = set(question.lower().split())
            
            def calculate_rerank_score(doc):
                content = doc['content'].lower()
                content_words = set(content.split())
                
                # Keyword overlap score
                overlap = len(question_words.intersection(content_words))
                overlap_score = overlap / len(question_words) if question_words else 0
                
                # Combine with original similarity
                original_score = doc['similarity_score']
                
                # Weighted combination
                rerank_score = (0.7 * original_score) + (0.3 * overlap_score)
                
                return rerank_score
            
            # Rerank and sort
            for doc in documents:
                doc['rerank_score'] = calculate_rerank_score(doc)
            
            reranked = sorted(documents, key=lambda x: x['rerank_score'], reverse=True)
            
            logger.debug(f"Reranked {len(documents)} documents")
            return reranked
            
        except Exception as e:
            logger.error(f"Error reranking documents: {e}")
            return documents  # Return original order if reranking fails
    
    def _prepare_context(self, documents: List[Dict[str, Any]], max_tokens: int) -> Tuple[str, List[Citation]]:
        """Prepare context string and citations from retrieved documents."""
        context_parts = []
        citations = []
        current_tokens = 0
        
        for doc in documents:
            content = doc['content']
            metadata = doc['metadata']
            source = metadata.get('source', 'unknown')
            
            # Estimate tokens for this document
            doc_tokens = len(self.tokenizer.encode(content))
            
            # Check if adding this document would exceed token limit
            if current_tokens + doc_tokens > max_tokens and context_parts:
                break
            
            # Add to context
            context_parts.append(f"[Source: {source}]\n{content}\n")
            current_tokens += doc_tokens
            
            # Create citation
            citation = Citation(
                source=source,
                content=content,
                relevance_score=doc.get('rerank_score', doc.get('similarity_score', 0)),
                metadata=metadata
            )
            citations.append(citation)
        
        context = "\n".join(context_parts)
        
        logger.debug(f"Prepared context with {len(citations)} citations, ~{current_tokens} tokens")
        return context, citations
    
    async def _generate_answer(
        self, 
        question: str, 
        context: str, 
        conversation_context: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Generate an answer using the LLM."""
        try:
            # Build the user prompt
            user_prompt_parts = [
                f"Question: {question}",
                f"\nContext Documents:\n{context}"
            ]
            
            if conversation_context:
                user_prompt_parts.insert(1, f"\nConversation Context:\n{conversation_context}")
            
            user_prompt = "\n".join(user_prompt_parts)
            
            # Generate response
            response = await self.openai_client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,  # Low temperature for consistent answers
                max_tokens=500,   # Reasonable limit for answers
                timeout=20.0
            )
            
            # Parse JSON response
            response_text = response.choices[0].message.content.strip()
            
            # Try to parse as JSON
            try:
                answer_data = json.loads(response_text)
                return answer_data
            except json.JSONDecodeError:
                # If not JSON, treat as plain text answer
                return {
                    "answer": response_text,
                    "confidence": 0.7,
                    "reasoning": "Generated response (non-JSON format)",
                    "sources_used": []
                }
                
        except Exception as e:
            logger.error(f"Error generating answer: {e}")
            return None
    
    def _create_fallback_response(self, question: str, error: Optional[str] = None) -> RAGResponse:
        """Create a fallback response when RAG fails."""
        if error:
            answer = f"I apologize, but I'm experiencing technical difficulties answering your question. {self.fallback_message}"
            reasoning = f"System error: {error}"
        else:
            answer = self.fallback_message
            reasoning = "No relevant documents found or insufficient context"
        
        return RAGResponse(
            answer=answer,
            citations=[],
            confidence=0.1,
            reasoning=reasoning
        )
    
    def _extract_key_terms(self, text: str) -> List[str]:
        """Extract key terms from text for query enhancement."""
        # Simple keyword extraction
        words = text.lower().split()
        
        # Filter out common stop words
        stop_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with',
            'by', 'is', 'are', 'was', 'were', 'be', 'been', 'have', 'has', 'had', 'do', 'does',
            'did', 'will', 'would', 'could', 'should', 'may', 'might', 'can', 'i', 'you', 'he',
            'she', 'it', 'we', 'they', 'me', 'him', 'her', 'us', 'them', 'my', 'your', 'his',
            'her', 'its', 'our', 'their'
        }
        
        key_terms = []
        for word in words:
            # Clean word
            clean_word = ''.join(c for c in word if c.isalnum())
            if len(clean_word) > 3 and clean_word not in stop_words:
                key_terms.append(clean_word)
        
        # Return unique terms, limited to avoid query bloat
        return list(set(key_terms))[:5]
    
    async def get_system_stats(self) -> Dict[str, Any]:
        """Get RAG system statistics."""
        try:
            doc_stats = await self.doc_service.get_stats()
            
            return {
                'client_id': self.client_id,
                'business_name': self.client_config.business_name,
                'business_type': self.client_config.business_type,
                'rag_config': {
                    'max_documents': self.max_documents,
                    'similarity_threshold': self.similarity_threshold,
                    'max_citations': self.max_citations,
                    'max_context_length': self.max_context_length,
                    'rerank_results': self.rerank_results
                },
                'document_stats': doc_stats,
                'model': self.model
            }
            
        except Exception as e:
            logger.error(f"Error getting RAG system stats: {e}")
            return {'error': str(e)}
    
    async def ingest_documents_from_directory(self, directory_path: str) -> Dict[str, Any]:
        """Ingest documents from a directory."""
        try:
            return await self.doc_service.ingest_directory(directory_path)
        except Exception as e:
            logger.error(f"Error ingesting documents: {e}")
            return {'error': str(e)}
    
    async def search_similar_questions(self, question: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Find similar questions that have been asked before."""
        try:
            # Search for documents that might contain similar questions
            results = await self.doc_service.search_documents(
                query=question,
                top_k=top_k,
                similarity_threshold=0.6  # Lower threshold for similar questions
            )
            
            # Filter for FAQ-type content
            faq_results = []
            for result in results:
                metadata = result.get('metadata', {})
                content_type = metadata.get('content_type', '')
                
                # Look for FAQ sections or question-like content
                if 'faq' in content_type.lower() or '?' in result['content']:
                    faq_results.append({
                        'question_preview': result['content'][:100] + "...",
                        'source': metadata.get('source', 'unknown'),
                        'similarity_score': result['similarity_score']
                    })
            
            return faq_results
            
        except Exception as e:
            logger.error(f"Error finding similar questions: {e}")
            return []