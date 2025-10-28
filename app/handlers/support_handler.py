"""
Support Handler for the unified customer support bot.

This handler processes general support requests, complaints, and assistance needs
with escalation logic and customer satisfaction tracking.
"""

import logging
import json
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime
import asyncio

from openai import AsyncOpenAI
from app.core.types import BaseHandler, UnifiedBotState, HandlerResponse
from app.services.config import ClientConfig
from app.services.satisfaction_tracker import SatisfactionTracker

logger = logging.getLogger(__name__)


class SupportTicket:
    """Represents a support ticket for tracking issues."""
    
    def __init__(self, ticket_id: str, category: str, description: str, 
                 priority: str = "medium", status: str = "open"):
        self.ticket_id = ticket_id
        self.category = category
        self.description = description
        self.priority = priority  # low, medium, high, urgent
        self.status = status  # open, in_progress, resolved, escalated
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
        self.messages = []
        self.satisfaction_score = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'ticket_id': self.ticket_id,
            'category': self.category,
            'description': self.description,
            'priority': self.priority,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'messages': self.messages,
            'satisfaction_score': self.satisfaction_score
        }


class SentimentAnalyzer:
    """Analyzes sentiment and emotional tone of customer messages."""
    
    def __init__(self, openai_client: AsyncOpenAI):
        self.openai_client = openai_client
        self.sentiment_cache = {}
    
    async def analyze_sentiment(self, message: str) -> Dict[str, Any]:
        """Analyze sentiment and emotional indicators in a message."""
        try:
            # Check cache first
            cache_key = hash(message.lower().strip())
            if cache_key in self.sentiment_cache:
                return self.sentiment_cache[cache_key]
            
            # Analyze with OpenAI
            response = await self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": """Analyze the sentiment and emotional tone of customer messages. 
                        
