"""
Comprehensive monitoring and health management system for the unified customer bot.

This module provides health checks, performance metrics collection, alerting,
and system monitoring capabilities with Prometheus integration.
"""

import logging
import asyncio
import time
import psutil
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import json
from collections import defaultdict, deque

from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest
import httpx

from ..services.logging_system import get_logging_manager, EventType
from ..services.recovery_manager import get_recovery_manager

logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    """Health status levels."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    CRITICAL = "critical"


class AlertSeverity(Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class HealthCheck:
    """Health check configuration."""
    name: str
    check_function: Callable
    interval: int = 30  # seconds
    timeout: int = 10   # seconds
    failure_threshold: int = 3
    recovery_threshold: int = 2
    enabled: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class HealthCheckResult:
    """Result of a health check."""
    name: str
    status: HealthStatus
    message: str
    response_time: float
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


@dataclass
class Alert:
    """System alert."""
    id: str
    severity: AlertSeverity
    title: str
    message: str
    source: str
    timestamp: datetime
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class MetricsCollector:
    """Collects and manages system metrics using Prometheus."""
    
    def __init__(self):
        self.registry = CollectorRegistry()
        
        # Request metrics
        self.request_count = Counter(
            'bot_requests_total',
            'Total number of requests',
            ['client_id', 'handler', 'status'],
            registry=self.registry
        )
        
        self.request_duration = Histogram(
            'bot_request_duration_seconds',
            'Request duration in seconds',
            ['client_id', 'handler'],
            registry=self.registry
        )
        
        # Conversation metrics
        self.conversation_count = Counter(
            'bot_conversations_total',
            'Total number of conversations',
            ['client_id'],
            registry=self.registry
        )
        
        self.message_count = Counter(
            'bot_messages_total',
            'Total number of messages',
            ['client_id', 'sender'],
            registry=self.registry
        )
        
        # Intent classification metrics
        self.intent_classification_count = Counter(
            'bot_intent_classifications_total',
            'Total intent classifications',
            ['client_id', 'intent', 'confidence_bucket'],
            registry=self.registry
        )
        
        self.intent_classification_accuracy = Gauge(
            'bot_intent_classification_accuracy',
            'Intent classification accuracy',
            ['client_id'],
            registry=self.registry
        )
        
        # System metrics
        self.system_cpu_usage = Gauge(
            'bot_system_cpu_usage_percent',
            'System CPU usage percentage',
            registry=self.registry
        )
        
        self.system_memory_usage = Gauge(
            'bot_system_memory_usage_percent',
            'System memory usage percentage',
            registry=self.registry
        )
        
        self.system_disk_usage = Gauge(
            'bot_system_disk_usage_percent',
            'System disk usage percentage',
            registry=self.registry
        )
        
        # Error metrics
        self.error_count = Counter(
            'bot_errors_total',
            'Total number of errors',
            ['client_id', 'error_type', 'severity'],
            registry=self.registry
        )
        
        # Health check metrics
        self.health_check_status = Gauge(
            'bot_health_check_status',
            'Health check status (1=healthy, 0=unhealthy)',
            ['check_name'],
            registry=self.registry
        )
        
        self.health_check_duration = Histogram(
            'bot_health_check_duration_seconds',
            'Health check duration in seconds',
            ['check_name'],
            registry=self.registry
        )
        
        # Business metrics
        self.order_count = Counter(
            'bot_orders_total',
            'Total number of orders',
            ['client_id', 'status'],
            registry=self.registry
        )
        
        self.order_value = Histogram(
            'bot_order_value',
            'Order values',
            ['client_id'],
            registry=self.registry
        )
        
        self.customer_satisfaction = Histogram(
            'bot_customer_satisfaction_score',
            'Customer satisfaction scores',
            ['client_id'],
            registry=self.registry
        )
    
    def record_request(self, client_id: str, handler: str, status: str, duration: float):
        """Record request metrics."""
        self.request_count.labels(client_id=client_id, handler=handler, status=status).inc()
        self.request_duration.labels(client_id=client_id, handler=handler).observe(duration)
    
    def record_conversation(self, client_id: str):
        """Record conversation start."""
        self.conversation_count.labels(client_id=client_id).inc()
    
    def record_message(self, client_id: str, sender: str):
        """Record message."""
        self.message_count.labels(client_id=client_id, sender=sender).inc()
    
    def record_intent_classification(self, client_id: str, intent: str, confidence: float):
        """Record intent classification."""
        confidence_bucket = self._get_confidence_bucket(confidence)
        self.intent_classification_count.labels(
            client_id=client_id, 
            intent=intent, 
            confidence_bucket=confidence_bucket
        ).inc()
    
    def update_intent_accuracy(self, client_id: str, accuracy: float):
        """Update intent classification accuracy."""
        self.intent_classification_accuracy.labels(client_id=client_id).set(accuracy)
    
    def record_error(self, client_id: str, error_type: str, severity: str):
        """Record error occurrence."""
        self.error_count.labels(
            client_id=client_id, 
            error_type=error_type, 
            severity=severity
        ).inc()
    
    def record_order(self, client_id: str, status: str, value: float):
        """Record order metrics."""
        self.order_count.labels(client_id=client_id, status=status).inc()
        self.order_value.labels(client_id=client_id).observe(value)
    
    def record_satisfaction(self, client_id: str, score: float):
        """Record customer satisfaction score."""
        self.customer_satisfaction.labels(client_id=client_id).observe(score)
    
    def update_system_metrics(self):
        """Update system resource metrics."""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)
            self.system_cpu_usage.set(cpu_percent)
            
            # Memory usage
            memory = psutil.virtual_memory()
            self.system_memory_usage.set(memory.percent)
            
            # Disk usage
            disk = psutil.disk_usage('/')
            disk_percent = (disk.used / disk.total) * 100
            self.system_disk_usage.set(disk_percent)
            
        except Exception as e:
            logger.error(f"Error updating system metrics: {e}")
    
    def update_health_check_metrics(self, check_name: str, status: HealthStatus, duration: float):
        """Update health check metrics."""
        status_value = 1 if status == HealthStatus.HEALTHY else 0
        self.health_check_status.labels(check_name=check_name).set(status_value)
        self.health_check_duration.labels(check_name=check_name).observe(duration)
    
    def _get_confidence_bucket(self, confidence: float) -> str:
        """Get confidence bucket for metrics."""
        if confidence >= 0.9:
            return "high"
        elif confidence >= 0.7:
            return "medium"
        elif confidence >= 0.5:
            return "low"
        else:
            return "very_low"
    
    def get_metrics(self) -> str:
        """Get Prometheus metrics in text format."""
        return generate_latest(self.registry).decode('utf-8')


class HealthCheckManager:
    """Manages health checks and system monitoring."""
    
    def __init__(self, metrics_collector: MetricsCollector):
        self.metrics_collector = metrics_collector
        self.health_checks = {}
        self.check_results = {}
        self.check_history = defaultdict(lambda: deque(maxlen=100))
        self.running = False
        self.check_tasks = []
        
        # Register default health checks
        self._register_default_health_checks()
    
    def _register_default_health_checks(self):
        """Register default system health checks."""
        # System resource checks
        self.register_health_check(HealthCheck(
            name="system_resources",
            check_function=self._check_system_resources,
            interval=30,
            timeout=5
        ))
        
        # Memory usage check
        self.register_health_check(HealthCheck(
            name="memory_usage",
            check_function=self._check_memory_usage,
            interval=60,
            timeout=5
        ))
        
        # Disk space check
        self.register_health_check(HealthCheck(
            name="disk_space",
            check_function=self._check_disk_space,
            interval=300,  # 5 minutes
            timeout=5
        ))
        
        # Database connectivity check
        self.register_health_check(HealthCheck(
            name="database_connectivity",
            check_function=self._check_database_connectivity,
            interval=60,
            timeout=10
        ))
        
        # Redis connectivity check
        self.register_health_check(HealthCheck(
            name="redis_connectivity",
            check_function=self._check_redis_connectivity,
            interval=60,
            timeout=10
        ))
        
        # OpenAI API check
        self.register_health_check(HealthCheck(
            name="openai_api",
            check_function=self._check_openai_api,
            interval=120,  # 2 minutes
            timeout=15
        ))
    
    def register_health_check(self, health_check: HealthCheck):
        """Register a health check."""
        self.health_checks[health_check.name] = health_check
        logger.info(f"Registered health check: {health_check.name}")
    
    def unregister_health_check(self, name: str):
        """Unregister a health check."""
        if name in self.health_checks:
            del self.health_checks[name]
            if name in self.check_results:
                del self.check_results[name]
            logger.info(f"Unregistered health check: {name}")
    
    async def start_monitoring(self):
        """Start health check monitoring."""
        if self.running:
            return
        
        self.running = True
        
        # Start health check tasks
        for check_name, health_check in self.health_checks.items():
            if health_check.enabled:
                task = asyncio.create_task(self._run_health_check_loop(health_check))
                self.check_tasks.append(task)
        
        # Start system metrics update task
        metrics_task = asyncio.create_task(self._update_system_metrics_loop())
        self.check_tasks.append(metrics_task)
        
        logger.info(f"Started health monitoring with {len(self.check_tasks)} tasks")
    
    async def stop_monitoring(self):
        """Stop health check monitoring."""
        self.running = False
        
        # Cancel all tasks
        for task in self.check_tasks:
            task.cancel()
        
        # Wait for tasks to complete
        await asyncio.gather(*self.check_tasks, return_exceptions=True)
        self.check_tasks.clear()
        
        logger.info("Stopped health monitoring")
    
    async def _run_health_check_loop(self, health_check: HealthCheck):
        """Run health check in a loop."""
        logger.info(f"Started health check loop: {health_check.name}")
        
        while self.running:
            try:
                result = await self._execute_health_check(health_check)
                self.check_results[health_check.name] = result
                self.check_history[health_check.name].append(result)
                
                # Update metrics
                self.metrics_collector.update_health_check_metrics(
                    health_check.name, result.status, result.response_time
                )
                
                await asyncio.sleep(health_check.interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Health check loop error for {health_check.name}: {e}")
                await asyncio.sleep(health_check.interval)
    
    async def _execute_health_check(self, health_check: HealthCheck) -> HealthCheckResult:
        """Execute a single health check."""
        start_time = time.time()
        
        try:
            # Execute check with timeout
            result = await asyncio.wait_for(
                health_check.check_function(),
                timeout=health_check.timeout
            )
            
            response_time = time.time() - start_time
            
            if isinstance(result, dict):
                status = HealthStatus(result.get("status", "healthy"))
                message = result.get("message", "Check passed")
                metadata = result.get("metadata", {})
            else:
                status = HealthStatus.HEALTHY if result else HealthStatus.UNHEALTHY
                message = "Check passed" if result else "Check failed"
                metadata = {}
            
            return HealthCheckResult(
                name=health_check.name,
                status=status,
                message=message,
                response_time=response_time,
                timestamp=datetime.utcnow(),
                metadata=metadata
            )
            
        except asyncio.TimeoutError:
            response_time = time.time() - start_time
            return HealthCheckResult(
                name=health_check.name,
                status=HealthStatus.UNHEALTHY,
                message=f"Check timed out after {health_check.timeout}s",
                response_time=response_time,
                timestamp=datetime.utcnow(),
                error="timeout"
            )
            
        except Exception as e:
            response_time = time.time() - start_time
            return HealthCheckResult(
                name=health_check.name,
                status=HealthStatus.UNHEALTHY,
                message=f"Check failed: {str(e)}",
                response_time=response_time,
                timestamp=datetime.utcnow(),
                error=str(e)
            )
    
    async def _update_system_metrics_loop(self):
        """Update system metrics periodically."""
        while self.running:
            try:
                self.metrics_collector.update_system_metrics()
                await asyncio.sleep(30)  # Update every 30 seconds
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"System metrics update error: {e}")
                await asyncio.sleep(30)
    
    # Default health check implementations
    
    async def _check_system_resources(self) -> Dict[str, Any]:
        """Check system resource usage."""
        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            
            if cpu_percent > 90 or memory.percent > 90:
                return {
                    "status": "unhealthy",
                    "message": f"High resource usage: CPU {cpu_percent}%, Memory {memory.percent}%",
                    "metadata": {"cpu_percent": cpu_percent, "memory_percent": memory.percent}
                }
            elif cpu_percent > 70 or memory.percent > 70:
                return {
                    "status": "degraded",
                    "message": f"Moderate resource usage: CPU {cpu_percent}%, Memory {memory.percent}%",
                    "metadata": {"cpu_percent": cpu_percent, "memory_percent": memory.percent}
                }
            else:
                return {
                    "status": "healthy",
                    "message": f"Resource usage normal: CPU {cpu_percent}%, Memory {memory.percent}%",
                    "metadata": {"cpu_percent": cpu_percent, "memory_percent": memory.percent}
                }
                
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Failed to check system resources: {e}"
            }
    
    async def _check_memory_usage(self) -> Dict[str, Any]:
        """Check memory usage specifically."""
        try:
            memory = psutil.virtual_memory()
            
            if memory.percent > 95:
                return {
                    "status": "critical",
                    "message": f"Critical memory usage: {memory.percent}%"
                }
            elif memory.percent > 85:
                return {
                    "status": "unhealthy",
                    "message": f"High memory usage: {memory.percent}%"
                }
            elif memory.percent > 70:
                return {
                    "status": "degraded",
                    "message": f"Moderate memory usage: {memory.percent}%"
                }
            else:
                return {
                    "status": "healthy",
                    "message": f"Memory usage normal: {memory.percent}%"
                }
                
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Failed to check memory usage: {e}"
            }
    
    async def _check_disk_space(self) -> Dict[str, Any]:
        """Check disk space usage."""
        try:
            disk = psutil.disk_usage('/')
            disk_percent = (disk.used / disk.total) * 100
            
            if disk_percent > 95:
                return {
                    "status": "critical",
                    "message": f"Critical disk usage: {disk_percent:.1f}%"
                }
            elif disk_percent > 85:
                return {
                    "status": "unhealthy",
                    "message": f"High disk usage: {disk_percent:.1f}%"
                }
            elif disk_percent > 70:
                return {
                    "status": "degraded",
                    "message": f"Moderate disk usage: {disk_percent:.1f}%"
                }
            else:
                return {
                    "status": "healthy",
                    "message": f"Disk usage normal: {disk_percent:.1f}%"
                }
                
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Failed to check disk space: {e}"
            }
    
    async def _check_database_connectivity(self) -> Dict[str, Any]:
        """Check database connectivity."""
        try:
            from ..integrations.external_systems import get_external_systems_manager
            
            external_systems = get_external_systems_manager()
            db_manager = external_systems.get_database_manager()
            
            if not db_manager:
                return {
                    "status": "degraded",
                    "message": "Database manager not configured"
                }
            
            # Try to get a session
            async with db_manager.get_session() as session:
                await session.execute("SELECT 1")
            
            return {
                "status": "healthy",
                "message": "Database connectivity OK"
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Database connectivity failed: {e}"
            }
    
    async def _check_redis_connectivity(self) -> Dict[str, Any]:
        """Check Redis connectivity."""
        try:
            from ..services.memory_manager import get_memory_manager
            
            memory_manager = get_memory_manager()
            
            if not memory_manager.session_memory.redis_client:
                await memory_manager.session_memory.initialize()
            
            # Test Redis connection
            await memory_manager.session_memory.redis_client.ping()
            
            return {
                "status": "healthy",
                "message": "Redis connectivity OK"
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Redis connectivity failed: {e}"
            }
    
    async def _check_openai_api(self) -> Dict[str, Any]:
        """Check OpenAI API connectivity."""
        try:
            import os
            from openai import AsyncOpenAI
            
            if not os.getenv("OPENAI_API_KEY"):
                return {
                    "status": "degraded",
                    "message": "OpenAI API key not configured"
                }
            
            client = AsyncOpenAI()
            
            # Make a simple API call
            response = await client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": "test"}],
                max_tokens=1
            )
            
            return {
                "status": "healthy",
                "message": "OpenAI API connectivity OK"
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"OpenAI API connectivity failed: {e}"
            }
    
    def get_health_status(self) -> Dict[str, Any]:
        """Get overall health status."""
        if not self.check_results:
            return {
                "status": "unknown",
                "message": "No health checks completed yet",
                "checks": {}
            }
        
        # Determine overall status
        statuses = [result.status for result in self.check_results.values()]
        
        if HealthStatus.CRITICAL in statuses:
            overall_status = "critical"
        elif HealthStatus.UNHEALTHY in statuses:
            overall_status = "unhealthy"
        elif HealthStatus.DEGRADED in statuses:
            overall_status = "degraded"
        else:
            overall_status = "healthy"
        
        # Count statuses
        status_counts = {status.value: statuses.count(status) for status in HealthStatus}
        
        return {
            "status": overall_status,
            "timestamp": datetime.utcnow().isoformat(),
            "checks": {
                name: {
                    "status": result.status.value,
                    "message": result.message,
                    "response_time": result.response_time,
                    "last_check": result.timestamp.isoformat(),
                    "error": result.error
                }
                for name, result in self.check_results.items()
            },
            "summary": {
                "total_checks": len(self.check_results),
                "status_counts": status_counts
            }
        }
    
    def get_check_history(self, check_name: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get history for a specific health check."""
        if check_name not in self.check_history:
            return []
        
        history = list(self.check_history[check_name])[-limit:]
        
        return [
            {
                "status": result.status.value,
                "message": result.message,
                "response_time": result.response_time,
                "timestamp": result.timestamp.isoformat(),
                "error": result.error,
                "metadata": result.metadata
            }
            for result in history
        ]


# Global monitoring instances
_metrics_collector: Optional[MetricsCollector] = None
_health_check_manager: Optional[HealthCheckManager] = None


def get_metrics_collector() -> MetricsCollector:
    """Get the global metrics collector."""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector


def get_health_check_manager() -> HealthCheckManager:
    """Get the global health check manager."""
    global _health_check_manager
    if _health_check_manager is None:
        metrics_collector = get_metrics_collector()
        _health_check_manager = HealthCheckManager(metrics_collector)
    return _health_check_manager


async def initialize_monitoring():
    """Initialize the monitoring system."""
    health_manager = get_health_check_manager()
    await health_manager.start_monitoring()
    logger.info("Monitoring system initialized")


async def shutdown_monitoring():
    """Shutdown the monitoring system."""
    global _health_check_manager
    if _health_check_manager:
        await _health_check_manager.stop_monitoring()
    logger.info("Monitoring system shutdown")