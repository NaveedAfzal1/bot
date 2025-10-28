# Deployment Guide

This guide covers deploying the Unified Customer Bot in various environments from development to production.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Environment Configuration](#environment-configuration)
- [Docker Deployment](#docker-deployment)
- [Kubernetes Deployment](#kubernetes-deployment)
- [Cloud Deployments](#cloud-deployments)
- [Monitoring Setup](#monitoring-setup)
- [Security Considerations](#security-considerations)
- [Troubleshooting](#troubleshooting)

## Prerequisites

### System Requirements
- **CPU**: 2+ cores (4+ recommended for production)
- **Memory**: 4GB+ RAM (8GB+ recommended for production)
- **Storage**: 20GB+ available space
- **Network**: Stable internet connection for OpenAI API

### Software Dependencies
- Docker 20.10+
- Docker Compose 2.0+
- Kubernetes 1.20+ (for K8s deployment)
- kubectl configured for your cluster

### External Services
- **OpenAI API**: Valid API key with sufficient credits
- **Redis**: 6.0+ (can be containerized)
- **PostgreSQL**: 13+ (optional, for long-term memory)
- **Google Sheets API**: Credentials for order management (optional)

## Environment Configuration

### Environment Variables

Create a `.env` file with the following variables:

```bash
# Application Configuration
ENVIRONMENT=production
LOG_LEVEL=INFO
WORKERS=4

# API Keys and Secrets
OPENAI_API_KEY=sk-your-openai-api-key
JWT_SECRET=your-jwt-secret-key
REDIS_PASSWORD=your-redis-password
POSTGRES_PASSWORD=your-postgres-password

# Database URLs
REDIS_URL=redis://redis:6379/0
DATABASE_URL=postgresql://postgres:${POSTGRES_PASSWORD}@postgres:5432/unified_bot

# External Services
GOOGLE_SHEETS_CREDENTIALS_PATH=/app/credentials/google-sheets.json
CHROMA_URL=http://chromadb:8000

# Monitoring
PROMETHEUS_ENABLED=true
GRAFANA_PASSWORD=your-grafana-password

# Security
ALLOWED_HOSTS=["yourdomain.com", "api.yourdomain.com"]
CORS_ORIGINS=["https://yourdomain.com"]
```

### Secrets Management

For production deployments, use proper secrets management:

#### Docker Secrets
```bash
# Create secrets
echo "your-openai-api-key" | docker secret create openai_api_key -
echo "your-postgres-password" | docker secret create postgres_password -

# Reference in docker-compose.yml
secrets:
  - openai_api_key
  - postgres_password
```

#### Kubernetes Secrets
```bash
# Create secrets
kubectl create secret generic unified-bot-secrets \
  --from-literal=OPENAI_API_KEY=your-openai-api-key \
  --from-literal=POSTGRES_PASSWORD=your-postgres-password \
  -n unified-customer-bot
```

## Docker Deployment

### Development Deployment

```bash
# Clone repository
git clone <repository-url>
cd unified-customer-bot

# Create environment file
cp .env.example .env
# Edit .env with your configuration

# Start services
docker-compose up -d

# Check status
docker-compose ps

# View logs
docker-compose logs -f unified-bot
```

### Production Deployment

```bash
# Use production compose file
docker-compose -f docker-compose.yml -f deployment/docker-compose.prod.yml up -d

# Or use Docker Swarm for high availability
docker swarm init
docker stack deploy -c deployment/docker-compose.prod.yml unified-bot-stack
```

### Docker Configuration

#### Multi-stage Dockerfile
The production Dockerfile uses multi-stage builds for optimization:

```dockerfile
# Builder stage - installs dependencies
FROM python:3.11-slim as builder
# ... build steps

# Production stage - minimal runtime image
FROM python:3.11-slim as production
# ... runtime configuration
```

#### Health Checks
All services include health checks:

```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
  interval: 30s
  timeout: 10s
  retries: 3
  start_period: 40s
```

## Kubernetes Deployment

### Prerequisites

1. **Kubernetes Cluster**: Running cluster with kubectl access
2. **Ingress Controller**: NGINX ingress controller installed
3. **Cert Manager**: For SSL certificate management (optional)
4. **Storage Class**: For persistent volumes

### Deployment Steps

1. **Create Namespace**
```bash
kubectl apply -f deployment/kubernetes/namespace.yaml
```

2. **Create Secrets**
```bash
# Edit secrets file with base64 encoded values
kubectl apply -f deployment/kubernetes/secrets.yaml
```

3. **Create ConfigMaps**
```bash
kubectl apply -f deployment/kubernetes/configmap.yaml
```

4. **Deploy Database Services**
```bash
kubectl apply -f deployment/kubernetes/redis.yaml
kubectl apply -f deployment/kubernetes/postgres.yaml
```

5. **Deploy Application**
```bash
kubectl apply -f deployment/kubernetes/app.yaml
```

6. **Verify Deployment**
```bash
# Check pods
kubectl get pods -n unified-customer-bot

# Check services
kubectl get svc -n unified-customer-bot

# Check ingress
kubectl get ingress -n unified-customer-bot
```

### Scaling Configuration

The deployment includes Horizontal Pod Autoscaler (HPA):

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: unified-customer-bot-hpa
spec:
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
```

### Storage Configuration

Persistent volumes for data storage:

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: postgres-pvc
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 20Gi
  storageClassName: standard
```

## Cloud Deployments

### AWS Deployment

#### Using EKS (Elastic Kubernetes Service)

1. **Create EKS Cluster**
```bash
eksctl create cluster --name unified-bot-cluster --region us-west-2
```

2. **Configure kubectl**
```bash
aws eks update-kubeconfig --region us-west-2 --name unified-bot-cluster
```

3. **Deploy Application**
```bash
kubectl apply -f deployment/kubernetes/
```

#### Using ECS (Elastic Container Service)

1. **Create Task Definition**
```json
{
  "family": "unified-customer-bot",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "1024",
  "memory": "2048",
  "containerDefinitions": [
    {
      "name": "unified-bot",
      "image": "your-account.dkr.ecr.region.amazonaws.com/unified-customer-bot:latest",
      "portMappings": [
        {
          "containerPort": 8000,
          "protocol": "tcp"
        }
      ],
      "environment": [
        {
          "name": "ENVIRONMENT",
          "value": "production"
        }
      ],
      "secrets": [
        {
          "name": "OPENAI_API_KEY",
          "valueFrom": "arn:aws:secretsmanager:region:account:secret:openai-api-key"
        }
      ]
    }
  ]
}
```

### Google Cloud Deployment

#### Using GKE (Google Kubernetes Engine)

1. **Create GKE Cluster**
```bash
gcloud container clusters create unified-bot-cluster \
  --zone us-central1-a \
  --num-nodes 3 \
  --enable-autoscaling \
  --min-nodes 1 \
  --max-nodes 10
```

2. **Configure kubectl**
```bash
gcloud container clusters get-credentials unified-bot-cluster --zone us-central1-a
```

3. **Deploy Application**
```bash
kubectl apply -f deployment/kubernetes/
```

### Azure Deployment

#### Using AKS (Azure Kubernetes Service)

1. **Create AKS Cluster**
```bash
az aks create \
  --resource-group unified-bot-rg \
  --name unified-bot-cluster \
  --node-count 3 \
  --enable-addons monitoring \
  --generate-ssh-keys
```

2. **Configure kubectl**
```bash
az aks get-credentials --resource-group unified-bot-rg --name unified-bot-cluster
```

3. **Deploy Application**
```bash
kubectl apply -f deployment/kubernetes/
```

## Monitoring Setup

### Prometheus and Grafana

The deployment includes monitoring stack:

1. **Prometheus**: Metrics collection
2. **Grafana**: Visualization dashboards
3. **AlertManager**: Alert management

#### Access Monitoring

```bash
# Port forward to access locally
kubectl port-forward svc/prometheus-service 9090:9090 -n unified-customer-bot
kubectl port-forward svc/grafana-service 3000:3000 -n unified-customer-bot

# Access via browser
# Prometheus: http://localhost:9090
# Grafana: http://localhost:3000 (admin/admin)
```

#### Custom Dashboards

Import pre-built dashboards from `deployment/grafana/dashboards/`:

- **Application Metrics**: Request rates, response times, error rates
- **Business Metrics**: Order volumes, customer satisfaction, conversion rates
- **System Metrics**: CPU, memory, disk usage
- **Database Metrics**: Connection pools, query performance

### Logging

#### Centralized Logging with ELK Stack

```yaml
# Add to docker-compose.yml
elasticsearch:
  image: docker.elastic.co/elasticsearch/elasticsearch:8.5.0
  environment:
    - discovery.type=single-node
    - xpack.security.enabled=false

kibana:
  image: docker.elastic.co/kibana/kibana:8.5.0
  environment:
    - ELASTICSEARCH_HOSTS=http://elasticsearch:9200

logstash:
  image: docker.elastic.co/logstash/logstash:8.5.0
  volumes:
    - ./deployment/logstash.conf:/usr/share/logstash/pipeline/logstash.conf
```

## Security Considerations

### Network Security

1. **Firewall Rules**: Restrict access to necessary ports only
2. **VPC/Network Isolation**: Use private networks for internal communication
3. **Load Balancer**: Use cloud load balancers with SSL termination

### Application Security

1. **API Rate Limiting**: Implemented in NGINX configuration
2. **Input Validation**: All inputs validated and sanitized
3. **CORS Configuration**: Restrict origins in production
4. **Security Headers**: Added via NGINX

### Data Security

1. **Encryption at Rest**: Use encrypted storage volumes
2. **Encryption in Transit**: HTTPS/TLS for all communications
3. **Secrets Management**: Use cloud-native secret management
4. **Database Security**: Network isolation and authentication

### Container Security

1. **Non-root User**: Containers run as non-root user
2. **Minimal Base Images**: Use slim/alpine images
3. **Security Scanning**: Scan images for vulnerabilities
4. **Resource Limits**: Set CPU and memory limits

## Troubleshooting

### Common Issues

#### Application Won't Start

1. **Check Environment Variables**
```bash
# Verify all required env vars are set
docker-compose config

# Check container logs
docker-compose logs unified-bot
```

2. **Database Connection Issues**
```bash
# Test database connectivity
docker-compose exec unified-bot python -c "
import asyncpg
import asyncio
async def test():
    conn = await asyncpg.connect('postgresql://postgres:password@postgres:5432/unified_bot')
    await conn.close()
    print('Database connection successful')
asyncio.run(test())
"
```

3. **Redis Connection Issues**
```bash
# Test Redis connectivity
docker-compose exec redis redis-cli ping
```

#### Performance Issues

1. **Check Resource Usage**
```bash
# Monitor container resources
docker stats

# Check application metrics
curl http://localhost:8000/metrics
```

2. **Database Performance**
```bash
# Check PostgreSQL performance
docker-compose exec postgres psql -U postgres -d unified_bot -c "
SELECT query, calls, total_time, mean_time 
FROM pg_stat_statements 
ORDER BY total_time DESC 
LIMIT 10;
"
```

#### Memory Issues

1. **Check Memory Usage**
```bash
# Application memory
docker-compose exec unified-bot python -c "
import psutil
print(f'Memory usage: {psutil.virtual_memory().percent}%')
"

# Redis memory
docker-compose exec redis redis-cli info memory
```

### Debugging Commands

```bash
# Get application logs
kubectl logs -f deployment/unified-customer-bot -n unified-customer-bot

# Execute commands in container
kubectl exec -it deployment/unified-customer-bot -n unified-customer-bot -- /bin/bash

# Check service endpoints
kubectl get endpoints -n unified-customer-bot

# Describe problematic pods
kubectl describe pod <pod-name> -n unified-customer-bot
```

### Health Check Endpoints

```bash
# Application health
curl http://localhost:8000/health

# Detailed health with component status
curl http://localhost:8000/health/detailed

# Metrics endpoint
curl http://localhost:8000/metrics/system
```

## Backup and Recovery

### Database Backup

```bash
# PostgreSQL backup
docker-compose exec postgres pg_dump -U postgres unified_bot > backup.sql

# Redis backup
docker-compose exec redis redis-cli BGSAVE
```

### Configuration Backup

```bash
# Backup client configurations
tar -czf config-backup.tar.gz data/clients/

# Backup Kubernetes configurations
kubectl get all -n unified-customer-bot -o yaml > k8s-backup.yaml
```

### Disaster Recovery

1. **Automated Backups**: Set up scheduled backups
2. **Multi-region Deployment**: Deploy across multiple regions
3. **Data Replication**: Use database replication
4. **Monitoring**: Set up alerts for system failures

## Performance Optimization

### Application Optimization

1. **Connection Pooling**: Configure database connection pools
2. **Caching**: Use Redis for caching frequently accessed data
3. **Async Processing**: Use async/await for I/O operations
4. **Resource Limits**: Set appropriate CPU and memory limits

### Database Optimization

1. **Indexing**: Create appropriate database indexes
2. **Query Optimization**: Optimize slow queries
3. **Connection Limits**: Configure max connections
4. **Maintenance**: Regular VACUUM and ANALYZE

### Infrastructure Optimization

1. **Auto-scaling**: Configure HPA for automatic scaling
2. **Resource Requests**: Set appropriate resource requests
3. **Node Affinity**: Use node affinity for optimal placement
4. **Load Balancing**: Distribute traffic across multiple instances

---

This deployment guide provides comprehensive instructions for deploying the Unified Customer Bot in various environments. For specific deployment scenarios or troubleshooting, refer to the relevant sections or contact support.