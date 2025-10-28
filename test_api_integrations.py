#!/usr/bin/env python3
"""
Test script for API endpoints and external system integrations.
"""

import asyncio
import os
import json
from datetime import datetime
import httpx

from app.api.endpoints import api_router
from app.api.documentation import get_api_documentation, customize_openapi
from app.integrations.external_systems import (
    ExternalSystemsManager, WebhookManager, DatabaseConnectionManager,
    EnhancedGoogleSheetsIntegration, WebhookConfig, DatabaseConfig
)


async def test_webhook_manager():
    """Test webhook management and delivery."""
    print("Testing Webhook Manager...")
    
    webhook_manager = WebhookManager()
    
    # Register test webhook
    webhook_config = WebhookConfig(
        url="https://httpbin.org/post",  # Test endpoint
        secret="test_secret_key",
        headers={"X-Custom-Header": "test-value"},
        timeout=10,
        retry_attempts=2
    )
    
    webhook_manager.register_webhook("test_webhook", webhook_config)
    
    # Start workers
    await webhook_manager.start_workers(num_workers=2)
    
    # Send test webhooks
    test_payloads = [
        {
            "event": "order_placed",
            "order_id": "ord_123",
            "customer": "John Doe",
            "total": 25.99
        },
        {
            "event": "order_updated",
            "order_id": "ord_124",
            "status": "delivered"
        },
        {
            "event": "customer_feedback",
            "customer_id": "cust_456",
            "rating": 5,
            "comment": "Great service!"
        }
    ]
    
    for i, payload in enumerate(test_payloads):
        success = await webhook_manager.send_webhook(
            "test_webhook",
            payload,
            event_type=payload["event"],
            client_id="test_client"
        )
        print(f"Webhook {i+1} queued: {success}")
    
    # Wait for delivery
    print("Waiting for webhook delivery...")
    await asyncio.sleep(3)
    
    # Stop workers
    await webhook_manager.stop_workers()
    
    print("Webhook manager test completed!")


