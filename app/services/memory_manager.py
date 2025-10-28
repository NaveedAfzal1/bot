"""
Comprehensive memory management system for the unified customer bot.

This module provides both session-based memory (Redis) and long-term memory (PostgreSQL)
with intelligent compression, context retrieval, and conversation history management.
"""

import logging
import json
import hashlib
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
import asyncio

import redis.asyncio as redis
from openai import AsyncOpenAI

from ..core.types import UnifiedBotState, Message
from ..core.state import StateManager

logger = logging.getLogger(__name__)


class MemoryCompressor:
    """Intelligent conversation compression using AI."""
    
    def __init__(self, openai_client: AsyncOpenAI):
        self.openai_client = openai_client
        self.compression_cache = {}
        self.cache_ttl = 3600  # 1 hour
    
    async def compress_conversation(
        self, 
        messages: List[Message], 
        context: Dict[str, Any]
    ) -> str:
        """Compress a conversation into a concise summary."""
        try:
            # Create cache key
            messages_hash = hashlib.md5(
                json.dumps([msg["content"] for msg in messages], sort_keys=True).encode()
            ).hexdigest()
            
            cache_key = f"compression_{messages_hash}"
            
            # Check cache
            if cache_key in self.compression_cache:
                cached_result, timestamp = self.compression_cache[cache_key]
                if datetime.now().timestamp() - timestamp < self.cache_ttl:
                    return cached_result
            
            # Prepare conversation text
            conversation_text = self._format_conversation_for_compression(messages)
            
            # Create compression prompt
            system_prompt = self._create_compression_prompt(context)
            
            # Call OpenAI for compression
            response = await self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": conversation_text}
                ],
                temperature=0.1,
                max_tokens=300,
                timeout=15.0
            )
            
            compressed_summary = response.choices[0].message.content.strip()
            
            # Cache result
            self.compression_cache[cache_key] = (compressed_summary, datetime.now().timestamp())
            
            return compressed_summary
            
        except Exception as e:
            logger.error(f"Error compressing conversation: {e}")
            # Fallback to simple truncation
            return self._simple_compression_fallback(messages)
    
    def _format_conversation_for_compression(self, messages: List[Message]) -> str:
        """Format conversation messages for compression."""
        formatted_lines = []
        
        for msg in messages:
            sender = msg.get("sender", "unknown")
            content = msg.get("content", "")
            timestamp = msg.get("timestamp", "")
            
            formatted_lines.append(f"{sender}: {content}")
        
        return "\n".join(formatted_lines)
    
    def _create_compression_prompt(self, context: Dict[str, Any]) -> str:
        """Create system prompt for conversation compression."""
        client_id = context.get("client_id", "unknown")
        current_handler = context.get("current_handler", "unknown")
        
        return f"""You are compressing a customer service conversation for long-term memory storage.

Context:
- Client: {client_id}
- Current Handler: {current_handler}

Create a concise summary (under 200 words) that captures:
1. Customer's main requests or issues
2. Key information provided (names, orders, addresses, etc.)
3. Actions taken or solutions provided
4. Current conversation state and any pending items
5. Customer satisfaction indicators

Focus on facts and actionable information. Omit pleasantries and redundant exchanges."""
    
    def _simple_compression_fallback(self, messages: List[Message]) -> str:
        """Simple fallback compression when AI compression fails."""
        if not messages:
            return "Empty conversation"
        
        # Take first and last few messages
        summary_parts = []
        
        if len(messages) <= 6:
            # Short conversation, include all
            for msg in messages:
                summary_parts.append(f"{msg.get('sender', 'unknown')}: {msg.get('content', '')[:100]}")
        else:
            # Long conversation, take first 2 and last 2
            for msg in messages[:2]:
                summary_parts.append(f"{msg.get('sender', 'unknown')}: {msg.get('content', '')[:100]}")
            
            summary_parts.append(f"... [{len(messages) - 4} messages omitted] ...")
            
            for msg in messages[-2:]:
                summary_parts.append(f"{msg.get('sender', 'unknown')}: {msg.get('content', '')[:100]}")
        
        return "\n".join(summary_parts)


