"""
Unit tests for the memory management system.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
import json

from app.services.memory_manager import (
    MemoryCompressor, ContextRetriever, SessionMemoryManager, 
    AdvancedMemoryManager, IntegratedMemoryManager
)
from app.core.types import Message


class TestMemoryCompressor:
    """Test cases for MemoryCompressor class."""
    
    @pytest.fixture
    def memory_compressor(self, mock_openai_client):
        """Create MemoryCompressor instance for testing."""
        return MemoryCompressor(mock_openai_client)
    
    @pytest.fixture
    def sample_messages(self):
        """Sample messages for testing."""
        return [
            {
                "sender": "user",
                "content": "Hello, I want to order pizza",
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "text"
            },
            {
                "sender": "bot",
                "content": "Great! What type of pizza would you like?",
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "text",
                "handler": "order_handler"
            },
            {
                "sender": "user",
                "content": "Large pepperoni pizza please",
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "text"
            },
            {
                "sender": "bot",
                "content": "Perfect! That will be $18.99. What's your delivery address?",
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "text",
                "handler": "order_handler"
            }
        ]
    
    @pytest.mark.asyncio
    async def test_compress_conversation(self, memory_compressor, mock_openai_client, sample_messages):
        """Test conversation compression."""
        # Mock OpenAI response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Customer ordered a large pepperoni pizza for $18.99. Requesting delivery address."
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        context = {"client_id": "test_client", "current_handler": "order_handler"}
        
        result = await memory_compressor.compress_conversation(sample_messages, context)
        
        assert isinstance(result, str)
        assert len(result) > 0
        assert "pizza" in result.lower()
        
        # Verify OpenAI was called
        mock_openai_client.chat.completions.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_compress_conversation_with_cache(self, memory_compressor, mock_openai_client, sample_messages):
        """Test conversation compression with caching."""
        # Mock OpenAI response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Cached compression result"
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        context = {"client_id": "test_client"}
        
        # First call
        result1 = await memory_compressor.compress_conversation(sample_messages, context)
        
        # Second call with same messages (should use cache)
        result2 = await memory_compressor.compress_conversation(sample_messages, context)
        
        assert result1 == result2
        # OpenAI should only be called once due to caching
        mock_openai_client.chat.completions.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_compress_conversation_api_error(self, memory_compressor, mock_openai_client, sample_messages):
        """Test conversation compression with API error."""
        # Make OpenAI API fail
        mock_openai_client.chat.completions.create.side_effect = Exception("API Error")
        
        context = {"client_id": "test_client"}
        
        result = await memory_compressor.compress_conversation(sample_messages, context)
        
        # Should fallback to simple compression
        assert isinstance(result, str)
        assert len(result) > 0
    
    def test_format_conversation_for_compression(self, memory_compressor, sample_messages):
        """Test conversation formatting for compression."""
        formatted = memory_compressor._format_conversation_for_compression(sample_messages)
        
        assert "user: Hello, I want to order pizza" in formatted
        assert "bot: Great! What type of pizza would you like?" in formatted
        assert formatted.count("\n") == len(sample_messages) - 1
    
    def test_simple_compression_fallback(self, memory_compressor, sample_messages):
        """Test simple compression fallback."""
        result = memory_compressor._simple_compression_fallback(sample_messages)
        
        assert isinstance(result, str)
        assert len(result) > 0
        assert "user:" in result
        assert "bot:" in result
    
    def test_simple_compression_fallback_long_conversation(self, memory_compressor):
        """Test simple compression fallback with long conversation."""
        # Create long conversation
        long_messages = []
        for i in range(20):
            long_messages.append({
                "sender": "user" if i % 2 == 0 else "bot",
                "content": f"Message {i}",
                "timestamp": datetime.utcnow().isoformat()
            })
        
        result = memory_compressor._simple_compression_fallback(long_messages)
        
        assert "Message 0" in result  # First message
        assert "Message 19" in result  # Last message
        assert "omitted" in result  # Indicates truncation


class TestContextRetriever:
    """Test cases for ContextRetriever class."""
    
    @pytest.fixture
    def context_retriever(self, mock_openai_client):
        """Create ContextRetriever instance for testing."""
        return ContextRetriever(mock_openai_client)
    
    @pytest.fixture
    def sample_conversation_history(self):
        """Sample conversation history for testing."""
        return [
            {"sender": "user", "content": "Hello"},
            {"sender": "bot", "content": "Hi! How can I help?"},
            {"sender": "user", "content": "I want to order pizza"},
            {"sender": "bot", "content": "What type of pizza?"},
            {"sender": "user", "content": "Pepperoni please"}
        ]
    
    @pytest.mark.asyncio
    async def test_get_relevant_context(self, context_retriever, sample_conversation_history):
        """Test getting relevant context."""
        current_message = "What's the total cost?"
        compressed_history = "Customer previously ordered pepperoni pizza"
        
        context = await context_retriever.get_relevant_context(
            current_message, sample_conversation_history, compressed_history
        )
        
        assert isinstance(context, str)
        assert len(context) > 0
        assert "pizza" in context.lower()
    
    @pytest.mark.asyncio
    async def test_get_relevant_context_with_ai_extraction(self, context_retriever, mock_openai_client):
        """Test context retrieval with AI extraction."""
        # Mock OpenAI response for context extraction
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Relevant context: Customer ordering pizza"
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        # Create long context that exceeds max length
        long_history = [{"sender": "user", "content": "x" * 1000}] * 10
        
        context = await context_retriever.get_relevant_context(
            "What's the price?", long_history, max_context_length=100
        )
        
        assert len(context) <= 100
        mock_openai_client.chat.completions.create.assert_called_once()
    
    def test_build_recent_context(self, context_retriever, sample_conversation_history):
        """Test building recent context."""
        context = context_retriever._build_recent_context(sample_conversation_history, 200)
        
        assert "USER: Hello" in context
        assert "BOT: Hi! How can I help?" in context
        assert len(context) <= 200
    
    def test_build_recent_context_empty_messages(self, context_retriever):
        """Test building context with empty messages."""
        context = context_retriever._build_recent_context([], 100)
        assert context == ""


class TestSessionMemoryManager:
    """Test cases for SessionMemoryManager class."""
    
    @pytest.fixture
    def session_manager(self, mock_redis_client):
        """Create SessionMemoryManager instance for testing."""
        with patch('app.services.memory_manager.redis.from_url', return_value=mock_redis_client):
            manager = SessionMemoryManager("redis://localhost:6379")
            manager.redis_client = mock_redis_client
            manager.initialized = True
            return manager
    
    @pytest.mark.asyncio
    async def test_get_session_memory(self, session_manager, mock_redis_client):
        """Test getting session memory."""
        session_data = {
            "conversation_history": [{"sender": "user", "content": "Hello"}],
            "last_updated": datetime.utcnow().isoformat()
        }
        mock_redis_client.get.return_value = json.dumps(session_data)
        
        result = await session_manager.get_session_memory("test_session")
        
        assert result == session_data
        mock_redis_client.get.assert_called_once_with("session:test_session")
    
    @pytest.mark.asyncio
    async def test_get_session_memory_not_found(self, session_manager, mock_redis_client):
        """Test getting session memory when not found."""
        mock_redis_client.get.return_value = None
        
        result = await session_manager.get_session_memory("nonexistent_session")
        
        assert result == {}
    
    @pytest.mark.asyncio
    async def test_save_session_memory(self, session_manager, mock_redis_client):
        """Test saving session memory."""
        session_data = {
            "conversation_history": [{"sender": "user", "content": "Hello"}]
        }
        
        result = await session_manager.save_session_memory("test_session", session_data)
        
        assert result is True
        mock_redis_client.setex.assert_called_once()
        
        # Verify the data includes timestamp
        call_args = mock_redis_client.setex.call_args
        saved_data = json.loads(call_args[0][2])
        assert "last_updated" in saved_data
    
    @pytest.mark.asyncio
    async def test_compress_session_if_needed(self, session_manager, mock_redis_client):
        """Test session compression when needed."""
        # Create session with many messages
        messages = [{"sender": "user", "content": f"Message {i}"} for i in range(25)]
        session_data = {"conversation_history": messages}
        
        mock_redis_client.get.return_value = json.dumps(session_data)
        
        # Mock compressor
        mock_compressor = AsyncMock()
        mock_compressor.compress_conversation.return_value = "Compressed conversation summary"
        
        context = {"client_id": "test_client"}
        
        result = await session_manager.compress_session_if_needed(
            "test_session", mock_compressor, context
        )
        
        assert result is True
        mock_compressor.compress_conversation.assert_called_once()
        mock_redis_client.setex.assert_called()  # Should save compressed version


class TestAdvancedMemoryManager:
    """Test cases for AdvancedMemoryManager class."""
    
    @pytest.fixture
    def advanced_memory_manager(self, mock_redis_client, mock_openai_client):
        """Create AdvancedMemoryManager instance for testing."""
        with patch('app.services.memory_manager.redis.from_url', return_value=mock_redis_client):
            manager = AdvancedMemoryManager("redis://localhost:6379", "test_api_key")
            manager.session_manager.redis_client = mock_redis_client
            manager.session_manager.initialized = True
            return manager
    
    @pytest.mark.asyncio
    async def test_get_conversation_context(self, advanced_memory_manager, mock_redis_client):
        """Test getting conversation context."""
        session_data = {
            "conversation_history": [
                {"sender": "user", "content": "Hello"},
                {"sender": "bot", "content": "Hi there!"}
            ],
            "compressed_history": "Previous conversation about ordering"
        }
        mock_redis_client.get.return_value = json.dumps(session_data)
        
        context = await advanced_memory_manager.get_conversation_context(
            "test_session", "What's the menu?"
        )
        
        assert isinstance(context, str)
        assert len(context) > 0
    
    @pytest.mark.asyncio
    async def test_add_message_to_memory(self, advanced_memory_manager, mock_redis_client):
        """Test adding message to memory."""
        mock_redis_client.get.return_value = json.dumps({"conversation_history": []})
        
        message = {
            "sender": "user",
            "content": "Hello",
            "timestamp": datetime.utcnow().isoformat()
        }
        
        result = await advanced_memory_manager.add_message_to_memory(
            "test_session", message, {"client_id": "test_client"}
        )
        
        assert result is True
        mock_redis_client.setex.assert_called()
    
    @pytest.mark.asyncio
    async def test_get_session_summary(self, advanced_memory_manager, mock_redis_client):
        """Test getting session summary."""
        session_data = {
            "conversation_history": [{"sender": "user", "content": "Hello"}] * 5,
            "compressed_history": "Some compressed history",
            "compression_count": 2,
            "last_updated": datetime.utcnow().isoformat()
        }
        mock_redis_client.get.return_value = json.dumps(session_data)
        
        summary = await advanced_memory_manager.get_session_summary("test_session")
        
        assert summary["session_id"] == "test_session"
        assert summary["message_count"] == 5
        assert summary["has_compressed_history"] is True
        assert summary["compression_count"] == 2
    
    @pytest.mark.asyncio
    async def test_clear_session_memory(self, advanced_memory_manager, mock_redis_client):
        """Test clearing session memory."""
        mock_redis_client.delete.return_value = 1
        
        result = await advanced_memory_manager.clear_session_memory("test_session")
        
        assert result is True
        mock_redis_client.delete.assert_called_once_with("session:test_session")
    
    @pytest.mark.asyncio
    async def test_get_memory_stats(self, advanced_memory_manager, mock_redis_client):
        """Test getting memory statistics."""
        # Mock Redis info
        mock_redis_client.info.return_value = {
            "used_memory_human": "10MB",
            "connected_clients": 5
        }
        mock_redis_client.keys.return_value = ["session:1", "session:2", "session:3"]
        
        stats = await advanced_memory_manager.get_memory_stats()
        
        assert stats["active_sessions"] == 3
        assert stats["redis_memory_used"] == "10MB"
        assert stats["redis_connected_clients"] == 5
        assert "configuration" in stats


class TestIntegratedMemoryManager:
    """Test cases for IntegratedMemoryManager class."""
    
    @pytest.fixture
    def integrated_manager(self, mock_redis_client, mock_openai_client):
        """Create IntegratedMemoryManager instance for testing."""
        with patch('app.services.memory_manager.redis.from_url', return_value=mock_redis_client), \
             patch('app.integrations.database.DatabaseManager'), \
             patch('app.integrations.database.LongTermMemoryManager'):
            
            manager = IntegratedMemoryManager(
                "redis://localhost:6379",
                "postgresql://test",
                "test_api_key"
            )
            manager.session_memory.session_manager.redis_client = mock_redis_client
            manager.session_memory.session_manager.initialized = True
            return manager
    
    @pytest.mark.asyncio
    async def test_get_customer_profile(self, integrated_manager):
        """Test getting customer profile."""
        # Mock long-term memory response
        if integrated_manager.long_term_memory:
            integrated_manager.long_term_memory.get_or_create_customer = AsyncMock(
                return_value={"id": "cust_123", "name": "John Doe"}
            )
            integrated_manager.long_term_memory.get_customer_context = AsyncMock(
                return_value={"recent_conversations": []}
            )
        
        profile = await integrated_manager.get_customer_profile(
            "test_client", "user_123", {"name": "John Doe"}
        )
        
        assert "user_id" in profile
        assert "client_id" in profile
    
    @pytest.mark.asyncio
    async def test_save_conversation_message(self, integrated_manager, mock_redis_client):
        """Test saving conversation message."""
        mock_redis_client.get.return_value = json.dumps({"conversation_history": []})
        
        message = {
            "sender": "user",
            "content": "Test message",
            "timestamp": datetime.utcnow().isoformat()
        }
        
        result = await integrated_manager.save_conversation_message(
            "test_session", message, "cust_123", "test_client"
        )
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_end_conversation_session(self, integrated_manager):
        """Test ending conversation session."""
        # Mock session memory
        integrated_manager.session_memory.session_manager.get_session_memory = AsyncMock(
            return_value={
                "conversation_history": [
                    {"sender": "user", "content": "Hello"},
                    {"sender": "bot", "content": "Hi there!"}
                ]
            }
        )
        
        # Mock long-term memory
        if integrated_manager.long_term_memory:
            integrated_manager.long_term_memory.save_conversation_history = AsyncMock(
                return_value=True
            )
        
        result = await integrated_manager.end_conversation_session(
            "test_session", "cust_123", "test_client", 5
        )
        
        # Should succeed even without long-term memory
        assert result is True