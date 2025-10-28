"""
System error recovery and resilience management for the unified customer bot.

This module provides automatic recovery mechanisms, conversation flow restoration,
API failure handling, and system resilience patterns.
"""

import logging
import json
import asyncio
from typing import Dict, Any, List, Optional, Callable, Union
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass, field
from collections import defaultdict, deque
import weakref

from ..services.error_handler import ErrorHandler, ErrorSeverity, CircuitBreaker
from ..services.logging_system import get_logging_manager, EventType
from ..core.types import UnifiedBotState

logger = logging.getLogger(__name__)


class RecoveryStrategy(Enum):
    """Recovery strategies for different failure scenarios."""
    RETRY = "retry"
    FALLBACK = "fallback"
    CIRCUIT_BREAKER = "circuit_breaker"
    GRACEFUL_DEGRADATION = "graceful_degradation"
    STATE_RESTORATION = "state_restoration"
    SERVICE_BYPASS = "service_bypass"


class ServiceStatus(Enum):
    """Service health status."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class ServiceHealth:
    """Health information for a service."""
    name: str
    status: ServiceStatus
    last_check: datetime
    error_count: int = 0
    success_count: int = 0
    response_time: float = 0.0
    last_error: Optional[str] = None
    recovery_attempts: int = 0


@dataclass
class ConversationCheckpoint:
    """Checkpoint for conversation state recovery."""
    session_id: str
    timestamp: datetime
    state: Dict[str, Any]
    handler: str
    last_message: str
    context: Dict[str, Any] = field(default_factory=dict)


class APIFailureHandler:
    """Handles API failures with retry logic and circuit breakers."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.circuit_breakers = {}
        self.retry_configs = config.get("retry_configs", {})
        self.fallback_handlers = {}
        
        # Default retry configuration
        self.default_retry_config = {
            "max_attempts": 3,
            "base_delay": 1.0,
            "max_delay": 30.0,
            "exponential_base": 2.0,
            "jitter": True
        }
    
    def register_circuit_breaker(
        self,
        service_name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60
    ):
        """Register a circuit breaker for a service."""
        self.circuit_breakers[service_name] = CircuitBreaker(
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout
        )
    
    def register_fallback_handler(self, service_name: str, handler: Callable):
        """Register a fallback handler for a service."""
        self.fallback_handlers[service_name] = handler
    
    async def call_with_recovery(
        self,
        service_name: str,
        func: Callable,
        *args,
        fallback_data: Dict[str, Any] = None,
        **kwargs
    ):
        """Call a service function with automatic recovery."""
        try:
            # Use circuit breaker if available
            if service_name in self.circuit_breakers:
                circuit_breaker = self.circuit_breakers[service_name]
                return await circuit_breaker.call(func, *args, **kwargs)
            else:
                # Direct call with retry
                return await self._retry_with_backoff(service_name, func, *args, **kwargs)
                
        except Exception as e:
            logger.error(f"Service {service_name} failed: {e}")
            
            # Try fallback handler
            if service_name in self.fallback_handlers:
                try:
                    fallback_handler = self.fallback_handlers[service_name]
                    return await fallback_handler(*args, fallback_data=fallback_data, **kwargs)
                except Exception as fallback_error:
                    logger.error(f"Fallback for {service_name} failed: {fallback_error}")
            
            # Re-raise if no fallback worked
            raise e
    
    async def _retry_with_backoff(
        self,
        service_name: str,
        func: Callable,
        *args,
        **kwargs
    ):
        """Retry function with exponential backoff."""
        retry_config = self.retry_configs.get(service_name, self.default_retry_config)
        
        max_attempts = retry_config["max_attempts"]
        base_delay = retry_config["base_delay"]
        max_delay = retry_config["max_delay"]
        exponential_base = retry_config["exponential_base"]
        use_jitter = retry_config.get("jitter", True)
        
        last_error = None
        
        for attempt in range(max_attempts):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                last_error = e
                
                if attempt < max_attempts - 1:  # Don't delay on last attempt
                    delay = min(
                        base_delay * (exponential_base ** attempt),
                        max_delay
                    )
                    
                    # Add jitter to prevent thundering herd
                    if use_jitter:
                        import random
                        delay *= (0.5 + random.random() * 0.5)
                    
                    logger.info(f"Retrying {service_name} in {delay:.2f}s (attempt {attempt + 1}/{max_attempts})")
                    await asyncio.sleep(delay)
        
        raise last_error


