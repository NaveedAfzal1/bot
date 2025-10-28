"""
Intent classification router for the unified customer support bot.

This module handles intelligent routing of user messages to appropriate handlers
based on intent classification using OpenAI GPT models.
"""

import logging
import json
import asyncio
from typing import Dict, Any, Optional, List
import openai
from openai import AsyncOpenAI
import os
from datetime import datetime

from app.core.types import IntentClassification, IntentType
from app.services.config import ClientConfig

logger = logging.getLogger(__name__)


class IntentRouter:
    """
    Intelligent intent classification router using OpenAI GPT models.
    """
    
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4o-mini"):
        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("OpenAI API key not provided. Intent classification will use fallback mode.")
            self.client = None
        else:
            logger.info("OpenAI API key found. Using AI-powered intent classification.")
            self.client = AsyncOpenAI(api_key=api_key)
        self.model = model
        self.classification_cache = {}  # Simple cache for repeated queries
        self.cache_ttl = 300  # 5 minutes
        
        # Enhanced intent classification prompts with examples
        self.system_prompt = """You are an expert intent classifier for customer support conversations. 
Your job is to classify user messages into one of these categories with high accuracy:

## Intent Categories:

1. **order** - User wants to place an order, buy something, or inquire about products/menu
   Examples: "I want to order 2 burgers", "Can I see your menu?", "How much is the pizza?", "I'd like to buy this product"

2. **faq** - User has questions about business info, policies, hours, general information
   Examples: "What are your hours?", "Do you deliver?", "What's your return policy?", "Where are you located?"

3. **support** - User needs help with existing orders, technical issues, or general assistance
   Examples: "I need help with my order", "My account isn't working", "Can you help me track my delivery?"

4. **complaint** - User is specifically complaining about service, product quality, or experience
   Examples: "My food was cold", "This is terrible service", "I'm very disappointed", "I want a refund"

5. **general** - Casual conversation, greetings, thanks, or unclear intent
   Examples: "Hello", "Thank you", "How are you?", "Good morning"

## Classification Guidelines:
- Consider conversation context and business type
- Look for emotional indicators (complaints often have negative sentiment)
- Distinguish between information seeking (faq) and action requests (order/support)
- Use high confidence (>0.8) only when very certain
- Set requires_clarification=true if intent is ambiguous

Respond with a JSON object containing:
- "intent": one of the 5 categories above
- "confidence": float between 0.0 and 1.0 (be conservative with high scores)
- "reasoning": brief explanation of your classification
- "requires_clarification": boolean if the intent is unclear or confidence < 0.7"""

    async def classify_intent(
        self, 
        message: str, 
        context: Optional[str] = None,
        client_config: Optional[ClientConfig] = None,
        conversation_history: Optional[List[str]] = None
    ) -> IntentClassification:
        """
        Classify the intent of a user message with advanced analysis.
        
        Args:
            message: The user's message to classify
            context: Previous conversation context
            client_config: Client configuration for business-specific classification
            conversation_history: List of previous messages for pattern analysis
            
        Returns:
            IntentClassification with intent, confidence, reasoning, and clarification flag
        """
        # Fallback mode when no API key is available
        if not self.client:
            return self._fallback_classify_intent(message, client_config)
            
        try:
            # Check cache first
            cache_key = self._get_cache_key(message, context)
            cached_result = self._get_cached_result(cache_key)
            if cached_result:
                logger.info(f"Intent from cache: {cached_result['intent']} (confidence: {cached_result['confidence']})")
                return cached_result
            
            # Analyze conversation patterns if history is available
            conversation_patterns = None
            if conversation_history:
                conversation_patterns = await self.analyze_conversation_patterns(conversation_history)
            
            # Build the classification prompt
            user_prompt = self._build_classification_prompt(message, context, client_config)
            
            # Call OpenAI API with retry logic
            result = None
            for attempt in range(2):  # Try twice
                try:
                    response = await self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {"role": "system", "content": self.system_prompt},
                            {"role": "user", "content": user_prompt}
                        ],
                        temperature=0.1,  # Low temperature for consistent classification
                        max_tokens=250,   # Increased for detailed reasoning
                        timeout=15.0      # Increased timeout
                    )
                    
                    # Parse the response
                    result = self._parse_classification_response(response.choices[0].message.content)
                    break
                    
                except Exception as api_error:
                    logger.warning(f"OpenAI API attempt {attempt + 1} failed: {api_error}")
                    if attempt == 1:  # Last attempt
                        raise api_error
                    await asyncio.sleep(1)  # Brief delay before retry
            
            if not result:
                raise Exception("Failed to get classification result")
            
            # Calibrate confidence based on additional factors
            calibrated_result = await self.calibrate_confidence(
                result, message, context, conversation_patterns
            )
            
            # Apply business-specific confidence threshold
            if client_config:
                threshold = await self.get_classification_confidence_threshold(client_config)
                if calibrated_result["confidence"] < threshold:
                    calibrated_result["requires_clarification"] = True
                    calibrated_result["reasoning"] += f" (Below threshold: {threshold})"
            
            # Cache the result
            self._cache_result(cache_key, calibrated_result)
            
            logger.info(
                f"Intent classified: {calibrated_result['intent']} "
                f"(confidence: {calibrated_result['confidence']:.2f}, "
                f"clarification: {calibrated_result['requires_clarification']})"
            )
            
            return calibrated_result
            
        except Exception as e:
            logger.error(f"Intent classification error: {e}")
            fallback_result = self._fallback_classification(message)
            
            # Still try to calibrate fallback result
            if conversation_history:
                conversation_patterns = await self.analyze_conversation_patterns(conversation_history)
                fallback_result = await self.calibrate_confidence(
                    fallback_result, message, context, conversation_patterns
                )
            
            return fallback_result
    
    def _build_classification_prompt(
        self, 
        message: str, 
        context: Optional[str], 
        client_config: Optional[ClientConfig]
    ) -> str:
        """Build the classification prompt with context and business info."""
        prompt_parts = []
        
        # Add business context with specific details
        if client_config:
            prompt_parts.append(f"## Business Context:")
            prompt_parts.append(f"Business Type: {client_config.business_type}")
            prompt_parts.append(f"Business Name: {client_config.business_name}")
            prompt_parts.append(f"Tone: {client_config.tone}")
            
            # Add business-specific context and keywords
            if client_config.business_type == "restaurant":
                prompt_parts.append("Restaurant Context:")
                prompt_parts.append("- Orders: food items, delivery, pickup, menu, prices, ingredients")
                prompt_parts.append("- FAQ: hours, location, dietary options, delivery areas")
                prompt_parts.append("- Support: order status, delivery issues, special requests")
                prompt_parts.append("- Complaints: food quality, delivery delays, wrong orders")
                
                # Add menu-specific context if available
                if hasattr(client_config, 'order_config') and client_config.order_config:
                    rules = client_config.order_config.business_rules
                    prompt_parts.append(f"- Min order: ₹{rules.min_order_value}, Free delivery: ₹{rules.free_delivery_threshold}")
                    
            elif client_config.business_type == "retail":
                prompt_parts.append("Retail Context:")
                prompt_parts.append("- Orders: products, purchase, cart, checkout, shipping")
                prompt_parts.append("- FAQ: store hours, return policy, product info, warranties")
                prompt_parts.append("- Support: order tracking, returns, exchanges, account issues")
                prompt_parts.append("- Complaints: product defects, shipping delays, billing issues")
                
            elif client_config.business_type == "service":
                prompt_parts.append("Service Context:")
                prompt_parts.append("- Orders: booking services, appointments, scheduling")
                prompt_parts.append("- FAQ: service areas, pricing, availability, policies")
                prompt_parts.append("- Support: appointment changes, service issues, billing")
                prompt_parts.append("- Complaints: service quality, staff behavior, scheduling problems")
        
        # Add conversation context with analysis
        if context and context.strip():
            prompt_parts.append(f"\n## Previous Conversation:")
            prompt_parts.append(context)
            
            # Analyze context for patterns
            context_lower = context.lower()
            if "order" in context_lower or "buy" in context_lower:
                prompt_parts.append("Note: Previous context suggests ordering intent")
            elif "complaint" in context_lower or "problem" in context_lower:
                prompt_parts.append("Note: Previous context suggests support/complaint intent")
        
        # Add the current message with emphasis
        prompt_parts.append(f"\n## Current Message to Classify:")
        prompt_parts.append(f'"{message}"')
        
        # Add sentiment analysis hint
        message_lower = message.lower()
        negative_words = ["bad", "terrible", "awful", "disappointed", "angry", "frustrated", "wrong", "broken"]
        positive_words = ["good", "great", "excellent", "thank", "thanks", "appreciate", "love"]
        
        if any(word in message_lower for word in negative_words):
            prompt_parts.append("\nNote: Message contains negative sentiment - consider complaint intent")
        elif any(word in message_lower for word in positive_words):
            prompt_parts.append("\nNote: Message contains positive sentiment")
        
        # Add specific classification instructions
        prompt_parts.append("\n## Classification Instructions:")
        prompt_parts.append("1. Analyze the message in context of the business type")
        prompt_parts.append("2. Consider emotional tone and sentiment")
        prompt_parts.append("3. Look for action words (order, buy, help, complain)")
        prompt_parts.append("4. Be conservative with confidence scores")
        prompt_parts.append("5. Respond with JSON only - no additional text")
        
        return "\n".join(prompt_parts)
    
    def _parse_classification_response(self, response_text: str) -> IntentClassification:
        """Parse the OpenAI response into an IntentClassification."""
        try:
            # Try to extract JSON from the response
            response_text = response_text.strip()
            
            # Handle cases where response might have extra text
            if "```json" in response_text:
                start = response_text.find("```json") + 7
                end = response_text.find("```", start)
                response_text = response_text[start:end].strip()
            elif "{" in response_text:
                start = response_text.find("{")
                end = response_text.rfind("}") + 1
                response_text = response_text[start:end]
            
            result = json.loads(response_text)
            
            # Validate and normalize the result
            intent = result.get("intent", "faq").lower()
            if intent not in ["order", "faq", "support", "complaint", "general"]:
                intent = "faq"
            
            confidence = float(result.get("confidence", 0.5))
            confidence = max(0.0, min(1.0, confidence))  # Clamp to 0-1 range
            
            return {
                "intent": intent,
                "confidence": confidence,
                "reasoning": result.get("reasoning", "Classified by AI"),
                "requires_clarification": result.get("requires_clarification", False)
            }
            
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error(f"Error parsing classification response: {e}")
            logger.debug(f"Response text: {response_text}")
            return self._fallback_classification("")
    
    def _fallback_classification(self, message: str) -> IntentClassification:
        """Provide sophisticated fallback classification when AI classification fails."""
        message_lower = message.lower()
        
        # Enhanced keyword sets with scoring
        order_keywords = {
            "strong": ["order", "buy", "purchase", "checkout", "cart", "add to cart"],
            "medium": ["menu", "price", "cost", "delivery", "pickup", "available"],
            "weak": ["want", "need", "get", "take"]
        }
        
        support_keywords = {
            "strong": ["help", "support", "assistance", "problem", "issue", "trouble"],
            "medium": ["wrong", "missing", "error", "broken", "not working"],
            "weak": ["question", "ask", "wondering"]
        }
        
        complaint_keywords = {
            "strong": ["complaint", "complain", "terrible", "awful", "disappointed", "angry"],
            "medium": ["bad", "poor", "unsatisfied", "refund", "cancel"],
            "weak": ["not happy", "not good", "expected better"]
        }
        
        faq_keywords = {
            "strong": ["hours", "location", "address", "phone", "contact"],
            "medium": ["policy", "information", "about", "when", "where", "how"],
            "weak": ["tell me", "know", "find out"]
        }
        
        greeting_keywords = {
            "strong": ["hello", "hi", "hey", "good morning", "good afternoon", "good evening"],
            "medium": ["thanks", "thank you", "appreciate", "goodbye", "bye"],
            "weak": ["how are you", "nice to meet"]
        }
        
        # Calculate scores for each intent
        scores = {}
        
        for intent, keyword_sets in [
            ("order", order_keywords),
            ("support", support_keywords), 
            ("complaint", complaint_keywords),
            ("faq", faq_keywords),
            ("general", greeting_keywords)
        ]:
            score = 0
            matched_keywords = []
            
            for strength, keywords in keyword_sets.items():
                for keyword in keywords:
                    if keyword in message_lower:
                        if strength == "strong":
                            score += 3
                        elif strength == "medium":
                            score += 2
                        else:  # weak
                            score += 1
                        matched_keywords.append(keyword)
            
            if score > 0:
                scores[intent] = {
                    "score": score,
                    "keywords": matched_keywords
                }
        
        # Determine best intent
        if not scores:
            return {
                "intent": "faq",
                "confidence": 0.3,
                "reasoning": "Fallback: No keywords matched, defaulting to FAQ",
                "requires_clarification": True
            }
        
        # Get highest scoring intent
        best_intent = max(scores.keys(), key=lambda k: scores[k]["score"])
        best_score = scores[best_intent]["score"]
        matched_keywords = scores[best_intent]["keywords"]
        
        # Calculate confidence based on score and message length
        message_words = len(message_lower.split())
        confidence = min(0.8, (best_score / max(message_words, 1)) + 0.3)
        
        # Special handling for complaints (often have negative sentiment)
        negative_sentiment_words = ["bad", "terrible", "awful", "hate", "disappointed", "angry", "frustrated"]
        if any(word in message_lower for word in negative_sentiment_words):
            if best_intent in ["support", "faq"]:
                best_intent = "complaint"
                confidence = min(confidence + 0.1, 0.8)
        
        # Adjust confidence based on message clarity
        question_words = ["what", "when", "where", "how", "why", "which", "who"]
        if any(word in message_lower for word in question_words):
            if best_intent == "order":
                # Questions about ordering might be FAQ
                if best_score < 4:
                    best_intent = "faq"
        
        return {
            "intent": best_intent,
            "confidence": round(confidence, 2),
            "reasoning": f"Fallback: Matched keywords {matched_keywords[:3]} (score: {best_score})",
            "requires_clarification": confidence < 0.6
        }
    
    def _get_cache_key(self, message: str, context: Optional[str]) -> str:
        """Generate a cache key for the classification request."""
        import hashlib
        content = f"{message}|{context or ''}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def _get_cached_result(self, cache_key: str) -> Optional[IntentClassification]:
        """Get cached classification result if still valid."""
        if cache_key in self.classification_cache:
            cached_data = self.classification_cache[cache_key]
            if (datetime.now() - cached_data["timestamp"]).total_seconds() < self.cache_ttl:
                return cached_data["result"]
            else:
                # Remove expired cache entry
                del self.classification_cache[cache_key]
        return None
    
    def _cache_result(self, cache_key: str, result: IntentClassification):
        """Cache the classification result."""
        self.classification_cache[cache_key] = {
            "result": result,
            "timestamp": datetime.now()
        }
        
        # Simple cache cleanup - remove old entries if cache gets too large
        if len(self.classification_cache) > 1000:
            # Remove oldest 20% of entries
            sorted_items = sorted(
                self.classification_cache.items(),
                key=lambda x: x[1]["timestamp"]
            )
            for key, _ in sorted_items[:200]:
                del self.classification_cache[key]
    
    async def batch_classify(
        self, 
        messages: List[str], 
        client_config: Optional[ClientConfig] = None
    ) -> List[IntentClassification]:
        """
        Classify multiple messages in batch for better efficiency.
        """
        try:
            # For now, process sequentially - could be optimized with concurrent calls
            results = []
            for message in messages:
                result = await self.classify_intent(message, client_config=client_config)
                results.append(result)
            return results
            
        except Exception as e:
            logger.error(f"Batch classification error: {e}")
            return [self._fallback_classification(msg) for msg in messages]
    
    async def get_classification_confidence_threshold(self, client_config: ClientConfig) -> float:
        """Get the confidence threshold for requiring clarification based on client config."""
        # Different business types might have different thresholds
        base_thresholds = {
            "restaurant": 0.7,  # Food orders need high confidence
            "retail": 0.6,      # Product inquiries can be more flexible
            "service": 0.8      # Service bookings need very high confidence
        }
        
        base_threshold = base_thresholds.get(client_config.business_type, 0.7)
        
        # Adjust based on business configuration
        if hasattr(client_config, 'support_config') and client_config.support_config:
            # If escalation threshold is high, be more conservative with classification
            escalation_threshold = client_config.support_config.escalation_threshold
            if escalation_threshold > 0.8:
                base_threshold += 0.05
        
        return min(base_threshold, 0.85)  # Cap at 0.85
    
    async def analyze_conversation_patterns(self, messages: List[str]) -> Dict[str, Any]:
        """Analyze conversation patterns to improve classification accuracy."""
        if not messages:
            return {}
        
        patterns = {
            "message_count": len(messages),
            "avg_message_length": sum(len(msg.split()) for msg in messages) / len(messages),
            "question_ratio": 0,
            "exclamation_ratio": 0,
            "dominant_intent_pattern": None,
            "escalation_indicators": []
        }
        
        question_count = 0
        exclamation_count = 0
        intent_counts = {"order": 0, "faq": 0, "support": 0, "complaint": 0, "general": 0}
        
        for message in messages:
            # Count question and exclamation marks
            if "?" in message:
                question_count += 1
            if "!" in message:
                exclamation_count += 1
            
            # Quick intent analysis for pattern detection
            message_lower = message.lower()
            if any(word in message_lower for word in ["order", "buy", "menu"]):
                intent_counts["order"] += 1
            elif any(word in message_lower for word in ["hours", "location", "policy"]):
                intent_counts["faq"] += 1
            elif any(word in message_lower for word in ["help", "problem", "issue"]):
                intent_counts["support"] += 1
            elif any(word in message_lower for word in ["complaint", "terrible", "bad"]):
                intent_counts["complaint"] += 1
            else:
                intent_counts["general"] += 1
            
            # Check for escalation indicators
            escalation_words = ["manager", "supervisor", "escalate", "unacceptable", "lawsuit"]
            if any(word in message_lower for word in escalation_words):
                patterns["escalation_indicators"].append(message[:50] + "...")
        
        patterns["question_ratio"] = question_count / len(messages)
        patterns["exclamation_ratio"] = exclamation_count / len(messages)
        
        # Find dominant intent pattern
        if max(intent_counts.values()) > 0:
            patterns["dominant_intent_pattern"] = max(intent_counts, key=intent_counts.get)
        
        return patterns
    
    async def calibrate_confidence(
        self, 
        initial_result: IntentClassification, 
        message: str,
        context: Optional[str] = None,
        conversation_patterns: Optional[Dict[str, Any]] = None
    ) -> IntentClassification:
        """Calibrate confidence based on additional factors."""
        calibrated_result = initial_result.copy()
        confidence_adjustments = []
        
        # Message length adjustment
        word_count = len(message.split())
        if word_count < 3:
            calibrated_result["confidence"] *= 0.9
            confidence_adjustments.append("Short message penalty")
        elif word_count > 20:
            calibrated_result["confidence"] *= 1.05
            confidence_adjustments.append("Detailed message bonus")
        
        # Context consistency check
        if context and conversation_patterns:
            dominant_pattern = conversation_patterns.get("dominant_intent_pattern")
            if dominant_pattern and dominant_pattern == initial_result["intent"]:
                calibrated_result["confidence"] *= 1.1
                confidence_adjustments.append("Context consistency bonus")
            elif dominant_pattern and dominant_pattern != initial_result["intent"]:
                calibrated_result["confidence"] *= 0.95
                confidence_adjustments.append("Context inconsistency penalty")
        
        # Escalation indicators
        if conversation_patterns and conversation_patterns.get("escalation_indicators"):
            if initial_result["intent"] not in ["complaint", "support"]:
                calibrated_result["intent"] = "complaint"
                calibrated_result["confidence"] = 0.85
                confidence_adjustments.append("Escalation indicators detected")
        
        # Question pattern analysis
        if conversation_patterns:
            question_ratio = conversation_patterns.get("question_ratio", 0)
            if question_ratio > 0.7 and initial_result["intent"] == "order":
                # Lots of questions might indicate FAQ intent instead
                calibrated_result["confidence"] *= 0.9
                confidence_adjustments.append("High question ratio for order intent")
        
        # Clamp confidence to valid range
        calibrated_result["confidence"] = max(0.1, min(0.95, calibrated_result["confidence"]))
        
        # Update reasoning with calibration info
        if confidence_adjustments:
            calibrated_result["reasoning"] += f" (Calibrated: {', '.join(confidence_adjustments)})"
        
        return calibrated_result
    
    def clear_cache(self):
        """Clear the classification cache."""
        self.classification_cache.clear()
        logger.info("Intent classification cache cleared")
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics for monitoring."""
        now = datetime.now()
        valid_entries = 0
        expired_entries = 0
        
        for cached_data in self.classification_cache.values():
            age = (now - cached_data["timestamp"]).total_seconds()
            if age < self.cache_ttl:
                valid_entries += 1
            else:
                expired_entries += 1
        
        return {
            "total_entries": len(self.classification_cache),
            "valid_entries": valid_entries,
            "expired_entries": expired_entries,
            "cache_hit_rate": "Not tracked",  # Could be implemented
            "cache_ttl_seconds": self.cache_ttl
        }    

    def _fallback_classify_intent(self, message: str, client_config: Optional[ClientConfig] = None) -> IntentClassification:
        """Fallback intent classification when OpenAI API is not available."""
        logger.info("Using fallback intent classification (no API key)")
        return self._fallback_classification(message)