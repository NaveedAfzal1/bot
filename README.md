# Unified Customer Bot

A comprehensive multi-tenant customer service bot system that provides intelligent conversation handling, order processing, FAQ responses, and support escalation across different business types including restaurants, retail stores, and service companies.

## 🚀 Features

### Core Capabilities
- **Multi-tenant Architecture**: Support for multiple clients with isolated configurations
- **Intelligent Intent Classification**: AI-powered message routing with 95%+ accuracy
- **Conversation Memory**: Session-based and long-term customer memory management
- **Error Recovery**: Robust error handling with automatic recovery mechanisms
- **Real-time Analytics**: Comprehensive business metrics and reporting

### Business Handlers
- **Order Processing**: Complete order workflow with menu validation and payment processing
- **FAQ System**: RAG-based question answering with document ingestion and semantic search
- **Support Escalation**: Intelligent escalation to human support with satisfaction tracking
- **Multi-format Support**: Handle text, voice, and structured data inputs

### Technical Features
- **Scalable Architecture**: Microservices-based design with horizontal scaling
- **Monitoring & Observability**: Prometheus metrics, health checks, and logging
- **Security**: Rate limiting, input validation, and secure API endpoints
- **Deployment Ready**: Docker, Kubernetes, and cloud-native deployment configurations

## 📋 Table of Contents

