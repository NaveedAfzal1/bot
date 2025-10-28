"""
Order entity extraction service using OpenAI GPT for natural language processing.

This module extracts order information from natural language messages,
including items, quantities, add-ons, delivery details, and payment preferences.
"""

import logging
import json
import re
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
import asyncio

from openai import AsyncOpenAI
from app.services.config import ClientConfig

logger = logging.getLogger(__name__)


class OrderEntity:
    """Represents an extracted order entity."""
    
    def __init__(self, item_name: str, quantity: int = 1, add_ons: List[str] = None, 
                 special_instructions: str = None):
        self.item_name = item_name
        self.quantity = quantity
        self.add_ons = add_ons or []
        self.special_instructions = special_instructions
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'item_name': self.item_name,
            'quantity': self.quantity,
            'add_ons': self.add_ons,
            'special_instructions': self.special_instructions
        }


class DeliveryInfo:
    """Represents extracted delivery information."""
    
    def __init__(self, address: str = None, delivery_type: str = "delivery", 
                 schedule: str = "now", notes: str = None):
        self.address = address
        self.delivery_type = delivery_type  # "delivery", "pickup", "dine_in"
        self.schedule = schedule  # "now", "asap", or specific time
        self.notes = notes
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'address': self.address,
            'delivery_type': self.delivery_type,
            'schedule': self.schedule,
            'notes': self.notes
        }


class PaymentInfo:
    """Represents extracted payment information."""
    
    def __init__(self, method: str = "cod", details: Dict[str, Any] = None):
        self.method = method  # "cod", "card", "online", "cash"
        self.details = details or {}
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'method': self.method,
            'details': self.details
        }


class OrderExtractionResult:
    """Complete order extraction result."""
    
    def __init__(self, items: List[OrderEntity], delivery: DeliveryInfo, 
                 payment: PaymentInfo, confidence: float, reasoning: str):
        self.items = items
        self.delivery = delivery
        self.payment = payment
        self.confidence = confidence
        self.reasoning = reasoning
        self.extracted_at = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'items': [item.to_dict() for item in self.items],
            'delivery': self.delivery.to_dict(),
            'payment': self.payment.to_dict(),
            'confidence': self.confidence,
            'reasoning': self.reasoning,
            'extracted_at': self.extracted_at.isoformat()
        }


