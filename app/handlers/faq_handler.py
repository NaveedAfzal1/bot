"""
FAQ Handler for the unified customer support bot.

This handler processes FAQ and general information requests using RAG
(Retrieval-Augmented Generation) to provide accurate, cited responses.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.core.types import BaseHandler, UnifiedBotState, HandlerResponse
from app.services.rag_system import RAGSystem
from app.services.config import ClientConfig

logger = logging.getLogger(__name__)


class FAQHandler(BaseHandler):
    """
    Handler for FAQ and general information requests.
    
    Uses RAG system to retrieve relevant documents and generate
    accurate, cited responses to customer questions.
    """
    
    def __init__(self, client_id: str, client_config: ClientConfig):
        self.client_id = client_id
        self.client_config = client_config
        self.handler_name = "faq"
        
        # Initialize RAG system
        self.rag_system = RAGSystem(client_id, client_config)
        self.initialized = False
        
        # FAQ-specific configuration
        self.faq_config = client_config.faq_config
        self.enable_followup_questions = self.faq_config.enable_followup_questions
        self.max_context_length = self.faq_config.max_context_length
        
        # Response templates based on business type and tone
        self.response_templates = self._build_response_templates()
    
    def _build_response_templates(self) -> Dict[str, str]:
        """Build response templates based on business configuration."""
        business_name = self.client_config.business_name
        tone = self.client_config.tone
        
        templates = {
            "greeting": {
                "professional": f"Thank you for contacting {business_name}. How may I assist you today?",
                "casual": f"Hey there! Welcome to {business_name}. What can I help you with?",
                "friendly": f"Hello! Welcome to {business_name}. I'm here to help answer any questions you have!"
            },
            "clarification": {
                "professional": "Could you please provide more specific details about your inquiry?",
                "casual": "Can you give me a bit more info about what you're looking for?",
                "friendly": "I'd be happy to help! Could you tell me a bit more about what you're looking for?"
            },
            "followup": {
                "professional": "Is there anything else I can help you with regarding this topic?",
                "casual": "Anything else you'd like to know about this?",
                "friendly": "Is there anything else you'd like to know? I'm here to help!"
            }
        }
        
        return {key: template_dict.get(tone, template_dict["friendly"]) 
                for key, template_dict in templates.items()}
    
    async def initialize_context(self, state: UnifiedBotState) -> UnifiedBotState:
        """Initialize FAQ handler context."""
        try:
            # Initialize RAG system if not already done
            if not self.initialized:
                success = await self.rag_system.initialize()
                if success:
                    self.initialized = True
                    logger.info(f"FAQ handler initialized for client: {self.client_id}")
                else:
                    logger.error(f"Failed to initialize FAQ handler for client: {self.client_id}")
            
            # Set FAQ context
            faq_context = {
                "initialized_at": datetime.now().isoformat(),
                "handler_type": "faq",
                "ready": self.initialized,
                "last_query": None,
                "retrieved_documents": [],
                "conversation_topic": None,
                "follow_up_questions": [],
                "total_questions_answered": 0
            }
            
            state["faq_context"] = faq_context
            return state
            
        except Exception as e:
            logger.error(f"Error initializing FAQ context: {e}")
            state["faq_context"] = {"error": str(e), "ready": False}
            return state
    
    async def process_message(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Process an FAQ message using RAG system."""
        try:
            # Ensure handler is initialized
            if not self.initialized:
                await self.initialize_context(state)
            
            if not self.initialized:
                return self._create_error_response(
                    state, 
                    "I'm having trouble accessing our knowledge base right now. Please try again in a moment."
                )
            
            # Get FAQ context
            faq_context = state.get("faq_context", {})
            
            # Handle greeting messages
            if self._is_greeting(message):
                response_text = self.response_templates["greeting"]
                
                # Update context
                faq_context["last_interaction"] = "greeting"
                state["faq_context"] = faq_context
                
                return {
                    "response": response_text,
                    "updated_state": state,
                    "requires_followup": False,
                    "escalate_to_human": False,
                    "log_data": {
                        "handler": self.handler_name,
                        "interaction_type": "greeting",
                        "message_length": len(message)
                    }
                }
            
            # Get conversation context for better RAG
            conversation_context = await self._get_conversation_context(state)
            
            # Use RAG system to answer the question
            rag_response = await self.rag_system.answer_question(
                question=message,
                conversation_context=conversation_context,
                max_context_tokens=self.max_context_length
            )
            
            # Process RAG response
            response_text = rag_response.answer
            
            # Add citations if available
            if rag_response.citations:
                citation_text = self._format_citations(rag_response.citations)
                response_text += f"\n\n{citation_text}"
            
            # Add follow-up questions if enabled and confidence is high
            if (self.enable_followup_questions and 
                rag_response.confidence > 0.7 and 
                rag_response.citations):
                
                followup_questions = await self._generate_followup_questions(message, rag_response)
                if followup_questions:
                    faq_context["follow_up_questions"] = followup_questions
                    followup_text = "\n\nYou might also be interested in:\n" + "\n".join(f"• {q}" for q in followup_questions[:3])
                    response_text += followup_text
            
            # Update FAQ context
            faq_context.update({
                "last_query": message,
                "retrieved_documents": [c.source for c in rag_response.citations],
                "conversation_topic": self._extract_topic(message),
                "total_questions_answered": faq_context.get("total_questions_answered", 0) + 1,
                "last_confidence": rag_response.confidence,
                "last_interaction": "question_answered"
            })
            state["faq_context"] = faq_context
            
            # Determine if human escalation is needed
            escalate_to_human = (
                rag_response.confidence < 0.3 or 
                len(rag_response.citations) == 0 or
                "escalate" in message.lower() or
                "human" in message.lower()
            )
            
            # Log interaction
            log_data = {
                "handler": self.handler_name,
                "question": message[:100],
                "confidence": rag_response.confidence,
                "num_citations": len(rag_response.citations),
                "escalate_to_human": escalate_to_human,
                "reasoning": rag_response.reasoning
            }
            
            return {
                "response": response_text,
                "updated_state": state,
                "requires_followup": rag_response.confidence > 0.8,
                "escalate_to_human": escalate_to_human,
                "log_data": log_data
            }
            
        except Exception as e:
            logger.error(f"Error processing FAQ message: {e}")
            return self._create_error_response(state, str(e))
    
    async def can_handle(self, intent: str, confidence: float) -> bool:
        """Check if this handler can process the given intent."""
        # FAQ handler handles 'faq' and 'general' intents
        return intent in ["faq", "general"] and confidence > 0.5
    
    async def get_context_summary(self, state: UnifiedBotState) -> str:
        """Get a summary of the current FAQ context."""
        faq_context = state.get("faq_context", {})
        
        if not faq_context:
            return "FAQ handler - No context available"
        
        summary_parts = [
            f"FAQ handler - Ready: {faq_context.get('ready', False)}"
        ]
        
        if faq_context.get("last_query"):
            summary_parts.append(f"Last query: {faq_context['last_query'][:50]}...")
        
        if faq_context.get("conversation_topic"):
            summary_parts.append(f"Topic: {faq_context['conversation_topic']}")
        
        questions_answered = faq_context.get("total_questions_answered", 0)
        if questions_answered > 0:
            summary_parts.append(f"Questions answered: {questions_answered}")
        
        return "; ".join(summary_parts)
    
    def _is_greeting(self, message: str) -> bool:
        """Check if message is a greeting."""
        greeting_words = {
            "hello", "hi", "hey", "good morning", "good afternoon", 
            "good evening", "greetings", "howdy"
        }
        
        message_lower = message.lower().strip()
        
        # Check for exact matches or messages that start with greetings
        return (
            message_lower in greeting_words or
            any(message_lower.startswith(greeting) for greeting in greeting_words) or
            (len(message.split()) <= 3 and any(word in message_lower for word in greeting_words))
        )
    
    async def _get_conversation_context(self, state: UnifiedBotState) -> Optional[str]:
        """Extract relevant conversation context for RAG."""
        try:
            conversation_memory = state.get("conversation_memory", [])
            
            if not conversation_memory:
                return None
            
            # Get last few messages for context
            recent_messages = conversation_memory[-6:]  # Last 3 exchanges
            
            context_parts = []
            for msg in recent_messages:
                sender = msg["sender"].upper()
                content = msg["content"][:200]  # Limit length
                context_parts.append(f"{sender}: {content}")
            
            return "\n".join(context_parts) if context_parts else None
            
        except Exception as e:
            logger.error(f"Error getting conversation context: {e}")
            return None
    
    def _format_citations(self, citations) -> str:
        """Format citations for display."""
        if not citations:
            return ""
        
        if len(citations) == 1:
            return f"[Source: {citations[0].source}]"
        else:
            sources = [c.source for c in citations]
            unique_sources = list(dict.fromkeys(sources))  # Remove duplicates while preserving order
            return f"[Sources: {', '.join(unique_sources)}]"
    
    async def _generate_followup_questions(self, original_question: str, rag_response) -> List[str]:
        """Generate relevant follow-up questions."""
        try:
            # Simple follow-up generation based on topic and citations
            followup_questions = []
            
            # Extract topic from original question
            topic = self._extract_topic(original_question)
            
            if not topic:
                return []
            
            # Generate topic-based follow-ups
            business_type = self.client_config.business_type
            
            if business_type == "restaurant":
                if "hours" in topic:
                    followup_questions.extend([
                        "Do you offer delivery?",
                        "What are your delivery areas?",
                        "Do you take reservations?"
                    ])
                elif "menu" in topic or "food" in topic:
                    followup_questions.extend([
                        "Do you have vegetarian options?",
                        "What are your most popular dishes?",
                        "Do you offer catering services?"
                    ])
                elif "delivery" in topic:
                    followup_questions.extend([
                        "What's the minimum order for delivery?",
                        "How long does delivery usually take?",
                        "What areas do you deliver to?"
                    ])
            
            elif business_type == "retail":
                if "return" in topic or "policy" in topic:
                    followup_questions.extend([
                        "What's your exchange policy?",
                        "Do you offer store credit?",
                        "How long do I have to return items?"
                    ])
                elif "shipping" in topic:
                    followup_questions.extend([
                        "Do you offer express shipping?",
                        "What are your shipping costs?",
                        "Do you ship internationally?"
                    ])
            
            elif business_type == "service":
                if "booking" in topic or "appointment" in topic:
                    followup_questions.extend([
                        "How far in advance should I book?",
                        "Can I reschedule my appointment?",
                        "What's your cancellation policy?"
                    ])
                elif "pricing" in topic or "cost" in topic:
                    followup_questions.extend([
                        "Do you offer package deals?",
                        "Are there any additional fees?",
                        "Do you provide free estimates?"
                    ])
            
            # Limit to 3 most relevant questions
            return followup_questions[:3]
            
        except Exception as e:
            logger.error(f"Error generating follow-up questions: {e}")
            return []
    
    def _extract_topic(self, message: str) -> Optional[str]:
        """Extract the main topic from a message."""
        message_lower = message.lower()
        
        # Common topic keywords
        topic_keywords = {
            "hours": ["hours", "time", "open", "close", "schedule"],
            "location": ["location", "address", "where", "directions"],
            "menu": ["menu", "food", "dish", "meal", "eat"],
            "pricing": ["price", "cost", "expensive", "cheap", "fee"],
            "delivery": ["delivery", "deliver", "shipping", "ship"],
            "policy": ["policy", "rule", "return", "refund", "exchange"],
            "contact": ["contact", "phone", "email", "call"],
            "booking": ["book", "appointment", "schedule", "reserve"],
            "service": ["service", "help", "support", "assistance"]
        }
        
        for topic, keywords in topic_keywords.items():
            if any(keyword in message_lower for keyword in keywords):
                return topic
        
        return None
    
    def _create_error_response(self, state: UnifiedBotState, error_message: str) -> HandlerResponse:
        """Create an error response."""
        fallback_message = self.faq_config.fallback_message
        
        return {
            "response": fallback_message,
            "updated_state": state,
            "requires_followup": False,
            "escalate_to_human": True,
            "log_data": {
                "handler": self.handler_name,
                "error": error_message,
                "fallback_used": True
            }
        }
    
    async def get_status(self) -> Dict[str, Any]:
        """Get FAQ handler status."""
        try:
            rag_stats = await self.rag_system.get_system_stats()
            
            return {
                "handler_name": self.handler_name,
                "client_id": self.client_id,
                "initialized": self.initialized,
                "can_handle_intents": ["faq", "general"],
                "rag_system_stats": rag_stats,
                "configuration": {
                    "max_citations": self.faq_config.max_citations,
                    "similarity_threshold": self.faq_config.similarity_threshold,
                    "enable_followup_questions": self.enable_followup_questions,
                    "max_context_length": self.max_context_length
                }
            }
            
        except Exception as e:
            return {
                "handler_name": self.handler_name,
                "error": str(e),
                "initialized": False
            }
    
    async def ingest_documents(self, directory_path: str) -> Dict[str, Any]:
        """Ingest documents for this client."""
        try:
            if not self.initialized:
                await self.initialize_context({})
            
            return await self.rag_system.ingest_documents_from_directory(directory_path)
            
        except Exception as e:
            logger.error(f"Error ingesting documents: {e}")
            return {"error": str(e)}