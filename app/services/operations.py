"""
Operational management features for the unified customer bot.

This module provides graceful shutdown, maintenance mode, service management,
system status monitoring, and operational control capabilities.
"""

import logging
import asyncio
import signal
import os
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path

from ..services.logging_system import get_logging_manager, EventType
from ..services.monitoring import get_health_check_manager, get_metrics_collector
from ..services.recovery_manager import get_recovery_manager

logger = logging.getLogger(__name__)


class ServiceState(Enum):
    """Service operational states."""
    STARTING = "starting"
    RUNNING = "running"
    MAINTENANCE = "maintenance"
    SHUTTING_DOWN = "shutting_down"
    STOPPED = "stopped"
    ERROR = "error"


class MaintenanceMode(Enum):
    """Maintenance mode types."""
    NONE = "none"
    READ_ONLY = "read_only"
    EMERGENCY = "emergency"
    SCHEDULED = "scheduled"


@dataclass
class ServiceInfo:
    """Service information."""
    name: str
    state: ServiceState
    started_at: datetime
    version: str
    pid: int
    uptime: float
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MaintenanceWindow:
    """Maintenance window configuration."""
    start_time: datetime
    end_time: datetime
    mode: MaintenanceMode
    reason: str
    notify_users: bool = True
    allow_existing_sessions: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