class ContextRetriever:
    """Intelligent context retrieval for conversations."""
    
    def __init__(self, openai_client: AsyncOpenAI):
        self.openai_client = openai_client
    
    async def get_relevant_context(
        self,
        current_message: str,
        conversation_history: List[Message],
        compressed_history: str = "",
        max_context_length: int = 2000
    ) -> str:
        """Get relevant conversation context for the current message."""
        try:
            # Build full context
            full_context = ""
            
            if compressed_history:
                full_context += f"Previous conversation summary:\n{compressed_history}\n\n"
            
            if conversation_history:
                recent_context = self._build_recent_context(conversation_history, max_context_length // 2)
                full_context += f"Recent conversation:\n{recent_context}"
            
            # If context is too long, use AI to extract most relevant parts
            if len(full_context) > max_context_length:
                full_context = await self._extract_relevant_context(
                    current_message, full_context, max_context_length
                )
            
            return full_context
            
        except Exception as e:
            logger.error(f"Error getting relevant context: {e}")
            return self._build_recent_context(conversation_history, max_context_length)
    
    def _build_recent_context(self, messages: List[Message], max_length: int) -> str:
        """Build context from recent messages."""
        if not messages:
            return ""
        
        context_lines = []
        current_length = 0
        
        # Start from most recent messages
        for msg in reversed(messages):
            sender = msg["sender"].upper()
            content = msg["content"]
            line = f"{sender}: {content}"
            
            if current_length + len(line) > max_length and context_lines:
                break
            
            context_lines.insert(0, line)
            current_length += len(line)
        
        return "\n".join(context_lines)
    
    async def _extract_relevant_context(
        self, 
        current_message: str, 
        full_context: str, 
        max_length: int
    ) -> str:
        """Use AI to extract most relevant context."""
        try:
            system_prompt = f"""Extract the most relevant parts of this conversation history for answering the current message. 
Keep the response under {max_length} characters while preserving the most important context.

Focus on:
1. Information directly related to the current message
2. Recent customer requests or issues
3. Important details like names, orders, addresses
4. Previous resolutions or commitments made"""
            
            user_prompt = f"Current message: \"{current_message}\"\n\nFull context:\n{full_context}"
            
            response = await self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_tokens=int(max_length / 4),  # Rough token estimate
                timeout=10.0
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Error extracting relevant context: {e}")
            # Fallback to truncating the full context
            return full_context[:max_length]


class SessionMemoryManager:
    """Redis-based session memory management."""
    
    def __init__(self, redis_url: str = "redis://localhost:6379"):
        self.redis_url = redis_url
        self.redis_client = None
        self.session_ttl = 24 * 3600  # 24 hours
        self.compression_threshold = 20  # messages
        self.max_session_messages = 50
    
    async def initialize(self):
        """Initialize Redis connection."""
        try:
            self.redis_client = redis.from_url(self.redis_url, decode_responses=True)
            await self.redis_client.ping()
            logger.info("Redis session memory initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Redis: {e}")
            raise
    
    async def get_session_memory(self, session_id: str) -> Dict[str, Any]:
        """Get session memory from Redis."""
        try:
            if not self.redis_client:
                await self.initialize()
            
            session_key = f"session:{session_id}"
            session_data = await self.redis_client.get(session_key)
            
            if session_data:
                return json.loads(session_data)
            
            return {}
            
        except Exception as e:
            logger.error(f"Error getting session memory: {e}")
            return {}
    
    async def save_session_memory(
        self, 
        session_id: str, 
        memory_data: Dict[str, Any]
    ) -> bool:
        """Save session memory to Redis."""
        try:
            if not self.redis_client:
                await self.initialize()
            
            session_key = f"session:{session_id}"
            
            # Add timestamp
            memory_data["last_updated"] = datetime.now().isoformat()
            
            # Serialize and save
            await self.redis_client.setex(
                session_key,
                self.session_ttl,
                json.dumps(memory_data, default=str)
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error saving session memory: {e}")
            return False
    
    async def compress_session_if_needed(
        self, 
        session_id: str, 
        compressor: MemoryCompressor,
        context: Dict[str, Any]
    ) -> bool:
        """Compress session memory if it exceeds threshold."""
        try:
            memory_data = await self.get_session_memory(session_id)
            messages = memory_data.get("conversation_history", [])
            
            if len(messages) <= self.compression_threshold:
                return False
            
            # Split messages
            recent_messages = messages[-self.max_session_messages:]
            old_messages = messages[:-self.max_session_messages]
            
            if old_messages:
                # Compress old messages
                compressed_summary = await compressor.compress_conversation(old_messages, context)
                
                # Update memory
                existing_summary = memory_data.get("compressed_history", "")
                if existing_summary:
                    # Merge summaries
                    combined_summary = f"{existing_summary}\n\n--- Session Continuation ---\n{compressed_summary}"
                else:
                    combined_summary = compressed_summary
                
                memory_data["conversation_history"] = recent_messages
                memory_data["compressed_history"] = combined_summary
                memory_data["compression_count"] = memory_data.get("compression_count", 0) + 1
                
                await self.save_session_memory(session_id, memory_data)
                
                logger.info(f"Compressed {len(old_messages)} messages for session {session_id}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error compressing session memory: {e}")
            return False
    
    async def cleanup_expired_sessions(self) -> int:
        """Clean up expired sessions."""
        try:
            if not self.redis_client:
                await self.initialize()
            
            # Redis TTL handles automatic cleanup
            # This method can be used for manual cleanup or stats
            pattern = "session:*"
            keys = await self.redis_client.keys(pattern)
            
            expired_count = 0
            for key in keys:
                ttl = await self.redis_client.ttl(key)
                if ttl == -2:  # Key doesn't exist
                    expired_count += 1
            
            return expired_count
            
        except Exception as e:
            logger.error(f"Error cleaning up expired sessions: {e}")
            return 0


class AdvancedMemoryManager:
    """Advanced memory management combining session and long-term memory."""
    
    def __init__(
        self, 
        redis_url: str = "redis://localhost:6379",
        openai_api_key: str = None
    ):
        # Initialize components
        self.session_manager = SessionMemoryManager(redis_url)
        self.openai_client = AsyncOpenAI(api_key=openai_api_key)
        self.compressor = MemoryCompressor(self.openai_client)
        self.context_retriever = ContextRetriever(self.openai_client)
        
        # Configuration
        self.max_context_length = 2000
        self.auto_compression = True
    
    async def initialize(self):
        """Initialize all memory components."""
        await self.session_manager.initialize()
        logger.info("Advanced memory manager initialized")
    
    async def get_conversation_context(
        self,
        session_id: str,
        current_message: str,
        max_length: int = None
    ) -> str:
        """Get intelligent conversation context."""
        try:
            max_length = max_length or self.max_context_length
            
            # Get session memory
            memory_data = await self.session_manager.get_session_memory(session_id)
            conversation_history = memory_data.get("conversation_history", [])
            compressed_history = memory_data.get("compressed_history", "")
            
            # Get relevant context
            context = await self.context_retriever.get_relevant_context(
                current_message=current_message,
                conversation_history=conversation_history,
                compressed_history=compressed_history,
                max_context_length=max_length
            )
            
            return context
            
        except Exception as e:
            logger.error(f"Error getting conversation context: {e}")
            return ""
    
    async def add_message_to_memory(
        self,
        session_id: str,
        message: Message,
        context: Dict[str, Any] = None
    ) -> bool:
        """Add a message to session memory."""
        try:
            # Get current memory
            memory_data = await self.session_manager.get_session_memory(session_id)
            
            # Add message
            conversation_history = memory_data.get("conversation_history", [])
            conversation_history.append(message)
            memory_data["conversation_history"] = conversation_history
            
            # Save updated memory
            await self.session_manager.save_session_memory(session_id, memory_data)
            
            # Auto-compress if needed
            if self.auto_compression and context:
                await self.session_manager.compress_session_if_needed(
                    session_id, self.compressor, context
                )
            
            return True
            
        except Exception as e:
            logger.error(f"Error adding message to memory: {e}")
            return False
    
    async def get_session_summary(self, session_id: str) -> Dict[str, Any]:
        """Get session summary and statistics."""
        try:
            memory_data = await self.session_manager.get_session_memory(session_id)
            
            conversation_history = memory_data.get("conversation_history", [])
            compressed_history = memory_data.get("compressed_history", "")
            
            return {
                "session_id": session_id,
                "message_count": len(conversation_history),
                "has_compressed_history": bool(compressed_history),
                "compression_count": memory_data.get("compression_count", 0),
                "last_updated": memory_data.get("last_updated"),
                "memory_size_estimate": len(json.dumps(memory_data, default=str))
            }
            
        except Exception as e:
            logger.error(f"Error getting session summary: {e}")
            return {"error": str(e)}
    
    async def clear_session_memory(self, session_id: str) -> bool:
        """Clear session memory."""
        try:
            if not self.session_manager.redis_client:
                await self.session_manager.initialize()
            
            session_key = f"session:{session_id}"
            result = await self.session_manager.redis_client.delete(session_key)
            
            return result > 0
            
        except Exception as e:
            logger.error(f"Error clearing session memory: {e}")
            return False
    
    async def get_memory_stats(self) -> Dict[str, Any]:
        """Get comprehensive memory statistics."""
        try:
            if not self.session_manager.redis_client:
                await self.session_manager.initialize()
            
            # Get Redis stats
            info = await self.session_manager.redis_client.info()
            
            # Count active sessions
            session_keys = await self.session_manager.redis_client.keys("session:*")
            
            return {
                "active_sessions": len(session_keys),
                "redis_memory_used": info.get("used_memory_human", "unknown"),
                "redis_connected_clients": info.get("connected_clients", 0),
                "compression_cache_size": len(self.compressor.compression_cache),
                "configuration": {
                    "session_ttl": self.session_manager.session_ttl,
                    "compression_threshold": self.session_manager.compression_threshold,
                    "max_session_messages": self.session_manager.max_session_messages,
                    "max_context_length": self.max_context_length
                }
            }
            
        except Exception as e:
            logger.error(f"Error getting memory stats: {e}")
            return {"error": str(e)}

class IntegratedMemoryManager:
    """Integrated memory manager combining session and long-term memory."""
    
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379",
        database_url: str = None,
        openai_api_key: str = None
    ):
        # Initialize session memory
        self.session_memory = AdvancedMemoryManager(redis_url, openai_api_key)
        
        # Initialize long-term memory if database URL provided
        self.long_term_memory = None
        if database_url:
            from ..integrations.database import DatabaseManager, LongTermMemoryManager
            self.db_manager = DatabaseManager(database_url)
            self.long_term_memory = LongTermMemoryManager(self.db_manager)
        
        self.initialized = False
    
    async def initialize(self):
        """Initialize all memory components."""
        await self.session_memory.initialize()
        
        if self.long_term_memory:
            await self.db_manager.initialize()
        
        self.initialized = True
        logger.info("Integrated memory manager initialized")
    
    async def get_customer_profile(
        self,
        client_id: str,
        user_id: str,
        profile_data: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Get or create customer profile with long-term context."""
        try:
            if not self.long_term_memory:
                return {"user_id": user_id, "client_id": client_id}
            
            customer = await self.long_term_memory.get_or_create_customer(
                client_id, user_id, profile_data
            )
            
            # Get comprehensive context
            if customer.get('id'):
                context = await self.long_term_memory.get_customer_context(
                    str(customer['id'])
                )
                customer.update(context)
            
            return customer
            
        except Exception as e:
            logger.error(f"Error getting customer profile: {e}")
            return {"user_id": user_id, "client_id": client_id}
    
    async def get_enhanced_conversation_context(
        self,
        session_id: str,
        current_message: str,
        customer_id: str = None,
        max_length: int = 2000
    ) -> str:
        """Get enhanced conversation context combining session and long-term memory."""
        try:
            # Get session context
            session_context = await self.session_memory.get_conversation_context(
                session_id, current_message, max_length // 2
            )
            
            # Get long-term context if available
            long_term_context = ""
            if self.long_term_memory and customer_id:
                customer_context = await self.long_term_memory.get_customer_context(customer_id)
                
                if customer_context.get('recent_conversations'):
                    recent_convs = customer_context['recent_conversations'][:2]  # Last 2 conversations
                    long_term_parts = []
                    
                    for conv in recent_convs:
                        if conv.get('conversation_summary'):
                            date = conv.get('started_at', '')
                            summary = conv.get('conversation_summary', '')
                            long_term_parts.append(f"Previous conversation ({date}): {summary}")
                    
                    if long_term_parts:
                        long_term_context = "\n".join(long_term_parts)
            
            # Combine contexts
            combined_context = ""
            if long_term_context:
                combined_context += f"Customer History:\n{long_term_context}\n\n"
            
            if session_context:
                combined_context += f"Current Session:\n{session_context}"
            
            # Truncate if too long
            if len(combined_context) > max_length:
                combined_context = combined_context[:max_length] + "..."
            
            return combined_context
            
        except Exception as e:
            logger.error(f"Error getting enhanced conversation context: {e}")
            return await self.session_memory.get_conversation_context(session_id, current_message)
    
    async def save_conversation_message(
        self,
        session_id: str,
        message: Dict[str, Any],
        customer_id: str = None,
        client_id: str = None
    ) -> bool:
        """Save message to both session and long-term memory."""
        try:
            # Save to session memory
            context = {"client_id": client_id, "customer_id": customer_id}
            session_success = await self.session_memory.add_message_to_memory(
                session_id, message, context
            )
            
            # Long-term memory is updated when session ends
            return session_success
            
        except Exception as e:
            logger.error(f"Error saving conversation message: {e}")
            return False
    
    async def end_conversation_session(
        self,
        session_id: str,
        customer_id: str = None,
        client_id: str = None,
        satisfaction_rating: int = None
    ) -> bool:
        """End conversation session and save to long-term memory."""
        try:
            if not self.long_term_memory or not customer_id:
                return True
            
            # Get session memory
            memory_data = await self.session_memory.session_manager.get_session_memory(session_id)
            messages = memory_data.get("conversation_history", [])
            
            if not messages:
                return True
            
            # Create conversation summary
            summary = memory_data.get("compressed_history", "")
            if not summary and len(messages) > 3:
                # Generate summary for substantial conversations
                context = {"client_id": client_id, "customer_id": customer_id}
                summary = await self.session_memory.compressor.compress_conversation(messages, context)
            
            # Save to long-term memory
            metadata = {
                "satisfaction_rating": satisfaction_rating,
                "session_ended_at": datetime.now().isoformat()
            }
            
            success = await self.long_term_memory.save_conversation_history(
                customer_id, session_id, client_id, messages, summary, metadata
            )
            
            if success:
                logger.info(f"Conversation session {session_id} saved to long-term memory")
            
            return success
            
        except Exception as e:
            logger.error(f"Error ending conversation session: {e}")
            return False
    
    async def save_customer_order(
        self,
        customer_id: str,
        session_id: str,
        order_data: Dict[str, Any]
    ) -> bool:
        """Save customer order to long-term memory."""
        try:
            if not self.long_term_memory or not customer_id:
                return True
            
            return await self.long_term_memory.save_order_to_history(
                customer_id, session_id, order_data
            )
            
        except Exception as e:
            logger.error(f"Error saving customer order: {e}")
            return False
    
    async def update_customer_preferences(
        self,
        customer_id: str,
        preferences: Dict[str, Any]
    ) -> bool:
        """Update customer preferences in long-term memory."""
        try:
            if not self.long_term_memory or not customer_id:
                return True
            
            return await self.long_term_memory.update_customer_preferences(
                customer_id, preferences
            )
            
        except Exception as e:
            logger.error(f"Error updating customer preferences: {e}")
            return False
    
    async def get_comprehensive_analytics(
        self,
        client_id: str,
        days_back: int = 30
    ) -> Dict[str, Any]:
        """Get comprehensive analytics combining session and long-term data."""
        try:
            analytics = {}
            
            # Get session memory stats
            session_stats = await self.session_memory.get_memory_stats()
            analytics["session_memory"] = session_stats
            
            # Get long-term analytics if available
            if self.long_term_memory:
                long_term_analytics = await self.long_term_memory.get_customer_analytics(
                    client_id, days_back
                )
                analytics["long_term_memory"] = long_term_analytics
            
            return analytics
            
        except Exception as e:
            logger.error(f"Error getting comprehensive analytics: {e}")
            return {"error": str(e)}
    
    async def cleanup_old_data(self, days_to_keep: int = 30) -> Dict[str, Any]:
        """Clean up old data from both memory systems."""
        try:
            cleanup_results = {}
            
            # Clean up session memory
            session_cleanup = await self.session_memory.session_manager.cleanup_expired_sessions()
            cleanup_results["session_cleanup"] = session_cleanup
            
            # Clean up long-term memory
            if self.long_term_memory:
                long_term_cleanup = await self.long_term_memory.cleanup_old_data(days_to_keep)
                cleanup_results["long_term_cleanup"] = long_term_cleanup
            
            return cleanup_results
            
        except Exception as e:
            logger.error(f"Error cleaning up old data: {e}")
            return {"error": str(e)}
    
    async def close(self):
        """Close all memory connections."""
        try:
            if self.db_manager:
                await self.db_manager.close()
            
            if self.session_memory.session_manager.redis_client:
                await self.session_memory.session_manager.redis_client.close()
            
            logger.info("All memory connections closed")
            
        except Exception as e:
            logger.error(f"Error closing memory connections: {e}")


# Factory function for easy initialization
async def create_memory_manager(
    redis_url: str = "redis://localhost:6379",
    database_url: str = None,
    openai_api_key: str = None
) -> IntegratedMemoryManager:
    """Factory function to create and initialize memory manager."""
    manager = IntegratedMemoryManager(redis_url, database_url, openai_api_key)
    await manager.initialize()
    return manager