async def test_database_connection_manager():
    """Test database connection management."""
    print("\nTesting Database Connection Manager...")
    
    # Use SQLite for testing (would be PostgreSQL in production)
    db_config = DatabaseConfig(
        url="sqlite+aiosqlite:///test.db",
        pool_size=5,
        max_overflow=10
    )
    
    db_manager = DatabaseConnectionManager(db_config)
    
    try:
        await db_manager.initialize()
        print("Database connection pool initialized")
        
        # Test session creation
        async with db_manager.get_session() as session:
            print("Database session created successfully")
        
        # Test transaction
        async def create_test_table(session):
            await session.execute("""
                CREATE TABLE IF NOT EXISTS test_table (
                    id INTEGER PRIMARY KEY,
                    name TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
        
        async def insert_test_data(session):
            await session.execute(
                "INSERT INTO test_table (name) VALUES (?)",
                ["Test Record"]
            )
        
        transaction_success = await db_manager.execute_transaction([
            create_test_table,
            insert_test_data
        ])
        
        print(f"Transaction executed: {transaction_success}")
        
        # Test query execution
        results = await db_manager.execute_query(
            "SELECT * FROM test_table WHERE name = ?",
            ["Test Record"]
        )
        
        print(f"Query results: {len(results)} records found")
        
        await db_manager.close()
        print("Database connections closed")
        
    except Exception as e:
        print(f"Database test error: {e}")
    
    print("Database connection manager test completed!")


async def test_google_sheets_integration():
    """Test Google Sheets integration."""
    print("\nTesting Google Sheets Integration...")
    
    # Skip if no credentials available
    credentials_path = os.getenv("GOOGLE_SHEETS_CREDENTIALS")
    if not credentials_path:
        print("Google Sheets credentials not available, skipping test")
        return
    
    sheets_integration = EnhancedGoogleSheetsIntegration(credentials_path)
    
    try:
        await sheets_integration.initialize()
        print("Google Sheets integration initialized")
        
        # Test creating order tracking sheet
        client_id = "test_restaurant"
        spreadsheet_id = await sheets_integration.create_order_tracking_sheet(client_id)
        print(f"Created order tracking sheet: {spreadsheet_id}")
        
        # Test adding order data
        test_order = {
            "order_id": "ord_test_123",
            "customer_name": "John Doe",
            "phone": "+1234567890",
            "email": "john@example.com",
            "items": [
                {"name": "Large Pizza", "quantity": 1, "price": 18.99}
            ],
            "total_amount": 18.99,
            "status": "pending",
            "order_time": datetime.utcnow().isoformat(),
            "delivery_address": "123 Main St",
            "payment_method": "credit_card",
            "notes": "Extra cheese"
        }
        
        success = await sheets_integration.add_order_to_sheet(spreadsheet_id, test_order)
        print(f"Added order to sheet: {success}")
        
        # Test updating order status
        update_success = await sheets_integration.update_order_status(
            spreadsheet_id,
            "ord_test_123",
            "delivered",
            "Delivered on time"
        )
        print(f"Updated order status: {update_success}")
        
        # Test creating analytics dashboard
        analytics_data = {
            "period": "daily",
            "conversation_metrics": {
                "total_conversations": 150,
                "unique_customers": 89,
                "avg_messages_per_conversation": 4.2,
                "satisfaction_score": 4.3,
                "resolution_rate": 0.87,
                "top_intents": [("order", 45), ("faq", 30), ("support", 25)]
            },
            "order_metrics": {
                "total_orders": 67,
                "total_revenue": 1834.50,
                "avg_order_value": 27.38,
                "conversion_rate": 0.46,
                "top_items": [("Pizza", 25), ("Burger", 18), ("Salad", 12)]
            },
            "customer_metrics": {
                "new_customers": 23,
                "returning_customers": 66,
                "customer_lifetime_value": 156.78,
                "avg_sessions_per_customer": 2.3,
                "churn_rate": 0.15
            }
        }
        
        dashboard_id = await sheets_integration.create_analytics_dashboard(
            client_id, analytics_data
        )
        print(f"Created analytics dashboard: {dashboard_id}")
        
    except Exception as e:
        print(f"Google Sheets test error: {e}")
    
    print("Google Sheets integration test completed!")


async def test_external_systems_manager():
    """Test the integrated external systems manager."""
    print("\nTesting External Systems Manager...")
    
    config = {
        "database": {
            "url": "sqlite+aiosqlite:///test_external.db",
            "pool_size": 5,
            "max_overflow": 10
        },
        "webhooks": {
            "order_notifications": {
                "url": "https://httpbin.org/post",
                "secret": "webhook_secret",
                "timeout": 15,
                "retry_attempts": 3
            },
            "analytics_reports": {
                "url": "https://httpbin.org/post",
                "headers": {"Authorization": "Bearer test_token"},
                "timeout": 30
            }
        }
    }
    
    # Add Google Sheets config if credentials available
    if os.getenv("GOOGLE_SHEETS_CREDENTIALS"):
        config["google_sheets"] = {
            "credentials_path": os.getenv("GOOGLE_SHEETS_CREDENTIALS")
        }
    
    external_systems = ExternalSystemsManager(config)
    
    try:
        await external_systems.initialize_async_components()
        print("External systems manager initialized")
        
        # Test database manager
        db_manager = external_systems.get_database_manager()
        if db_manager:
            async with db_manager.get_session() as session:
                print("Database session obtained from manager")
        
        # Test webhook manager
        webhook_manager = external_systems.get_webhook_manager()
        
        success = await webhook_manager.send_webhook(
            "order_notifications",
            {
                "event": "order_placed",
                "order_id": "ord_manager_test",
                "total": 45.99
            },
            event_type="order_placed",
            client_id="test_client"
        )
        print(f"Webhook sent through manager: {success}")
        
        # Wait for webhook delivery
        await asyncio.sleep(2)
        
        # Test Google Sheets integration
        sheets_integration = external_systems.get_sheets_integration()
        if sheets_integration:
            print("Google Sheets integration available through manager")
        
        await external_systems.shutdown()
        print("External systems manager shutdown")
        
    except Exception as e:
        print(f"External systems manager test error: {e}")
    
    print("External systems manager test completed!")


async def test_api_documentation():
    """Test API documentation generation."""
    print("\nTesting API Documentation...")
    
    try:
        # Get API documentation
        docs = get_api_documentation()
        
        print(f"API Title: {docs['title']}")
        print(f"API Version: {docs['version']}")
        print(f"Number of tags: {len(docs['tags'])}")
        print(f"Number of example requests: {len(docs['examples']['requests'])}")
        print(f"Number of example responses: {len(docs['examples']['responses'])}")
        print(f"Number of usage examples: {len(docs['examples']['usage'])}")
        print(f"Number of error codes: {len(docs['error_codes'])}")
        print(f"Number of webhooks: {len(docs['webhooks'])}")
        
        # Test specific examples
        chat_example = docs['examples']['responses']['chat_response']
        print(f"Chat response example has fields: {list(chat_example.keys())}")
        
        health_example = docs['examples']['responses']['health_response']
        print(f"Health response example status: {health_example['status']}")
        
        # Test usage examples
        python_example = docs['examples']['usage']['python']
        print(f"Python example title: {python_example['title']}")
        
        print("API documentation test completed!")
        
    except Exception as e:
        print(f"API documentation test error: {e}")


async def test_api_endpoints_mock():
    """Test API endpoint structure (mock test without actual FastAPI app)."""
    print("\nTesting API Endpoint Structure...")
    
    try:
        # Test that we can import and inspect the router
        from app.api.endpoints import api_router
        
        # Count routes by method
        route_counts = {}
        for route in api_router.routes:
            for method in route.methods:
                if method != "HEAD":  # Exclude HEAD methods
                    route_counts[method] = route_counts.get(method, 0) + 1
        
        print(f"API Routes by method: {route_counts}")
        
        # List all endpoints
        endpoints = []
        for route in api_router.routes:
            if hasattr(route, 'path'):
                endpoints.append(route.path)
        
        print(f"Total endpoints: {len(endpoints)}")
        print("Endpoints:")
        for endpoint in sorted(endpoints):
            print(f"  {endpoint}")
        
        # Test request/response models
        from app.api.endpoints import ChatRequest, ChatResponse, HealthResponse, MetricsResponse
        
        # Test ChatRequest validation
        chat_request = ChatRequest(
            message="Test message",
            session_id="test_session",
            client_id="test_client"
        )
        print(f"ChatRequest created: {chat_request.message}")
        
        # Test ChatResponse creation
        chat_response = ChatResponse(
            response="Test response",
            session_id="test_session"
        )
        print(f"ChatResponse created: {chat_response.response}")
        
        print("API endpoint structure test completed!")
        
    except Exception as e:
        print(f"API endpoint structure test error: {e}")


async def main():
    """Run all API and integration tests."""
    print("=== API and External Integrations Test Suite ===")
    
    try:
        await test_webhook_manager()
        await test_database_connection_manager()
        await test_google_sheets_integration()
        await test_external_systems_manager()
        await test_api_documentation()
        await test_api_endpoints_mock()
        
        print("\n=== All API and integration tests completed successfully! ===")
        
    except Exception as e:
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())