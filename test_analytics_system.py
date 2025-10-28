#!/usr/bin/env python3
"""
Test script for the analytics and logging systems.
"""

import asyncio
import os
import json
from datetime import datetime, timedelta

from app.services.logging_system import initialize_logging, get_logging_manager, EventType
from app.services.analytics_system import BusinessAnalyticsManager
from app.integrations.sheets import GoogleSheetsManager


async def test_logging_system():
    """Test the comprehensive logging system."""
    print("Testing Logging System...")
    
    # Initialize logging
    logging_manager = await initialize_logging("test_logs", retention_days=30)
    
    # Get loggers
    conv_logger = logging_manager.get_conversation_logger()
    perf_logger = logging_manager.get_performance_logger()
    system_logger = logging_manager.get_system_logger()
    
    # Test conversation logging
    session_id = "test_session_analytics"
    client_id = "test_client"
    user_id = "test_user_123"
    
    # Log conversation start
    await conv_logger.log_conversation_event(
        EventType.CONVERSATION_START,
        session_id,
        client_id,
        {"user_id": user_id, "channel": "web"},
        user_id=user_id
    )
    
    # Log some messages
    await conv_logger.log_message(
        session_id, client_id, "user", 
        "Hello, I want to order a pizza", 
        user_id=user_id
    )
    
    await conv_logger.log_message(
        session_id, client_id, "bot", 
        "I'd be happy to help you order a pizza! What type would you like?",
        handler="order", user_id=user_id
    )
    
    # Log intent classification
    await conv_logger.log_intent_classification(
        session_id, client_id,
        "I want to order a pizza",
        "order", 0.95,
        {"order": 0.95, "faq": 0.03, "support": 0.02},
        user_id=user_id
    )
    
    # Log handler switch
    await conv_logger.log_handler_switch(
        session_id, client_id,
        "intent_router", "order_handler",
        "High confidence order intent detected",
        user_id=user_id
    )
    
    # Log performance metric
    timer_id = await perf_logger.start_timer(session_id, "order_processing")
    await asyncio.sleep(0.1)  # Simulate processing time
    await perf_logger.end_timer(timer_id, client_id, success=True, metadata={"items": 2})
    
    # Log order event
    order_data = {
        "items": [
            {"name": "Large Pepperoni Pizza", "quantity": 1, "price": 18.99}
        ],
        "total": 18.99,
        "payment_method": "credit_card",
        "delivery": {"address": "123 Main St", "zone": "downtown"}
    }
    
    await conv_logger.log_order_event(
        session_id, client_id, order_data, "placed", user_id=user_id
    )
    
    # Log conversation end
    await conv_logger.log_conversation_event(
        EventType.CONVERSATION_END,
        session_id,
        client_id,
        {"satisfaction_rating": 5, "resolution": "order_placed"},
        user_id=user_id
    )
    
    # Test log retrieval
    logs = await conv_logger.get_conversation_logs(session_id)
    print(f"Retrieved {len(logs)} log entries for session {session_id}")
    
    # Test system logging
    await system_logger.log_configuration_change(
        client_id, {"menu_updated": True}, "admin"
    )
    
    print("Logging system test completed!")
    return logging_manager


async def test_analytics_system():
    """Test the analytics system."""
    print("\nTesting Analytics System...")
    
    # Initialize analytics manager
    sheets_manager = None
    if os.getenv("GOOGLE_SHEETS_CREDENTIALS"):
        sheets_manager = GoogleSheetsManager()
        await sheets_manager.initialize()
    
    analytics_manager = BusinessAnalyticsManager(sheets_manager)
    
    # Generate test reports
    client_id = "test_client"
    
    print("Generating daily report...")
    daily_report = await analytics_manager.generate_daily_report(client_id)
    print(f"Daily report generated: {json.dumps(daily_report, indent=2, default=str)}")
    
    print("Generating weekly report...")
    weekly_report = await analytics_manager.generate_weekly_report(client_id)
    print(f"Weekly report keys: {list(weekly_report.keys())}")
    
    # Test Google Sheets export if available
    if sheets_manager:
        print("Exporting to Google Sheets...")
        spreadsheet_id = await analytics_manager.export_report_to_sheets(
            client_id, "weekly"
        )
        if spreadsheet_id:
            print(f"Report exported to spreadsheet: {spreadsheet_id}")
        else:
            print("Failed to export to Google Sheets")
    else:
        print("Google Sheets not configured, skipping export test")
    
    print("Analytics system test completed!")


