"""
Central orchestrator for the unified customer support bot.

The orchestrator coordinates conversation flow between different handlers,
manages state transitions, and ensures consistent user experience.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
import asyncio

from app.core.types import (
    UnifiedBotState, HandlerResponse, BaseHandler, IntentClassification,
    BotError, HandlerError, IntentType
)
from app.core.state import StateManager
from app.services.config import ClientConfig

logger = logging.getLogger(__name__)


class ConversationOrchestrator:
    """
    Central orchestrator that manages conversation flow and handler coordination.
    """
    
    def __init__(self, state_manager: StateManager):
        self.state_manager = state_manager
        self.handlers: Dict[str, BaseHandler] = {}
        self.intent_router = None
        self.conversation_history_limit = 20
        self.max_handler_switches = 5  # Prevent infinite loops
    
    def register_handler(self, handler_name: str, handler: BaseHandler):
        """Register a conversation handler."""
        self.handlers[handler_name] = handler
        logger.info(f"Registered handler: {handler_name}")
    
    def register_intent_router(self, router):
        """Register the intent classification router."""
        self.intent_router = router
        logger.info("Registered intent router")
    
    async def process_message(
        self, 
        client_id: str, 
        session_id: str, 
        message: str, 
        client_config: ClientConfig
    ) -> HandlerResponse:
        """
        Main orchestration method that processes a user message.
        
        Flow:
        1. Get/create conversation state
        2. Classify intent if needed
        3. Route to appropriate handler
        4. Process message with handler
        5. Handle state transitions
        6. Update and save state
        7. Return response
        """
        try:
            # Get or create conversation state
            state = await self.state_manager.get_state(session_id, client_id)
            if not state:
                state = await self.state_manager.create_new_state(session_id, client_id, f"user_{session_id[:8]}")
                state["client_config"] = client_config.dict()
            
            # Add user message to conversation memory
            state = await self.state_manager.add_message(state, "user", message)
            
            # Track handler switches to prevent loops
            handler_switches = 0
            original_handler = state["current_handler"]
            
            while handler_switches < self.max_handler_switches:
                # Classify intent if we don't have a current handler or confidence is low
                if (state["current_handler"] == "faq" and state["intent_confidence"] < 0.7) or not state["current_handler"]:
                    intent_result = await self._classify_intent(message, state, client_config)
                    state["intent_confidence"] = intent_result["confidence"]
                    
                    # Determine target handler based on intent
                    target_handler = self._get_handler_for_intent(intent_result["intent"])
                    
                    # Switch handler if needed
                    if target_handler != state["current_handler"]:
                        logger.info(f"Switching handler from {state['current_handler']} to {target_handler}")
                        state = await self._switch_handler(state, target_handler)
                        handler_switches += 1
                
                # Get the current handler
                current_handler_name = state["current_handler"]
                handler = self.handlers.get(current_handler_name)
                
                if not handler:
                    logger.error(f"Handler not found: {current_handler_name}")
                    return await self._create_error_response(
                        state, 
                        f"System error: Handler '{current_handler_name}' not available"
                    )
                
                # Process message with current handler
                try:
                    handler_response = await handler.process_message(state, message)
                    
                    # Update state with handler response
                    state = handler_response["updated_state"]
                    
                    # Check if handler requests a switch
                    if handler_response.get("switch_to_handler"):
                        target_handler = handler_response["switch_to_handler"]
                        if target_handler != current_handler_name:
                            logger.info(f"Handler requested switch to: {target_handler}")
                            state = await self._switch_handler(state, target_handler)
                            handler_switches += 1
                            continue  # Process with new handler
                    
                    # Add bot response to conversation memory
                    state = await self.state_manager.add_message(
                        state, 
                        "bot", 
                        handler_response["response"],
                        intent=state.get("last_intent"),
                        handler=current_handler_name
                    )
                    
                    # Save updated state
                    await self.state_manager.save_state(state)
                    
                    # Log conversation metrics
                    await self._log_conversation_metrics(state, handler_response, client_config)
                    
                    return handler_response
                    
                except HandlerError as e:
                    logger.error(f"Handler error in {current_handler_name}: {e}")
                    return await self._create_error_response(state, str(e))
                
                except Exception as e:
                    logger.error(f"Unexpected error in handler {current_handler_name}: {e}")
                    return await self._create_error_response(
                        state, 
                        "I'm experiencing technical difficulties. Please try again."
                    )
            
            # If we've exceeded max handler switches, return error
            logger.warning(f"Exceeded max handler switches ({self.max_handler_switches}) for session {session_id}")
            return await self._create_error_response(
                state,
                "I'm having trouble understanding your request. Let me connect you with our support team."
            )
            
        except Exception as e:
            logger.error(f"Orchestrator error: {e}")
            # Try to create a basic error response
            try:
                error_state = await self.state_manager.get_state(session_id, client_id)
                if error_state:
                    return await self._create_error_response(error_state, "System error occurred")
            except:
                pass
            
            # Fallback response
            return {
                "response": "I'm experiencing technical difficulties. Please try again later.",
                "updated_state": {},
                "requires_followup": False,
                "escalate_to_human": True,
                "log_data": {"error": str(e)}
            }
    
    async def _classify_intent(
        self, 
        message: str, 
        state: UnifiedBotState, 
        client_config: ClientConfig
    ) -> IntentClassification:
        """Classify the intent of a user message with enhanced context."""
        try:
            if self.intent_router:
                # Get conversation context for better classification
                context = await self.state_manager.get_conversation_context(state, max_messages=5)
                
                # Extract conversation history for pattern analysis
                conversation_history = []
                for msg in state.get("conversation_memory", [])[-10:]:  # Last 10 messages
                    if msg["sender"] == "user":
                        conversation_history.append(msg["content"])
                
                intent_result = await self.intent_router.classify_intent(
                    message, 
                    context=context,
                    client_config=client_config,
                    conversation_history=conversation_history
                )
                
                # Store the classified intent in state
                state["last_intent"] = intent_result["intent"]
                
                return intent_result
            else:
                # Fallback to simple keyword-based classification
                return await self._simple_intent_classification(message, client_config)
                
        except Exception as e:
            logger.error(f"Intent classification error: {e}")
            # Fallback to FAQ handler
            return {
                "intent": "faq",
                "confidence": 0.5,
                "reasoning": "Fallback due to classification error",
                "requires_clarification": False
            }
    
    async def _simple_intent_classification(self, message: str, client_config: ClientConfig) -> IntentClassification:
        """Simple keyword-based intent classification as fallback."""
        message_lower = message.lower()
        
        # Order keywords
        order_keywords = ["order", "buy", "purchase", "menu", "food", "delivery", "cart", "checkout"]
        if any(keyword in message_lower for keyword in order_keywords):
            return {
                "intent": "order",
                "confidence": 0.7,
                "reasoning": "Contains order-related keywords",
                "requires_clarification": False
            }
        
        # Support/complaint keywords
        support_keywords = ["complaint", "problem", "issue", "wrong", "missing", "refund", "cancel"]
        if any(keyword in message_lower for keyword in support_keywords):
            return {
                "intent": "support",
                "confidence": 0.7,
                "reasoning": "Contains support-related keywords",
                "requires_clarification": False
            }
        
        # Default to FAQ
        return {
            "intent": "faq",
            "confidence": 0.6,
            "reasoning": "Default classification",
            "requires_clarification": False
        }
    
    def _get_handler_for_intent(self, intent: IntentType) -> str:
        """Map intent to handler name."""
        intent_handler_map = {
            "order": "order",
            "faq": "faq",
            "support": "support",
            "complaint": "support",
            "general": "faq"
        }
        return intent_handler_map.get(intent, "faq")
    
    async def _switch_handler(self, state: UnifiedBotState, target_handler: str) -> UnifiedBotState:
        """Switch to a different handler and initialize its context."""
        try:
            # Get the target handler
            handler = self.handlers.get(target_handler)
            if not handler:
                logger.error(f"Cannot switch to unknown handler: {target_handler}")
                return state
            
            # Initialize context for the new handler
            state = await handler.initialize_context(state)
            
            # Update current handler
            state["current_handler"] = target_handler
            state["conversation_stage"] = "initial"
            
            logger.info(f"Successfully switched to handler: {target_handler}")
            return state
            
        except Exception as e:
            logger.error(f"Error switching to handler {target_handler}: {e}")
            return state
    
    async def _create_error_response(self, state: UnifiedBotState, error_message: str) -> HandlerResponse:
        """Create a standardized error response."""
        try:
            # Save state if possible
            await self.state_manager.save_state(state)
        except:
            pass
        
        return {
            "response": error_message,
            "updated_state": state,
            "requires_followup": False,
            "escalate_to_human": True,
            "log_data": {
                "error": True,
                "error_message": error_message,
                "timestamp": datetime.now().isoformat()
            }
        }
    
    async def _log_conversation_metrics(
        self, 
        state: UnifiedBotState, 
        response: HandlerResponse, 
        client_config: ClientConfig
    ):
        """Log conversation metrics for analytics."""
        try:
            metrics = {
                "client_id": state["client_id"],
                "session_id": state["session_id"],
                "handler": state["current_handler"],
                "intent": state.get("last_intent"),
                "intent_confidence": state.get("intent_confidence", 0),
                "message_count": len(state["conversation_memory"]),
                "requires_followup": response.get("requires_followup", False),
                "escalate_to_human": response.get("escalate_to_human", False),
                "business_type": client_config.business_type,
                "timestamp": datetime.now().isoformat()
            }
            
            # Log to structured logger (can be sent to analytics service)
            logger.info("Conversation metrics", extra={"metrics": metrics})
            
        except Exception as e:
            logger.error(f"Error logging conversation metrics: {e}")
    
    async def get_handler_status(self) -> Dict[str, Any]:
        """Get status of all registered handlers."""
        status = {
            "registered_handlers": list(self.handlers.keys()),
            "intent_router_available": self.intent_router is not None,
            "total_handlers": len(self.handlers)
        }
        
        # Get handler-specific status if available
        for name, handler in self.handlers.items():
            try:
                if hasattr(handler, 'get_status'):
                    status[f"{name}_status"] = await handler.get_status()
            except Exception as e:
                status[f"{name}_status"] = f"Error: {e}"
        
        return status
    
    async def reset_conversation(self, session_id: str, client_id: str) -> bool:
        """Reset a conversation to initial state."""
        try:
            state = await self.state_manager.get_state(session_id, client_id)
            if not state:
                return False
            
            # Reset to initial state
            state["current_handler"] = "faq"
            state["conversation_stage"] = "initial"
            state["intent_confidence"] = 0.0
            state["faq_context"] = None
            state["order_context"] = None
            state["support_context"] = None
            
            # Keep user profile and basic session info, clear conversation memory
            state["conversation_memory"] = []
            state["compressed_history"] = ""
            
            await self.state_manager.save_state(state)
            logger.info(f"Reset conversation for session {session_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error resetting conversation: {e}")
            return False