class ConversationRecoveryManager:
    """Manages conversation state recovery and flow restoration."""
    
    def __init__(self, max_checkpoints: int = 10):
        self.max_checkpoints = max_checkpoints
        self.checkpoints = defaultdict(lambda: deque(maxlen=max_checkpoints))
        self.recovery_strategies = {}
        
        # Default recovery strategies
        self.register_recovery_strategy("intent_classification_failed", self._recover_intent_classification)
        self.register_recovery_strategy("handler_crashed", self._recover_handler_crash)
        self.register_recovery_strategy("memory_lost", self._recover_memory_loss)
        self.register_recovery_strategy("state_corrupted", self._recover_state_corruption)
    
    def register_recovery_strategy(self, scenario: str, strategy: Callable):
        """Register a recovery strategy for a specific scenario."""
        self.recovery_strategies[scenario] = strategy
    
    async def create_checkpoint(
        self,
        session_id: str,
        state: UnifiedBotState,
        handler: str,
        last_message: str,
        context: Dict[str, Any] = None
    ):
        """Create a conversation checkpoint."""
        checkpoint = ConversationCheckpoint(
            session_id=session_id,
            timestamp=datetime.utcnow(),
            state=dict(state),  # Deep copy
            handler=handler,
            last_message=last_message,
            context=context or {}
        )
        
        self.checkpoints[session_id].append(checkpoint)
        logger.debug(f"Created checkpoint for session {session_id}")
    
    async def recover_conversation(
        self,
        session_id: str,
        failure_scenario: str,
        current_state: Optional[UnifiedBotState] = None
    ) -> Optional[Dict[str, Any]]:
        """Recover conversation from failure scenario."""
        try:
            # Try specific recovery strategy first
            if failure_scenario in self.recovery_strategies:
                strategy = self.recovery_strategies[failure_scenario]
                recovery_result = await strategy(session_id, current_state)
                if recovery_result:
                    logger.info(f"Recovered conversation {session_id} using strategy {failure_scenario}")
                    return recovery_result
            
            # Fall back to checkpoint recovery
            return await self._recover_from_checkpoint(session_id, current_state)
            
        except Exception as e:
            logger.error(f"Failed to recover conversation {session_id}: {e}")
            return None
    
    async def _recover_from_checkpoint(
        self,
        session_id: str,
        current_state: Optional[UnifiedBotState] = None
    ) -> Optional[Dict[str, Any]]:
        """Recover conversation from the most recent checkpoint."""
        if session_id not in self.checkpoints or not self.checkpoints[session_id]:
            logger.warning(f"No checkpoints available for session {session_id}")
            return None
        
        # Get the most recent checkpoint
        latest_checkpoint = self.checkpoints[session_id][-1]
        
        recovery_data = {
            "recovered_state": latest_checkpoint.state,
            "recovered_handler": latest_checkpoint.handler,
            "last_known_message": latest_checkpoint.last_message,
            "recovery_context": latest_checkpoint.context,
            "checkpoint_timestamp": latest_checkpoint.timestamp.isoformat(),
            "recovery_message": "I had a brief technical issue, but I'm back now. Let me continue helping you."
        }
        
        logger.info(f"Recovered session {session_id} from checkpoint at {latest_checkpoint.timestamp}")
        return recovery_data
    
    async def _recover_intent_classification(
        self,
        session_id: str,
        current_state: Optional[UnifiedBotState] = None
    ) -> Optional[Dict[str, Any]]:
        """Recover from intent classification failure."""
        return {
            "recovery_action": "fallback_to_general_handler",
            "recovery_message": "I'm not sure I understood that correctly. Could you please rephrase your request?",
            "suggested_handler": "support_handler",
            "context": {"recovery_reason": "intent_classification_failed"}
        }
    
    async def _recover_handler_crash(
        self,
        session_id: str,
        current_state: Optional[UnifiedBotState] = None
    ) -> Optional[Dict[str, Any]]:
        """Recover from handler crash."""
        return {
            "recovery_action": "switch_to_fallback_handler",
            "recovery_message": "I encountered a technical issue. Let me try a different approach to help you.",
            "suggested_handler": "support_handler",
            "context": {"recovery_reason": "handler_crashed"}
        }
    
    async def _recover_memory_loss(
        self,
        session_id: str,
        current_state: Optional[UnifiedBotState] = None
    ) -> Optional[Dict[str, Any]]:
        """Recover from memory loss."""
        return {
            "recovery_action": "acknowledge_memory_loss",
            "recovery_message": "I'm sorry, I seem to have lost track of our conversation. Could you please remind me what you were looking for?",
            "suggested_handler": "intent_router",
            "context": {"recovery_reason": "memory_lost", "request_context_refresh": True}
        }
    
    async def _recover_state_corruption(
        self,
        session_id: str,
        current_state: Optional[UnifiedBotState] = None
    ) -> Optional[Dict[str, Any]]:
        """Recover from state corruption."""
        return {
            "recovery_action": "reset_to_clean_state",
            "recovery_message": "I need to start fresh due to a technical issue. How can I help you today?",
            "suggested_handler": "intent_router",
            "context": {"recovery_reason": "state_corrupted", "clean_slate": True}
        }