async def test_performance_monitoring():
    """Test performance monitoring capabilities."""
    print("\nTesting Performance Monitoring...")
    
    logging_manager = get_logging_manager()
    perf_logger = logging_manager.get_performance_logger()
    
    session_id = "perf_test_session"
    client_id = "test_client"
    
    # Test multiple operations
    operations = [
        "intent_classification",
        "faq_search", 
        "order_processing",
        "memory_retrieval"
    ]
    
    timers = []
    for operation in operations:
        timer_id = await perf_logger.start_timer(session_id, operation)
        timers.append((timer_id, operation))
        
        # Simulate different processing times
        if operation == "intent_classification":
            await asyncio.sleep(0.05)
        elif operation == "faq_search":
            await asyncio.sleep(0.15)
        elif operation == "order_processing":
            await asyncio.sleep(0.25)
        else:
            await asyncio.sleep(0.1)
    
    # End all timers
    for timer_id, operation in timers:
        await perf_logger.end_timer(
            timer_id, client_id, success=True, 
            metadata={"operation_type": operation}
        )
    
    # Test response time logging
    await perf_logger.log_response_time(
        session_id, client_id, "order_handler", 0.8, success=True
    )
    
    print("Performance monitoring test completed!")


async def test_data_privacy():
    """Test data privacy and sanitization features."""
    print("\nTesting Data Privacy Features...")
    
    logging_manager = get_logging_manager()
    conv_logger = logging_manager.get_conversation_logger()
    
    # Test data with PII
    sensitive_data = {
        "user_id": "user123",
        "name": "John Doe",
        "phone_number": "+1234567890",
        "email": "john.doe@example.com",
        "address": "123 Main St, City, State",
        "message": "I want to update my delivery address",
        "order_total": 25.99
    }
    
    # Test different privacy levels
    from app.services.logging_system import PrivacyLevel
    
    public_data = conv_logger.sanitize_data(sensitive_data, PrivacyLevel.PUBLIC)
    internal_data = conv_logger.sanitize_data(sensitive_data, PrivacyLevel.INTERNAL)
    sensitive_sanitized = conv_logger.sanitize_data(sensitive_data, PrivacyLevel.SENSITIVE)
    confidential_data = conv_logger.sanitize_data(sensitive_data, PrivacyLevel.CONFIDENTIAL)
    
    print("Original data keys:", list(sensitive_data.keys()))
    print("Public data keys:", list(public_data.keys()))
    print("Internal data keys:", list(internal_data.keys()))
    print("Sensitive data keys:", list(sensitive_sanitized.keys()))
    print("Confidential data keys:", list(confidential_data.keys()))
    
    # Test log cleanup
    cleanup_stats = await conv_logger.cleanup_old_logs(days_to_keep=1)
    print(f"Cleanup stats: {cleanup_stats}")
    
    print("Data privacy test completed!")


async def main():
    """Run all analytics and logging tests."""
    print("=== Analytics and Logging Test Suite ===")
    
    try:
        # Test logging system
        logging_manager = await test_logging_system()
        
        # Test analytics system
        await test_analytics_system()
        
        # Test performance monitoring
        await test_performance_monitoring()
        
        # Test data privacy
        await test_data_privacy()
        
        # Cleanup
        await logging_manager.cleanup_and_shutdown()
        
        print("\n=== All analytics and logging tests completed successfully! ===")
        
    except Exception as e:
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())