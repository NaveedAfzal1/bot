"""
API documentation and OpenAPI specification for the unified customer bot.

This module provides comprehensive API documentation, examples, and OpenAPI schema
configuration for all endpoints.
"""

from typing import Dict, Any
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

# API Documentation Configuration
API_TITLE = "Unified Customer Bot API"
API_VERSION = "1.0.0"
API_DESCRIPTION = """
# Unified Customer Bot API

A comprehensive customer service bot API that provides multi-tenant support for various business types including restaurants, retail stores, and service companies.

## Features

- **Multi-tenant Architecture**: Support for multiple clients with isolated configurations
- **Intelligent Intent Classification**: AI-powered message routing to appropriate handlers
- **Conversation Memory**: Session-based and long-term customer memory management
- **Business Analytics**: Comprehensive metrics and reporting capabilities
- **Error Recovery**: Robust error handling and automatic recovery mechanisms
- **Real-time Chat**: WebSocket and REST API support for chat interactions

## Authentication

Currently, the API uses client-based authentication through the `client_id` parameter. Future versions will include API key authentication.

## Rate Limiting

API endpoints are rate-limited to ensure fair usage:
- Chat endpoints: 60 requests per minute per session
- Metrics endpoints: 10 requests per minute per client
- Configuration endpoints: 5 requests per minute per client

## Error Handling

All endpoints return standardized error responses with appropriate HTTP status codes:

```json
{
  "error": "error_type",
  "message": "Human-readable error message",
  "details": "Additional error details",
  "timestamp": "2024-01-01T12:00:00Z"
}
```

## Webhooks

The API supports webhooks for real-time notifications:
- Order status updates
- Customer satisfaction surveys
- System health alerts

## SDKs and Libraries

Official SDKs are available for:
- Python
- JavaScript/Node.js
- Java
- C#

## Support

For API support, please contact: api-support@example.com
"""

# OpenAPI Tags
OPENAPI_TAGS = [
    {
        "name": "Chat",
        "description": "Chat and conversation endpoints for processing user messages and retrieving conversation history."
    },
    {
        "name": "Health",
        "description": "System health monitoring endpoints for checking service status and performance."
    },
    {
        "name": "Metrics",
        "description": "Business analytics and metrics endpoints for reporting and insights."
    },
    {
        "name": "Configuration",
        "description": "Client configuration management endpoints for updating bot behavior and settings."
    },
    {
        "name": "Sessions",
        "description": "Session management endpoints for handling conversation lifecycle."
    },
    {
        "name": "Administration",
        "description": "Administrative endpoints for system management and maintenance."
    },
    {
        "name": "Webhooks",
        "description": "Webhook endpoints for receiving external system notifications."
    }
]

# Example Responses
EXAMPLE_RESPONSES = {
    "chat_response": {
        "response": "I'd be happy to help you place an order! What would you like to order today?",
        "session_id": "sess_123456789",
        "handler": "order_handler",
        "intent": "order_placement",
        "confidence": 0.95,
        "suggestions": [
            "View menu",
            "Check order status",
            "Contact support"
        ],
        "metadata": {
            "processing_time": 0.234,
            "handler_switched": False
        },
        "timestamp": "2024-01-01T12:00:00Z"
    },
    "health_response": {
        "status": "healthy",
        "timestamp": "2024-01-01T12:00:00Z",
        "version": "1.0.0",
        "services": {
            "database": {
                "status": "healthy",
                "response_time": 0.045,
                "last_check": "2024-01-01T12:00:00Z"
            },
            "redis": {
                "status": "healthy",
                "response_time": 0.012,
                "last_check": "2024-01-01T12:00:00Z"
            },
            "openai": {
                "status": "healthy",
                "response_time": 0.567,
                "last_check": "2024-01-01T12:00:00Z"
            }
        },
        "uptime": 86400.0
    },
    "metrics_response": {
        "client_id": "restaurant_abc",
        "period": "daily",
        "conversation_metrics": {
            "total_conversations": 145,
            "unique_customers": 89,
            "avg_messages_per_conversation": 4.2,
            "satisfaction_score": 4.3,
            "resolution_rate": 0.87
        },
        "order_metrics": {
            "total_orders": 67,
            "total_revenue": 1834.50,
            "avg_order_value": 27.38,
            "conversion_rate": 0.46
        },
        "customer_metrics": {
            "new_customers": 23,
            "returning_customers": 66,
            "customer_lifetime_value": 156.78
        },
        "performance_metrics": {
            "avg_response_time": 1.2,
            "intent_classification_accuracy": 0.94,
            "system_uptime": 0.999
        },
        "generated_at": "2024-01-01T12:00:00Z"
    }
}