class ServiceHealthMonitor:
    """Monitors service health and triggers recovery actions."""
    
    def __init__(self, check_interval: int = 30):
        self.check_interval = check_interval
        self.services = {}
        self.health_checks = {}
        self.monitoring_active = False
        self.recovery_callbacks = defaultdict(list)
    
    def register_service(
        self,
        service_name: str,
        health_check: Callable,
        recovery_callback: Optional[Callable] = None
    ):
        """Register a service for health monitoring."""
        self.services[service_name] = ServiceHealth(
            name=service_name,
            status=ServiceStatus.UNKNOWN,
            last_check=datetime.utcnow()
        )
        self.health_checks[service_name] = health_check
        
        if recovery_callback:
            self.recovery_callbacks[service_name].append(recovery_callback)
    
    def register_recovery_callback(self, service_name: str, callback: Callable):
        """Register a recovery callback for a service."""
        self.recovery_callbacks[service_name].append(callback)
    
    async def start_monitoring(self):
        """Start health monitoring loop."""
        self.monitoring_active = True
        logger.info("Starting service health monitoring")
        
        while self.monitoring_active:
            try:
                await self._check_all_services()
                await asyncio.sleep(self.check_interval)
            except Exception as e:
                logger.error(f"Error in health monitoring loop: {e}")
                await asyncio.sleep(self.check_interval)
    
    def stop_monitoring(self):
        """Stop health monitoring."""
        self.monitoring_active = False
        logger.info("Stopped service health monitoring")
    
    async def _check_all_services(self):
        """Check health of all registered services."""
        for service_name in self.services:
            await self._check_service_health(service_name)
    
    async def _check_service_health(self, service_name: str):
        """Check health of a specific service."""
        if service_name not in self.health_checks:
            return
        
        service_health = self.services[service_name]
        health_check = self.health_checks[service_name]
        
        try:
            start_time = datetime.utcnow()
            is_healthy = await health_check()
            response_time = (datetime.utcnow() - start_time).total_seconds()
            
            # Update health status
            service_health.last_check = datetime.utcnow()
            service_health.response_time = response_time
            
            if is_healthy:
                service_health.success_count += 1
                previous_status = service_health.status
                service_health.status = ServiceStatus.HEALTHY
                
                # Reset error count on successful check
                if service_health.error_count > 0:
                    service_health.error_count = 0
                    service_health.recovery_attempts = 0
                
                # Log recovery if service was previously unhealthy
                if previous_status in [ServiceStatus.UNHEALTHY, ServiceStatus.DEGRADED]:
                    logger.info(f"Service {service_name} recovered")
            else:
                service_health.error_count += 1
                service_health.status = ServiceStatus.DEGRADED
                
                # Trigger recovery if error count exceeds threshold
                if service_health.error_count >= 3:
                    service_health.status = ServiceStatus.UNHEALTHY
                    await self._trigger_recovery(service_name)
                
        except Exception as e:
            service_health.error_count += 1
            service_health.last_error = str(e)
            service_health.last_check = datetime.utcnow()
            service_health.status = ServiceStatus.UNHEALTHY
            
            logger.error(f"Health check failed for {service_name}: {e}")
            await self._trigger_recovery(service_name)
    
    async def _trigger_recovery(self, service_name: str):
        """Trigger recovery actions for an unhealthy service."""
        service_health = self.services[service_name]
        service_health.recovery_attempts += 1
        
        logger.warning(f"Triggering recovery for {service_name} (attempt {service_health.recovery_attempts})")
        
        # Execute recovery callbacks
        for callback in self.recovery_callbacks[service_name]:
            try:
                await callback(service_name, service_health)
            except Exception as e:
                logger.error(f"Recovery callback failed for {service_name}: {e}")
    
    def get_service_status(self, service_name: str) -> Optional[ServiceHealth]:
        """Get current status of a service."""
        return self.services.get(service_name)
    
    def get_all_service_status(self) -> Dict[str, ServiceHealth]:
        """Get status of all services."""
        return dict(self.services)


