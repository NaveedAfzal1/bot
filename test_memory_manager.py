#!/usr/bin/env python3
"""
Test script for the comprehensive memory management system.
"""

import asyncio
import os
import json
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from app.services.memory_manager import create_memory_manager


async def test_session_memory():
    """Test session memory functionality."""
    print("Testing Session Memory...")
    
    # Create memory manager (session only)
    memory_manager = await create_memory_manager(
        redis_url="redis://localhost:6379",
        openai_api_key=os.getenv("OPENAI_API_KEY")
    )
    
    session_id = "test_session_123"
    
    # Test adding messages
    messages = [
        {
            "sender": "user",
            "content": "Hello, I need help with my order",
            "timestamp": datetime.now().isoformat(),
            "message_type": "text"
        },
        {
            "sender": "bot",
            "content": "I'd be happy to help you with your order. Can you provide your order number?",
            "timestamp": datetime.now().isoformat(),
            "message_type": "text",
            "handler": "support"
        },
        {
            "sender": "user",
            "content": "My order number is ORD-12345",
            "timestamp": datetime.now().isoformat(),
            "message_type": "text"
        }
    ]
    
    # Add messages to memory
    for msg in messages:
        success = await memory_manager.save_conversation_message(
            session_id, msg, client_id="test_client"
        )
        print(f"Message saved: {success}")
    
    # Test context retrieval
    context = await memory_manager.get_enhanced_conversation_context(
        session_id, "What's the status of my order?"
    )
    print(f"Retrieved context:\n{context}")
    
    # Test session summary
    summary = await memory_manager.session_memory.get_session_summary(session_id)
    print(f"Session summary: {json.dumps(summary, indent=2)}")
    
    # Test memory stats
    stats = await memory_manager.get_comprehensive_analytics("test_client")
    print(f"Memory stats: {json.dumps(stats, indent=2)}")
    
    await memory_manager.close()
    print("Session memory test completed!")


async def test_integrated_memory():
    """Test integrated memory with PostgreSQL (if available)."""
    print("\nTesting Integrated Memory...")
    
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL not set, skipping integrated memory test")
        return
    
    # Create integrated memory manager
    memory_manager = await create_memory_manager(
        redis_url="redis://localhost:6379",
        database_url=database_url,
        openai_api_key=os.getenv("OPENAI_API_KEY")
    )
    
    # Test customer profile
    customer = await memory_manager.get_customer_profile(
        client_id="test_client",
        user_id="test_user_456",
        profile_data={"name": "John Doe", "phone": "+1234567890"}
    )
    print(f"Customer profile: {json.dumps(customer, indent=2, default=str)}")
    
    customer_id = str(customer.get('id', ''))
    if not customer_id:
        print("Could not create customer profile")
        return
    
    session_id = "integrated_test_session"
    
    # Add conversation messages
    messages = [
        {
            "sender": "user",
            "content": "I want to place an order for pizza",
            "timestamp": datetime.now().isoformat(),
            "message_type": "text"
        },
        {
            "sender": "bot",
            "content": "Great! What type of pizza would you like?",
            "timestamp": datetime.now().isoformat(),
            "message_type": "text",
            "handler": "order"
        },
        {
            "sender": "user",
            "content": "Large pepperoni pizza please",
            "timestamp": datetime.now().isoformat(),
            "message_type": "text"
        }
    ]
    
    for msg in messages:
        await memory_manager.save_conversation_message(
            session_id, msg, customer_id, "test_client"
        )
    
    # Test enhanced context
    enhanced_context = await memory_manager.get_enhanced_conversation_context(
        session_id, "Can I add extra cheese?", customer_id
    )
    print(f"Enhanced context:\n{enhanced_context}")
    
    # Test saving order
    order_data = {
        "items": [{"name": "Large Pepperoni Pizza", "quantity": 1, "price": 18.99}],
        "total": 18.99,
        "status": "confirmed"
    }
    
    order_saved = await memory_manager.save_customer_order(
        customer_id, session_id, order_data
    )
    print(f"Order saved: {order_saved}")
    
    # Test updating preferences
    preferences = {
        "favorite_pizza": "pepperoni",
        "delivery_address": "123 Main St"
    }
    
    prefs_updated = await memory_manager.update_customer_preferences(
        customer_id, preferences
    )
    print(f"Preferences updated: {prefs_updated}")
    
    # End conversation session
    session_ended = await memory_manager.end_conversation_session(
        session_id, customer_id, "test_client", satisfaction_rating=5
    )
    print(f"Session ended: {session_ended}")
    
    # Get comprehensive analytics
    analytics = await memory_manager.get_comprehensive_analytics("test_client")
    print(f"Comprehensive analytics: {json.dumps(analytics, indent=2, default=str)}")
    
    await memory_manager.close()
    print("Integrated memory test completed!")


async def main():
    """Run all memory tests."""
    print("=== Memory Manager Test Suite ===")
    
    try:
        await test_session_memory()
        await test_integrated_memory()
        print("\n=== All tests completed successfully! ===")
    except Exception as e:
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())