# Request Examples
EXAMPLE_REQUESTS = {
    "chat_request": {
        "message": "I'd like to order a large pepperoni pizza for delivery",
        "session_id": "sess_123456789",
        "client_id": "restaurant_abc",
        "user_id": "user_456",
        "context": {
            "channel": "web",
            "user_agent": "Mozilla/5.0...",
            "referrer": "https://restaurant-abc.com"
        },
        "metadata": {
            "timestamp": "2024-01-01T12:00:00Z",
            "ip_address": "192.168.1.1"
        }
    },
    "config_update_request": {
        "client_id": "restaurant_abc",
        "config_updates": {
            "business_hours": {
                "monday": {"open": "09:00", "close": "22:00"},
                "tuesday": {"open": "09:00", "close": "22:00"}
            },
            "menu_items": [
                {
                    "id": "pizza_pepperoni_large",
                    "name": "Large Pepperoni Pizza",
                    "price": 18.99,
                    "category": "pizza"
                }
            ]
        },
        "updated_by": "admin_user"
    }
}


def customize_openapi(app: FastAPI) -> Dict[str, Any]:
    """
    Customize OpenAPI schema with additional information and examples.
    """
    if app.openapi_schema:
        return app.openapi_schema
    
    openapi_schema = get_openapi(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        routes=app.routes,
        tags=OPENAPI_TAGS
    )
    
    # Add custom information
    openapi_schema["info"]["contact"] = {
        "name": "API Support",
        "email": "api-support@example.com",
        "url": "https://docs.example.com"
    }
    
    openapi_schema["info"]["license"] = {
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT"
    }
    
    # Add servers
    openapi_schema["servers"] = [
        {
            "url": "https://api.example.com/v1",
            "description": "Production server"
        },
        {
            "url": "https://staging-api.example.com/v1",
            "description": "Staging server"
        },
        {
            "url": "http://localhost:8000",
            "description": "Development server"
        }
    ]
    
    # Add security schemes
    openapi_schema["components"]["securitySchemes"] = {
        "ApiKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key"
        },
        "ClientAuth": {
            "type": "apiKey",
            "in": "query",
            "name": "client_id"
        }
    }
    
    # Add examples to schemas
    if "components" in openapi_schema and "schemas" in openapi_schema["components"]:
        schemas = openapi_schema["components"]["schemas"]
        
        # Add examples to request/response models
        if "ChatRequest" in schemas:
            schemas["ChatRequest"]["example"] = EXAMPLE_REQUESTS["chat_request"]
        
        if "ChatResponse" in schemas:
            schemas["ChatResponse"]["example"] = EXAMPLE_RESPONSES["chat_response"]
        
        if "HealthResponse" in schemas:
            schemas["HealthResponse"]["example"] = EXAMPLE_RESPONSES["health_response"]
        
        if "MetricsResponse" in schemas:
            schemas["MetricsResponse"]["example"] = EXAMPLE_RESPONSES["metrics_response"]
        
        if "ConfigUpdateRequest" in schemas:
            schemas["ConfigUpdateRequest"]["example"] = EXAMPLE_REQUESTS["config_update_request"]
    
    # Add custom extensions
    openapi_schema["x-logo"] = {
        "url": "https://example.com/logo.png",
        "altText": "Unified Customer Bot API"
    }
    
    app.openapi_schema = openapi_schema
    return app.openapi_schema


