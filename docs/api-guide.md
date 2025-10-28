# API Guide

Complete guide to using the Unified Customer Bot API, including authentication, endpoints, examples, and best practices.

## Table of Contents

- [Overview](#overview)
- [Authentication](#authentication)
- [Base URL and Versioning](#base-url-and-versioning)
- [Request/Response Format](#requestresponse-format)
- [Core Endpoints](#core-endpoints)
- [Error Handling](#error-handling)
- [Rate Limiting](#rate-limiting)
- [SDKs and Libraries](#sdks-and-libraries)
- [Examples](#examples)
- [Best Practices](#best-practices)

## Overview

The Unified Customer Bot API provides a RESTful interface for:
- Processing chat messages and conversations
- Managing client configurations
- Retrieving analytics and metrics
- Managing sessions and user data
- System health monitoring

### API Features
- **Multi-tenant**: Support for multiple clients with isolated data
- **Real-time**: Low-latency message processing
- **Scalable**: Handles concurrent requests efficiently
- **Secure**: Rate limiting, input validation, and authentication
- **Observable**: Comprehensive logging and metrics

## Authentication

### API Key Authentication (Recommended)

```http
POST /chat
Authorization: Bearer your-api-key
Content-Type: application/json
```

### Client ID Authentication

For development and testing, you can use client ID-based authentication:

```http
POST /chat
X-Client-ID: your-client-id
Content-Type: application/json
```

### Getting API Keys

Contact your system administrator or use the configuration API to generate API keys:

```bash
curl -X POST "http://localhost:8000/admin/api-keys" \
  -H "Content-Type: application/json" \
  -d '{"client_id": "your-client-id", "description": "Production API key"}'
```

## Base URL and Versioning

### Base URL
```
Production: https://api.yourdomain.com
Development: http://localhost:8000
```

### API Versioning
The API uses URL path versioning:
```
/v1/chat          # Version 1 (current)
/v2/chat          # Version 2 (future)
```

Current version: **v1** (default when no version specified)

## Request/Response Format

### Content Type
All requests must use `Content-Type: application/json`

### Request Format
```json
{
  "message": "User message text",
  "session_id": "unique-session-identifier",
  "client_id": "client-identifier",
  "user_id": "optional-user-identifier",
  "context": {
    "channel": "web",
    "user_agent": "Mozilla/5.0...",
    "referrer": "https://example.com"
  },
  "metadata": {
    "timestamp": "2024-01-01T12:00:00Z",
    "ip_address": "192.168.1.1"
  }
}
```

### Response Format
```json
{
  "response": "Bot response text",
  "session_id": "unique-session-identifier",
  "handler": "order_handler",
  "intent": "order",
  "confidence": 0.95,
  "suggestions": ["View menu", "Check order status"],
  "metadata": {
    "processing_time": 0.234,
    "handler_switched": false,
    "order_id": "ord_123456"
  },
  "timestamp": "2024-01-01T12:00:01Z"
}
```

## Core Endpoints

### Chat Endpoints

#### Process Message
Process a chat message and return bot response.

```http
POST /chat
```

**Request Body:**
```json
{
  "message": "I want to order a large pepperoni pizza",
  "session_id": "sess_abc123",
  "client_id": "restaurant_demo",
  "user_id": "user_456"
}
```

**Response:**
```json
{
  "response": "Great! I'll help you order a large pepperoni pizza. That will be $18.99. What's your delivery address?",
  "session_id": "sess_abc123",
  "handler": "order_handler",
  "intent": "order",
  "confidence": 0.95,
  "suggestions": ["Add drinks", "Change size", "Delivery info"],
  "metadata": {
    "processing_time": 0.456,
    "items_added": 1,
    "order_total": 18.99
  },
  "timestamp": "2024-01-01T12:00:01Z"
}
```

#### Get Chat History
Retrieve conversation history for a session.

```http
GET /chat/history/{session_id}?client_id={client_id}&limit=50
```

**Response:**
```json
{
  "session_id": "sess_abc123",
  "client_id": "restaurant_demo",
  "messages": [
    {
      "sender": "user",
      "content": "Hello",
      "timestamp": "2024-01-01T12:00:00Z"
    },
    {
      "sender": "bot",
      "content": "Hi! How can I help you today?",
      "timestamp": "2024-01-01T12:00:01Z",
      "handler": "support_handler"
    }
  ],
  "total_messages": 2,
  "retrieved_at": "2024-01-01T12:05:00Z"
}
```

### Health Endpoints

#### Basic Health Check
Check if the system is running.

```http
GET /health
```

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-01T12:00:00Z",
  "version": "1.0.0",
  "services": {
    "database": {
      "status": "healthy",
      "response_time": 0.045
    },
    "redis": {
      "status": "healthy",
      "response_time": 0.012
    }
  },
  "uptime": 86400.0
}
```

#### Detailed Health Check
Get comprehensive system health information.

```http
GET /health/detailed
```

### Metrics Endpoints

#### Get Business Metrics
Retrieve business analytics and metrics.

```http
GET /metrics/{client_id}?period=daily
```

**Parameters:**
- `period`: `daily`, `weekly`, `monthly`

**Response:**
```json
{
  "client_id": "restaurant_demo",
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
  "generated_at": "2024-01-01T12:00:00Z"
}
```

#### Export Metrics to Sheets
Export analytics to Google Sheets.

```http
POST /metrics/{client_id}/export
```

**Request Body:**
```json
{
  "period": "weekly",
  "spreadsheet_id": "optional-existing-sheet-id"
}
```

### Configuration Endpoints

#### Get Client Configuration
Retrieve configuration for a client.

```http
GET /config/{client_id}
```

**Response:**
```json
{
  "client_id": "restaurant_demo",
  "config": {
    "business_type": "restaurant",
    "business_hours": {
      "monday": {"open": "09:00", "close": "22:00"}
    },
    "menu_items": [...],
    "welcome_message": "Welcome to Demo Restaurant!"
  },
  "retrieved_at": "2024-01-01T12:00:00Z"
}
```

#### Update Client Configuration
Update configuration for a client.

```http
PUT /config/{client_id}
```

**Request Body:**
```json
{
  "client_id": "restaurant_demo",
  "config_updates": {
    "welcome_message": "Welcome to our updated restaurant!",
    "business_hours": {
      "monday": {"open": "08:00", "close": "23:00"}
    }
  },
  "updated_by": "admin_user"
}
```

#### Validate Configuration
Validate configuration without applying changes.

```http
POST /config/{client_id}/validate
```

### Session Management

#### End Session
End a conversation session and save to long-term memory.

```http
DELETE /sessions/{session_id}?client_id={client_id}&satisfaction_rating=5
```

**Response:**
```json
{
  "success": true,
  "session_id": "sess_abc123",
  "message": "Session ended successfully",
  "ended_at": "2024-01-01T12:00:00Z"
}
```

#### Get Session Summary
Get summary information for a session.

```http
GET /sessions/{session_id}/summary
```

### Administrative Endpoints

#### System Statistics
Get comprehensive system statistics.

```http
GET /admin/stats
```

#### Cleanup Old Data
Clean up old data based on retention policies.

```http
POST /admin/cleanup?days_to_keep=30
```

#### Webhook Endpoints
Receive external system notifications.

```http
POST /webhooks/{client_id}/order-update
```

## Error Handling

### Error Response Format
```json
{
  "error": "VALIDATION_ERROR",
  "message": "Invalid phone number format",
  "details": "Phone number must be at least 10 digits",
  "timestamp": "2024-01-01T12:00:00Z",
  "request_id": "req_abc123"
}
```

### HTTP Status Codes

| Code | Description | Example |
|------|-------------|---------|
| 200 | Success | Request processed successfully |
| 400 | Bad Request | Invalid request format or parameters |
| 401 | Unauthorized | Missing or invalid API key |
| 403 | Forbidden | Insufficient permissions |
| 404 | Not Found | Resource not found |
| 422 | Validation Error | Request validation failed |
| 429 | Rate Limited | Too many requests |
| 500 | Server Error | Internal server error |
| 503 | Service Unavailable | System maintenance or overload |

### Common Error Codes

| Error Code | Description | Resolution |
|------------|-------------|------------|
| `VALIDATION_ERROR` | Request validation failed | Check request format and required fields |
| `CLIENT_NOT_FOUND` | Client configuration not found | Verify client_id exists |
| `SESSION_NOT_FOUND` | Session not found | Create new session or check session_id |
| `RATE_LIMIT_EXCEEDED` | API rate limit exceeded | Reduce request frequency |
| `SYSTEM_ERROR` | Internal system error | Retry request or contact support |
| `MAINTENANCE_MODE` | System in maintenance | Wait for maintenance to complete |

## Rate Limiting

### Rate Limits

| Endpoint | Limit | Window |
|----------|-------|--------|
| `/chat` | 30 requests | per minute |
| `/metrics` | 10 requests | per minute |
| `/config` | 5 requests | per minute |
| `/health` | 100 requests | per minute |

### Rate Limit Headers
```http
X-RateLimit-Limit: 30
X-RateLimit-Remaining: 25
X-RateLimit-Reset: 1640995200
```

### Handling Rate Limits
```python
import time
import requests

def make_request_with_retry(url, data, max_retries=3):
    for attempt in range(max_retries):
        response = requests.post(url, json=data)
        
        if response.status_code == 429:
            retry_after = int(response.headers.get('Retry-After', 60))
            time.sleep(retry_after)
            continue
        
        return response
    
    raise Exception("Max retries exceeded")
```

## SDKs and Libraries

### Python SDK
```python
from unified_bot_sdk import UnifiedBotClient

client = UnifiedBotClient(
    api_key="your-api-key",
    base_url="https://api.yourdomain.com"
)

response = client.chat(
    message="I want to order pizza",
    session_id="sess_123",
    client_id="restaurant_demo"
)

print(response.response)
```

### JavaScript SDK
```javascript
import { UnifiedBotClient } from 'unified-bot-sdk';

const client = new UnifiedBotClient({
  apiKey: 'your-api-key',
  baseUrl: 'https://api.yourdomain.com'
});

const response = await client.chat({
  message: 'I want to order pizza',
  sessionId: 'sess_123',
  clientId: 'restaurant_demo'
});

console.log(response.response);
```

### cURL Examples
```bash
# Chat request
curl -X POST "https://api.yourdomain.com/chat" \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "I want to order pizza",
    "session_id": "sess_123",
    "client_id": "restaurant_demo"
  }'

# Get metrics
curl -X GET "https://api.yourdomain.com/metrics/restaurant_demo?period=daily" \
  -H "Authorization: Bearer your-api-key"
```

## Examples

### Complete Order Flow
```python
import requests

base_url = "https://api.yourdomain.com"
headers = {
    "Authorization": "Bearer your-api-key",
    "Content-Type": "application/json"
}

session_id = "order_session_123"
client_id = "restaurant_demo"

# Step 1: Greeting
response1 = requests.post(f"{base_url}/chat", 
    headers=headers,
    json={
        "message": "Hello",
        "session_id": session_id,
        "client_id": client_id
    }
)

# Step 2: Order request
response2 = requests.post(f"{base_url}/chat",
    headers=headers,
    json={
        "message": "I want to order a large pepperoni pizza",
        "session_id": session_id,
        "client_id": client_id
    }
)

# Step 3: Provide delivery address
response3 = requests.post(f"{base_url}/chat",
    headers=headers,
    json={
        "message": "123 Main Street, Anytown, CA 12345",
        "session_id": session_id,
        "client_id": client_id
    }
)

# Step 4: Confirm order
response4 = requests.post(f"{base_url}/chat",
    headers=headers,
    json={
        "message": "Yes, please confirm the order",
        "session_id": session_id,
        "client_id": client_id
    }
)

print("Order completed:", response4.json())
```

### FAQ Interaction
```python
# Ask FAQ question
response = requests.post(f"{base_url}/chat",
    headers=headers,
    json={
        "message": "What are your business hours?",
        "session_id": "faq_session_456",
        "client_id": "restaurant_demo"
    }
)

print("FAQ Response:", response.json()["response"])
```

### Configuration Management
```python
# Get current configuration
config_response = requests.get(
    f"{base_url}/config/restaurant_demo",
    headers=headers
)

current_config = config_response.json()["config"]

# Update welcome message
update_response = requests.put(
    f"{base_url}/config/restaurant_demo",
    headers=headers,
    json={
        "client_id": "restaurant_demo",
        "config_updates": {
            "welcome_message": "Welcome to our newly renovated restaurant!"
        },
        "updated_by": "api_user"
    }
)

print("Config updated:", update_response.json())
```

## Best Practices

### Session Management
1. **Unique Session IDs**: Use UUIDs or similar unique identifiers
2. **Session Persistence**: Maintain session IDs across user interactions
3. **Session Cleanup**: End sessions when conversations complete
4. **Session Timeout**: Handle session timeouts gracefully

### Error Handling
1. **Retry Logic**: Implement exponential backoff for retries
2. **Graceful Degradation**: Handle API failures gracefully
3. **User Feedback**: Provide meaningful error messages to users
4. **Logging**: Log API errors for debugging

### Performance Optimization
1. **Connection Pooling**: Use HTTP connection pooling
2. **Async Requests**: Use async/await for concurrent requests
3. **Caching**: Cache configuration and static data
4. **Request Batching**: Batch multiple operations when possible

### Security
1. **API Key Security**: Store API keys securely
2. **HTTPS Only**: Always use HTTPS in production
3. **Input Validation**: Validate all user inputs
4. **Rate Limiting**: Respect rate limits and implement backoff

### Monitoring
1. **Request Logging**: Log all API requests and responses
2. **Performance Metrics**: Track response times and error rates
3. **Business Metrics**: Monitor conversation success rates
4. **Alerting**: Set up alerts for API failures

---

This API guide provides comprehensive information for integrating with the Unified Customer Bot API. For additional support or questions, please refer to the documentation or contact the development team.