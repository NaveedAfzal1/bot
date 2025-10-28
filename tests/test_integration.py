"""
Integration tests for the unified customer bot system.

These tests verify that different components work together correctly
and test complete workflows from end to end.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime
import json

from app.core.orchestrator import UnifiedOrchestrator
from app.core.router import IntentRouter
from app.handlers.order_handler import OrderHandler
from app.handlers.faq_handler import FAQHandler
from app.handlers.support_handler import SupportHandler
from app.services.config import ConfigurationManager
from app.services.memory_manager import AdvancedMemoryManager


class TestOrderWorkflow:
    """Integration tests for complete order workflow."""
    
    @pytest.fixture
    async def integrated_system(self, sample_client_config, mock_openai_client, mock_redis_client):
        """Set up integrated system for testing."""
        with patch('app.core.router.AsyncOpenAI', return_value=mock_openai_client), \
             patch('app.services.memory_manager.redis.from_url', return_value=mock_redis_client), \
             patch('app.integrations.sheets.GoogleSheetsManager'):
            
            # Create orchestrator with real components
            orchestrator = UnifiedOrchestrator(sample_client_config)
            
            # Initialize memory manager
            memory_manager = AdvancedMemoryManager("redis://localhost:6379", "test_key")
            memory_manager.session_manager.redis_client = mock_redis_client
            memory_manager.session_manager.initialized = True
            
            return {
                "orchestrator": orchestrator,
                "memory_manager": memory_manager,
                "config": sample_client_config
            }
    
    @pytest.mark.asyncio
    async def test_complete_order_flow(self, integrated_system, mock_openai_client, mock_redis_client):
        """Test complete order flow from greeting to confirmation."""
        orchestrator = integrated_system["orchestrator"]
        session_id = "integration_test_session"
        client_id = "test_restaurant"
        
        # Mock Redis to return empty session initially
        mock_redis_client.get.return_value = None
        
        # Step 1: User greeting - should route to general/support
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "general", "confidence": 0.7, "entities": {}}'
            ))]
        )
        
        result1 = await orchestrator.process_message("Hello", session_id, client_id)
        assert result1["success"] is True
        assert "hello" in result1["response"].lower() or "help" in result1["response"].lower()
        
        # Step 2: Order intent - should route to order handler
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "order", "confidence": 0.95, "entities": {"items": ["pizza"]}}'
            ))]
        )
        
        result2 = await orchestrator.process_message("I want to order a pizza", session_id, client_id)
        assert result2["success"] is True
        assert result2["intent"] == "order"
        assert result2["handler"] == "order_handler"
        
        # Step 3: Specify pizza details
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "order", "confidence": 0.92, "entities": {"size": "large", "toppings": ["pepperoni"]}}'
            ))]
        )
        
        result3 = await orchestrator.process_message("Large pepperoni pizza", session_id, client_id)
        assert result3["success"] is True
        assert result3["handler"] == "order_handler"
        
        # Step 4: Provide delivery information
        result4 = await orchestrator.process_message("Deliver to 123 Main St", session_id, client_id)
        assert result4["success"] is True
        
        # Verify state persistence across messages
        assert mock_redis_client.setex.call_count >= 4  # Should save state after each message
    
    @pytest.mark.asyncio
    async def test_order_with_menu_inquiry(self, integrated_system, mock_openai_client):
        """Test order flow with menu inquiry."""
        orchestrator = integrated_system["orchestrator"]
        session_id = "menu_test_session"
        client_id = "test_restaurant"
        
        # Step 1: Ask about menu - should route to FAQ
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "faq", "confidence": 0.88, "entities": {"topic": "menu"}}'
            ))]
        )
        
        result1 = await orchestrator.process_message("What's on your menu?", session_id, client_id)
        assert result1["success"] is True
        assert result1["intent"] == "faq"
        assert result1["handler"] == "faq_handler"
        
        # Step 2: Switch to ordering after seeing menu
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "order", "confidence": 0.93, "entities": {"items": ["burger"]}}'
            ))]
        )
        
        result2 = await orchestrator.process_message("I'll take a burger", session_id, client_id)
        assert result2["success"] is True
        assert result2["intent"] == "order"
        assert result2["handler"] == "order_handler"
        
        # Verify handler switching worked correctly
        assert result1["handler"] != result2["handler"]
    
    @pytest.mark.asyncio
    async def test_order_with_support_escalation(self, integrated_system, mock_openai_client):
        """Test order flow with support escalation."""
        orchestrator = integrated_system["orchestrator"]
        session_id = "support_test_session"
        client_id = "test_restaurant"
        
        # Step 1: Start order
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "order", "confidence": 0.95, "entities": {"items": ["pizza"]}}'
            ))]
        )
        
        result1 = await orchestrator.process_message("I want pizza", session_id, client_id)
        assert result1["handler"] == "order_handler"
        
        # Step 2: Encounter problem - escalate to support
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "support", "confidence": 0.90, "entities": {"issue_type": "complaint"}}'
            ))]
        )
        
        result2 = await orchestrator.process_message("This is taking too long, I'm frustrated", session_id, client_id)
        assert result2["success"] is True
        assert result2["intent"] == "support"
        assert result2["handler"] == "support_handler"


class TestFAQWorkflow:
    """Integration tests for FAQ workflow."""
    
    @pytest.fixture
    async def faq_system(self, sample_client_config, mock_openai_client):
        """Set up FAQ system for testing."""
        with patch('app.core.router.AsyncOpenAI', return_value=mock_openai_client), \
             patch('app.integrations.vectorstore.ChromaDBManager'), \
             patch('app.services.document_ingestion.DocumentIngestionService'):
            
            orchestrator = UnifiedOrchestrator(sample_client_config)
            return orchestrator
    
    @pytest.mark.asyncio
    async def test_business_hours_inquiry(self, faq_system, mock_openai_client):
        """Test business hours FAQ."""
        # Mock intent classification for FAQ
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "faq", "confidence": 0.92, "entities": {"topic": "hours"}}'
            ))]
        )
        
        result = await faq_system.process_message(
            "What are your business hours?",
            "faq_test_session",
            "test_restaurant"
        )
        
        assert result["success"] is True
        assert result["intent"] == "faq"
        assert result["handler"] == "faq_handler"
        # Should contain business hours information
        assert any(day in result["response"].lower() for day in ["monday", "tuesday", "hours"])
    
    @pytest.mark.asyncio
    async def test_menu_inquiry(self, faq_system, mock_openai_client):
        """Test menu FAQ."""
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "faq", "confidence": 0.89, "entities": {"topic": "menu"}}'
            ))]
        )
        
        result = await faq_system.process_message(
            "Do you have vegetarian options?",
            "faq_test_session",
            "test_restaurant"
        )
        
        assert result["success"] is True
        assert result["handler"] == "faq_handler"
    
    @pytest.mark.asyncio
    async def test_faq_to_order_transition(self, faq_system, mock_openai_client):
        """Test transition from FAQ to order."""
        session_id = "faq_order_session"
        client_id = "test_restaurant"
        
        # Step 1: FAQ about menu
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "faq", "confidence": 0.88, "entities": {"topic": "menu"}}'
            ))]
        )
        
        result1 = await faq_system.process_message("What pizzas do you have?", session_id, client_id)
        assert result1["handler"] == "faq_handler"
        
        # Step 2: Decide to order
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "order", "confidence": 0.94, "entities": {"items": ["margherita"]}}'
            ))]
        )
        
        result2 = await faq_system.process_message("I'll order the Margherita", session_id, client_id)
        assert result2["handler"] == "order_handler"
        
        # Verify smooth transition
        assert result1["handler"] != result2["handler"]


class TestErrorHandlingIntegration:
    """Integration tests for error handling across components."""
    
    @pytest.fixture
    async def error_test_system(self, sample_client_config):
        """Set up system for error testing."""
        with patch('app.core.router.AsyncOpenAI'), \
             patch('app.services.memory_manager.redis.from_url'):
            
            orchestrator = UnifiedOrchestrator(sample_client_config)
            return orchestrator
    
    @pytest.mark.asyncio
    async def test_intent_classification_failure_recovery(self, error_test_system):
        """Test recovery from intent classification failure."""
        # Mock intent router to fail
        error_test_system.intent_router.classify_intent = AsyncMock(
            side_effect=Exception("Intent classification failed")
        )
        
        result = await error_test_system.process_message(
            "Test message",
            "error_test_session",
            "test_client"
        )
        
        # Should handle error gracefully
        assert result["success"] is False
        assert "error" in result["response"].lower()
    
    @pytest.mark.asyncio
    async def test_handler_failure_recovery(self, error_test_system, mock_openai_client):
        """Test recovery from handler failure."""
        with patch('app.core.router.AsyncOpenAI', return_value=mock_openai_client):
            # Mock successful intent classification
            mock_openai_client.chat.completions.create.return_value = MagicMock(
                choices=[MagicMock(message=MagicMock(
                    content='{"intent": "order", "confidence": 0.95, "entities": {}}'
                ))]
            )
            
            # Make order handler fail
            error_test_system.handlers["order_handler"].handle_message = AsyncMock(
                side_effect=Exception("Handler failed")
            )
            
            result = await error_test_system.process_message(
                "I want to order",
                "error_test_session",
                "test_client"
            )
            
            # Should handle handler failure
            assert result["success"] is False
            assert result["handler"] == "order_handler"
    
    @pytest.mark.asyncio
    async def test_state_persistence_failure_recovery(self, error_test_system):
        """Test recovery from state persistence failure."""
        # Mock state manager to fail on save
        error_test_system.state_manager.save_state = AsyncMock(
            side_effect=Exception("State save failed")
        )
        
        result = await error_test_system.process_message(
            "Test message",
            "error_test_session",
            "test_client"
        )
        
        # Should still process message despite state save failure
        # (depends on implementation - might succeed or fail gracefully)
        assert "success" in result


class TestMemoryIntegration:
    """Integration tests for memory management across components."""
    
    @pytest.fixture
    async def memory_integrated_system(self, sample_client_config, mock_redis_client, mock_openai_client):
        """Set up system with memory integration."""
        with patch('app.core.router.AsyncOpenAI', return_value=mock_openai_client), \
             patch('app.services.memory_manager.redis.from_url', return_value=mock_redis_client):
            
            orchestrator = UnifiedOrchestrator(sample_client_config)
            memory_manager = AdvancedMemoryManager("redis://localhost:6379", "test_key")
            memory_manager.session_manager.redis_client = mock_redis_client
            memory_manager.session_manager.initialized = True
            
            return {
                "orchestrator": orchestrator,
                "memory_manager": memory_manager
            }
    
    @pytest.mark.asyncio
    async def test_conversation_context_persistence(self, memory_integrated_system, mock_redis_client, mock_openai_client):
        """Test conversation context persistence across messages."""
        orchestrator = memory_integrated_system["orchestrator"]
        memory_manager = memory_integrated_system["memory_manager"]
        
        session_id = "memory_test_session"
        client_id = "test_client"
        
        # Mock Redis to simulate conversation history
        conversation_history = []
        
        def mock_redis_get(key):
            if key == f"session:{session_id}":
                return json.dumps({"conversation_history": conversation_history})
            return None
        
        def mock_redis_setex(key, ttl, value):
            nonlocal conversation_history
            data = json.loads(value)
            conversation_history = data.get("conversation_history", [])
            return True
        
        mock_redis_client.get.side_effect = mock_redis_get
        mock_redis_client.setex.side_effect = mock_redis_setex
        
        # Mock OpenAI responses
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content='{"intent": "order", "confidence": 0.95, "entities": {}}'
            ))]
        )
        
        # Send multiple messages
        messages = [
            "Hello",
            "I want to order pizza",
            "Make it large",
            "With pepperoni"
        ]
        
        for message in messages:
            await orchestrator.process_message(message, session_id, client_id)
            
            # Add message to memory
            await memory_manager.add_message_to_memory(
                session_id,
                {"sender": "user", "content": message, "timestamp": datetime.utcnow().isoformat()},
                {"client_id": client_id}
            )
        
        # Verify conversation history was built up
        assert len(conversation_history) > 0
        assert any("pizza" in msg.get("content", "") for msg in conversation_history)
    
    @pytest.mark.asyncio
    async def test_memory_compression_integration(self, memory_integrated_system, mock_redis_client, mock_openai_client):
        """Test memory compression during long conversations."""
        memory_manager = memory_integrated_system["memory_manager"]
        
        # Create long conversation history
        long_history = []
        for i in range(30):  # Exceeds compression threshold
            long_history.append({
                "sender": "user" if i % 2 == 0 else "bot",
                "content": f"Message {i}",
                "timestamp": datetime.utcnow().isoformat()
            })
        
        mock_redis_client.get.return_value = json.dumps({
            "conversation_history": long_history
        })
        
        # Mock compression response
        mock_openai_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(
                content="Compressed conversation summary"
            ))]
        )
        
        # Add new message (should trigger compression)
        await memory_manager.add_message_to_memory(
            "compression_test_session",
            {"sender": "user", "content": "New message", "timestamp": datetime.utcnow().isoformat()},
            {"client_id": "test_client"}
        )
        
        # Verify compression was attempted
        mock_openai_client.chat.completions.create.assert_called()


class TestConfigurationIntegration:
    """Integration tests for configuration management."""
    
    @pytest.mark.asyncio
    async def test_dynamic_configuration_update(self, sample_client_config):
        """Test dynamic configuration updates affecting behavior."""
        with patch('app.core.router.AsyncOpenAI'), \
             patch('app.services.memory_manager.redis.from_url'):
            
            # Create orchestrator with initial config
            orchestrator = UnifiedOrchestrator(sample_client_config)
            
            # Verify initial configuration
            assert orchestrator.client_config["business_type"] == "restaurant"
            
            # Update configuration
            updated_config = sample_client_config.copy()
            updated_config["welcome_message"] = "Updated welcome message"
            updated_config["business_hours"]["monday"]["close"] = "23:00"
            
            # Apply configuration update (in real system, this would come through config manager)
            orchestrator.client_config = updated_config
            
            # Verify configuration was updated
            assert orchestrator.client_config["welcome_message"] == "Updated welcome message"
            assert orchestrator.client_config["business_hours"]["monday"]["close"] == "23:00"


class TestPerformanceIntegration:
    """Integration tests for performance and scalability."""
    
    @pytest.mark.asyncio
    async def test_concurrent_session_handling(self, sample_client_config, mock_openai_client, mock_redis_client):
        """Test handling multiple concurrent sessions."""
        with patch('app.core.router.AsyncOpenAI', return_value=mock_openai_client), \
             patch('app.services.memory_manager.redis.from_url', return_value=mock_redis_client):
            
            orchestrator = UnifiedOrchestrator(sample_client_config)
            
            # Mock OpenAI response
            mock_openai_client.chat.completions.create.return_value = MagicMock(
                choices=[MagicMock(message=MagicMock(
                    content='{"intent": "general", "confidence": 0.8, "entities": {}}'
                ))]
            )
            
            # Mock Redis responses
            mock_redis_client.get.return_value = None  # No existing session
            
            # Create multiple concurrent sessions
            tasks = []
            for i in range(10):
                task = orchestrator.process_message(
                    f"Hello from session {i}",
                    f"session_{i}",
                    "test_client"
                )
                tasks.append(task)
            
            # Process all sessions concurrently
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Verify all sessions were handled successfully
            assert len(results) == 10
            for result in results:
                assert not isinstance(result, Exception)
                assert result["success"] is True
    
    @pytest.mark.asyncio
    async def test_high_message_volume_handling(self, sample_client_config, mock_openai_client, mock_redis_client):
        """Test handling high volume of messages in single session."""
        with patch('app.core.router.AsyncOpenAI', return_value=mock_openai_client), \
             patch('app.services.memory_manager.redis.from_url', return_value=mock_redis_client):
            
            orchestrator = UnifiedOrchestrator(sample_client_config)
            
            # Mock responses
            mock_openai_client.chat.completions.create.return_value = MagicMock(
                choices=[MagicMock(message=MagicMock(
                    content='{"intent": "general", "confidence": 0.8, "entities": {}}'
                ))]
            )
            
            session_id = "high_volume_session"
            client_id = "test_client"
            
            # Send many messages sequentially
            for i in range(50):
                result = await orchestrator.process_message(
                    f"Message {i}",
                    session_id,
                    client_id
                )
                assert result["success"] is True
            
            # Verify system remained stable
            assert mock_redis_client.setex.call_count >= 50  # State saved for each message