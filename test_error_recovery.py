#!/usr/bin/env python3
"""
Test script for error handling and recovery systems.
"""

import asyncio
import os
import json
from datetime import datetime, timedelta

from app.services.error_handler import (
    ErrorHandler, BusinessLogicError, ValidationError, 
    BusinessHoursValidator, InventoryValidator, InputValidator,
    with_error_handling, CircuitBreaker, RetryManager,
    initialize_error_handler, get_error_handler
)
from app.services.recovery_manager import (
    SystemRecoveryManager, ConversationRecoveryManager, 
    APIFailureHandler, ServiceHealthMonitor,
    initialize_recovery_manager, get_recovery_manager
)
from app.core.types import UnifiedBotState


async def test_business_logic_validation():
    """Test business logic validation and error handling."""
    print("Testing Business Logic Validation...")
    
    # Test business hours validation
    business_hours_config = {
        "business_hours": {
            "monday": {"open": "09:00", "close": "21:00"},
            "tuesday": {"open": "09:00", "close": "21:00"},
            "wednesday": {"open": "09:00", "close": "21:00"},
            "thursday": {"open": "09:00", "close": "21:00"},
            "friday": {"open": "09:00", "close": "22:00"},
            "saturday": {"open": "10:00", "close": "22:00"},
            "sunday": {"open": "10:00", "close": "20:00"}
        },
        "timezone": "UTC",
        "holidays": ["2024-12-25", "2024-01-01"]
    }
    
    validator = BusinessHoursValidator(business_hours_config)
    
    # Test current business hours
    is_open = validator.is_business_hours()
    print(f"Currently open: {is_open}")
    
    # Test next business hours
    next_open = validator.get_next_business_hours()
    if next_open:
        print(f"Next open: {next_open}")
    
    # Test validation error
    try:
        validator.validate_business_hours("order_placement")
        print("Business hours validation passed")
    except BusinessLogicError as e:
        print(f"Business hours error: {e.user_message}")
    
    # Test input validation
    print("\nTesting Input Validation...")
    
    # Test phone number validation
    test_phones = ["+1234567890", "123-456-7890", "(123) 456-7890", "invalid"]
    
    for phone in test_phones:
        try:
            normalized = InputValidator.validate_phone_number(phone)
            print(f"Phone {phone} -> {normalized}")
        except ValidationError as e:
            print(f"Phone validation error for {phone}: {e.user_message}")
    
    # Test email validation
    test_emails = ["user@example.com", "invalid-email", "test@domain"]
    
    for email in test_emails:
        try:
            validated = InputValidator.validate_email(email)
            print(f"Email {email} -> {validated}")
        except ValidationError as e:
            print(f"Email validation error for {email}: {e.user_message}")
    
    # Test address validation
    test_addresses = [
        {"street": "123 Main St", "city": "Anytown", "state": "CA", "zip_code": "12345"},
        {"street": "123", "city": "Anytown"},  # Too short street
        {"city": "Anytown"}  # Missing street
    ]
    
    for address in test_addresses:
        try:
            validated = InputValidator.validate_address(address)
            print(f"Address validated: {validated['street']}, {validated['city']}")
        except ValidationError as e:
            print(f"Address validation error: {e.user_message}")
    
    print("Business logic validation test completed!")


async def test_error_handler():
    """Test the central error handler."""
    print("\nTesting Error Handler...")
    
    # Initialize error handler
    config = {
        "business_hours": {
            "monday": {"open": "09:00", "close": "17:00"}
        },
        "retry": {
            "max_attempts": 3,
            "base_delay": 0.1,
            "max_delay": 1.0
        }
    }
    
    error_handler = initialize_error_handler(config)
    
    # Test different error types
    from app.services.error_handler import ErrorContext
    
    context = ErrorContext(
        session_id="test_session",
        client_id="test_client",
        user_id="test_user",
        handler="test_handler",
        operation="test_operation"
    )
    
    # Test business logic error
    try:
        raise BusinessLogicError(
            "Test business error",
            error_code="TEST_ERROR",
            user_message="This is a test error for the user"
        )
    except BusinessLogicError as e:
        response = await error_handler.handle_error(e, context)
        print(f"Business error response: {response.user_message}")
    
    # Test validation error
    try:
        raise ValidationError("Invalid input", field="test_field")
    except ValidationError as e:
        response = await error_handler.handle_error(e, context)
        print(f"Validation error response: {response.user_message}")
    
    # Test system error
    try:
        raise ConnectionError("Network connection failed")
    except Exception as e:
        response = await error_handler.handle_error(e, context)
        print(f"System error response: {response.user_message}")
    
    print("Error handler test completed!")


