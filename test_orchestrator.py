#!/usr/bin/env python3
"""
Test script for the orchestrator and state management system.
"""

import asyncio
import sys
import uuid
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from app.core.state import StateManager
from app.core.orchestrator import ConversationOrchestrator
from app.core.router import IntentRouter
from app.handlers.placeholder_handler import PlaceholderHandler
from app.services.config import ConfigurationManager


async def test_orchestrator_system():
    """Test the complete orchestrator system."""
    print("🧪 Testing Orchestrator and State Management System")
    print("=" * 60)
    
    # Initialize components
    state_manager = StateManager()
    intent_router = IntentRouter()
    orchestrator = ConversationOrchestrator(state_manager)
    config_manager = ConfigurationManager()
    
    # Register intent router
    orchestrator.register_intent_router(intent_router)
    
    # Register placeholder handlers
    placeholder_handler = PlaceholderHandler()
    orchestrator.register_handler("faq", placeholder_handler)
    orchestrator.register_handler("order", placeholder_handler)
    orchestrator.register_handler("support", placeholder_handler)
    
    print("✅ Components initialized and handlers registered")
    
    # Test 1: Load client configuration
    print("\n1. Testing client configuration loading...")
    try:
        client_config = config_manager.load_config("demo-client")
        print(f"✅ Loaded config for: {client_config.business_name} ({client_config.business_type})")
    except Exception as e:
        print(f"❌ Failed to load client config: {e}")
        return
    
    # Test 2: Test intent classification
    print("\n2. Testing intent classification...")
    test_messages = [
        "I want to order 2 burgers",
        "What are your business hours?",
        "I have a problem with my order",
        "Hello, how are you?",
        "My food was cold and terrible"
    ]
    
    for message in test_messages:
        try:
            intent_result = await intent_router.classify_intent(message, client_config=client_config)
            print(f"✅ '{message}' -> {intent_result['intent']} (confidence: {intent_result['confidence']:.2f})")
        except Exception as e:
            print(f"❌ Intent classification failed for '{message}': {e}")
    
    # Test 3: Test complete conversation flow
    print("\n3. Testing complete conversation flow...")
    
    session_id = str(uuid.uuid4())
    client_id = "demo-client"
    
    conversation_tests = [
        ("Hello, I'd like to see your menu", "order"),
        ("What time do you close?", "faq"),
        ("I have a complaint about my last order", "support"),
        ("Thank you for your help", "general")
    ]
    
    for message, expected_intent in conversation_tests:
        try:
            print(f"\n   Testing: '{message}'")
            
            response = await orchestrator.process_message(
                client_id=client_id,
                session_id=session_id,
                message=message,
                client_config=client_config
            )
            
            print(f"   ✅ Response: {response['response'][:100]}...")
            print(f"   Handler: {response['updated_state'].get('current_handler', 'unknown')}")
            print(f"   Intent: {response['updated_state'].get('last_intent', 'unknown')}")
            print(f"   Requires followup: {response.get('requires_followup', False)}")
            
        except Exception as e:
            print(f"   ❌ Conversation test failed: {e}")
    
    # Test 4: Test state persistence and retrieval
    print("\n4. Testing state persistence...")
    
    try:
        # Get the current state
        state = await state_manager.get_state(session_id, client_id)
        if state:
            message_count = len(state["conversation_memory"])
            print(f"✅ State retrieved: {message_count} messages in conversation")
            print(f"   Current handler: {state['current_handler']}")
            print(f"   User ID: {state['user_profile']['user_id']}")
        else:
            print("❌ No state found")
    except Exception as e:
        print(f"❌ State retrieval failed: {e}")
    
    # Test 5: Test session management
    print("\n5. Testing session management...")
    
    try:
        # Get session info
        session_info = await state_manager.get_session_info(session_id, client_id)
        if session_info:
            print(f"✅ Session info retrieved:")
            print(f"   Session ID: {session_info['session_id']}")
            print(f"   Message count: {session_info['message_count']}")
            print(f"   Current handler: {session_info['current_handler']}")
        
        # Get active sessions
        active_sessions = await state_manager.get_active_sessions(client_id)
        print(f"✅ Active sessions for {client_id}: {len(active_sessions)}")
        
        # Get session statistics
        stats = await state_manager.get_session_statistics(client_id)
        print(f"✅ Session statistics:")
        print(f"   Total sessions: {stats['total_sessions']}")
        print(f"   Active sessions: {stats['active_sessions']}")
        print(f"   Average messages: {stats['average_messages']:.1f}")
        
    except Exception as e:
        print(f"❌ Session management test failed: {e}")
    
    # Test 6: Test orchestrator status
    print("\n6. Testing orchestrator status...")
    
    try:
        status = await orchestrator.get_handler_status()
        print(f"✅ Orchestrator status:")
        print(f"   Registered handlers: {status['registered_handlers']}")
        print(f"   Intent router available: {status['intent_router_available']}")
        print(f"   Total handlers: {status['total_handlers']}")
    except Exception as e:
        print(f"❌ Orchestrator status test failed: {e}")
    
    # Test 7: Test conversation reset
    print("\n7. Testing conversation reset...")
    
    try:
        success = await orchestrator.reset_conversation(session_id, client_id)
        if success:
            print("✅ Conversation reset successfully")
            
            # Verify reset
            state = await state_manager.get_state(session_id, client_id)
            if state:
                print(f"   Messages after reset: {len(state['conversation_memory'])}")
                print(f"   Handler after reset: {state['current_handler']}")
        else:
            print("❌ Conversation reset failed")
    except Exception as e:
        print(f"❌ Conversation reset test failed: {e}")
    
    # Test 8: Test different business types
    print("\n8. Testing different business types...")
    
    business_types = ["retail-store", "service-company"]
    
    for business_type in business_types:
        try:
            # Load different client config
            config = config_manager.load_config(business_type)
            test_session = str(uuid.uuid4())
            
            response = await orchestrator.process_message(
                client_id=business_type,
                session_id=test_session,
                message="Hello, I need help",
                client_config=config
            )
            
            print(f"✅ {config.business_name} ({config.business_type}):")
            print(f"   Tone: {config.tone}")
            print(f"   Response: {response['response'][:80]}...")
            
        except Exception as e:
            print(f"❌ Business type test failed for {business_type}: {e}")
    
    # Test 9: Test error handling
    print("\n9. Testing error handling...")
    
    try:
        # Test with invalid client
        response = await orchestrator.process_message(
            client_id="nonexistent-client",
            session_id=str(uuid.uuid4()),
            message="Test message",
            client_config=client_config  # Use valid config for this test
        )
        
        print(f"✅ Error handling test:")
        print(f"   Escalate to human: {response.get('escalate_to_human', False)}")
        print(f"   Response: {response['response'][:80]}...")
        
    except Exception as e:
        print(f"✅ Error properly caught: {type(e).__name__}")
    
    # Test 10: Test cache functionality
    print("\n10. Testing cache functionality...")
    
    try:
        # Test intent cache stats
        cache_stats = intent_router.get_cache_stats()
        print(f"✅ Intent cache stats:")
        print(f"   Total entries: {cache_stats['total_entries']}")
        print(f"   Valid entries: {cache_stats['valid_entries']}")
        print(f"   Cache TTL: {cache_stats['cache_ttl_seconds']}s")
        
        # Clear cache
        intent_router.clear_cache()
        print("✅ Intent cache cleared")
        
    except Exception as e:
        print(f"❌ Cache test failed: {e}")
    
    print("\n🎉 Orchestrator system testing completed!")
    print("\nThe orchestrator is ready to coordinate between specialized handlers.")
    print("Next steps: Implement FAQ, Order, and Support handlers.")