class SystemRecoveryManager:
    """Main system recovery manager coordinating all recovery mechanisms."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.api_failure_handler = APIFailureHandler(config.get("api_recovery", {}))
        self.conversation_recovery = ConversationRecoveryManager(
            max_checkpoints=config.get("max_checkpoints", 10)
        )
        self.health_monitor = ServiceHealthMonitor(
            check_interval=config.get("health_check_interval", 30)
        )
        
        self.recovery_stats = {
            "total_recoveries": 0,
            "successful_recoveries": 0,
            "failed_recoveries": 0,
            "recovery_by_type": defaultdict(int)
        }
        
        self.setup_default_services()
    
    def setup_default_services(self):
        """Setup default service monitoring and recovery."""
        # Register common services
        services_config = self.config.get("services", {})
        
        for service_name, service_config in services_config.items():
            # Register circuit breaker
            self.api_failure_handler.register_circuit_breaker(
                service_name,
                failure_threshold=service_config.get("failure_threshold", 5),
                recovery_timeout=service_config.get("recovery_timeout", 60)
            )
            
            # Register health check if provided
            if "health_check_url" in service_config:
                health_check = self._create_http_health_check(service_config["health_check_url"])
                self.health_monitor.register_service(service_name, health_check)
    
    def _create_http_health_check(self, url: str) -> Callable:
        """Create HTTP health check function."""
        async def health_check():
            try:
                import httpx
                async with httpx.AsyncClient(timeout=5.0) as client:
                    response = await client.get(url)
                    return response.status_code == 200
            except Exception:
                return False
        
        return health_check
    
    async def initialize(self):
        """Initialize the recovery manager."""
        # Start health monitoring
        asyncio.create_task(self.health_monitor.start_monitoring())
        logger.info("System recovery manager initialized")
    
    async def shutdown(self):
        """Shutdown the recovery manager."""
        self.health_monitor.stop_monitoring()
        logger.info("System recovery manager shutdown")
    
    async def handle_system_failure(
        self,
        failure_type: str,
        session_id: str,
        context: Dict[str, Any] = None
    ) -> Optional[Dict[str, Any]]:
        """Handle system failure with appropriate recovery strategy."""
        try:
            self.recovery_stats["total_recoveries"] += 1
            self.recovery_stats["recovery_by_type"][failure_type] += 1
            
            recovery_result = None
            
            # Try conversation recovery first
            if session_id:
                recovery_result = await self.conversation_recovery.recover_conversation(
                    session_id, failure_type, context
                )
            
            if recovery_result:
                self.recovery_stats["successful_recoveries"] += 1
                logger.info(f"Successfully recovered from {failure_type} for session {session_id}")
            else:
                self.recovery_stats["failed_recoveries"] += 1
                logger.warning(f"Failed to recover from {failure_type} for session {session_id}")
            
            return recovery_result
            
        except Exception as e:
            self.recovery_stats["failed_recoveries"] += 1
            logger.error(f"Recovery handling failed: {e}")
            return None
    
    async def create_conversation_checkpoint(
        self,
        session_id: str,
        state: UnifiedBotState,
        handler: str,
        last_message: str,
        context: Dict[str, Any] = None
    ):
        """Create a conversation checkpoint."""
        await self.conversation_recovery.create_checkpoint(
            session_id, state, handler, last_message, context
        )
    
    def get_recovery_stats(self) -> Dict[str, Any]:
        """Get recovery statistics."""
        return dict(self.recovery_stats)
    
    def get_system_health(self) -> Dict[str, Any]:
        """Get overall system health status."""
        service_statuses = self.health_monitor.get_all_service_status()
        
        healthy_count = sum(1 for s in service_statuses.values() if s.status == ServiceStatus.HEALTHY)
        total_count = len(service_statuses)
        
        overall_health = "healthy"
        if healthy_count == 0:
            overall_health = "critical"
        elif healthy_count < total_count * 0.5:
            overall_health = "unhealthy"
        elif healthy_count < total_count:
            overall_health = "degraded"
        
        return {
            "overall_health": overall_health,
            "healthy_services": healthy_count,
            "total_services": total_count,
            "service_details": {name: {
                "status": health.status.value,
                "error_count": health.error_count,
                "success_count": health.success_count,
                "response_time": health.response_time,
                "last_check": health.last_check.isoformat()
            } for name, health in service_statuses.items()},
            "recovery_stats": self.get_recovery_stats()
        }


# Global recovery manager instance
_recovery_manager: Optional[SystemRecoveryManager] = None


def get_recovery_manager() -> SystemRecoveryManager:
    """Get the global recovery manager instance."""
    global _recovery_manager
    if _recovery_manager is None:
        _recovery_manager = SystemRecoveryManager({})
    return _recovery_manager


async def initialize_recovery_manager(config: Dict[str, Any]) -> SystemRecoveryManager:
    """Initialize the global recovery manager."""
    global _recovery_manager
    _recovery_manager = SystemRecoveryManager(config)
    await _recovery_manager.initialize()
    return _recovery_manager