async def test_circuit_breaker():
    """Test circuit breaker functionality."""
    print("\nTesting Circuit Breaker...")
    
    circuit_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=2)
    
    # Simulate failing service
    async def failing_service():
        raise ConnectionError("Service unavailable")
    
    # Test circuit breaker opening
    for i in range(5):
        try:
            await circuit_breaker.call(failing_service)
        except Exception as e:
            print(f"Attempt {i+1}: {type(e).__name__}: {e}")
    
    print(f"Circuit breaker state: {circuit_breaker.state}")
    
    # Wait for recovery timeout
    print("Waiting for recovery timeout...")
    await asyncio.sleep(2.5)
    
    # Test recovery
    async def working_service():
        return "Service is working"
    
    try:
        result = await circuit_breaker.call(working_service)
        print(f"Service recovered: {result}")
        print(f"Circuit breaker state: {circuit_breaker.state}")
    except Exception as e:
        print(f"Recovery failed: {e}")
    
    print("Circuit breaker test completed!")


async def test_conversation_recovery():
    """Test conversation recovery mechanisms."""
    print("\nTesting Conversation Recovery...")
    
    recovery_manager = ConversationRecoveryManager(max_checkpoints=5)
    
    # Create test state
    test_state = {
        "user_id": "test_user",
        "client_id": "test_client",
        "current_handler": "order_handler",
        "conversation_history": [
            {"sender": "user", "content": "I want to order pizza"},
            {"sender": "bot", "content": "What type of pizza would you like?"}
        ],
        "order_data": {"items": []}
    }
    
    session_id = "test_recovery_session"
    
    # Create checkpoints
    for i in range(3):
        await recovery_manager.create_checkpoint(
            session_id=session_id,
            state=test_state,
            handler=f"handler_{i}",
            last_message=f"Test message {i}",
            context={"checkpoint": i}
        )
        
        # Modify state for next checkpoint
        test_state["conversation_history"].append({
            "sender": "user", 
            "content": f"Follow-up message {i}"
        })
    
    print(f"Created {len(recovery_manager.checkpoints[session_id])} checkpoints")
    
    # Test recovery scenarios
    recovery_scenarios = [
        "intent_classification_failed",
        "handler_crashed", 
        "memory_lost",
        "state_corrupted"
    ]
    
    for scenario in recovery_scenarios:
        recovery_result = await recovery_manager.recover_conversation(
            session_id, scenario, test_state
        )
        
        if recovery_result:
            print(f"Recovery for {scenario}: {recovery_result.get('recovery_message', 'No message')}")
        else:
            print(f"Recovery failed for {scenario}")
    
    print("Conversation recovery test completed!")


async def test_api_failure_handling():
    """Test API failure handling with retries and fallbacks."""
    print("\nTesting API Failure Handling...")
    
    config = {
        "retry_configs": {
            "test_service": {
                "max_attempts": 3,
                "base_delay": 0.1,
                "max_delay": 1.0,
                "exponential_base": 2.0
            }
        }
    }
    
    api_handler = APIFailureHandler(config)
    
    # Register circuit breaker
    api_handler.register_circuit_breaker("test_service", failure_threshold=2, recovery_timeout=1)
    
    # Test failing API call
    call_count = 0
    
    async def flaky_api_call():
        nonlocal call_count
        call_count += 1
        
        if call_count < 3:
            raise ConnectionError(f"API call failed (attempt {call_count})")
        
        return {"status": "success", "data": "API response"}
    
    try:
        result = await api_handler.call_with_recovery("test_service", flaky_api_call)
        print(f"API call succeeded after {call_count} attempts: {result}")
    except Exception as e:
        print(f"API call failed: {e}")
    
    # Test fallback handler
    async def fallback_handler(*args, fallback_data=None, **kwargs):
        return {"status": "fallback", "data": "Fallback response"}
    
    api_handler.register_fallback_handler("test_service", fallback_handler)
    
    # Reset call count and test with persistent failure
    call_count = 0
    
    async def always_failing_api():
        nonlocal call_count
        call_count += 1
        raise ConnectionError("API permanently down")
    
    try:
        result = await api_handler.call_with_recovery("test_service", always_failing_api)
        print(f"Fallback result: {result}")
    except Exception as e:
        print(f"Both API and fallback failed: {e}")
    
    print("API failure handling test completed!")