Respond with JSON:
{
    "sentiment": "positive/neutral/negative",
    "emotion": "happy/frustrated/angry/confused/satisfied/disappointed/etc",
    "urgency": "low/medium/high",
    "complaint_indicators": ["specific complaint signals"],
    "escalation_needed": true/false,
    "confidence": 0.85,
    "reasoning": "brief explanation"
}"""
                    },
                    {
                        "role": "user", 
                        "content": f"Analyze this customer message: \"{message}\""
                    }
                ],
                temperature=0.1,
                max_tokens=200,
                timeout=10.0
            )
            
            # Parse response
            response_text = response.choices[0].message.content.strip()
            
            try:
                if "```json" in response_text:
                    start = response_text.find("```json") + 7
                    end = response_text.find("```", start)
                    response_text = response_text[start:end].strip()
                
                result = json.loads(response_text)
                
                # Cache result
                self.sentiment_cache[cache_key] = result
                
                return result
                
            except json.JSONDecodeError:
                logger.error("Failed to parse sentiment analysis response")
                return self._fallback_sentiment_analysis(message)
            
        except Exception as e:
            logger.error(f"Sentiment analysis error: {e}")
            return self._fallback_sentiment_analysis(message)
    
    def _fallback_sentiment_analysis(self, message: str) -> Dict[str, Any]:
        """Fallback sentiment analysis using keyword matching."""
        message_lower = message.lower()
        
        # Negative sentiment indicators
        negative_words = [
            "terrible", "awful", "horrible", "worst", "hate", "angry", "frustrated",
            "disappointed", "unacceptable", "disgusting", "never again", "refund",
            "complaint", "problem", "issue", "wrong", "broken", "failed"
        ]
        
        # Positive sentiment indicators
        positive_words = [
            "great", "excellent", "amazing", "love", "perfect", "wonderful",
            "fantastic", "satisfied", "happy", "thank", "appreciate", "good"
        ]
        
        # Urgency indicators
        urgent_words = [
            "urgent", "emergency", "immediately", "asap", "now", "critical",
            "serious", "important", "manager", "supervisor", "escalate"
        ]
        
        negative_count = sum(1 for word in negative_words if word in message_lower)
        positive_count = sum(1 for word in positive_words if word in message_lower)
        urgent_count = sum(1 for word in urgent_words if word in message_lower)
        
        # Determine sentiment
        if negative_count > positive_count:
            sentiment = "negative"
            emotion = "frustrated" if "frustrat" in message_lower else "disappointed"
        elif positive_count > negative_count:
            sentiment = "positive"
            emotion = "satisfied"
        else:
            sentiment = "neutral"
            emotion = "neutral"
        
        # Determine urgency
        if urgent_count > 0 or negative_count > 2:
            urgency = "high"
        elif negative_count > 0:
            urgency = "medium"
        else:
            urgency = "low"
        
        return {
            "sentiment": sentiment,
            "emotion": emotion,
            "urgency": urgency,
            "complaint_indicators": [word for word in negative_words if word in message_lower],
            "escalation_needed": urgency == "high" or negative_count > 2,
            "confidence": 0.6,
            "reasoning": "Fallback keyword-based analysis"
        }


class SupportHandler(BaseHandler):
    """
    Handler for general support, complaints, and assistance requests.
    
    Provides conversational support, complaint handling, escalation logic,
    and customer satisfaction tracking.
    """
    
    def __init__(self, client_id: str, client_config: ClientConfig):
        self.client_id = client_id
        self.client_config = client_config
        self.handler_name = "support"
        
        # Initialize OpenAI client
        self.openai_client = AsyncOpenAI()
        
        # Initialize sentiment analyzer
        self.sentiment_analyzer = SentimentAnalyzer(self.openai_client)
        
        # Initialize satisfaction tracker
        self.satisfaction_tracker = SatisfactionTracker(client_id)
        
        # Support configuration
        self.support_config = client_config.support_config
        self.escalation_threshold = self.support_config.escalation_threshold
        self.satisfaction_tracking = self.support_config.satisfaction_tracking
        self.complaint_categories = self.support_config.complaint_categories
        self.human_handoff_enabled = self.support_config.human_handoff_enabled
        self.max_conversation_turns = self.support_config.max_conversation_turns
        self.enable_sentiment_analysis = self.support_config.enable_sentiment_analysis
        self.auto_escalate_negative = self.support_config.auto_escalate_negative
        
        # Response templates
        self.response_templates = self._build_response_templates()
        
        # Active tickets (in production, this would be in a database)
        self.active_tickets = {}
        
        self.initialized = True
    
    def _build_response_templates(self) -> Dict[str, Dict[str, str]]:
        """Build response templates based on business configuration."""
        business_name = self.client_config.business_name
        tone = self.client_config.tone
        
        templates = {
            "greeting": {
                "professional": f"Thank you for contacting {business_name} support. How may I assist you today?",
                "casual": f"Hey there! I'm here to help with any questions or issues you have with {business_name}.",
                "friendly": f"Hello! I'm here to help you with any questions or concerns about {business_name}. What can I do for you?"
            },
            "complaint_acknowledgment": {
                "professional": f"I sincerely apologize for the inconvenience you've experienced with {business_name}. Let me help resolve this issue for you.",
                "casual": f"I'm really sorry to hear about this issue! Let me see what I can do to help fix this for you.",
                "friendly": f"I'm so sorry this happened! I completely understand your frustration, and I'm here to help make this right."
            },
            "escalation": {
                "professional": f"I understand this is important to you. Let me connect you with a {business_name} specialist who can provide additional assistance.",
                "casual": f"I want to make sure you get the best help possible. Let me get someone from our team to assist you further.",
                "friendly": f"I want to make sure we take great care of you! Let me connect you with someone who can give you the attention this deserves."
            },
            "satisfaction_request": {
                "professional": "Was I able to help resolve your concern today? Your feedback helps us improve our service.",
                "casual": "Did I help you out today? Let me know how we did!",
                "friendly": "I hope I was able to help! How did we do today? Your feedback means a lot to us."
            },
            "general_help": {
                "professional": f"I'm here to assist you with any questions about {business_name}. What specific information can I provide?",
                "casual": f"What can I help you with today? I know all about {business_name} and I'm here to help!",
                "friendly": f"I'm happy to help with anything you need to know about {business_name}! What questions do you have?"
            }
        }
        
        return {key: template_dict.get(tone, template_dict["friendly"]) 
                for key, template_dict in templates.items()}
    
    async def initialize_context(self, state: UnifiedBotState) -> UnifiedBotState:
        """Initialize support handler context."""
        try:
            support_context = {
                "initialized_at": datetime.now().isoformat(),
                "handler_type": "support",
                "ready": self.initialized,
                "conversation_turns": 0,
                "issue_category": None,
                "escalation_level": 0,
                "satisfaction_score": None,
                "resolution_status": "open",
                "ticket_id": None,
                "sentiment_history": [],
                "last_sentiment": None,
                "escalation_requested": False,
                "human_handoff_requested": False
            }
            
            state["support_context"] = support_context
            return state
            
        except Exception as e:
            logger.error(f"Error initializing support context: {e}")
            state["support_context"] = {"error": str(e), "ready": False}
            return state
    
    async def process_message(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Process a support message with sentiment analysis and escalation logic."""
        try:
            # Get support context
            support_context = state.get("support_context", {})
            if not support_context.get("ready"):
                await self.initialize_context(state)
                support_context = state["support_context"]
            
            # Increment conversation turns
            support_context["conversation_turns"] = support_context.get("conversation_turns", 0) + 1
            
            # Analyze sentiment if enabled
            sentiment_result = None
            if self.enable_sentiment_analysis:
                sentiment_result = await self.sentiment_analyzer.analyze_sentiment(message)
                support_context["last_sentiment"] = sentiment_result
                
                # Add to sentiment history
                sentiment_history = support_context.get("sentiment_history", [])
                sentiment_history.append({
                    "timestamp": datetime.now().isoformat(),
                    "sentiment": sentiment_result["sentiment"],
                    "emotion": sentiment_result["emotion"],
                    "urgency": sentiment_result["urgency"]
                })
                support_context["sentiment_history"] = sentiment_history[-10:]  # Keep last 10
            
            # Check for escalation conditions
            should_escalate = await self._should_escalate(message, support_context, sentiment_result)
            
            # Categorize the issue
            issue_category = await self._categorize_issue(message, sentiment_result)
            if issue_category:
                support_context["issue_category"] = issue_category
            
            # Generate appropriate response
            response_text = await self._generate_support_response(
                message, support_context, sentiment_result, should_escalate
            )
            
            # Handle escalation
            if should_escalate:
                support_context["escalation_level"] = support_context.get("escalation_level", 0) + 1
                support_context["escalation_requested"] = True
                
                if self.human_handoff_enabled:
                    response_text += f"\n\n{self.response_templates['escalation']}"
                    support_context["human_handoff_requested"] = True
            
            # Handle satisfaction feedback if present
            satisfaction_data = self.satisfaction_tracker.parse_satisfaction_from_message(message)
            if satisfaction_data:
                score, feedback = satisfaction_data
                success = self.satisfaction_tracker.record_score(
                    session_id=state["session_id"],
                    score=score,
                    feedback=feedback,
                    category=support_context.get("issue_category")
                )
                
                if success:
                    support_context["satisfaction_score"] = score
                    if score >= 4:
                        response_text += "\n\nThank you for the positive feedback! We're glad we could help."
                    elif score <= 2:
                        response_text += "\n\nI'm sorry we didn't meet your expectations. Let me connect you with our team lead."
                        should_escalate = True
            
            # Check for satisfaction tracking
            requires_followup = False
            if (self.satisfaction_tracking and 
                support_context["conversation_turns"] > 2 and 
                not support_context.get("satisfaction_score") and
                not should_escalate):
                
                should_request = self.satisfaction_tracker.should_request_feedback(
                    state["session_id"], 
                    support_context["conversation_turns"]
                )
                
                if should_request:
                    response_text += f"\n\n{self.response_templates['satisfaction_request']}"
                    requires_followup = True
            
            # Update state
            state["support_context"] = support_context
            
            # Log interaction
            log_data = {
                "handler": self.handler_name,
                "conversation_turns": support_context["conversation_turns"],
                "issue_category": issue_category,
                "escalation_level": support_context.get("escalation_level", 0),
                "should_escalate": should_escalate,
                "human_handoff_requested": support_context.get("human_handoff_requested", False)
            }
            
            if sentiment_result:
                log_data.update({
                    "sentiment": sentiment_result["sentiment"],
                    "emotion": sentiment_result["emotion"],
                    "urgency": sentiment_result["urgency"],
                    "sentiment_confidence": sentiment_result["confidence"]
                })
            
            return {
                "response": response_text,
                "updated_state": state,
                "requires_followup": requires_followup,
                "escalate_to_human": should_escalate or support_context.get("human_handoff_requested", False),
                "log_data": log_data
            }
            
        except Exception as e:
            logger.error(f"Error processing support message: {e}")
            return self._create_error_response(state, str(e))
    
    async def _generate_support_response(
        self, 
        message: str, 
        support_context: Dict[str, Any], 
        sentiment_result: Optional[Dict[str, Any]],
        should_escalate: bool
    ) -> str:
        """Generate an appropriate support response using AI."""
        try:
            # Build context for response generation
            context_parts = [
                f"Business: {self.client_config.business_name} ({self.client_config.business_type})",
                f"Tone: {self.client_config.tone}",
                f"Conversation turns: {support_context.get('conversation_turns', 0)}"
            ]
            
            if support_context.get("issue_category"):
                context_parts.append(f"Issue category: {support_context['issue_category']}")
            
            if sentiment_result:
                context_parts.append(f"Customer sentiment: {sentiment_result['sentiment']} ({sentiment_result['emotion']})")
                context_parts.append(f"Urgency: {sentiment_result['urgency']}")
            
            if should_escalate:
                context_parts.append("ESCALATION NEEDED - Be empathetic and prepare for handoff")
            
            # Build system prompt
            system_prompt = f"""You are a helpful customer support representative for {self.client_config.business_name}.

Context:
{chr(10).join(context_parts)}

Guidelines:
1. Be {self.client_config.tone} and empathetic
2. Acknowledge the customer's concern
3. Provide helpful information or next steps
4. If this is a complaint, apologize sincerely
5. Keep responses concise but thorough
6. Use "we", "our", "us" when referring to the business
7. If escalation is needed, prepare the customer for handoff

Respond naturally and helpfully to the customer's message."""
            
            # Generate response
            response = await self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ],
                temperature=0.3,  # Slightly higher for more natural responses
                max_tokens=300,
                timeout=15.0
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Error generating support response: {e}")
            return self._get_fallback_response(message, sentiment_result)
    
    def _get_fallback_response(self, message: str, sentiment_result: Optional[Dict[str, Any]]) -> str:
        """Get fallback response when AI generation fails."""
        message_lower = message.lower()
        
        # Check for complaint indicators
        if (sentiment_result and sentiment_result["sentiment"] == "negative") or \
           any(word in message_lower for word in ["complaint", "problem", "issue", "wrong"]):
            return self.response_templates["complaint_acknowledgment"]
        
        # Check for greeting
        elif any(word in message_lower for word in ["hello", "hi", "help"]):
            return self.response_templates["greeting"]
        
        # Default general help
        else:
            return self.response_templates["general_help"]
    
    async def _should_escalate(
        self, 
        message: str, 
        support_context: Dict[str, Any], 
        sentiment_result: Optional[Dict[str, Any]]
    ) -> bool:
        """Determine if the conversation should be escalated."""
        escalation_reasons = []
        
        # Check conversation turn limit
        if support_context.get("conversation_turns", 0) >= self.max_conversation_turns:
            escalation_reasons.append("max_turns_reached")
        
        # Check sentiment-based escalation
        if sentiment_result and self.auto_escalate_negative:
            if (sentiment_result["sentiment"] == "negative" and 
                sentiment_result["urgency"] == "high" and
                sentiment_result["confidence"] > 0.7):
                escalation_reasons.append("negative_sentiment")
        
        # Check for explicit escalation requests
        message_lower = message.lower()
        escalation_keywords = [
            "manager", "supervisor", "escalate", "speak to someone else",
            "this is unacceptable", "I demand", "lawsuit", "legal action"
        ]
        
        if any(keyword in message_lower for keyword in escalation_keywords):
            escalation_reasons.append("explicit_request")
        
        # Check escalation threshold
        if sentiment_result and sentiment_result["confidence"] > self.escalation_threshold:
            if sentiment_result["urgency"] == "high":
                escalation_reasons.append("high_urgency")
        
        # Log escalation reasons
        if escalation_reasons:
            logger.info(f"Escalation triggered for session {support_context.get('session_id', 'unknown')}: {escalation_reasons}")
        
        return len(escalation_reasons) > 0
    
    async def _categorize_issue(self, message: str, sentiment_result: Optional[Dict[str, Any]]) -> Optional[str]:
        """Categorize the support issue."""
        message_lower = message.lower()
        
        # Map keywords to categories
        category_keywords = {}
        for category in self.complaint_categories:
            if category == "food_quality":
                category_keywords[category] = ["cold", "taste", "quality", "fresh", "spoiled", "bad food"]
            elif category == "delivery_delay":
                category_keywords[category] = ["late", "delay", "slow", "waiting", "time", "delivery"]
            elif category == "wrong_order":
                category_keywords[category] = ["wrong", "incorrect", "missing", "forgot", "not what I ordered"]
            elif category == "billing":
                category_keywords[category] = ["charge", "bill", "payment", "refund", "money", "cost"]
            elif category == "product_defect":
                category_keywords[category] = ["broken", "defective", "not working", "damaged", "faulty"]
            elif category == "service_quality":
                category_keywords[category] = ["service", "staff", "rude", "unprofessional", "attitude"]
            elif category == "scheduling_issue":
                category_keywords[category] = ["appointment", "schedule", "booking", "time", "reschedule"]
            else:
                category_keywords[category] = [category.replace("_", " ")]
        
        # Find best matching category
        best_category = None
        best_score = 0
        
        for category, keywords in category_keywords.items():
            score = sum(1 for keyword in keywords if keyword in message_lower)
            if score > best_score:
                best_score = score
                best_category = category
        
        return best_category if best_score > 0 else "other"
    
    async def can_handle(self, intent: str, confidence: float) -> bool:
        """Check if this handler can process the given intent."""
        return intent in ["support", "complaint"] and confidence > 0.5
    
    async def get_context_summary(self, state: UnifiedBotState) -> str:
        """Get a summary of the current support context."""
        support_context = state.get("support_context", {})
        
        if not support_context:
            return "Support handler - No context available"
        
        summary_parts = [
            f"Support handler - Turns: {support_context.get('conversation_turns', 0)}"
        ]
        
        if support_context.get("issue_category"):
            summary_parts.append(f"Category: {support_context['issue_category']}")
        
        if support_context.get("last_sentiment"):
            sentiment = support_context["last_sentiment"]
            summary_parts.append(f"Sentiment: {sentiment['sentiment']} ({sentiment['emotion']})")
        
        escalation_level = support_context.get("escalation_level", 0)
        if escalation_level > 0:
            summary_parts.append(f"Escalation level: {escalation_level}")
        
        if support_context.get("human_handoff_requested"):
            summary_parts.append("Human handoff requested")
        
        return "; ".join(summary_parts)
    
    def _create_error_response(self, state: UnifiedBotState, error_message: str) -> HandlerResponse:
        """Create an error response."""
        return {
            "response": "I apologize, but I'm experiencing technical difficulties. Let me connect you with our support team right away.",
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
        """Get support handler status."""
        try:
            return {
                "handler_name": self.handler_name,
                "client_id": self.client_id,
                "initialized": self.initialized,
                "can_handle_intents": ["support", "complaint"],
                "active_tickets": len(self.active_tickets),
                "configuration": {
                    "escalation_threshold": self.escalation_threshold,
                    "satisfaction_tracking": self.satisfaction_tracking,
                    "complaint_categories": self.complaint_categories,
                    "human_handoff_enabled": self.human_handoff_enabled,
                    "max_conversation_turns": self.max_conversation_turns,
                    "enable_sentiment_analysis": self.enable_sentiment_analysis,
                    "auto_escalate_negative": self.auto_escalate_negative
                },
                "sentiment_cache_size": len(self.sentiment_analyzer.sentiment_cache),
                "satisfaction_stats": self.satisfaction_tracker.get_stats()
            }
            
        except Exception as e:
            return {
                "handler_name": self.handler_name,
                "error": str(e),
                "initialized": False
            }