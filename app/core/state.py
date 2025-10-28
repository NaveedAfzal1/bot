"""
State management for the unified bot system.
"""

import json
import uuid
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
import redis
import asyncio
import logging
from app.core.types import UnifiedBotState, UserProfile, Message, ConversationSession

logger = logging.getLogger(__name__)


class StateManager:
    """Manages conversation state with Redis backend and memory compression."""
    
    def __init__(self, redis_url: str = "redis://localhost:6379", ttl_hours: int = 24):
        self.redis_client = redis.from_url(redis_url, decode_responses=True)
        self.ttl_seconds = ttl_hours * 3600
        self.max_memory_tokens = 400
        self.max_messages_in_memory = 50
    
    async def get_state(self, session_id: str, client_id: str) -> Optional[UnifiedBotState]:
        """Retrieve conversation state from Redis."""
        try:
            state_key = f"session:{client_id}:{session_id}"
            state_data = self.redis_client.get(state_key)
            
            if state_data:
                state = json.loads(state_data)
                # Convert datetime strings back to datetime objects
                state = self._deserialize_state(state)
                return state
            
            return None
            
        except Exception as e:
            print(f"Error retrieving state: {e}")
            return None
    
    async def save_state(self, state: UnifiedBotState) -> bool:
        """Save conversation state to Redis with TTL."""
        try:
            state_key = f"session:{state['client_id']}:{state['session_id']}"
            
            # Compress memory if needed
            compressed_state = await self._compress_memory(state)
            
            # Serialize datetime objects
            serialized_state = self._serialize_state(compressed_state)
            
            # Save to Redis with TTL
            self.redis_client.setex(
                state_key, 
                self.ttl_seconds, 
                json.dumps(serialized_state, default=str)
            )
            
            return True
            
        except Exception as e:
            print(f"Error saving state: {e}")
            return False
    
    async def create_new_state(self, session_id: str, client_id: str, user_id: str) -> UnifiedBotState:
        """Create a new conversation state."""
        now = datetime.now()
        
        # Create basic user profile
        user_profile: UserProfile = {
            "user_id": user_id,
            "name": None,
            "phone": None,
            "email": None,
            "preferred_address": None,
            "order_history": [],
            "preferences": {},
            "created_at": now,
            "last_active": now
        }
        
        # Create new state
        state: UnifiedBotState = {
            "session_id": session_id,
            "client_id": client_id,
            "user_profile": user_profile,
            "current_handler": "faq",  # Default handler
            "conversation_stage": "initial",
            "intent_confidence": 0.0,
            "faq_context": None,
            "order_context": None,
            "support_context": None,
            "conversation_memory": [],
            "compressed_history": "",
            "client_config": {}
        }
        
        return state
    
    async def add_message(self, state: UnifiedBotState, sender: str, content: str, 
                         intent: Optional[str] = None, handler: Optional[str] = None) -> UnifiedBotState:
        """Add a message to the conversation memory."""
        message: Message = {
            "message_id": str(uuid.uuid4()),
            "session_id": state["session_id"],
            "timestamp": datetime.now(),
            "sender": sender,
            "content": content,
            "intent": intent,
            "handler": handler,
            "metadata": {}
        }
        
        state["conversation_memory"].append(message)
        state["user_profile"]["last_active"] = datetime.now()
        
        return state
    
    async def _compress_memory(self, state: UnifiedBotState) -> UnifiedBotState:
        """Compress conversation memory when it exceeds limits."""
        messages = state["conversation_memory"]
        
        if len(messages) <= self.max_messages_in_memory:
            return state
        
        # Keep recent messages and compress older ones
        recent_messages = messages[-self.max_messages_in_memory:]
        older_messages = messages[:-self.max_messages_in_memory]
        
        # Create summary of older messages
        if older_messages:
            summary = self._create_conversation_summary(older_messages)
            state["compressed_history"] = summary
        
        state["conversation_memory"] = recent_messages
        return state
    
    def _create_conversation_summary(self, messages: List[Message]) -> str:
        """Create a compressed summary of conversation messages."""
        if not messages:
            return ""
        
        # Enhanced summarization with more context
        user_messages = [msg for msg in messages if msg["sender"] == "user"]
        bot_messages = [msg for msg in messages if msg["sender"] == "bot"]
        
        summary_parts = []
        
        # Basic statistics
        if user_messages:
            summary_parts.append(f"User: {len(user_messages)} messages")
        if bot_messages:
            summary_parts.append(f"Bot: {len(bot_messages)} responses")
        
        # Extract key topics/intents
        intents = [msg.get("intent") for msg in messages if msg.get("intent")]
        unique_intents = list(set(filter(None, intents)))
        if unique_intents:
            summary_parts.append(f"Topics: {', '.join(unique_intents)}")
        
        # Extract handlers used
        handlers = [msg.get("handler") for msg in messages if msg.get("handler")]
        unique_handlers = list(set(filter(None, handlers)))
        if unique_handlers:
            summary_parts.append(f"Handlers: {', '.join(unique_handlers)}")
        
        # Time range
        if messages:
            start_time = messages[0]["timestamp"]
            end_time = messages[-1]["timestamp"]
            duration = end_time - start_time
            if duration.total_seconds() > 60:
                summary_parts.append(f"Duration: {int(duration.total_seconds() / 60)}min")
        
        # Key phrases from user messages (simple keyword extraction)
        user_content = " ".join([msg["content"].lower() for msg in user_messages[-5:]])  # Last 5 messages
        keywords = self._extract_keywords(user_content)
        if keywords:
            summary_parts.append(f"Keywords: {', '.join(keywords[:3])}")  # Top 3 keywords
        
        return "; ".join(summary_parts)
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract key words from text (simple implementation)."""
        # Simple keyword extraction - in production, use NLP libraries
        stop_words = {
            "i", "me", "my", "myself", "we", "our", "ours", "ourselves", "you", "your", "yours",
            "yourself", "yourselves", "he", "him", "his", "himself", "she", "her", "hers",
            "herself", "it", "its", "itself", "they", "them", "their", "theirs", "themselves",
            "what", "which", "who", "whom", "this", "that", "these", "those", "am", "is", "are",
            "was", "were", "be", "been", "being", "have", "has", "had", "having", "do", "does",
            "did", "doing", "a", "an", "the", "and", "but", "if", "or", "because", "as", "until",
            "while", "of", "at", "by", "for", "with", "through", "during", "before", "after",
            "above", "below", "up", "down", "in", "out", "on", "off", "over", "under", "again",
            "further", "then", "once", "want", "need", "can", "could", "would", "should"
        }
        
        words = text.lower().split()
        keywords = []
        
        for word in words:
            # Clean word
            word = ''.join(c for c in word if c.isalnum())
            if len(word) > 3 and word not in stop_words:
                keywords.append(word)
        
        # Count frequency and return most common
        word_count = {}
        for word in keywords:
            word_count[word] = word_count.get(word, 0) + 1
        
        # Sort by frequency and return top words
        sorted_words = sorted(word_count.items(), key=lambda x: x[1], reverse=True)
        return [word for word, count in sorted_words if count > 1][:5]
    
    def _serialize_state(self, state: UnifiedBotState) -> Dict[str, Any]:
        """Convert datetime objects to strings for JSON serialization."""
        serialized = state.copy()
        
        # Handle user profile datetimes
        if "user_profile" in serialized:
            profile = serialized["user_profile"].copy()
            if "created_at" in profile:
                profile["created_at"] = profile["created_at"].isoformat()
            if "last_active" in profile:
                profile["last_active"] = profile["last_active"].isoformat()
            serialized["user_profile"] = profile
        
        # Handle message timestamps
        if "conversation_memory" in serialized:
            messages = []
            for msg in serialized["conversation_memory"]:
                msg_copy = msg.copy()
                if "timestamp" in msg_copy:
                    msg_copy["timestamp"] = msg_copy["timestamp"].isoformat()
                messages.append(msg_copy)
            serialized["conversation_memory"] = messages
        
        return serialized
    
    def _deserialize_state(self, state_data: Dict[str, Any]) -> UnifiedBotState:
        """Convert string timestamps back to datetime objects."""
        state = state_data.copy()
        
        # Handle user profile datetimes
        if "user_profile" in state:
            profile = state["user_profile"].copy()
            if "created_at" in profile and isinstance(profile["created_at"], str):
                profile["created_at"] = datetime.fromisoformat(profile["created_at"])
            if "last_active" in profile and isinstance(profile["last_active"], str):
                profile["last_active"] = datetime.fromisoformat(profile["last_active"])
            state["user_profile"] = profile
        
        # Handle message timestamps
        if "conversation_memory" in state:
            messages = []
            for msg in state["conversation_memory"]:
                msg_copy = msg.copy()
                if "timestamp" in msg_copy and isinstance(msg_copy["timestamp"], str):
                    msg_copy["timestamp"] = datetime.fromisoformat(msg_copy["timestamp"])
                messages.append(msg_copy)
            state["conversation_memory"] = messages
        
        return state
    
    async def clear_session(self, session_id: str, client_id: str) -> bool:
        """Clear a conversation session."""
        try:
            state_key = f"session:{client_id}:{session_id}"
            self.redis_client.delete(state_key)
            return True
        except Exception as e:
            print(f"Error clearing session: {e}")
            return False
    
    async def get_active_sessions(self, client_id: str) -> List[str]:
        """Get list of active sessions for a client."""
        try:
            pattern = f"session:{client_id}:*"
            keys = self.redis_client.keys(pattern)
            return [key.split(":")[-1] for key in keys]
        except Exception as e:
            logger.error(f"Error getting active sessions: {e}")
            return []
    
    async def get_session_info(self, session_id: str, client_id: str) -> Optional[Dict[str, Any]]:
        """Get basic information about a session."""
        try:
            state = await self.get_state(session_id, client_id)
            if not state:
                return None
            
            return {
                "session_id": session_id,
                "client_id": client_id,
                "user_id": state["user_profile"]["user_id"],
                "current_handler": state["current_handler"],
                "conversation_stage": state["conversation_stage"],
                "message_count": len(state["conversation_memory"]),
                "last_activity": state["user_profile"]["last_active"],
                "created_at": state["user_profile"]["created_at"]
            }
        except Exception as e:
            logger.error(f"Error getting session info: {e}")
            return None
    
    async def update_user_profile(self, state: UnifiedBotState, profile_updates: Dict[str, Any]) -> UnifiedBotState:
        """Update user profile information."""
        try:
            for key, value in profile_updates.items():
                if key in state["user_profile"] and value is not None:
                    state["user_profile"][key] = value
            
            state["user_profile"]["last_active"] = datetime.now()
            return state
        except Exception as e:
            logger.error(f"Error updating user profile: {e}")
            return state
    
    async def get_conversation_context(self, state: UnifiedBotState, max_messages: int = 10) -> str:
        """Get conversation context for handler processing."""
        try:
            recent_messages = state["conversation_memory"][-max_messages:]
            
            context_parts = []
            
            # Add compressed history if available
            if state["compressed_history"]:
                context_parts.append(f"Previous conversation: {state['compressed_history']}")
            
            # Add recent messages
            if recent_messages:
                context_parts.append("Recent conversation:")
                for msg in recent_messages:
                    sender = msg["sender"].upper()
                    content = msg["content"][:200]  # Truncate long messages
                    context_parts.append(f"{sender}: {content}")
            
            return "\n".join(context_parts)
        except Exception as e:
            logger.error(f"Error getting conversation context: {e}")
            return ""
    
    async def set_handler_context(self, state: UnifiedBotState, handler: str, context: Dict[str, Any]) -> UnifiedBotState:
        """Set handler-specific context in the state."""
        try:
            if handler == "faq":
                state["faq_context"] = context
            elif handler == "order":
                state["order_context"] = context
            elif handler == "support":
                state["support_context"] = context
            
            state["current_handler"] = handler
            return state
        except Exception as e:
            logger.error(f"Error setting handler context: {e}")
            return state
    
    async def get_handler_context(self, state: UnifiedBotState, handler: str) -> Optional[Dict[str, Any]]:
        """Get handler-specific context from the state."""
        try:
            if handler == "faq":
                return state.get("faq_context")
            elif handler == "order":
                return state.get("order_context")
            elif handler == "support":
                return state.get("support_context")
            return None
        except Exception as e:
            logger.error(f"Error getting handler context: {e}")
            return None
    
    async def cleanup_expired_sessions(self, client_id: Optional[str] = None) -> int:
        """Clean up expired sessions and return count of cleaned sessions."""
        try:
            pattern = f"session:{client_id}:*" if client_id else "session:*"
            keys = self.redis_client.keys(pattern)
            
            cleaned_count = 0
            for key in keys:
                ttl = self.redis_client.ttl(key)
                if ttl == -1:  # No TTL set, set one
                    self.redis_client.expire(key, self.ttl_seconds)
                elif ttl == -2:  # Key doesn't exist (expired)
                    cleaned_count += 1
            
            logger.info(f"Cleaned up {cleaned_count} expired sessions")
            return cleaned_count
        except Exception as e:
            logger.error(f"Error cleaning up sessions: {e}")
            return 0
    
    async def get_session_statistics(self, client_id: Optional[str] = None) -> Dict[str, Any]:
        """Get session statistics for monitoring."""
        try:
            pattern = f"session:{client_id}:*" if client_id else "session:*"
            keys = self.redis_client.keys(pattern)
            
            stats = {
                "total_sessions": len(keys),
                "client_breakdown": {},
                "handler_breakdown": {},
                "average_messages": 0,
                "active_sessions": 0
            }
            
            total_messages = 0
            active_count = 0
            
            for key in keys:
                try:
                    # Parse client_id from key
                    key_parts = key.split(":")
                    if len(key_parts) >= 3:
                        key_client_id = key_parts[1]
                        stats["client_breakdown"][key_client_id] = stats["client_breakdown"].get(key_client_id, 0) + 1
                    
                    # Check if session is active (has recent activity)
                    ttl = self.redis_client.ttl(key)
                    if ttl > self.ttl_seconds * 0.5:  # Active if more than half TTL remaining
                        active_count += 1
                    
                    # Get session data for more detailed stats
                    session_data = self.redis_client.get(key)
                    if session_data:
                        data = json.loads(session_data)
                        if "conversation_memory" in data:
                            message_count = len(data["conversation_memory"])
                            total_messages += message_count
                        
                        if "current_handler" in data:
                            handler = data["current_handler"]
                            stats["handler_breakdown"][handler] = stats["handler_breakdown"].get(handler, 0) + 1
                
                except Exception as e:
                    logger.warning(f"Error processing session key {key}: {e}")
                    continue
            
            stats["active_sessions"] = active_count
            if len(keys) > 0:
                stats["average_messages"] = total_messages / len(keys)
            
            return stats
        except Exception as e:
            logger.error(f"Error getting session statistics: {e}")
            return {"error": str(e)}