async def test_service_health_monitoring():
    """Test service health monitoring."""
    print("\nTesting Service Health Monitoring...")
    
    health_monitor = ServiceHealthMonitor(check_interval=1)
    
    # Create test services
    service_states = {
        "healthy_service": True,
        "flaky_service": True,
        "failing_service": False
    }
    
    async def create_health_check(service_name):
        async def health_check():
            # Simulate flaky service
            if service_name == "flaky_service":
                import random
                return random.random() > 0.3  # 70% success rate
            
            return service_states[service_name]
        
        return health_check
    
    # Register services
    for service_name in service_states:
        health_check = await create_health_check(service_name)
        health_monitor.register_service(service_name, health_check)
    
    # Register recovery callback
    async def recovery_callback(service_name, service_health):
        print(f"Recovery triggered for {service_name} (errors: {service_health.error_count})")
        
        # Simulate recovery action
        if service_name == "failing_service":
            service_states[service_name] = True
            print(f"Attempted to recover {service_name}")
    
    for service_name in service_states:
        health_monitor.register_recovery_callback(service_name, recovery_callback)
    
    # Start monitoring for a short period
    monitoring_task = asyncio.create_task(health_monitor.start_monitoring())
    
    # Let it run for a few seconds
    await asyncio.sleep(3)
    
    # Stop monitoring
    health_monitor.stop_monitoring()
    await asyncio.sleep(0.1)  # Let the monitoring loop exit
    
    # Check final status
    all_status = health_monitor.get_all_service_status()
    for service_name, health in all_status.items():
        print(f"{service_name}: {health.status.value} (errors: {health.error_count}, successes: {health.success_count})")
    
    print("Service health monitoring test completed!")


async def test_system_recovery_manager():
    """Test the integrated system recovery manager."""
    print("\nTesting System Recovery Manager...")
    
    config = {
        "max_checkpoints": 5,
        "health_check_interval": 1,
        "api_recovery": {
            "retry_configs": {
                "test_service": {
                    "max_attempts": 2,
                    "base_delay": 0.1
                }
            }
        }
    }
    
    recovery_manager = await initialize_recovery_manager(config)
    
    # Test conversation checkpoint and recovery
    test_state = UnifiedBotState({
        "user_id": "test_user",
        "client_id": "test_client",
        "current_handler": "order_handler"
    })
    
    session_id = "system_test_session"
    
    # Create checkpoint
    await recovery_manager.create_conversation_checkpoint(
        session_id, test_state, "order_handler", "I want to order pizza"
    )
    
    # Test system failure recovery
    failure_types = ["handler_crashed", "memory_lost", "state_corrupted"]
    
    for failure_type in failure_types:
        recovery_result = await recovery_manager.handle_system_failure(
            failure_type, session_id, {"test": "context"}
        )
        
        if recovery_result:
            print(f"System recovery for {failure_type}: {recovery_result.get('recovery_message', 'Success')}")
    
    # Get recovery stats
    stats = recovery_manager.get_recovery_stats()
    print(f"Recovery stats: {stats}")
    
    # Get system health
    health = recovery_manager.get_system_health()
    print(f"System health: {health['overall_health']}")
    
    # Shutdown
    await recovery_manager.shutdown()
    
    print("System recovery manager test completed!")


async def main():
    """Run all error handling and recovery tests."""
    print("=== Error Handling and Recovery Test Suite ===")
    
    try:
        await test_business_logic_validation()
        await test_error_handler()
        await test_circuit_breaker()
        await test_conversation_recovery()
        await test_api_failure_handling()
        await test_service_health_monitoring()
        await test_system_recovery_manager()
        
        print("\n=== All error handling and recovery tests completed successfully! ===")
        
    except Exception as e:
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())