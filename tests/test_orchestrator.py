"""
Unit tests for the orchestrator component.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from app.core.orchestrator import UnifiedOrchestrator
from app.core.types import UnifiedBotState
from app.core.router import IntentClassificationResult


class TestUnifiedOrchestrator:
    """Test cases for UnifiedOrchestrator class."""
    
    @pytest.fixture
    def mock_handlers(self):
        """Create mock handlers for testing."""
        handlers = {}
        
        for handler_name in ["order_handler", "faq_handler", "support_handler"]:
            mock_handler = AsyncMock()
            mock_handler.handle_message.return_value = {
                "response": f"Response from {handler_name}",
                "success": True,
                "metadata": {"handler": handler_name}
            }
            handlers[handler_name] = mock_handler
        
        return handlers
    
    @pytest.fixture
    def mock_intent_router(self):
        """Create mock intent router for testing."""
        mock_router = AsyncMock()
        mock_router.classify_intent.return_value = IntentClassificationResult(
            intent="order",
            confidence=0.95,
            entities={"items": ["pizza"]}
        )
        return mock_router
    
    @pytest.fixture
    def mock_state_manager(self):
        """Create mock state manager for testing."""
        mock_manager = AsyncMock()
        mock_manager.get_state.return_value = UnifiedBotState({
            "session_id": "test_session",
            "client_id": "test_client",
            "current_handler": "intent_router",
            "conversation_history": []
        })
        mock_manager.save_state.return_value = True
        return mock_manager
    
    @pytest.fixture
    def orchestrator(self, mock_handlers, mock_intent_router, mock_state_manager, sample_client_config):
        """Create UnifiedOrchestrator instance for testing."""
        with patch('app.core.orchestrator.StateManager', return_value=mock_state_manager), \
             patch('app.core.orchestrator.IntentRouter', return_value=mock_intent_router):
            
            orchestrator = UnifiedOrchestrator(sample_client_config)
            
            # Inject mock handlers
            for handler_name, handler in mock_handlers.items():
                orchestrator.handlers[handler_name] = handler
            
            return orchestrator
    
    @pytest.mark.asyncio
    async def test_process_message_order_intent(self, orchestrator, mock_handlers, mock_intent_router):
        """Test processing message with order intent."""
        message = "I want to order a pizza"
        session_id = "test_session"
        client_id = "test_client"
        
        # Configure intent router to return order intent
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="order",
            confidence=0.95,
            entities={"items": ["pizza"]}
        )
        
        result = await orchestrator.process_message(message, session_id, client_id)
        
        assert result["success"] is True
        assert result["response"] == "Response from order_handler"
        assert result["handler"] == "order_handler"
        assert result["intent"] == "order"
        assert result["confidence"] == 0.95
        
        # Verify order handler was called
        mock_handlers["order_handler"].handle_message.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_process_message_faq_intent(self, orchestrator, mock_handlers, mock_intent_router):
        """Test processing message with FAQ intent."""
        message = "What are your hours?"
        session_id = "test_session"
        client_id = "test_client"
        
        # Configure intent router to return FAQ intent
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="faq",
            confidence=0.88,
            entities={"topic": "hours"}
        )
        
        result = await orchestrator.process_message(message, session_id, client_id)
        
        assert result["success"] is True
        assert result["response"] == "Response from faq_handler"
        assert result["handler"] == "faq_handler"
        assert result["intent"] == "faq"
        
        # Verify FAQ handler was called
        mock_handlers["faq_handler"].handle_message.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_process_message_support_intent(self, orchestrator, mock_handlers, mock_intent_router):
        """Test processing message with support intent."""
        message = "I have a complaint about my order"
        session_id = "test_session"
        client_id = "test_client"
        
        # Configure intent router to return support intent
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="support",
            confidence=0.92,
            entities={"issue_type": "complaint"}
        )
        
        result = await orchestrator.process_message(message, session_id, client_id)
        
        assert result["success"] is True
        assert result["response"] == "Response from support_handler"
        assert result["handler"] == "support_handler"
        assert result["intent"] == "support"
        
        # Verify support handler was called
        mock_handlers["support_handler"].handle_message.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_process_message_low_confidence(self, orchestrator, mock_handlers, mock_intent_router):
        """Test processing message with low confidence intent."""
        message = "Hello"
        session_id = "test_session"
        client_id = "test_client"
        
        # Configure intent router to return low confidence
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="general",
            confidence=0.3,
            entities={}
        )
        
        result = await orchestrator.process_message(message, session_id, client_id)
        
        assert result["success"] is True
        assert result["handler"] == "support_handler"  # Should fallback to support
        
        # Verify support handler was called as fallback
        mock_handlers["support_handler"].handle_message.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_process_message_handler_error(self, orchestrator, mock_handlers, mock_intent_router):
        """Test processing message when handler raises an error."""
        message = "I want to order pizza"
        session_id = "test_session"
        client_id = "test_client"
        
        # Configure intent router
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="order",
            confidence=0.95,
            entities={"items": ["pizza"]}
        )
        
        # Make order handler raise an error
        mock_handlers["order_handler"].handle_message.side_effect = Exception("Handler error")
        
        result = await orchestrator.process_message(message, session_id, client_id)
        
        assert result["success"] is False
        assert "error" in result["response"].lower()
        assert result["handler"] == "order_handler"
    
    @pytest.mark.asyncio
    async def test_process_message_with_context(self, orchestrator, mock_handlers, mock_intent_router):
        """Test processing message with additional context."""
        message = "Add extra cheese"
        session_id = "test_session"
        client_id = "test_client"
        context = {"previous_intent": "order", "current_order": {"items": ["pizza"]}}
        
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="order",
            confidence=0.90,
            entities={"modification": "extra_cheese"}
        )
        
        result = await orchestrator.process_message(message, session_id, client_id, context=context)
        
        assert result["success"] is True
        assert result["handler"] == "order_handler"
        
        # Verify handler was called with context
        call_args = mock_handlers["order_handler"].handle_message.call_args
        assert call_args[1]["context"] == context
    
    @pytest.mark.asyncio
    async def test_process_message_with_user_id(self, orchestrator, mock_handlers, mock_intent_router):
        """Test processing message with user ID."""
        message = "Check my order status"
        session_id = "test_session"
        client_id = "test_client"
        user_id = "user_123"
        
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="support",
            confidence=0.85,
            entities={"request_type": "order_status"}
        )
        
        result = await orchestrator.process_message(message, session_id, client_id, user_id=user_id)
        
        assert result["success"] is True
        assert result["handler"] == "support_handler"
        
        # Verify handler was called with user_id
        call_args = mock_handlers["support_handler"].handle_message.call_args
        assert call_args[1]["user_id"] == user_id
    
    @pytest.mark.asyncio
    async def test_handler_switching(self, orchestrator, mock_handlers, mock_intent_router, mock_state_manager):
        """Test switching between handlers in conversation."""
        session_id = "test_session"
        client_id = "test_client"
        
        # First message - order intent
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="order",
            confidence=0.95,
            entities={"items": ["pizza"]}
        )
        
        result1 = await orchestrator.process_message("I want pizza", session_id, client_id)
        assert result1["handler"] == "order_handler"
        
        # Second message - FAQ intent (handler switch)
        mock_intent_router.classify_intent.return_value = IntentClassificationResult(
            intent="faq",
            confidence=0.88,
            entities={"topic": "hours"}
        )
        
        result2 = await orchestrator.process_message("What are your hours?", session_id, client_id)
        assert result2["handler"] == "faq_handler"
        
        # Verify state was saved after each message
        assert mock_state_manager.save_state.call_count == 2
    
    @pytest.mark.asyncio
    async def test_conversation_context_building(self, orchestrator, mock_state_manager):
        """Test building conversation context from state."""
        session_id = "test_session"
        client_id = "test_client"
        
        # Mock state with conversation history
        mock_state = UnifiedBotState({
            "session_id": session_id,
            "client_id": client_id,
            "conversation_history": [
                {"sender": "user", "content": "Hello"},
                {"sender": "bot", "content": "Hi! How can I help?"},
                {"sender": "user", "content": "I want pizza"}
            ]
        })
        mock_state_manager.get_state.return_value = mock_state
        
        context = await orchestrator._build_conversation_context(session_id, client_id)
        
        assert "Hello" in context
        assert "pizza" in context
        assert len(context) > 0
    
    @pytest.mark.asyncio
    async def test_state_persistence(self, orchestrator, mock_state_manager):
        """Test state persistence during message processing."""
        message = "Test message"
        session_id = "test_session"
        client_id = "test_client"
        
        await orchestrator.process_message(message, session_id, client_id)
        
        # Verify state was retrieved and saved
        mock_state_manager.get_state.assert_called_once_with(session_id, client_id)
        mock_state_manager.save_state.assert_called_once()
        
        # Verify the saved state includes the new message
        saved_state = mock_state_manager.save_state.call_args[0][0]
        assert any(msg["content"] == message for msg in saved_state["conversation_history"])
    
    @pytest.mark.asyncio
    async def test_error_recovery(self, orchestrator, mock_intent_router):
        """Test error recovery mechanisms."""
        message = "Test message"
        session_id = "test_session"
        client_id = "test_client"
        
        # Make intent router fail
        mock_intent_router.classify_intent.side_effect = Exception("Intent classification failed")
        
        result = await orchestrator.process_message(message, session_id, client_id)
        
        # Should fallback gracefully
        assert result["success"] is False
        assert "error" in result["response"].lower()
    
    def test_orchestrator_initialization(self, sample_client_config):
        """Test orchestrator initialization."""
        with patch('app.core.orchestrator.StateManager'), \
             patch('app.core.orchestrator.IntentRouter'):
            
            orchestrator = UnifiedOrchestrator(sample_client_config)
            
            assert orchestrator.client_config == sample_client_config
            assert orchestrator.intent_router is not None
            assert orchestrator.state_manager is not None
            assert len(orchestrator.handlers) > 0
    
    @pytest.mark.asyncio
    async def test_handler_registration(self, orchestrator):
        """Test handler registration and retrieval."""
        # Test that default handlers are registered
        assert "order_handler" in orchestrator.handlers
        assert "faq_handler" in orchestrator.handlers
        assert "support_handler" in orchestrator.handlers
        
        # Test registering custom handler
        custom_handler = AsyncMock()
        orchestrator.handlers["custom_handler"] = custom_handler
        
        assert "custom_handler" in orchestrator.handlers
        assert orchestrator.handlers["custom_handler"] == custom_handler
    
    @pytest.mark.asyncio
    async def test_message_preprocessing(self, orchestrator):
        """Test message preprocessing."""
        # Test with various message formats
        test_messages = [
            "  Hello world  ",  # Whitespace
            "HELLO WORLD",     # Uppercase
            "hello\nworld",    # Newlines
            "hello\tworld"     # Tabs
        ]
        
        for message in test_messages:
            result = await orchestrator.process_message(message, "test_session", "test_client")
            # Should handle all message formats without errors
            assert "success" in result
    
    @pytest.mark.asyncio
    async def test_concurrent_message_processing(self, orchestrator):
        """Test concurrent message processing for different sessions."""
        import asyncio
        
        # Process multiple messages concurrently
        tasks = []
        for i in range(5):
            task = orchestrator.process_message(
                f"Message {i}",
                f"session_{i}",
                "test_client"
            )
            tasks.append(task)
        
        results = await asyncio.gather(*tasks)
        
        # All messages should be processed successfully
        assert len(results) == 5
        for result in results:
            assert "success" in result