# API Usage Examples
API_USAGE_EXAMPLES = {
    "python": {
        "title": "Python Example",
        "description": "Using the requests library to interact with the chat endpoint",
        "code": '''
import requests
import json

# Chat with the bot
def chat_with_bot(message, session_id, client_id):
    url = "https://api.example.com/chat"
    
    payload = {
        "message": message,
        "session_id": session_id,
        "client_id": client_id,
        "user_id": "user_123"
    }
    
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": "your_api_key_here"
    }
    
    response = requests.post(url, json=payload, headers=headers)
    
    if response.status_code == 200:
        return response.json()
    else:
        print(f"Error: {response.status_code} - {response.text}")
        return None

# Example usage
result = chat_with_bot(
    message="I want to order a pizza",
    session_id="sess_123",
    client_id="restaurant_abc"
)

if result:
    print(f"Bot response: {result['response']}")
    print(f"Intent: {result['intent']} (confidence: {result['confidence']})")
'''
    },
    "javascript": {
        "title": "JavaScript Example",
        "description": "Using fetch API to interact with the metrics endpoint",
        "code": '''
// Get metrics for a client
async function getMetrics(clientId, period = 'daily') {
    const url = `https://api.example.com/metrics/${clientId}?period=${period}`;
    
    try {
        const response = await fetch(url, {
            method: 'GET',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Key': 'your_api_key_here'
            }
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const metrics = await response.json();
        return metrics;
    } catch (error) {
        console.error('Error fetching metrics:', error);
        return null;
    }
}

// Example usage
getMetrics('restaurant_abc', 'weekly')
    .then(metrics => {
        if (metrics) {
            console.log('Total conversations:', metrics.conversation_metrics.total_conversations);
            console.log('Total revenue:', metrics.order_metrics.total_revenue);
        }
    });
'''
    },
    "curl": {
        "title": "cURL Example",
        "description": "Using cURL to update client configuration",
        "code": '''
# Update client configuration
curl -X PUT "https://api.example.com/config/restaurant_abc" \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: your_api_key_here" \\
  -d '{
    "client_id": "restaurant_abc",
    "config_updates": {
      "business_hours": {
        "monday": {"open": "09:00", "close": "22:00"},
        "tuesday": {"open": "09:00", "close": "22:00"}
      },
      "welcome_message": "Welcome to ABC Restaurant! How can I help you today?"
    },
    "updated_by": "admin"
  }'
'''
    }
}

# Error Code Documentation
ERROR_CODES = {
    "VALIDATION_ERROR": {
        "description": "Request validation failed",
        "http_status": 400,
        "example": {
            "error": "VALIDATION_ERROR",
            "message": "Invalid phone number format",
            "details": "Phone number must be at least 10 digits",
            "field": "phone_number"
        }
    },
    "CLIENT_NOT_FOUND": {
        "description": "Client configuration not found",
        "http_status": 404,
        "example": {
            "error": "CLIENT_NOT_FOUND",
            "message": "Client configuration not found",
            "details": "No configuration exists for client_id: invalid_client"
        }
    },
    "RATE_LIMIT_EXCEEDED": {
        "description": "API rate limit exceeded",
        "http_status": 429,
        "example": {
            "error": "RATE_LIMIT_EXCEEDED",
            "message": "Too many requests",
            "details": "Rate limit of 60 requests per minute exceeded",
            "retry_after": 60
        }
    },
    "SYSTEM_ERROR": {
        "description": "Internal system error",
        "http_status": 500,
        "example": {
            "error": "SYSTEM_ERROR",
            "message": "Internal server error",
            "details": "An unexpected error occurred while processing your request"
        }
    }
}

# Webhook Documentation
WEBHOOK_DOCUMENTATION = {
    "order_update": {
        "description": "Webhook called when order status changes",
        "method": "POST",
        "url": "/webhooks/{client_id}/order-update",
        "payload_example": {
            "order_id": "ord_123456",
            "status": "delivered",
            "customer_id": "cust_789",
            "timestamp": "2024-01-01T12:00:00Z",
            "metadata": {
                "delivery_time": "2024-01-01T12:30:00Z",
                "driver_id": "driver_456"
            }
        },
        "response_example": {
            "success": True,
            "message": "Order update processed",
            "processed_at": "2024-01-01T12:00:01Z"
        }
    }
}


def get_api_documentation() -> Dict[str, Any]:
    """Get comprehensive API documentation."""
    return {
        "title": API_TITLE,
        "version": API_VERSION,
        "description": API_DESCRIPTION,
        "tags": OPENAPI_TAGS,
        "examples": {
            "requests": EXAMPLE_REQUESTS,
            "responses": EXAMPLE_RESPONSES,
            "usage": API_USAGE_EXAMPLES
        },
        "error_codes": ERROR_CODES,
        "webhooks": WEBHOOK_DOCUMENTATION
    }