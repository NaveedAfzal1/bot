"""
Placeholder handler for testing the orchestrator system.

This handler provides basic responses while the specialized handlers are being implemented.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.core.types import BaseHandler, UnifiedBotState, HandlerResponse
from app.services.config import ClientConfig

logger = logging.getLogger(__name__)


class PlaceholderHandler(BaseHandler):
    """
    Placeholder handler that provides basic responses for all intents.
    This will be replaced by specialized handlers (FAQ, Order, Support).
    """
    
    def __init__(self, handler_name: str = "placeholder"):
        self.handler_name = handler_name
        self.response_templates = {
            "restaurant": {
                "friendly": "Hi there! Welcome to {business_name}. I'm here to help with your {intent} request. Our specialized handlers are being set up to serve you better!",
                "professional": "Thank you for contacting {business_name}. I'm ready to assist with your {intent} inquiry. Our system is being optimized for your needs.",
                "casual": "Hey! Thanks for reaching out to {business_name}. Got your {intent} message - we're getting everything ready to help you out!"
            },
            "retail": {
                "friendly": "Hello! Welcome to {business_name}. I'd be happy to help with your {intent} request. We're setting up our specialized systems to serve you better!",
                "professional": "Thank you for contacting {business_name}. I'm here to assist with your {intent} inquiry. Our product specialists will be available shortly.",
                "casual": "Hi there! Thanks for checking out {business_name}. I see you need help with {intent} - we're getting our systems ready!"
            },
            "service": {
                "friendly": "Hello! Welcome to {business_name}. I'm here to help with your {intent} request. Our service coordinators are being connected to assist you!",
                "professional": "Thank you for contacting {business_name}. I'm ready to assist with your {intent} inquiry. Our specialized service team will be available shortly.",
                "casual": "Hey! Thanks for reaching out to {business_name}. Got your {intent} request - our team is getting ready to help!"
            }
        }
    
    async def process_message(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Process a message with placeholder responses."""
        try:
            # Get client configuration
            client_config_dict = state.get("client_config", {})
            business_name = client_config_dict.get("business_name", "Our Business")
            business_type = client_config_dict.get("business_type", "restaurant")
            tone = client_config_dict.get("tone", "friendly")
            
            # Get the last classified intent
            intent = state.get("last_intent", "general")
            
            # Generate response based on business type and tone
            response_template = self.response_templates.get(business_type, self.response_templates["restaurant"])
            response_text = response_template.get(tone, response_template["friendly"])
            
            # Format the response
            formatted_response = response_text.format(
                business_name=business_name,
                intent=intent
            )
            
            # Add some intent-specific information
            if intent == "order":
                formatted_response += " Once our order system is ready, you'll be able to browse our menu and place orders easily."
            elif intent == "faq":
                formatted_response += " Our knowledge base will soon provide instant answers to your questions."
            elif intent == "support":
                formatted_response += " Our support team will be able to help with any issues or concerns you have."
            elif intent == "complaint":
                formatted_response += " We take all feedback seriously and will ensure your concerns are addressed promptly."
            
            # Update conversation stage
            state["conversation_stage"] = "placeholder_response"
            
            # Log the interaction
            log_data = {
                "handler": self.handler_name,
                "intent": intent,
                "business_type": business_type,
                "tone": tone,
                "message_length": len(message),
                "response_length": len(formatted_response)
            }
            
            return {
                "response": formatted_response,
                "updated_state": state,
                "requires_followup": False,
                "escalate_to_human": False,
                "log_data": log_data
            }
            
        except Exception as e:
            logger.error(f"Placeholder handler error: {e}")
            
            # Fallback response
            fallback_response = "I'm here to help! Our system is being set up to provide you with the best possible assistance."
            
            return {
                "response": fallback_response,
                "updated_state": state,
                "requires_followup": False,
                "escalate_to_human": True,
                "log_data": {"error": str(e), "handler": self.handler_name}
            }
    
    async def can_handle(self, intent: str, confidence: float) -> bool:
        """Placeholder handler can handle any intent (for testing)."""
        return True
    
    async def get_context_summary(self, state: UnifiedBotState) -> str:
        """Get context summary for this handler."""
        message_count = len(state.get("conversation_memory", []))
        current_stage = state.get("conversation_stage", "unknown")
        return f"Placeholder handler - {message_count} messages, stage: {current_stage}"
    
    async def initialize_context(self, state: UnifiedBotState) -> UnifiedBotState:
        """Initialize placeholder handler context."""
        # Set basic context
        placeholder_context = {
            "initialized_at": datetime.now().isoformat(),
            "handler_type": "placeholder",
            "ready": True
        }
        
        # Store in the appropriate context field based on current handler
        current_handler = state.get("current_handler", "faq")
        if current_handler == "faq":
            state["faq_context"] = placeholder_context
        elif current_handler == "order":
            state["order_context"] = placeholder_context
        elif current_handler == "support":
            state["support_context"] = placeholder_context
        
        return state
    
    async def get_status(self) -> Dict[str, Any]:
        """Get handler status."""
        return {
            "handler_name": self.handler_name,
            "status": "active",
            "can_handle_intents": ["order", "faq", "support", "complaint", "general"],
            "response_templates_loaded": len(self.response_templates),
            "ready": True
        }