"""
PostgreSQL database integration for long-term memory and persistent data storage.

This module handles customer profiles, conversation history, preferences,
and analytics data with proper schema management and migrations.
"""

import logging
import json
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
import asyncio

import asyncpg
from sqlalchemy import create_engine, MetaData, Table, Column, String, Integer, Float, DateTime, Text, Boolean, JSON
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.dialects.postgresql import UUID, JSONB
import uuid

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages PostgreSQL database operations for long-term memory."""
    
    def __init__(self, database_url: str):
        self.database_url = database_url
        self.engine = None
        self.async_session = None
        self.metadata = MetaData()
        
        # Define database schema
        self._define_schema()
        
        self.initialized = False
    
    def _define_schema(self):
        """Define database schema for long-term memory."""
        
        # Customer profiles table
        self.customers_table = Table(
            'customers',
            self.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('client_id', String(100), nullable=False, index=True),
            Column('user_id', String(100), nullable=False),
            Column('phone_number', String(20)),
            Column('email', String(255)),
            Column('name', String(255)),
            Column('preferences', JSONB, default={}),
            Column('profile_data', JSONB, default={}),
            Column('created_at', DateTime, default=datetime.utcnow),
            Column('updated_at', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow),
            Column('last_interaction', DateTime),
            Column('interaction_count', Integer, default=0),
            Column('satisfaction_score', Float),
            Column('is_active', Boolean, default=True)
        )
        
        # Conversation history table
        self.conversations_table = Table(
            'conversations',
            self.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('customer_id', UUID(as_uuid=True), nullable=False, index=True),
            Column('session_id', String(100), nullable=False, index=True),
            Column('client_id', String(100), nullable=False, index=True),
            Column('started_at', DateTime, default=datetime.utcnow),
            Column('ended_at', DateTime),
            Column('message_count', Integer, default=0),
            Column('handlers_used', JSONB, default=[]),
            Column('conversation_summary', Text),
            Column('satisfaction_rating', Integer),
            Column('resolution_status', String(50)),
            Column('metadata', JSONB, default={})
        )
        
        # Individual messages table
        self.messages_table = Table(
            'messages',
            self.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('conversation_id', UUID(as_uuid=True), nullable=False, index=True),
            Column('session_id', String(100), nullable=False, index=True),
            Column('sender', String(50), nullable=False),
            Column('content', Text, nullable=False),
            Column('message_type', String(50)),
            Column('handler', String(100)),
            Column('timestamp', DateTime, default=datetime.utcnow),
            Column('metadata', JSONB, default={})
        )
        
        # Customer preferences and settings
        self.customer_preferences_table = Table(
            'customer_preferences',
            self.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('customer_id', UUID(as_uuid=True), nullable=False, index=True),
            Column('preference_type', String(100), nullable=False),
            Column('preference_value', JSONB, nullable=False),
            Column('created_at', DateTime, default=datetime.utcnow),
            Column('updated_at', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
        )
        
        # Order history for cross-session context
        self.order_history_table = Table(
            'order_history',
            self.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('customer_id', UUID(as_uuid=True), nullable=False, index=True),
            Column('session_id', String(100), nullable=False),
            Column('order_data', JSONB, nullable=False),
            Column('order_status', String(50)),
            Column('total_amount', Float),
            Column('created_at', DateTime, default=datetime.utcnow),
            Column('updated_at', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
        )
    
    async def initialize(self):
        """Initialize database connection and create tables."""
        try:
            # Create async engine
            self.engine = create_async_engine(
                self.database_url,
                echo=False,
                pool_size=10,
                max_overflow=20
            )
            
            # Create session factory
            self.async_session = sessionmaker(
                self.engine, 
                class_=AsyncSession, 
                expire_on_commit=False
            )
            
            # Create tables
            async with self.engine.begin() as conn:
                await conn.run_sync(self.metadata.create_all)
            
            self.initialized = True
            logger.info("Database initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise
    
    async def close(self):
        """Close database connections."""
        if self.engine:
            await self.engine.dispose()
            logger.info("Database connections closed")


class LongTermMemoryManager:
    """Manages long-term customer memory and conversation history."""
    
    def __init__(self, database_manager: DatabaseManager):
        self.db = database_manager
        self.retention_days = 365  # Keep data for 1 year
    
    async def get_or_create_customer(
        self, 
        client_id: str, 
        user_id: str, 
        profile_data: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Get existing customer or create new one."""
        try:
            if not self.db.initialized:
                await self.db.initialize()
            
            async with self.db.async_session() as session:
                # Try to find existing customer
                query = f"""
                    SELECT * FROM customers 
                    WHERE client_id = $1 AND user_id = $2 AND is_active = true
                """
                
                result = await session.execute(query, [client_id, user_id])
                customer = result.fetchone()
                
                if customer:
                    # Update last interaction
                    update_query = f"""
                        UPDATE customers 
                        SET last_interaction = $1, interaction_count = interaction_count + 1
                        WHERE id = $2
                    """
                    await session.execute(update_query, [datetime.utcnow(), customer['id']])
                    await session.commit()
                    
                    return dict(customer)
                
                # Create new customer
                customer_id = uuid.uuid4()
                profile_data = profile_data or {}
                
                insert_query = f"""
                    INSERT INTO customers 
                    (id, client_id, user_id, profile_data, created_at, last_interaction, interaction_count)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    RETURNING *
                """
                
                result = await session.execute(insert_query, [
                    customer_id,
                    client_id,
                    user_id,
                    json.dumps(profile_data),
                    datetime.utcnow(),
                    datetime.utcnow(),
                    1
                ])
                
                await session.commit()
                new_customer = result.fetchone()
                
                logger.info(f"Created new customer: {customer_id} for client {client_id}")
                return dict(new_customer)
                
        except Exception as e:
            logger.error(f"Error getting/creating customer: {e}")
            return {}
    
    async def save_conversation_history(
        self,
        customer_id: str,
        session_id: str,
        client_id: str,
        messages: List[Dict[str, Any]],
        conversation_summary: str = "",
        metadata: Dict[str, Any] = None
    ) -> bool:
        """Save conversation history to database."""
        try:
            if not self.db.initialized:
                await self.db.initialize()
            
            async with self.db.async_session() as session:
                # Create conversation record
                conversation_id = uuid.uuid4()
                handlers_used = list(set([msg.get('handler') for msg in messages if msg.get('handler')]))
                
                conversation_query = f"""
                    INSERT INTO conversations 
                    (id, customer_id, session_id, client_id, started_at, message_count, 
                     handlers_used, conversation_summary, metadata)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                """
                
                await session.execute(conversation_query, [
                    conversation_id,
                    uuid.UUID(customer_id),
                    session_id,
                    client_id,
                    datetime.utcnow(),
                    len(messages),
                    json.dumps(handlers_used),
                    conversation_summary,
                    json.dumps(metadata or {})
                ])
                
                # Save individual messages
                for msg in messages:
                    message_query = f"""
                        INSERT INTO messages 
                        (id, conversation_id, session_id, sender, content, message_type, 
                         handler, timestamp, metadata)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                    """
                    
                    await session.execute(message_query, [
                        uuid.uuid4(),
                        conversation_id,
                        session_id,
                        msg.get('sender', 'unknown'),
                        msg.get('content', ''),
                        msg.get('message_type', 'text'),
                        msg.get('handler'),
                        msg.get('timestamp', datetime.utcnow()),
                        json.dumps(msg.get('metadata', {}))
                    ])
                
                await session.commit()
                logger.info(f"Saved conversation history: {conversation_id}")
                return True
                
        except Exception as e:
            logger.error(f"Error saving conversation history: {e}")
            return False
    
    async def get_customer_conversation_history(
        self,
        customer_id: str,
        limit: int = 10,
        days_back: int = 30
    ) -> List[Dict[str, Any]]:
        """Get customer's recent conversation history."""
        try:
            if not self.db.initialized:
                await self.db.initialize()
            
            cutoff_date = datetime.utcnow() - timedelta(days=days_back)
            
            async with self.db.async_session() as session:
                query = f"""
                    SELECT c.*, COUNT(m.id) as actual_message_count
                    FROM conversations c
                    LEFT JOIN messages m ON c.id = m.conversation_id
                    WHERE c.customer_id = $1 AND c.started_at >= $2
                    GROUP BY c.id
                    ORDER BY c.started_at DESC
                    LIMIT $3
                """
                
                result = await session.execute(query, [uuid.UUID(customer_id), cutoff_date, limit])
                conversations = [dict(row) for row in result.fetchall()]
                
                return conversations
                
        except Exception as e:
            logger.error(f"Error getting conversation history: {e}")
            return []
    
    async def get_customer_context(
        self,
        customer_id: str,
        max_conversations: int = 3
    ) -> Dict[str, Any]:
        """Get comprehensive customer context for current conversation."""
        try:
            if not self.db.initialized:
                await self.db.initialize()
            
            async with self.db.async_session() as session:
                # Get customer profile
                customer_query = f"""
                    SELECT * FROM customers WHERE id = $1 AND is_active = true
                """
                result = await session.execute(customer_query, [uuid.UUID(customer_id)])
                customer = result.fetchone()
                
                if not customer:
                    return {}
                
                # Get recent conversations
                conversations = await self.get_customer_conversation_history(
                    customer_id, max_conversations
                )
                
                # Get preferences
                prefs_query = f"""
                    SELECT preference_type, preference_value 
                    FROM customer_preferences 
                    WHERE customer_id = $1
                    ORDER BY updated_at DESC
                """
                result = await session.execute(prefs_query, [uuid.UUID(customer_id)])
                preferences = {row['preference_type']: row['preference_value'] for row in result.fetchall()}
                
                # Get recent orders
                orders_query = f"""
                    SELECT * FROM order_history 
                    WHERE customer_id = $1 
                    ORDER BY created_at DESC 
                    LIMIT 5
                """
                result = await session.execute(orders_query, [uuid.UUID(customer_id)])
                recent_orders = [dict(row) for row in result.fetchall()]
                
                return {
                    "customer_profile": dict(customer),
                    "recent_conversations": conversations,
                    "preferences": preferences,
                    "recent_orders": recent_orders,
                    "context_generated_at": datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error getting customer context: {e}")
            return {}
    
    async def update_customer_preferences(
        self,
        customer_id: str,
        preferences: Dict[str, Any]
    ) -> bool:
        """Update customer preferences."""
        try:
            if not self.db.initialized:
                await self.db.initialize()
            
            async with self.db.async_session() as session:
                for pref_type, pref_value in preferences.items():
                    # Upsert preference
                    upsert_query = f"""
                        INSERT INTO customer_preferences (id, customer_id, preference_type, preference_value)
                        VALUES ($1, $2, $3, $4)
                        ON CONFLICT (customer_id, preference_type) 
                        DO UPDATE SET 
                            preference_value = EXCLUDED.preference_value,
                            updated_at = $5
                    """
                    
                    await session.execute(upsert_query, [
                        uuid.uuid4(),
                        uuid.UUID(customer_id),
                        pref_type,
                        json.dumps(pref_value),
                        datetime.utcnow()
                    ])
                
                await session.commit()
                return True
                
        except Exception as e:
            logger.error(f"Error updating customer preferences: {e}")
            return False
    
    async def save_order_to_history(
        self,
        customer_id: str,
        session_id: str,
        order_data: Dict[str, Any]
    ) -> bool:
        """Save order to customer's order history."""
        try:
            if not self.db.initialized:
                await self.db.initialize()
            
            async with self.db.async_session() as session:
                query = f"""
                    INSERT INTO order_history 
                    (id, customer_id, session_id, order_data, order_status, total_amount)
                    VALUES ($1, $2, $3, $4, $5, $6)
                """
                
                await session.execute(query, [
                    uuid.uuid4(),
                    uuid.UUID(customer_id),
                    session_id,
                    json.dumps(order_data),
                    order_data.get('status', 'pending'),
                    order_data.get('total', 0.0)
                ])
                
                await session.commit()
                return True
                
        except Exception as e:
            logger.error(f"Error saving order to history: {e}")
            return False
    
    async def get_customer_analytics(
        self,
        client_id: str,
        days_back: int = 30
    ) -> Dict[str, Any]:
        """Get customer analytics for a client."""
        try:
            if not self.db.initialized:
                await self.db.initialize()
            
            cutoff_date = datetime.utcnow() - timedelta(days=days_back)
            
            async with self.db.async_session() as session:
                # Total customers
                total_customers_query = f"""
                    SELECT COUNT(*) as total FROM customers 
                    WHERE client_id = $1 AND is_active = true
                """
                result = await session.execute(total_customers_query, [client_id])
                total_customers = result.fetchone()['total']
                
                # Active customers (interacted recently)
                active_customers_query = f"""
                    SELECT COUNT(*) as active FROM customers 
                    WHERE client_id = $1 AND last_interaction >= $2 AND is_active = true
                """
                result = await session.execute(active_customers_query, [client_id, cutoff_date])
                active_customers = result.fetchone()['active']
                
                # Conversation stats
                conversation_stats_query = f"""
                    SELECT 
                        COUNT(*) as total_conversations,
                        AVG(message_count) as avg_messages_per_conversation,
                        AVG(satisfaction_rating) as avg_satisfaction
                    FROM conversations 
                    WHERE client_id = $1 AND started_at >= $2
                """
                result = await session.execute(conversation_stats_query, [client_id, cutoff_date])
                conv_stats = result.fetchone()
                
                # Handler usage
                handler_usage_query = f"""
                    SELECT handler, COUNT(*) as usage_count
                    FROM messages 
                    WHERE session_id IN (
                        SELECT session_id FROM conversations 
                        WHERE client_id = $1 AND started_at >= $2
                    )
                    AND handler IS NOT NULL
                    GROUP BY handler
                    ORDER BY usage_count DESC
                """
                result = await session.execute(handler_usage_query, [client_id, cutoff_date])
                handler_usage = [dict(row) for row in result.fetchall()]
                
                return {
                    "client_id": client_id,
                    "analysis_period_days": days_back,
                    "total_customers": total_customers,
                    "active_customers": active_customers,
                    "total_conversations": conv_stats['total_conversations'] or 0,
                    "avg_messages_per_conversation": float(conv_stats['avg_messages_per_conversation'] or 0),
                    "avg_satisfaction_rating": float(conv_stats['avg_satisfaction'] or 0),
                    "handler_usage": handler_usage,
                    "generated_at": datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error getting customer analytics: {e}")
            return {"error": str(e)}
    
    async def cleanup_old_data(self, days_to_keep: int = None) -> Dict[str, int]:
        """Clean up old conversation data."""
        try:
            days_to_keep = days_to_keep or self.retention_days
            cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)
            
            if not self.db.initialized:
                await self.db.initialize()
            
            async with self.db.async_session() as session:
                # Delete old messages
                messages_deleted_query = f"""
                    DELETE FROM messages 
                    WHERE conversation_id IN (
                        SELECT id FROM conversations WHERE started_at < $1
                    )
                """
                result = await session.execute(messages_deleted_query, [cutoff_date])
                messages_deleted = result.rowcount
                
                # Delete old conversations
                conversations_deleted_query = f"""
                    DELETE FROM conversations WHERE started_at < $1
                """
                result = await session.execute(conversations_deleted_query, [cutoff_date])
                conversations_deleted = result.rowcount
                
                # Delete old order history
                orders_deleted_query = f"""
                    DELETE FROM order_history WHERE created_at < $1
                """
                result = await session.execute(orders_deleted_query, [cutoff_date])
                orders_deleted = result.rowcount
                
                await session.commit()
                
                logger.info(f"Cleaned up old data: {conversations_deleted} conversations, "
                           f"{messages_deleted} messages, {orders_deleted} orders")
                
                return {
                    "conversations_deleted": conversations_deleted,
                    "messages_deleted": messages_deleted,
                    "orders_deleted": orders_deleted,
                    "cutoff_date": cutoff_date.isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error cleaning up old data: {e}")
            return {"error": str(e)}