class GracefulShutdownManager:
    """Manages graceful shutdown of the application."""
    
    def __init__(self, shutdown_timeout: int = 30):
        self.shutdown_timeout = shutdown_timeout
        self.shutdown_handlers = []
        self.shutdown_in_progress = False
        self.shutdown_start_time = None
        
        # Register signal handlers
        self._register_signal_handlers()
    
    def _register_signal_handlers(self):
        """Register signal handlers for graceful shutdown."""
        try:
            signal.signal(signal.SIGTERM, self._signal_handler)
            signal.signal(signal.SIGINT, self._signal_handler)
            
            # Windows doesn't have SIGHUP
            if hasattr(signal, 'SIGHUP'):
                signal.signal(signal.SIGHUP, self._signal_handler)
                
        except Exception as e:
            logger.error(f"Failed to register signal handlers: {e}")
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals."""
        signal_name = signal.Signals(signum).name
        logger.info(f"Received {signal_name} signal, initiating graceful shutdown")
        
        # Create shutdown task
        asyncio.create_task(self.shutdown())
    
    def register_shutdown_handler(self, handler: Callable, priority: int = 0):
        """Register a shutdown handler with priority (higher priority runs first)."""
        self.shutdown_handlers.append((priority, handler))
        self.shutdown_handlers.sort(key=lambda x: x[0], reverse=True)
        logger.info(f"Registered shutdown handler with priority {priority}")
    
    async def shutdown(self, reason: str = "Signal received"):
        """Perform graceful shutdown."""
        if self.shutdown_in_progress:
            logger.warning("Shutdown already in progress")
            return
        
        self.shutdown_in_progress = True
        self.shutdown_start_time = datetime.utcnow()
        
        logger.info(f"Starting graceful shutdown: {reason}")
        
        # Log shutdown event
        logging_manager = get_logging_manager()
        system_logger = logging_manager.get_system_logger()
        
        await system_logger.log_system_shutdown(reason)
        
        try:
            # Execute shutdown handlers in priority order
            for priority, handler in self.shutdown_handlers:
                try:
                    logger.info(f"Executing shutdown handler (priority {priority})")
                    
                    if asyncio.iscoroutinefunction(handler):
                        await asyncio.wait_for(handler(), timeout=10)
                    else:
                        handler()
                        
                except asyncio.TimeoutError:
                    logger.error(f"Shutdown handler timed out (priority {priority})")
                except Exception as e:
                    logger.error(f"Shutdown handler failed (priority {priority}): {e}")
            
            # Final cleanup
            await self._final_cleanup()
            
            shutdown_duration = (datetime.utcnow() - self.shutdown_start_time).total_seconds()
            logger.info(f"Graceful shutdown completed in {shutdown_duration:.2f}s")
            
        except Exception as e:
            logger.error(f"Error during graceful shutdown: {e}")
        
        finally:
            # Force exit if needed
            if shutdown_duration > self.shutdown_timeout:
                logger.warning("Shutdown timeout exceeded, forcing exit")
                os._exit(1)
    
    async def _final_cleanup(self):
        """Perform final cleanup operations."""
        try:
            # Stop monitoring
            from ..services.monitoring import shutdown_monitoring
            await shutdown_monitoring()
            
            # Close external systems
            from ..integrations.external_systems import get_external_systems_manager
            external_systems = get_external_systems_manager()
            await external_systems.shutdown()
            
            # Close memory manager
            from ..services.memory_manager import get_memory_manager
            memory_manager = get_memory_manager()
            await memory_manager.close()
            
            # Final log cleanup
            logging_manager = get_logging_manager()
            await logging_manager.cleanup_and_shutdown()
            
        except Exception as e:
            logger.error(f"Error in final cleanup: {e}")


class MaintenanceModeManager:
    """Manages maintenance mode operations."""
    
    def __init__(self):
        self.current_mode = MaintenanceMode.NONE
        self.maintenance_window = None
        self.maintenance_message = "System is currently under maintenance. Please try again later."
        self.scheduled_windows = []
        
        # Load maintenance configuration
        self._load_maintenance_config()
    
    def _load_maintenance_config(self):
        """Load maintenance configuration from file."""
        try:
            config_path = Path(".kiro/maintenance.json")
            if config_path.exists():
                with open(config_path, 'r') as f:
                    config = json.load(f)
                
                self.maintenance_message = config.get("message", self.maintenance_message)
                
                # Load scheduled windows
                for window_data in config.get("scheduled_windows", []):
                    window = MaintenanceWindow(
                        start_time=datetime.fromisoformat(window_data["start_time"]),
                        end_time=datetime.fromisoformat(window_data["end_time"]),
                        mode=MaintenanceMode(window_data["mode"]),
                        reason=window_data["reason"],
                        notify_users=window_data.get("notify_users", True),
                        allow_existing_sessions=window_data.get("allow_existing_sessions", True)
                    )
                    self.scheduled_windows.append(window)
                
                logger.info("Loaded maintenance configuration")
                
        except Exception as e:
            logger.error(f"Failed to load maintenance configuration: {e}")
    
    def _save_maintenance_config(self):
        """Save maintenance configuration to file."""
        try:
            config_path = Path(".kiro/maintenance.json")
            config_path.parent.mkdir(parents=True, exist_ok=True)
            
            config = {
                "message": self.maintenance_message,
                "scheduled_windows": [
                    {
                        "start_time": window.start_time.isoformat(),
                        "end_time": window.end_time.isoformat(),
                        "mode": window.mode.value,
                        "reason": window.reason,
                        "notify_users": window.notify_users,
                        "allow_existing_sessions": window.allow_existing_sessions
                    }
                    for window in self.scheduled_windows
                ]
            }
            
            with open(config_path, 'w') as f:
                json.dump(config, f, indent=2)
                
            logger.info("Saved maintenance configuration")
            
        except Exception as e:
            logger.error(f"Failed to save maintenance configuration: {e}")
    
    async def enable_maintenance_mode(
        self,
        mode: MaintenanceMode,
        reason: str,
        duration_minutes: Optional[int] = None,
        message: str = None
    ):
        """Enable maintenance mode."""
        self.current_mode = mode
        
        if message:
            self.maintenance_message = message
        
        # Create maintenance window
        start_time = datetime.utcnow()
        end_time = start_time + timedelta(minutes=duration_minutes) if duration_minutes else None
        
        self.maintenance_window = MaintenanceWindow(
            start_time=start_time,
            end_time=end_time,
            mode=mode,
            reason=reason
        )
        
        # Log maintenance mode activation
        logging_manager = get_logging_manager()
        system_logger = logging_manager.get_system_logger()
        
        await system_logger.log_configuration_change(
            "system",
            {
                "maintenance_mode": mode.value,
                "reason": reason,
                "duration_minutes": duration_minutes
            },
            "system"
        )
        
        logger.info(f"Enabled maintenance mode: {mode.value} - {reason}")
    
    async def disable_maintenance_mode(self):
        """Disable maintenance mode."""
        previous_mode = self.current_mode
        self.current_mode = MaintenanceMode.NONE
        self.maintenance_window = None
        
        # Log maintenance mode deactivation
        logging_manager = get_logging_manager()
        system_logger = logging_manager.get_system_logger()
        
        await system_logger.log_configuration_change(
            "system",
            {"maintenance_mode": "none", "previous_mode": previous_mode.value},
            "system"
        )
        
        logger.info(f"Disabled maintenance mode (was: {previous_mode.value})")
    
    def schedule_maintenance_window(self, window: MaintenanceWindow):
        """Schedule a maintenance window."""
        self.scheduled_windows.append(window)
        self.scheduled_windows.sort(key=lambda w: w.start_time)
        self._save_maintenance_config()
        
        logger.info(f"Scheduled maintenance window: {window.start_time} - {window.end_time}")
    
    def cancel_scheduled_maintenance(self, window_id: int):
        """Cancel a scheduled maintenance window."""
        if 0 <= window_id < len(self.scheduled_windows):
            window = self.scheduled_windows.pop(window_id)
            self._save_maintenance_config()
            logger.info(f"Cancelled scheduled maintenance window: {window.start_time}")
            return True
        return False
    
    async def check_scheduled_maintenance(self):
        """Check if any scheduled maintenance should be activated."""
        now = datetime.utcnow()
        
        for window in self.scheduled_windows[:]:  # Copy list to allow modification
            if window.start_time <= now <= window.end_time:
                if self.current_mode == MaintenanceMode.NONE:
                    await self.enable_maintenance_mode(
                        window.mode,
                        f"Scheduled maintenance: {window.reason}"
                    )
            elif now > window.end_time:
                # Remove expired windows
                self.scheduled_windows.remove(window)
                self._save_maintenance_config()
                
                if self.current_mode != MaintenanceMode.NONE:
                    await self.disable_maintenance_mode()
    
    def is_maintenance_mode(self) -> bool:
        """Check if system is in maintenance mode."""
        return self.current_mode != MaintenanceMode.NONE
    
    def can_accept_requests(self, is_existing_session: bool = False) -> bool:
        """Check if system can accept requests based on maintenance mode."""
        if self.current_mode == MaintenanceMode.NONE:
            return True
        
        if self.current_mode == MaintenanceMode.READ_ONLY:
            return True  # Allow read operations
        
        if self.current_mode == MaintenanceMode.SCHEDULED:
            return is_existing_session and self.maintenance_window.allow_existing_sessions
        
        if self.current_mode == MaintenanceMode.EMERGENCY:
            return False
        
        return False
    
    def get_maintenance_response(self) -> Dict[str, Any]:
        """Get maintenance mode response for API requests."""
        if not self.is_maintenance_mode():
            return None
        
        response = {
            "maintenance": True,
            "mode": self.current_mode.value,
            "message": self.maintenance_message,
            "started_at": self.maintenance_window.start_time.isoformat() if self.maintenance_window else None
        }
        
        if self.maintenance_window and self.maintenance_window.end_time:
            response["estimated_end"] = self.maintenance_window.end_time.isoformat()
        
        return response


class ServiceManager:
    """Manages service lifecycle and status."""
    
    def __init__(self):
        self.service_info = ServiceInfo(
            name="unified-customer-bot",
            state=ServiceState.STARTING,
            started_at=datetime.utcnow(),
            version="1.0.0",  # Would come from config
            pid=os.getpid(),
            uptime=0.0
        )
        
        self.shutdown_manager = GracefulShutdownManager()
        self.maintenance_manager = MaintenanceModeManager()
        
        # Register shutdown handlers
        self._register_shutdown_handlers()
        
        # Start background tasks
        self.background_tasks = []
        self._start_background_tasks()
    
    def _register_shutdown_handlers(self):
        """Register shutdown handlers in priority order."""
        # High priority: Stop accepting new requests
        self.shutdown_manager.register_shutdown_handler(
            self._stop_accepting_requests, priority=100
        )
        
        # Medium priority: Complete existing requests
        self.shutdown_manager.register_shutdown_handler(
            self._complete_existing_requests, priority=50
        )
        
        # Low priority: Cleanup resources
        self.shutdown_manager.register_shutdown_handler(
            self._cleanup_resources, priority=10
        )
    
    def _start_background_tasks(self):
        """Start background maintenance tasks."""
        # Maintenance window checker
        task = asyncio.create_task(self._maintenance_checker_loop())
        self.background_tasks.append(task)
        
        # Service status updater
        task = asyncio.create_task(self._status_updater_loop())
        self.background_tasks.append(task)
    
    async def _maintenance_checker_loop(self):
        """Background task to check scheduled maintenance."""
        while self.service_info.state not in [ServiceState.SHUTTING_DOWN, ServiceState.STOPPED]:
            try:
                await self.maintenance_manager.check_scheduled_maintenance()
                await asyncio.sleep(60)  # Check every minute
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Maintenance checker error: {e}")
                await asyncio.sleep(60)
    
    async def _status_updater_loop(self):
        """Background task to update service status."""
        while self.service_info.state not in [ServiceState.SHUTTING_DOWN, ServiceState.STOPPED]:
            try:
                self._update_service_status()
                await asyncio.sleep(30)  # Update every 30 seconds
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Status updater error: {e}")
                await asyncio.sleep(30)
    
    def _update_service_status(self):
        """Update service status information."""
        self.service_info.uptime = (datetime.utcnow() - self.service_info.started_at).total_seconds()
        
        # Update metadata
        health_manager = get_health_check_manager()
        health_status = health_manager.get_health_status()
        
        self.service_info.metadata.update({
            "health_status": health_status["status"],
            "maintenance_mode": self.maintenance_manager.current_mode.value,
            "active_checks": len(health_status["checks"]),
            "last_updated": datetime.utcnow().isoformat()
        })
    
    async def start_service(self):
        """Start the service."""
        self.service_info.state = ServiceState.RUNNING
        
        # Log service startup
        logging_manager = get_logging_manager()
        system_logger = logging_manager.get_system_logger()
        
        await system_logger.log_system_startup({
            "service_name": self.service_info.name,
            "version": self.service_info.version,
            "pid": self.service_info.pid,
            "started_at": self.service_info.started_at.isoformat()
        })
        
        logger.info(f"Service started: {self.service_info.name} v{self.service_info.version}")
    
    async def _stop_accepting_requests(self):
        """Stop accepting new requests."""
        self.service_info.state = ServiceState.SHUTTING_DOWN
        logger.info("Stopped accepting new requests")
    
    async def _complete_existing_requests(self):
        """Wait for existing requests to complete."""
        # This would integrate with the actual request handling system
        # For now, just wait a bit
        await asyncio.sleep(5)
        logger.info("Completed existing requests")
    
    async def _cleanup_resources(self):
        """Cleanup service resources."""
        # Cancel background tasks
        for task in self.background_tasks:
            task.cancel()
        
        await asyncio.gather(*self.background_tasks, return_exceptions=True)
        
        self.service_info.state = ServiceState.STOPPED
        logger.info("Cleaned up service resources")
    
    def get_service_status(self) -> Dict[str, Any]:
        """Get current service status."""
        self._update_service_status()
        
        return {
            "name": self.service_info.name,
            "state": self.service_info.state.value,
            "version": self.service_info.version,
            "pid": self.service_info.pid,
            "started_at": self.service_info.started_at.isoformat(),
            "uptime": self.service_info.uptime,
            "maintenance": self.maintenance_manager.get_maintenance_response(),
            "metadata": self.service_info.metadata
        }
    
    def get_maintenance_manager(self) -> MaintenanceModeManager:
        """Get maintenance manager."""
        return self.maintenance_manager
    
    def get_shutdown_manager(self) -> GracefulShutdownManager:
        """Get shutdown manager."""
        return self.shutdown_manager


# Global service manager instance
_service_manager: Optional[ServiceManager] = None


def get_service_manager() -> ServiceManager:
    """Get the global service manager."""
    global _service_manager
    if _service_manager is None:
        _service_manager = ServiceManager()
    return _service_manager


async def initialize_operations():
    """Initialize operational management."""
    service_manager = get_service_manager()
    await service_manager.start_service()
    logger.info("Operational management initialized")


async def shutdown_operations():
    """Shutdown operational management."""
    service_manager = get_service_manager()
    await service_manager.shutdown_manager.shutdown("Application shutdown")
    logger.info("Operational management shutdown")