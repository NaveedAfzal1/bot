"""
Pytest configuration and fixtures for the unified customer bot test suite.

This module provides shared fixtures, test configuration, and utilities
for testing all components of the unified customer bot system.
"""

import pytest
import asyncio
import os
import tempfile
import json
from datetime import datetime
from typing import Dict, Any, List, AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

# Test configuration
pytest_plugins = ["pytest_asyncio"]

# Configure asyncio for pytest
@pytest.fixture(scope="session")
def event_loop_policy():
    return asyncio.get_event_loop_policy()


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_openai_client():
    """Mock OpenAI client for testing."""
    mock_client = AsyncMock()
    
    # Mock chat completion response
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Test response from AI"
    
    mock_client.chat.completions.create.return_value = mock_response
    
    return mock_client


@pytest.fixture
def mock_redis_client():
    """Mock Redis client for testing."""
    mock_redis = AsyncMock()
    
    # Mock Redis operations
    mock_redis.get.return_value = None
    mock_redis.set.return_value = True
    mock_redis.setex.return_value = True
    mock_redis.delete.return_value = 1
    mock_redis.ping.return_value = True
    mock_redis.keys.return_value = []
    
    return mock_redis


@pytest.fixture
def mock_database_session():
    """Mock database session for testing."""
    mock_session = AsyncMock()
    
    # Mock database operations
    mock_session.execute.return_value = AsyncMock()
    mock_session.commit.return_value = None
    mock_session.rollback.return_value = None
    mock_session.close.return_value = None
    
    return mock_session


@pytest.fixture
def sample_client_config():
    """Sample client configuration for testing."""
    return {
        "client_id": "test_restaurant",
        "business_type": "restaurant",
        "business_hours": {
            "monday": {"open": "09:00", "close": "22:00"},
            "tuesday": {"open": "09:00", "close": "22:00"},
            "wednesday": {"open": "09:00", "close": "22:00"},
            "thursday": {"open": "09:00", "close": "22:00"},
            "friday": {"open": "09:00", "close": "23:00"},
            "saturday": {"open": "10:00", "close": "23:00"},
            "sunday": {"open": "10:00", "close": "21:00"}
        },
        "menu_items": [
            {
                "id": "pizza_margherita",
                "name": "Margherita Pizza",
                "price": 16.99,
                "category": "pizza",
                "available": True
            },
            {
                "id": "burger_classic",
                "name": "Classic Burger",
                "price": 12.99,
                "category": "burger",
                "available": True
            }
        ],
        "delivery_zones": ["downtown", "midtown", "uptown"],
        "payment_methods": ["credit_card", "cash", "digital_wallet"],
        "welcome_message": "Welcome to Test Restaurant! How can I help you today?",
        "faq_enabled": True,
        "order_enabled": True,
        "support_enabled": True
    }


@pytest.fixture
def sample_conversation_state():
    """Sample conversation state for testing."""
    return {
        "session_id": "test_session_123",
        "client_id": "test_restaurant",
        "user_id": "test_user_456",
        "current_handler": "intent_router",
        "conversation_history": [
            {
                "sender": "user",
                "content": "Hello",
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "text"
            },
            {
                "sender": "bot",
                "content": "Hello! How can I help you today?",
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "text",
                "handler": "intent_router"
            }
        ],
        "user_profile": {
            "user_id": "test_user_456",
            "name": "Test User",
            "phone": "+1234567890",
            "preferences": {}
        },
        "context": {},
        "metadata": {}
    }


@pytest.fixture
def sample_order_data():
    """Sample order data for testing."""
    return {
        "order_id": "ord_test_123",
        "customer_name": "John Doe",
        "phone": "+1234567890",
        "email": "john@example.com",
        "items": [
            {
                "id": "pizza_margherita",
                "name": "Margherita Pizza",
                "quantity": 1,
                "price": 16.99,
                "customizations": ["extra_cheese"]
            },
            {
                "id": "burger_classic",
                "name": "Classic Burger",
                "quantity": 2,
                "price": 12.99,
                "customizations": []
            }
        ],
        "subtotal": 42.97,
        "tax": 3.44,
        "delivery_fee": 2.99,
        "total": 49.40,
        "delivery_address": {
            "street": "123 Main St",
            "city": "Anytown",
            "state": "CA",
            "zip_code": "12345"
        },
        "payment_method": "credit_card",
        "special_instructions": "Ring doorbell twice",
        "status": "pending"
    }


