"""
Unit tests for the intent router component.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from app.core.router import IntentRouter, IntentClassificationResult
from app.core.types import UnifiedBotState


class TestIntentRouter:
    """Test cases for IntentRouter class."""
    
    @pytest.fixture
    def intent_router(self, mock_openai_client, sample_client_config):
        """Create IntentRouter instance for testing."""
        with patch('app.core.router.AsyncOpenAI', return_value=mock_openai_client):
            router = IntentRouter(sample_client_config)
            return router
    
    @pytest.mark.asyncio
    async def test_classify_intent_order(self, intent_router, mock_openai_client):
        """Test intent classification for order messages."""
        # Mock OpenAI response for order intent
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"intent": "order", "confidence": 0.95, "entities": {"items": ["pizza"]}}'
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        message = "I want to order a large pepperoni pizza"
        context = "User is asking about ordering food"
        
        result = await intent_router.classify_intent(message, context)
        
        assert isinstance(result, IntentClassificationResult)
        assert result.intent == "order"
        assert result.confidence >= 0.9
        assert "items" in result.entities
        
        # Verify OpenAI was called with correct parameters
        mock_openai_client.chat.completions.create.assert_called_once()
        call_args = mock_openai_client.chat.completions.create.call_args
        assert "gpt-4o-mini" in str(call_args)
    
    @pytest.mark.asyncio
    async def test_classify_intent_faq(self, intent_router, mock_openai_client):
        """Test intent classification for FAQ messages."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"intent": "faq", "confidence": 0.88, "entities": {"topic": "hours"}}'
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        message = "What are your business hours?"
        
        result = await intent_router.classify_intent(message)
        
        assert result.intent == "faq"
        assert result.confidence >= 0.8
        assert "topic" in result.entities
    
    @pytest.mark.asyncio
    async def test_classify_intent_support(self, intent_router, mock_openai_client):
        """Test intent classification for support messages."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"intent": "support", "confidence": 0.92, "entities": {"issue_type": "complaint"}}'
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        message = "I'm not happy with my order, it was cold when it arrived"
        
        result = await intent_router.classify_intent(message)
        
        assert result.intent == "support"
        assert result.confidence >= 0.9
        assert "issue_type" in result.entities
    
    @pytest.mark.asyncio
    async def test_classify_intent_low_confidence(self, intent_router, mock_openai_client):
        """Test intent classification with low confidence."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"intent": "general", "confidence": 0.45, "entities": {}}'
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        message = "Hello"
        
        result = await intent_router.classify_intent(message)
        
        assert result.intent == "general"
        assert result.confidence < 0.5
        assert result.entities == {}
    
    @pytest.mark.asyncio
    async def test_classify_intent_invalid_json_response(self, intent_router, mock_openai_client):
        """Test handling of invalid JSON response from OpenAI."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Invalid JSON response"
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        message = "Test message"
        
        result = await intent_router.classify_intent(message)
        
        # Should fallback to general intent with low confidence
        assert result.intent == "general"
        assert result.confidence < 0.5
    
    @pytest.mark.asyncio
    async def test_classify_intent_api_error(self, intent_router, mock_openai_client):
        """Test handling of OpenAI API errors."""
        mock_openai_client.chat.completions.create.side_effect = Exception("API Error")
        
        message = "Test message"
        
        result = await intent_router.classify_intent(message)
        
        # Should fallback to general intent with low confidence
        assert result.intent == "general"
        assert result.confidence < 0.5
    
    def test_get_intent_prompt(self, intent_router):
        """Test intent classification prompt generation."""
        message = "I want to order pizza"
        context = "User is browsing menu"
        
        prompt = intent_router._get_intent_prompt(message, context)
        
        assert "pizza" in prompt
        assert "order" in prompt.lower()
        assert "faq" in prompt.lower()
        assert "support" in prompt.lower()
        assert "JSON" in prompt
    
    def test_parse_intent_response_valid(self, intent_router):
        """Test parsing valid intent response."""
        response = '{"intent": "order", "confidence": 0.95, "entities": {"items": ["pizza"]}}'
        
        result = intent_router._parse_intent_response(response)
        
        assert result.intent == "order"
        assert result.confidence == 0.95
        assert result.entities == {"items": ["pizza"]}
    
    def test_parse_intent_response_invalid_json(self, intent_router):
        """Test parsing invalid JSON response."""
        response = "Invalid JSON"
        
        result = intent_router._parse_intent_response(response)
        
        assert result.intent == "general"
        assert result.confidence < 0.5
    
    def test_parse_intent_response_missing_fields(self, intent_router):
        """Test parsing response with missing fields."""
        response = '{"intent": "order"}'  # Missing confidence and entities
        
        result = intent_router._parse_intent_response(response)
        
        assert result.intent == "order"
        assert result.confidence == 0.5  # Default value
        assert result.entities == {}  # Default value
    
    @pytest.mark.asyncio
    async def test_classify_intent_with_conversation_history(self, intent_router, mock_openai_client):
        """Test intent classification with conversation history context."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"intent": "order", "confidence": 0.97, "entities": {"items": ["burger"]}}'
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        message = "Make it a large"
        context = "Previous messages: User: I want a burger, Bot: What size would you like?"
        
        result = await intent_router.classify_intent(message, context)
        
        assert result.intent == "order"
        assert result.confidence >= 0.9
        
        # Verify context was included in the prompt
        call_args = mock_openai_client.chat.completions.create.call_args
        prompt_content = str(call_args)
        assert "burger" in prompt_content
    
    def test_intent_router_initialization(self, sample_client_config):
        """Test IntentRouter initialization."""
        with patch('app.core.router.AsyncOpenAI') as mock_openai:
            router = IntentRouter(sample_client_config)
            
            assert router.client_config == sample_client_config
            assert router.client is not None
            mock_openai.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_classify_intent_empty_message(self, intent_router):
        """Test intent classification with empty message."""
        result = await intent_router.classify_intent("")
        
        assert result.intent == "general"
        assert result.confidence < 0.5
    
    @pytest.mark.asyncio
    async def test_classify_intent_very_long_message(self, intent_router, mock_openai_client):
        """Test intent classification with very long message."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"intent": "support", "confidence": 0.85, "entities": {}}'
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        # Create a very long message
        long_message = "I have a complaint about my order. " * 100
        
        result = await intent_router.classify_intent(long_message)
        
        assert result.intent == "support"
        assert result.confidence >= 0.8
    
    @pytest.mark.asyncio
    async def test_classify_intent_special_characters(self, intent_router, mock_openai_client):
        """Test intent classification with special characters."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"intent": "order", "confidence": 0.90, "entities": {}}'
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        message = "I want 2 🍕 pizzas & 1 🍔 burger! Cost = $25.99?"
        
        result = await intent_router.classify_intent(message)
        
        assert result.intent == "order"
        assert result.confidence >= 0.8
    
    def test_confidence_threshold_validation(self, intent_router):
        """Test confidence threshold validation."""
        # Test high confidence
        high_conf_result = IntentClassificationResult("order", 0.95, {})
        assert high_conf_result.confidence >= 0.9
        
        # Test medium confidence
        med_conf_result = IntentClassificationResult("faq", 0.75, {})
        assert 0.5 <= med_conf_result.confidence < 0.9
        
        # Test low confidence
        low_conf_result = IntentClassificationResult("general", 0.3, {})
        assert low_conf_result.confidence < 0.5
    
    @pytest.mark.asyncio
    async def test_classify_intent_timeout_handling(self, intent_router, mock_openai_client):
        """Test handling of API timeout."""
        import asyncio
        mock_openai_client.chat.completions.create.side_effect = asyncio.TimeoutError("Request timed out")
        
        message = "Test message"
        
        result = await intent_router.classify_intent(message)
        
        # Should fallback gracefully
        assert result.intent == "general"
        assert result.confidence < 0.5