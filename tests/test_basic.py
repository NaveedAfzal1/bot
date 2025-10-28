"""
Basic tests for the unified customer support bot.
"""

import pytest
import asyncio
from app.core.state import StateManager
from app.core.types import UnifiedBotState


class TestStateManager:
    """Test the state management system."""
    
    @pytest.fixture
    def state_manager(self):
        """Create a test state manager."""
        return StateManager(redis_url="redis://localhost:6379")
    
    @pytest.mark.asyncio
    async def test_create_new_state(self, state_manager):
        """Test creating a new conversation state."""
        session_id = "test_session_123"
        client_id = "test_client"
        user_id = "test_user"
        
        state = await state_manager.create_new_state(session_id, client_id, user_id)
        
        assert state["session_id"] == session_id
        assert state["client_id"] == client_id
        assert state["user_profile"]["user_id"] == user_id
        assert state["current_handler"] == "faq"
        assert len(state["conversation_memory"]) == 0
    
    @pytest.mark.asyncio
    async def test_add_message(self, state_manager):
        """Test adding messages to conversation memory."""
        state = await state_manager.create_new_state("test", "client", "user")
        
        # Add user message
        state = await state_manager.add_message(state, "user", "Hello bot!")
        assert len(state["conversation_memory"]) == 1
        assert state["conversation_memory"][0]["sender"] == "user"
        assert state["conversation_memory"][0]["content"] == "Hello bot!"
        
        # Add bot response
        state = await state_manager.add_message(state, "bot", "Hello! How can I help?")
        assert len(state["conversation_memory"]) == 2
        assert state["conversation_memory"][1]["sender"] == "bot"


class TestAPI:
    """Test the FastAPI endpoints."""
    
    def test_placeholder(self):
        """Placeholder test - will be expanded when API is fully implemented."""
        assert True  # Basic test to ensure test suite runs