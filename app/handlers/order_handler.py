"""
Order Handler for the unified customer support bot.

This handler processes order requests using entity extraction, menu validation,
pricing calculations, and order persistence to Google Sheets.
"""

import logging
import uuid
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.core.types import BaseHandler, UnifiedBotState, HandlerResponse
from app.services.config import ClientConfig
from app.services.order_extraction import OrderEntityExtractor, OrderExtractionResult
from app.services.menu_manager import MenuManager
from app.integrations.sheets import SheetsManager

logger = logging.getLogger(__name__)


class OrderHandler(BaseHandler):
    """
    Handler for order processing workflow.
    
    Manages the complete order lifecycle from entity extraction through
    menu validation, pricing, confirmation, and persistence.
    """
    
    def __init__(self, client_id: str, client_config: ClientConfig):
        self.client_id = client_id
        self.client_config = client_config
        self.handler_name = "order"
        
        # Initialize components
        self.entity_extractor = OrderEntityExtractor(client_config)
        self.menu_manager = MenuManager(client_config)
        
        # Initialize sheets manager if configured
        self.sheets_manager = None
        if client_config.sheets_config:
            self.sheets_manager = SheetsManager(
                spreadsheet_id=client_config.sheets_config.spreadsheet_id,
                credentials_file=client_config.sheets_config.credentials_file
            )
        
        # Order configuration
        self.order_config = client_config.order_config
        self.confirmation_required = self.order_config.confirmation_required
        self.enable_modifications = self.order_config.enable_modifications
        self.edit_timeout_minutes = self.order_config.edit_timeout_minutes
        
        # Response templates
        self.response_templates = self._build_response_templates()
        
        self.initialized = False
    
    def _build_response_templates(self) -> Dict[str, str]:
        """Build response templates based on business configuration."""
        business_name = self.client_config.business_name
        business_type = self.client_config.business_type
        tone = self.client_config.tone
        
        if business_type == "restaurant":
            item_type = "food items"
            action = "order"
        elif business_type == "retail":
            item_type = "products"
            action = "purchase"
        else:  # service
            item_type = "services"
            action = "book"
        
        templates = {
            "welcome": {
                "professional": f"Thank you for choosing {business_name}. I'll help you {action} {item_type} today.",
                "casual": f"Hey! Ready to {action} some great {item_type} from {business_name}?",
                "friendly": f"Hello! I'm excited to help you {action} {item_type} from {business_name}!"
            },
            "confirmation_prompt": {
                "professional": "Please review your order details above. Type 'confirm' to place your order or 'edit' to make changes.",
                "casual": "Look good? Type 'confirm' to place your order or 'edit' if you want to change anything!",
                "friendly": "How does this look? Type 'confirm' to place your order, or 'edit' if you'd like to make any changes!"
            },
            "order_confirmed": {
                "professional": f"Your order has been confirmed and submitted to {business_name}. You will receive a confirmation call shortly.",
                "casual": f"Awesome! Your order is in. {business_name} will give you a call to confirm!",
                "friendly": f"Perfect! Your order is confirmed. {business_name} will call you soon to confirm the details!"
            }
        }
        
        return {key: template_dict.get(tone, template_dict["friendly"]) 
                for key, template_dict in templates.items()}
    
    async def initialize_context(self, state: UnifiedBotState) -> UnifiedBotState:
        """Initialize order handler context."""
        try:
            # Initialize menu manager
            if not self.menu_manager.loaded:
                menu_loaded = await self.menu_manager.load_menu()
                if not menu_loaded:
                    logger.error(f"Failed to load menu for client: {self.client_id}")
            
            # Initialize sheets manager
            if self.sheets_manager and not self.sheets_manager.initialized:
                sheets_initialized = await self.sheets_manager.initialize()
                if not sheets_initialized:
                    logger.warning(f"Failed to initialize sheets for client: {self.client_id}")
            
            self.initialized = True
            
            # Set order context
            order_context = {
                "initialized_at": datetime.now().isoformat(),
                "handler_type": "order",
                "ready": self.initialized,
                "stage": "initial",  # initial, collecting, reviewing, confirming, confirmed
                "cart": [],
                "totals": {},
                "delivery_info": {},
                "payment_method": "cod",
                "order_id": None,
                "modifications_count": 0,
                "last_extraction": None,
                "confirmation_attempts": 0
            }
            
            state["order_context"] = order_context
            return state
            
        except Exception as e:
            logger.error(f"Error initializing order context: {e}")
            state["order_context"] = {"error": str(e), "ready": False}
            return state
    
    async def process_message(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Process an order message through the complete workflow."""
        try:
            # Ensure handler is initialized
            if not self.initialized:
                await self.initialize_context(state)
            
            if not self.initialized:
                return self._create_error_response(
                    state, 
                    "I'm having trouble accessing our menu right now. Please try again in a moment."
                )
            
            # Get order context
            order_context = state.get("order_context", {})
            current_stage = order_context.get("stage", "initial")
            
            # Handle different stages of the order process
            if current_stage == "initial":
                return await self._handle_initial_order(state, message)
            elif current_stage == "collecting":
                return await self._handle_order_collection(state, message)
            elif current_stage == "reviewing":
                return await self._handle_order_review(state, message)
            elif current_stage == "confirming":
                return await self._handle_order_confirmation(state, message)
            else:
                # Reset to initial if in unknown stage
                order_context["stage"] = "initial"
                state["order_context"] = order_context
                return await self._handle_initial_order(state, message)
            
        except Exception as e:
            logger.error(f"Error processing order message: {e}")
            return self._create_error_response(state, str(e))
    
    async def _handle_initial_order(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Handle initial order request."""
        try:
            # Extract order entities
            conversation_context = await self._get_conversation_context(state)
            extraction_result = await self.entity_extractor.extract_order_entities(
                message=message,
                conversation_context=conversation_context
            )
            
            # Validate extraction
            if extraction_result.confidence < 0.3 or not extraction_result.items:
                return await self._handle_unclear_order(state, message, extraction_result)
            
            # Validate items against menu
            validated_cart, validation_errors = await self._validate_order_items(extraction_result.items)
            
            if validation_errors:
                return await self._handle_validation_errors(state, validation_errors, extraction_result)
            
            if not validated_cart:
                return self._create_error_response(
                    state,
                    "I couldn't find any valid items in your order. Could you please specify what you'd like to order?"
                )
            
            # Calculate pricing
            delivery_type = extraction_result.delivery.delivery_type
            totals = self.menu_manager.calculate_order_totals(validated_cart, delivery_type)
            
            # Validate business rules
            rules_valid, rules_errors = self.menu_manager.validate_business_rules(totals)
            if not rules_valid:
                return await self._handle_business_rules_errors(state, rules_errors)
            
            # Update order context
            order_context = state["order_context"]
            order_context.update({
                "stage": "reviewing",
                "cart": validated_cart,
                "totals": totals,
                "delivery_info": extraction_result.delivery.to_dict(),
                "payment_method": extraction_result.payment.method,
                "last_extraction": extraction_result.to_dict()
            })
            state["order_context"] = order_context
            
            # Generate order summary
            summary_text = self._generate_order_summary(totals, extraction_result.delivery, extraction_result.payment)
            
            if self.confirmation_required:
                response_text = f"{summary_text}\n\n{self.response_templates['confirmation_prompt']}"
                requires_followup = True
            else:
                # Auto-confirm if confirmation not required
                return await self._confirm_order(state)
            
            return {
                "response": response_text,
                "updated_state": state,
                "requires_followup": requires_followup,
                "escalate_to_human": False,
                "log_data": {
                    "handler": self.handler_name,
                    "stage": "reviewing",
                    "items_count": len(validated_cart),
                    "total_amount": totals["grand_total"],
                    "extraction_confidence": extraction_result.confidence
                }
            }
            
        except Exception as e:
            logger.error(f"Error handling initial order: {e}")
            return self._create_error_response(state, str(e))
    
    async def _handle_order_collection(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Handle additional information collection."""
        # This would handle cases where we need more info (address, payment, etc.)
        # For now, redirect to initial handling
        return await self._handle_initial_order(state, message)
    
    async def _handle_order_review(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Handle order review and modification requests."""
        try:
            message_lower = message.lower().strip()
            order_context = state["order_context"]
            
            # Handle confirmation
            if any(word in message_lower for word in ["confirm", "yes", "place order", "proceed"]):
                return await self._confirm_order(state)
            
            # Handle edits/modifications
            elif any(word in message_lower for word in ["edit", "change", "modify", "update"]):
                order_context["stage"] = "collecting"
                state["order_context"] = order_context
                
                return {
                    "response": "What would you like to change in your order?",
                    "updated_state": state,
                    "requires_followup": True,
                    "escalate_to_human": False,
                    "log_data": {"handler": self.handler_name, "action": "edit_requested"}
                }
            
            # Handle cancellation
            elif any(word in message_lower for word in ["cancel", "nevermind", "stop"]):
                order_context["stage"] = "initial"
                order_context["cart"] = []
                state["order_context"] = order_context
                
                return {
                    "response": "Your order has been cancelled. Let me know if you'd like to start a new order!",
                    "updated_state": state,
                    "requires_followup": False,
                    "escalate_to_human": False,
                    "log_data": {"handler": self.handler_name, "action": "order_cancelled"}
                }
            
            # Try to interpret as modifications
            else:
                return await self._handle_order_modifications(state, message)
            
        except Exception as e:
            logger.error(f"Error handling order review: {e}")
            return self._create_error_response(state, str(e))
    
    async def _handle_order_confirmation(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Handle final order confirmation."""
        # This stage would handle any final confirmations or payment processing
        return await self._confirm_order(state)
    
    async def _confirm_order(self, state: UnifiedBotState) -> HandlerResponse:
        """Confirm and persist the order."""
        try:
            order_context = state["order_context"]
            
            # Generate order ID
            order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
            
            # Prepare order data for persistence
            order_data = {
                "order_id": order_id,
                "session_id": state["session_id"],
                "client_id": state["client_id"],
                "user_id": state["user_profile"]["user_id"],
                "user_name": state["user_profile"].get("name", ""),
                "phone": state["user_profile"].get("phone", ""),
                "address": order_context["delivery_info"].get("address", ""),
                "delivery_type": order_context["delivery_info"].get("delivery_type", "delivery"),
                "schedule": order_context["delivery_info"].get("schedule", "now"),
                "payment_method": order_context.get("payment_method", "cod"),
                "subtotal": order_context["totals"]["subtotal"],
                "tax_amount": order_context["totals"]["tax_amount"],
                "delivery_fee": order_context["totals"]["delivery_fee"],
                "grand_total": order_context["totals"]["grand_total"],
                "currency": order_context["totals"]["currency"],
                "status": "confirmed",
                "created_at": datetime.now().isoformat(),
                "items": order_context["totals"]["item_details"],
                "notes": order_context["delivery_info"].get("notes", ""),
                "special_instructions": ""
            }
            
            # Persist to Google Sheets
            persistence_success = True
            if self.sheets_manager:
                persistence_success = await self.sheets_manager.write_order(order_data)
                if not persistence_success:
                    logger.error(f"Failed to persist order {order_id} to sheets")
            
            # Update order context
            order_context.update({
                "stage": "confirmed",
                "order_id": order_id,
                "confirmed_at": datetime.now().isoformat()
            })
            state["order_context"] = order_context
            
            # Generate confirmation response
            confirmation_text = f"{self.response_templates['order_confirmed']}\n\n"
            confirmation_text += f"**Order ID:** {order_id}\n"
            confirmation_text += f"**Total:** {order_context['totals']['currency']}{order_context['totals']['grand_total']}"
            
            if not persistence_success:
                confirmation_text += "\n\n*Note: There was an issue saving your order details, but your order has been received.*"
            
            return {
                "response": confirmation_text,
                "updated_state": state,
                "requires_followup": False,
                "escalate_to_human": not persistence_success,
                "log_data": {
                    "handler": self.handler_name,
                    "action": "order_confirmed",
                    "order_id": order_id,
                    "total_amount": order_context["totals"]["grand_total"],
                    "persistence_success": persistence_success
                }
            }
            
        except Exception as e:
            logger.error(f"Error confirming order: {e}")
            return self._create_error_response(state, f"Error confirming order: {str(e)}")
    
    async def _validate_order_items(self, items: List) -> tuple:
        """Validate order items against menu."""
        validated_cart = []
        validation_errors = []
        
        for item in items:
            item_name = item.item_name
            quantity = item.quantity
            add_ons = item.add_ons or []
            
            # Validate item
            is_valid, menu_item, errors = self.menu_manager.validate_item(item_name)
            
            if not is_valid:
                validation_errors.extend(errors)
                continue
            
            # Validate add-ons
            valid_addons = []
            for addon_name in add_ons:
                addon_valid, addon, addon_errors = self.menu_manager.validate_addon(addon_name, menu_item.sku)
                if addon_valid:
                    valid_addons.append(addon_name)
                else:
                    validation_errors.extend(addon_errors)
            
            # Add to validated cart
            validated_cart.append({
                "item_name": menu_item.name,
                "sku": menu_item.sku,
                "quantity": quantity,
                "add_ons": valid_addons,
                "special_instructions": item.special_instructions
            })
        
        return validated_cart, validation_errors
    
    def _generate_order_summary(self, totals: Dict[str, Any], delivery_info, payment_info) -> str:
        """Generate a formatted order summary."""
        summary_parts = ["**Order Summary:**\n"]
        
        # Items
        for item in totals["item_details"]:
            item_line = f"{item['quantity']}× {item['name']}"
            if item.get('addons'):
                addon_names = [addon['name'] for addon in item['addons']]
                item_line += f" ({', '.join(addon_names)})"
            item_line += f" - {totals['currency']}{item['line_total']}"
            summary_parts.append(item_line)
        
        summary_parts.append("")  # Empty line
        
        # Totals
        summary_parts.append(f"**Subtotal:** {totals['currency']}{totals['subtotal']}")
        if totals['tax_amount'] > 0:
            summary_parts.append(f"**Tax:** {totals['currency']}{totals['tax_amount']}")
        if totals['delivery_fee'] > 0:
            summary_parts.append(f"**Delivery Fee:** {totals['currency']}{totals['delivery_fee']}")
        else:
            summary_parts.append("**Delivery Fee:** FREE")
        
        summary_parts.append(f"**Grand Total:** {totals['currency']}{totals['grand_total']}")
        summary_parts.append("")  # Empty line
        
        # Delivery info
        if delivery_info.address:
            summary_parts.append(f"**Deliver to:** {delivery_info.address}")
        summary_parts.append(f"**Delivery Type:** {delivery_info.delivery_type.title()}")
        summary_parts.append(f"**Payment:** {payment_info.method.upper()}")
        
        return "\n".join(summary_parts)
    
    async def _get_conversation_context(self, state: UnifiedBotState) -> Optional[str]:
        """Get conversation context for entity extraction."""
        try:
            conversation_memory = state.get("conversation_memory", [])
            if not conversation_memory:
                return None
            
            # Get last few messages
            recent_messages = conversation_memory[-4:]  # Last 2 exchanges
            
            context_parts = []
            for msg in recent_messages:
                sender = msg["sender"].upper()
                content = msg["content"][:150]  # Limit length
                context_parts.append(f"{sender}: {content}")
            
            return "\n".join(context_parts) if context_parts else None
            
        except Exception as e:
            logger.error(f"Error getting conversation context: {e}")
            return None
    
    async def can_handle(self, intent: str, confidence: float) -> bool:
        """Check if this handler can process the given intent."""
        return intent == "order" and confidence > 0.5
    
    async def get_context_summary(self, state: UnifiedBotState) -> str:
        """Get a summary of the current order context."""
        order_context = state.get("order_context", {})
        
        if not order_context:
            return "Order handler - No context available"
        
        summary_parts = [
            f"Order handler - Stage: {order_context.get('stage', 'unknown')}"
        ]
        
        cart = order_context.get("cart", [])
        if cart:
            summary_parts.append(f"Items in cart: {len(cart)}")
        
        totals = order_context.get("totals", {})
        if totals.get("grand_total"):
            summary_parts.append(f"Total: {totals.get('currency', '₹')}{totals['grand_total']}")
        
        if order_context.get("order_id"):
            summary_parts.append(f"Order ID: {order_context['order_id']}")
        
        return "; ".join(summary_parts)
    
    def _create_error_response(self, state: UnifiedBotState, error_message: str) -> HandlerResponse:
        """Create an error response."""
        return {
            "response": "I'm having trouble processing your order right now. Let me connect you with our support team.",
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
        """Get order handler status."""
        try:
            menu_summary = self.menu_manager.get_menu_summary()
            sheets_stats = {}
            
            if self.sheets_manager:
                sheets_stats = await self.sheets_manager.get_stats()
            
            return {
                "handler_name": self.handler_name,
                "client_id": self.client_id,
                "initialized": self.initialized,
                "can_handle_intents": ["order"],
                "menu_loaded": self.menu_manager.loaded,
                "menu_summary": menu_summary,
                "sheets_initialized": self.sheets_manager.initialized if self.sheets_manager else False,
                "sheets_stats": sheets_stats,
                "configuration": {
                    "confirmation_required": self.confirmation_required,
                    "enable_modifications": self.enable_modifications,
                    "edit_timeout_minutes": self.edit_timeout_minutes
                }
            }
            
        except Exception as e:
            return {
                "handler_name": self.handler_name,
                "error": str(e),
                "initialized": False
            }
    
    # Additional helper methods would go here for handling modifications, 
    # validation errors, business rules errors, etc.