@pytest.fixture
def temp_config_dir():
    """Create temporary configuration directory for testing."""
    with tempfile.TemporaryDirectory() as temp_dir:
        # Create .kiro directory structure
        kiro_dir = os.path.join(temp_dir, ".kiro")
        os.makedirs(kiro_dir, exist_ok=True)
        
        # Create subdirectories
        for subdir in ["specs", "settings", "logs"]:
            os.makedirs(os.path.join(kiro_dir, subdir), exist_ok=True)
        
        yield temp_dir


@pytest.fixture
def mock_google_sheets():
    """Mock Google Sheets client for testing."""
    mock_sheets = MagicMock()
    
    # Mock spreadsheet operations
    mock_spreadsheet = MagicMock()
    mock_spreadsheet.id = "test_spreadsheet_id"
    mock_spreadsheet.sheet1 = MagicMock()
    
    mock_sheets.create.return_value = mock_spreadsheet
    mock_sheets.open_by_key.return_value = mock_spreadsheet
    
    return mock_sheets


@pytest.fixture
async def mock_memory_manager():
    """Mock memory manager for testing."""
    mock_manager = AsyncMock()
    
    # Mock memory operations
    mock_manager.get_enhanced_conversation_context.return_value = "Test conversation context"
    mock_manager.save_conversation_message.return_value = True
    mock_manager.end_conversation_session.return_value = True
    mock_manager.get_comprehensive_analytics.return_value = {
        "session_memory": {"active_sessions": 5},
        "long_term_memory": {"total_customers": 100}
    }
    
    return mock_manager


@pytest.fixture
def mock_analytics_data():
    """Mock analytics data for testing."""
    return {
        "conversation_metrics": {
            "total_conversations": 150,
            "unique_customers": 89,
            "avg_messages_per_conversation": 4.2,
            "avg_conversation_duration": 180.5,
            "satisfaction_score": 4.3,
            "resolution_rate": 0.87,
            "escalation_rate": 0.05,
            "top_intents": [("order", 45), ("faq", 30), ("support", 25)],
            "handler_distribution": {"order_handler": 45, "faq_handler": 30, "support_handler": 25}
        },
        "order_metrics": {
            "total_orders": 67,
            "total_revenue": 1834.50,
            "avg_order_value": 27.38,
            "conversion_rate": 0.46,
            "top_items": [("Pizza", 25), ("Burger", 18), ("Salad", 12)],
            "order_status_distribution": {"completed": 45, "pending": 15, "cancelled": 7},
            "payment_method_distribution": {"credit_card": 40, "cash": 20, "digital_wallet": 7},
            "delivery_zone_distribution": {"downtown": 30, "midtown": 25, "uptown": 12}
        },
        "customer_metrics": {
            "new_customers": 23,
            "returning_customers": 66,
            "customer_lifetime_value": 156.78,
            "avg_sessions_per_customer": 2.3,
            "churn_rate": 0.15,
            "top_customer_segments": [("high_value", 10), ("regular", 35), ("occasional", 30), ("new", 23)],
            "satisfaction_by_segment": {"high_value": 4.5, "regular": 4.2, "occasional": 4.0, "new": 3.8}
        },
        "performance_metrics": {
            "avg_response_time": 1.2,
            "intent_classification_accuracy": 0.94,
            "system_uptime": 0.999,
            "error_rate": 0.001,
            "peak_concurrent_users": 50,
            "resource_utilization": {"cpu": 0.65, "memory": 0.70, "disk": 0.45}
        }
    }


@pytest.fixture
def mock_webhook_config():
    """Mock webhook configuration for testing."""
    return {
        "order_notifications": {
            "url": "https://example.com/webhooks/orders",
            "secret": "test_webhook_secret",
            "headers": {"Authorization": "Bearer test_token"},
            "timeout": 30,
            "retry_attempts": 3,
            "retry_delay": 1.0
        },
        "analytics_reports": {
            "url": "https://example.com/webhooks/analytics",
            "timeout": 60,
            "retry_attempts": 2
        }
    }