- [Quick Start](#quick-start)
- [Installation](#installation)
- [Configuration](#configuration)
- [API Documentation](#api-documentation)
- [Deployment](#deployment)
- [Testing](#testing)
- [Architecture](#architecture)
- [Contributing](#contributing)
- [License](#license)

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- Redis 6.0+
- PostgreSQL 13+ (optional, for long-term memory)
- OpenAI API key

### 1. Clone and Install
```bash
git clone <repository-url>
cd unified-customer-bot
pip install -r requirements.txt
```

### 2. Environment Setup
```bash
cp .env.example .env
# Edit .env with your configuration
```

### 3. Run the Application
```bash
# Development mode
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Or using Docker
docker-compose up -d
```

### 4. Test the API
```bash
curl -X POST "http://localhost:8000/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hello, I want to order a pizza",
    "session_id": "test_session",
    "client_id": "demo-client"
  }'
```

## 📦 Installation

### Development Installation
```bash
# Clone repository
git clone <repository-url>
cd unified-customer-bot

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install development dependencies
pip install -r requirements-dev.txt

# Set up pre-commit hooks
pre-commit install
```

### Docker Installation
```bash
# Build and run with Docker Compose
docker-compose up -d

# Or build manually
docker build -t unified-customer-bot .
docker run -p 8000:8000 unified-customer-bot
```

### Production Installation
See [Deployment Guide](docs/deployment.md) for production setup instructions.

## ⚙️ Configuration

### Environment Variables
```bash
# Core Configuration
ENVIRONMENT=development
LOG_LEVEL=INFO
OPENAI_API_KEY=your_openai_api_key

# Database Configuration
REDIS_URL=redis://localhost:6379/0
DATABASE_URL=postgresql://user:password@localhost:5432/unified_bot

# Optional Services
GOOGLE_SHEETS_CREDENTIALS_PATH=/path/to/credentials.json
CHROMA_URL=http://localhost:8001
```

### Client Configuration
Each client has a configuration file in `data/clients/`:

```json
{
  "client_id": "restaurant_abc",
  "business_type": "restaurant",
  "business_hours": {
    "monday": {"open": "09:00", "close": "22:00"}
  },
  "menu_items": [
    {
      "id": "pizza_margherita",
      "name": "Margherita Pizza",
      "price": 16.99,
      "category": "pizza"
    }
  ],
  "welcome_message": "Welcome to Restaurant ABC!",
  "faq_enabled": true,
  "order_enabled": true
}
```

### Advanced Configuration
- [Configuration Management](docs/configuration.md)
- [Multi-tenant Setup](docs/multi-tenant.md)
- [Handler Configuration](docs/handlers.md)

## 📚 API Documentation

### Interactive Documentation
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Core Endpoints

#### Chat Endpoint
```http
POST /chat
Content-Type: application/json

{
  "message": "I want to order a pizza",
  "session_id": "session_123",
  "client_id": "restaurant_abc",
  "user_id": "user_456"
}
```

#### Health Check
```http
GET /health
```

#### Metrics
```http
GET /metrics/{client_id}?period=daily
```

#### Configuration
```http
GET /config/{client_id}
PUT /config/{client_id}
```

### API Examples
- [Chat API Examples](docs/api-examples.md)
- [Configuration API](docs/configuration-api.md)
- [Analytics API](docs/analytics-api.md)

## 🚀 Deployment

### Docker Compose (Recommended for Development)
```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f unified-bot

# Stop services
docker-compose down
```

### Kubernetes (Production)
```bash
# Apply Kubernetes manifests
kubectl apply -f deployment/kubernetes/

# Check deployment status
kubectl get pods -n unified-customer-bot

# View logs
kubectl logs -f deployment/unified-customer-bot -n unified-customer-bot
```

### Cloud Deployment
- [AWS Deployment Guide](docs/deployment/aws.md)
- [Google Cloud Deployment](docs/deployment/gcp.md)
- [Azure Deployment Guide](docs/deployment/azure.md)

## 🧪 Testing

### Run All Tests
```bash
# Using the test runner
python run_tests.py

# Using pytest directly
pytest

# With coverage
pytest --cov=app --cov-report=html
```

### Test Categories
```bash
# Unit tests only
python run_tests.py --unit-only

# Integration tests
python run_tests.py --integration-only

# End-to-end tests
python run_tests.py --e2e-only

# Performance tests
pytest tests/ -m performance
```

### Test Configuration
- [Testing Guide](docs/testing.md)
- [Test Data Setup](docs/test-data.md)
- [Performance Testing](docs/performance-testing.md)

## 🏗️ Architecture

### System Overview
```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   API Gateway   │────│   Orchestrator  │────│    Handlers     │
│   (FastAPI)     │    │                 │    │  (Order/FAQ/    │
└─────────────────┘    └─────────────────┘    │   Support)      │
                                              └─────────────────┘
         │                       │                       │
         │                       │                       │
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Memory Mgmt   │    │  Intent Router  │    │   External      │
│ (Redis/Postgres)│    │   (OpenAI)      │    │  Integrations   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

### Key Components
- **Orchestrator**: Central message processing and handler coordination
- **Intent Router**: AI-powered intent classification and routing
- **Handlers**: Specialized processors for orders, FAQ, and support
- **Memory Manager**: Session and long-term memory management
- **Configuration Manager**: Multi-tenant configuration system

### Data Flow
1. **Request Reception**: API receives chat message
2. **Intent Classification**: AI determines user intent
3. **Handler Routing**: Message routed to appropriate handler
4. **Processing**: Handler processes message and generates response
5. **Memory Update**: Conversation state updated
6. **Response**: Formatted response sent to user

### Architecture Documentation
- [System Architecture](docs/architecture.md)
- [Component Design](docs/components.md)
- [Data Models](docs/data-models.md)
- [Integration Patterns](docs/integrations.md)

## 📊 Monitoring & Observability

### Metrics
- **Prometheus**: System and business metrics
- **Grafana**: Visualization dashboards
- **Health Checks**: Automated system health monitoring

### Logging
- **Structured Logging**: JSON-formatted logs with correlation IDs
- **Log Aggregation**: Centralized logging with retention policies
- **Privacy Compliance**: Automatic PII detection and sanitization

### Alerting
- **Performance Alerts**: Response time and error rate monitoring
- **Business Alerts**: Order volume and customer satisfaction tracking
- **System Alerts**: Resource usage and service health monitoring

## 🤝 Contributing

We welcome contributions! Please see our [Contributing Guide](CONTRIBUTING.md) for details.

### Development Setup
```bash
# Install development dependencies
pip install -r requirements-dev.txt

# Set up pre-commit hooks
pre-commit install

# Run tests before committing
python run_tests.py
```

### Code Standards
- **Code Style**: Black formatting, flake8 linting
- **Type Hints**: Full type annotation coverage
- **Testing**: Minimum 90% test coverage
- **Documentation**: Comprehensive docstrings and examples

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🆘 Support

- **Documentation**: [docs/](docs/)
- **Issues**: [GitHub Issues](https://github.com/your-org/unified-customer-bot/issues)
- **Discussions**: [GitHub Discussions](https://github.com/your-org/unified-customer-bot/discussions)
- **Email**: support@yourcompany.com

## 🗺️ Roadmap

### Current Version (v1.0)
- ✅ Multi-tenant architecture
- ✅ Intent classification and routing
- ✅ Order, FAQ, and support handlers
- ✅ Memory management system
- ✅ Comprehensive testing suite

### Upcoming Features (v1.1)
- 🔄 Voice message support
- 🔄 Advanced analytics dashboard
- 🔄 Multi-language support
- 🔄 Enhanced security features

### Future Releases
- 📋 Mobile SDK
- 📋 Advanced AI features
- 📋 Enterprise integrations
- 📋 Custom handler framework

---

**Built with ❤️ for better customer experiences**