class OrderEntityExtractor:
    """Extracts order entities from natural language using OpenAI GPT."""
    
    def __init__(self, client_config: ClientConfig, openai_api_key: Optional[str] = None,
                 model: str = "gpt-4o-mini"):
        self.client_config = client_config
        self.model = model
        self.openai_client = AsyncOpenAI(api_key=openai_api_key)
        
        # Build system prompt based on business type
        self.system_prompt = self._build_system_prompt()
        
        # Common patterns for different business types
        self.quantity_patterns = [
            r'(\d+)\s*x?\s*([a-zA-Z\s]+)',
            r'(\d+)\s+([a-zA-Z\s]+)',
            r'([a-zA-Z\s]+)\s*x\s*(\d+)',
            r'(one|two|three|four|five|six|seven|eight|nine|ten)\s+([a-zA-Z\s]+)'
        ]
        
        self.number_words = {
            'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
            'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10
        }
    
    def _build_system_prompt(self) -> str:
        """Build system prompt based on business configuration."""
        business_name = self.client_config.business_name
        business_type = self.client_config.business_type
        
        base_prompt = f"""You are an order processing assistant for {business_name}, a {business_type} business.

Your job is to extract order information from customer messages. Extract the following:

1. **Items**: Product/service names with quantities
2. **Add-ons/Modifications**: Any customizations, extras, or special requests
3. **Delivery Information**: Address, delivery type (delivery/pickup/dine-in), timing
4. **Payment Information**: Payment method preferences

"""
        
        if business_type == "restaurant":
            base_prompt += """
**Restaurant-specific guidelines:**
- Look for food items, drinks, sides
- Common add-ons: cheese, bacon, extra sauce, no onions, etc.
- Delivery types: delivery, pickup, dine-in
- Payment: cash on delivery (COD), card, online payment
- Timing: now, ASAP, specific time

**Example items:** burgers, pizza, fries, drinks, salads
**Example add-ons:** extra cheese, no pickles, spicy sauce, large size
"""
        
        elif business_type == "retail":
            base_prompt += """
**Retail-specific guidelines:**
- Look for product names, models, colors, sizes
- Common modifications: size, color, quantity, warranty
- Delivery types: shipping, store pickup, express delivery
- Payment: credit card, debit card, online payment, cash
- Timing: standard shipping, express, next-day

**Example items:** phones, laptops, clothes, accessories
**Example modifications:** blue color, size large, extended warranty
"""
        
        elif business_type == "service":
            base_prompt += """
**Service-specific guidelines:**
- Look for service types, packages, appointments
- Common modifications: service level, add-on services, special requirements
- Service types: on-site, remote, in-store
- Payment: cash, card, invoice, online
- Timing: specific date/time, ASAP, flexible

**Example services:** cleaning, repair, consultation, installation
**Example modifications:** deep cleaning, same-day service, weekend appointment
"""
        
        base_prompt += """
**Response Format:**
Respond with JSON in this exact structure:
{
    "items": [
        {
            "item_name": "Product/Service Name",
            "quantity": 2,
            "add_ons": ["extra cheese", "no onions"],
            "special_instructions": "any special notes"
        }
    ],
    "delivery": {
        "address": "customer address if provided",
        "delivery_type": "delivery/pickup/dine_in/shipping",
        "schedule": "now/asap/specific time",
        "notes": "delivery notes"
    },
    "payment": {
        "method": "cod/card/cash/online",
        "details": {}
    },
    "confidence": 0.85,
    "reasoning": "Brief explanation of extraction"
}

**Important:**
- Only extract information explicitly mentioned
- Use null for missing information
- Be conservative with confidence scores
- Include reasoning for your extraction decisions
"""
        
        return base_prompt
    
    async def extract_order_entities(
        self, 
        message: str, 
        conversation_context: Optional[str] = None,
        existing_order: Optional[Dict[str, Any]] = None
    ) -> OrderExtractionResult:
        """
        Extract order entities from a message.
        
        Args:
            message: The customer's message
            conversation_context: Previous conversation context
            existing_order: Existing order data for modifications
            
        Returns:
            OrderExtractionResult with extracted entities
        """
        try:
            # Build user prompt
            user_prompt = self._build_user_prompt(message, conversation_context, existing_order)
            
            # Call OpenAI API
            response = await self.openai_client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,  # Low temperature for consistent extraction
                max_tokens=500,
                timeout=15.0
            )
            
            # Parse response
            result = self._parse_extraction_response(response.choices[0].message.content)
            
            # Apply fallback extraction if AI fails
            if not result or result.confidence < 0.3:
                fallback_result = await self._fallback_extraction(message)
                if fallback_result and fallback_result.confidence > result.confidence if result else 0:
                    result = fallback_result
            
            logger.info(f"Extracted order entities with confidence: {result.confidence:.2f}")
            return result
            
        except Exception as e:
            logger.error(f"Order entity extraction error: {e}")
            return await self._fallback_extraction(message)
    
    def _build_user_prompt(
        self, 
        message: str, 
        conversation_context: Optional[str] = None,
        existing_order: Optional[Dict[str, Any]] = None
    ) -> str:
        """Build the user prompt for entity extraction."""
        prompt_parts = []
        
        if conversation_context:
            prompt_parts.append(f"Previous conversation:\n{conversation_context}\n")
        
        if existing_order:
            prompt_parts.append(f"Existing order data:\n{json.dumps(existing_order, indent=2)}\n")
        
        prompt_parts.append(f"Customer message to process:\n\"{message}\"")
        
        if existing_order:
            prompt_parts.append("\nNote: This might be a modification to the existing order. Extract any changes or additions.")
        
        return "\n".join(prompt_parts)
    
    def _parse_extraction_response(self, response_text: str) -> Optional[OrderExtractionResult]:
        """Parse the OpenAI response into OrderExtractionResult."""
        try:
            # Clean and parse JSON
            response_text = response_text.strip()
            
            # Handle code blocks
            if "```json" in response_text:
                start = response_text.find("```json") + 7
                end = response_text.find("```", start)
                response_text = response_text[start:end].strip()
            elif "```" in response_text:
                start = response_text.find("```") + 3
                end = response_text.rfind("```")
                response_text = response_text[start:end].strip()
            
            data = json.loads(response_text)
            
            # Parse items
            items = []
            for item_data in data.get('items', []):
                if item_data.get('item_name'):
                    items.append(OrderEntity(
                        item_name=item_data['item_name'],
                        quantity=item_data.get('quantity', 1),
                        add_ons=item_data.get('add_ons', []),
                        special_instructions=item_data.get('special_instructions')
                    ))
            
            # Parse delivery info
            delivery_data = data.get('delivery', {})
            delivery = DeliveryInfo(
                address=delivery_data.get('address'),
                delivery_type=delivery_data.get('delivery_type', 'delivery'),
                schedule=delivery_data.get('schedule', 'now'),
                notes=delivery_data.get('notes')
            )
            
            # Parse payment info
            payment_data = data.get('payment', {})
            payment = PaymentInfo(
                method=payment_data.get('method', 'cod'),
                details=payment_data.get('details', {})
            )
            
            confidence = float(data.get('confidence', 0.5))
            reasoning = data.get('reasoning', 'Extracted by AI')
            
            return OrderExtractionResult(items, delivery, payment, confidence, reasoning)
            
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error(f"Error parsing extraction response: {e}")
            logger.debug(f"Response text: {response_text}")
            return None
    
    async def _fallback_extraction(self, message: str) -> OrderExtractionResult:
        """Fallback extraction using pattern matching."""
        try:
            items = []
            delivery = DeliveryInfo()
            payment = PaymentInfo()
            
            message_lower = message.lower()
            
            # Extract quantities and items using patterns
            for pattern in self.quantity_patterns:
                matches = re.findall(pattern, message, re.IGNORECASE)
                for match in matches:
                    if len(match) == 2:
                        qty_str, item_name = match
                        
                        # Convert quantity
                        try:
                            quantity = int(qty_str)
                        except ValueError:
                            quantity = self.number_words.get(qty_str.lower(), 1)
                        
                        # Clean item name
                        item_name = item_name.strip()
                        if len(item_name) > 2:  # Avoid single letters
                            items.append(OrderEntity(item_name, quantity))
            
            # Extract delivery information
            if any(word in message_lower for word in ['deliver', 'delivery', 'send']):
                delivery.delivery_type = 'delivery'
            elif any(word in message_lower for word in ['pickup', 'collect', 'take away']):
                delivery.delivery_type = 'pickup'
            
            # Extract address patterns
            address_patterns = [
                r'(?:deliver to|send to|address:?)\s*([^.!?]+)',
                r'(?:my address is|address is)\s*([^.!?]+)'
            ]
            
            for pattern in address_patterns:
                match = re.search(pattern, message, re.IGNORECASE)
                if match:
                    delivery.address = match.group(1).strip()
                    break
            
            # Extract payment information
            if any(word in message_lower for word in ['cod', 'cash on delivery']):
                payment.method = 'cod'
            elif any(word in message_lower for word in ['card', 'credit', 'debit']):
                payment.method = 'card'
            elif 'cash' in message_lower:
                payment.method = 'cash'
            
            # Calculate confidence based on what we found
            confidence = 0.3  # Base fallback confidence
            if items:
                confidence += 0.3
            if delivery.address or delivery.delivery_type != 'delivery':
                confidence += 0.2
            if payment.method != 'cod':
                confidence += 0.1
            
            confidence = min(confidence, 0.8)  # Cap at 0.8 for fallback
            
            return OrderExtractionResult(
                items=items,
                delivery=delivery,
                payment=payment,
                confidence=confidence,
                reasoning="Fallback pattern-based extraction"
            )
            
        except Exception as e:
            logger.error(f"Fallback extraction error: {e}")
            return OrderExtractionResult(
                items=[],
                delivery=DeliveryInfo(),
                payment=PaymentInfo(),
                confidence=0.1,
                reasoning=f"Extraction failed: {str(e)}"
            )
    
    async def extract_modifications(
        self, 
        message: str, 
        existing_order: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract order modifications from a message."""
        try:
            # Build modification-specific prompt
            modification_prompt = f"""
The customer wants to modify their existing order. Here's the current order:
{json.dumps(existing_order, indent=2)}

Customer modification request: "{message}"

Extract what they want to change. Respond with JSON:
{{
    "action": "add/remove/modify/replace",
    "items_to_add": [...],
    "items_to_remove": [...],
    "items_to_modify": [...],
    "delivery_changes": {{}},
    "payment_changes": {{}},
    "confidence": 0.85,
    "reasoning": "explanation"
}}
"""
            
            response = await self.openai_client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are an order modification assistant. Extract modification requests accurately."},
                    {"role": "user", "content": modification_prompt}
                ],
                temperature=0.1,
                max_tokens=400,
                timeout=15.0
            )
            
            # Parse modification response
            response_text = response.choices[0].message.content.strip()
            
            try:
                if "```json" in response_text:
                    start = response_text.find("```json") + 7
                    end = response_text.find("```", start)
                    response_text = response_text[start:end].strip()
                
                modifications = json.loads(response_text)
                return modifications
                
            except json.JSONDecodeError:
                logger.error("Failed to parse modification response")
                return {"action": "unknown", "confidence": 0.1}
            
        except Exception as e:
            logger.error(f"Error extracting modifications: {e}")
            return {"action": "error", "confidence": 0.1, "error": str(e)}
    
    def validate_extracted_entities(self, result: OrderExtractionResult) -> Tuple[bool, List[str]]:
        """Validate extracted entities and return validation results."""
        is_valid = True
        errors = []
        
        # Validate items
        if not result.items:
            errors.append("No items found in the order")
            is_valid = False
        
        for item in result.items:
            if not item.item_name or len(item.item_name.strip()) < 2:
                errors.append(f"Invalid item name: '{item.item_name}'")
                is_valid = False
            
            if item.quantity <= 0:
                errors.append(f"Invalid quantity for {item.item_name}: {item.quantity}")
                is_valid = False
        
        # Validate delivery info for certain business types
        if self.client_config.business_type == "restaurant":
            if result.delivery.delivery_type == "delivery" and not result.delivery.address:
                errors.append("Delivery address is required for delivery orders")
                is_valid = False
        
        # Validate confidence threshold
        if result.confidence < 0.3:
            errors.append(f"Low extraction confidence: {result.confidence:.2f}")
            is_valid = False
        
        return is_valid, errors