@pytest.fixture
def mock_health_check_results():
    """Mock health check results for testing."""
    return {
        "system_resources": {
            "status": "healthy",
            "message": "Resource usage normal: CPU 45%, Memory 60%",
            "response_time": 0.123,
            "metadata": {"cpu_percent": 45, "memory_percent": 60}
        },
        "database_connectivity": {
            "status": "healthy",
            "message": "Database connectivity OK",
            "response_time": 0.045
        },
        "redis_connectivity": {
            "status": "healthy",
            "message": "Redis connectivity OK",
            "response_time": 0.012
        },
        "openai_api": {
            "status": "degraded",
            "message": "OpenAI API responding slowly",
            "response_time": 2.345
        }
    }


@pytest.fixture
def mock_error_scenarios():
    """Mock error scenarios for testing."""
    return {
        "validation_errors": [
            {"field": "phone", "message": "Invalid phone number format"},
            {"field": "email", "message": "Invalid email address"},
            {"field": "address", "message": "Address is required"}
        ],
        "business_logic_errors": [
            {"code": "OUTSIDE_BUSINESS_HOURS", "message": "We're currently closed"},
            {"code": "ITEM_OUT_OF_STOCK", "message": "Item is out of stock"},
            {"code": "DELIVERY_ZONE_INVALID", "message": "We don't deliver to this area"}
        ],
        "system_errors": [
            {"type": "ConnectionError", "message": "Database connection failed"},
            {"type": "TimeoutError", "message": "Request timed out"},
            {"type": "APIError", "message": "External API error"}
        ]
    }


# Test utilities

class AsyncContextManager:
    """Utility class for testing async context managers."""
    
    def __init__(self, return_value=None):
        self.return_value = return_value
    
    async def __aenter__(self):
        return self.return_value
    
    async def __aenter__(self):
        return None


def create_mock_response(status_code: int = 200, json_data: Dict[str, Any] = None):
    """Create a mock HTTP response for testing."""
    mock_response = MagicMock()
    mock_response.status_code = status_code
    mock_response.json.return_value = json_data or {}
    mock_response.text = json.dumps(json_data or {})
    return mock_response


def assert_valid_uuid(uuid_string: str):
    """Assert that a string is a valid UUID."""
    import uuid
    try:
        uuid.UUID(uuid_string)
    except ValueError:
        pytest.fail(f"'{uuid_string}' is not a valid UUID")


def assert_valid_timestamp(timestamp_string: str):
    """Assert that a string is a valid ISO timestamp."""
    try:
        datetime.fromisoformat(timestamp_string.replace('Z', '+00:00'))
    except ValueError:
        pytest.fail(f"'{timestamp_string}' is not a valid ISO timestamp")


def assert_dict_contains_keys(dictionary: Dict[str, Any], required_keys: List[str]):
    """Assert that a dictionary contains all required keys."""
    missing_keys = [key for key in required_keys if key not in dictionary]
    if missing_keys:
        pytest.fail(f"Dictionary missing required keys: {missing_keys}")


# Async test helpers

async def wait_for_condition(condition_func: callable, timeout: float = 5.0, interval: float = 0.1):
    """Wait for a condition to become true within a timeout."""
    start_time = asyncio.get_event_loop().time()
    
    while True:
        if condition_func():
            return True
        
        if asyncio.get_event_loop().time() - start_time > timeout:
            return False
        
        await asyncio.sleep(interval)


# Environment setup for tests

@pytest.fixture(autouse=True)
def setup_test_environment(monkeypatch):
    """Set up test environment variables."""
    # Set test environment variables
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("OPENAI_API_KEY", "test_openai_key")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/1")  # Use test database
    
    # Mock external service URLs
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    
    yield


# Cleanup fixtures

@pytest.fixture(autouse=True)
async def cleanup_after_test():
    """Clean up after each test."""
    yield
    
    # Clean up any global state
    # This would reset singletons, clear caches, etc.
    pass