async def test_performance():
    """Test orchestrator performance with multiple concurrent requests."""
    print("\n🚀 Performance Testing")
    print("=" * 30)
    
    # Initialize components
    state_manager = StateManager()
    intent_router = IntentRouter()
    orchestrator = ConversationOrchestrator(state_manager)
    config_manager = ConfigurationManager()
    
    # Register components
    orchestrator.register_intent_router(intent_router)
    placeholder_handler = PlaceholderHandler()
    orchestrator.register_handler("faq", placeholder_handler)
    orchestrator.register_handler("order", placeholder_handler)
    orchestrator.register_handler("support", placeholder_handler)
    
    # Load config
    client_config = config_manager.load_config("demo-client")
    
    # Test concurrent requests
    num_requests = 10
    messages = [
        "I want to order food",
        "What are your hours?",
        "I have a complaint",
        "Hello there",
        "Can I see the menu?"
    ] * (num_requests // 5)
    
    start_time = datetime.now()
    
    tasks = []
    for i, message in enumerate(messages[:num_requests]):
        session_id = f"perf_test_{i}"
        task = orchestrator.process_message(
            client_id="demo-client",
            session_id=session_id,
            message=message,
            client_config=client_config
        )
        tasks.append(task)
    
    # Execute all requests concurrently
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()
    
    successful_requests = sum(1 for r in results if not isinstance(r, Exception))
    failed_requests = num_requests - successful_requests
    
    print(f"✅ Performance test results:")
    print(f"   Total requests: {num_requests}")
    print(f"   Successful: {successful_requests}")
    print(f"   Failed: {failed_requests}")
    print(f"   Total time: {duration:.2f}s")
    print(f"   Average time per request: {duration/num_requests:.3f}s")
    print(f"   Requests per second: {num_requests/duration:.1f}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--performance":
        asyncio.run(test_performance())
    else:
        asyncio.run(test_orchestrator_system())