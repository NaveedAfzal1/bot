"""
Comprehensive logging and analytics system for the unified customer bot.

This module provides structured logging, conversation tracking, performance monitoring,
and privacy-compliant data retention for analysis and debugging purposes.
"""

import logging
import json
import hashlib
from typing import Dict, Any, List, Optional, Union
from datetime import datetime, timedelta
from enum import Enum
import asyncio
import os
from pathlib import Path

import structlog
from structlog.stdlib import LoggerFactory
from structlog.processors import JSONRenderer, TimeStamper, add_log_level, StackInfoRenderer
from structlog.contextvars import merge_contextvars


class LogLevel(Enum):
    """Log levels for structured logging."""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class EventType(Enum):
    """Types of events to log."""
    CONVERSATION_START = "conversation_start"
    CONVERSATION_END = "conversation_end"
    MESSAGE_RECEIVED = "message_received"
    MESSAGE_SENT = "message_sent"
    INTENT_CLASSIFIED = "intent_classified"
    HANDLER_SWITCHED = "handler_switched"
    ORDER_PLACED = "order_placed"
    FAQ_ANSWERED = "faq_answered"
    SUPPORT_ESCALATED = "support_escalated"
    ERROR_OCCURRED = "error_occurred"
    PERFORMANCE_METRIC = "performance_metric"
    SYSTEM_EVENT = "system_event"


class PrivacyLevel(Enum):
    """Privacy levels for data retention."""
    PUBLIC = "public"          # No PII, can be kept indefinitely
    INTERNAL = "internal"      # Business data, standard retention
    SENSITIVE = "sensitive"    # Contains PII, limited retention
    CONFIDENTIAL = "confidential"  # Highly sensitive, minimal retention


class ConversationLogger:
    """Handles conversation-specific logging with privacy compliance."""
    
    def __init__(self, log_directory: str = "logs", retention_days: int = 90):
        self.log_directory = Path(log_directory)
        self.retention_days = retention_days
        self.logger = structlog.get_logger("conversation")
        
        # Create log directories
        self.log_directory.mkdir(exist_ok=True)
        (self.log_directory / "conversations").mkdir(exist_ok=True)
        (self.log_directory / "analytics").mkdir(exist_ok=True)
        (self.log_directory / "errors").mkdir(exist_ok=True)
        
        # Privacy settings
        self.pii_fields = {
            "phone_number", "email", "address", "name", 
            "credit_card", "ssn", "user_id"
        }
        
        self.setup_structured_logging()
    
    def setup_structured_logging(self):
        """Configure structured logging with JSON output."""
        structlog.configure(
            processors=[
                merge_contextvars,
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                add_log_level,
                StackInfoRenderer(),
                TimeStamper(fmt="ISO"),
                JSONRenderer()
            ],
            context_class=dict,
            logger_factory=LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
    
    def sanitize_data(self, data: Dict[str, Any], privacy_level: PrivacyLevel) -> Dict[str, Any]:
        """Sanitize data based on privacy level."""
        if privacy_level == PrivacyLevel.PUBLIC:
            return data
        
        sanitized = data.copy()
        
        # Hash or remove PII fields
        for field in self.pii_fields:
            if field in sanitized:
                if privacy_level == PrivacyLevel.CONFIDENTIAL:
                    # Remove completely
                    del sanitized[field]
                else:
                    # Hash the value
                    value = str(sanitized[field])
                    sanitized[field] = hashlib.sha256(value.encode()).hexdigest()[:16]
        
        # Sanitize nested dictionaries
        for key, value in sanitized.items():
            if isinstance(value, dict):
                sanitized[key] = self.sanitize_data(value, privacy_level)
            elif isinstance(value, str) and len(value) > 1000:
                # Truncate very long strings
                sanitized[key] = value[:1000] + "..."
        
        return sanitized
    
    async def log_conversation_event(
        self,
        event_type: EventType,
        session_id: str,
        client_id: str,
        data: Dict[str, Any],
        privacy_level: PrivacyLevel = PrivacyLevel.INTERNAL,
        user_id: str = None
    ):
        """Log a conversation event with proper privacy handling."""
        try:
            # Sanitize data based on privacy level
            sanitized_data = self.sanitize_data(data, privacy_level)
            
            # Create log entry
            log_entry = {
                "event_type": event_type.value,
                "session_id": session_id,
                "client_id": client_id,
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "privacy_level": privacy_level.value,
                "data": sanitized_data
            }
            
            # Log to structured logger
            self.logger.info(
                f"Conversation event: {event_type.value}",
                **log_entry
            )
            
            # Save to conversation-specific file
            await self._save_conversation_log(session_id, log_entry)
            
        except Exception as e:
            self.logger.error(f"Failed to log conversation event: {e}")
    
    async def _save_conversation_log(self, session_id: str, log_entry: Dict[str, Any]):
        """Save log entry to conversation-specific file."""
        try:
            log_file = self.log_directory / "conversations" / f"{session_id}.jsonl"
            
            # Append to file
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry, default=str) + "\n")
                
        except Exception as e:
            self.logger.error(f"Failed to save conversation log: {e}")
    
    async def log_message(
        self,
        session_id: str,
        client_id: str,
        sender: str,
        content: str,
        message_type: str = "text",
        handler: str = None,
        metadata: Dict[str, Any] = None,
        user_id: str = None
    ):
        """Log a conversation message."""
        message_data = {
            "sender": sender,
            "content": content,
            "message_type": message_type,
            "handler": handler,
            "metadata": metadata or {}
        }
        
        event_type = EventType.MESSAGE_RECEIVED if sender == "user" else EventType.MESSAGE_SENT
        privacy_level = PrivacyLevel.SENSITIVE if sender == "user" else PrivacyLevel.INTERNAL
        
        await self.log_conversation_event(
            event_type, session_id, client_id, message_data, privacy_level, user_id
        )
    
    async def log_intent_classification(
        self,
        session_id: str,
        client_id: str,
        message: str,
        classified_intent: str,
        confidence: float,
        all_scores: Dict[str, float] = None,
        user_id: str = None
    ):
        """Log intent classification results."""
        classification_data = {
            "message": message,
            "classified_intent": classified_intent,
            "confidence": confidence,
            "all_scores": all_scores or {},
            "processing_time": datetime.utcnow().isoformat()
        }
        
        await self.log_conversation_event(
            EventType.INTENT_CLASSIFIED,
            session_id,
            client_id,
            classification_data,
            PrivacyLevel.SENSITIVE,
            user_id
        )
    
    async def log_handler_switch(
        self,
        session_id: str,
        client_id: str,
        from_handler: str,
        to_handler: str,
        reason: str,
        user_id: str = None
    ):
        """Log handler switching events."""
        switch_data = {
            "from_handler": from_handler,
            "to_handler": to_handler,
            "reason": reason,
            "switch_time": datetime.utcnow().isoformat()
        }
        
        await self.log_conversation_event(
            EventType.HANDLER_SWITCHED,
            session_id,
            client_id,
            switch_data,
            PrivacyLevel.INTERNAL,
            user_id
        )
    
    async def log_order_event(
        self,
        session_id: str,
        client_id: str,
        order_data: Dict[str, Any],
        event_type: str = "placed",
        user_id: str = None
    ):
        """Log order-related events."""
        # Remove sensitive payment information
        sanitized_order = order_data.copy()
        if "payment_info" in sanitized_order:
            payment = sanitized_order["payment_info"]
            if "card_number" in payment:
                payment["card_number"] = "****" + payment["card_number"][-4:]
        
        order_log_data = {
            "event_type": event_type,
            "order": sanitized_order,
            "order_time": datetime.utcnow().isoformat()
        }
        
        await self.log_conversation_event(
            EventType.ORDER_PLACED,
            session_id,
            client_id,
            order_log_data,
            PrivacyLevel.INTERNAL,
            user_id
        )
    
    async def log_error(
        self,
        session_id: str,
        client_id: str,
        error: Exception,
        context: Dict[str, Any] = None,
        user_id: str = None
    ):
        """Log error events with context."""
        error_data = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "context": context or {},
            "error_time": datetime.utcnow().isoformat()
        }
        
        await self.log_conversation_event(
            EventType.ERROR_OCCURRED,
            session_id,
            client_id,
            error_data,
            PrivacyLevel.INTERNAL,
            user_id
        )
        
        # Also save to error log
        await self._save_error_log(error_data)
    
    async def _save_error_log(self, error_data: Dict[str, Any]):
        """Save error to dedicated error log."""
        try:
            error_file = self.log_directory / "errors" / f"errors_{datetime.utcnow().strftime('%Y%m%d')}.jsonl"
            
            with open(error_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(error_data, default=str) + "\n")
                
        except Exception as e:
            self.logger.error(f"Failed to save error log: {e}")
    
    async def get_conversation_logs(
        self,
        session_id: str,
        event_types: List[EventType] = None
    ) -> List[Dict[str, Any]]:
        """Retrieve conversation logs for a session."""
        try:
            log_file = self.log_directory / "conversations" / f"{session_id}.jsonl"
            
            if not log_file.exists():
                return []
            
            logs = []
            with open(log_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        log_entry = json.loads(line.strip())
                        
                        # Filter by event types if specified
                        if event_types:
                            event_type_values = [et.value for et in event_types]
                            if log_entry.get("event_type") not in event_type_values:
                                continue
                        
                        logs.append(log_entry)
                    except json.JSONDecodeError:
                        continue
            
            return logs
            
        except Exception as e:
            self.logger.error(f"Failed to retrieve conversation logs: {e}")
            return []
    
    async def cleanup_old_logs(self, days_to_keep: int = None) -> Dict[str, int]:
        """Clean up old logs based on retention policy."""
        try:
            days_to_keep = days_to_keep or self.retention_days
            cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)
            
            cleanup_stats = {
                "conversations_cleaned": 0,
                "errors_cleaned": 0,
                "analytics_cleaned": 0
            }
            
            # Clean conversation logs
            conv_dir = self.log_directory / "conversations"
            if conv_dir.exists():
                for log_file in conv_dir.glob("*.jsonl"):
                    if log_file.stat().st_mtime < cutoff_date.timestamp():
                        log_file.unlink()
                        cleanup_stats["conversations_cleaned"] += 1
            
            # Clean error logs
            error_dir = self.log_directory / "errors"
            if error_dir.exists():
                for log_file in error_dir.glob("*.jsonl"):
                    if log_file.stat().st_mtime < cutoff_date.timestamp():
                        log_file.unlink()
                        cleanup_stats["errors_cleaned"] += 1
            
            # Clean analytics logs
            analytics_dir = self.log_directory / "analytics"
            if analytics_dir.exists():
                for log_file in analytics_dir.glob("*.jsonl"):
                    if log_file.stat().st_mtime < cutoff_date.timestamp():
                        log_file.unlink()
                        cleanup_stats["analytics_cleaned"] += 1
            
            self.logger.info(f"Log cleanup completed", **cleanup_stats)
            return cleanup_stats
            
        except Exception as e:
            self.logger.error(f"Failed to cleanup old logs: {e}")
            return {"error": str(e)}


class PerformanceLogger:
    """Handles performance monitoring and metrics logging."""
    
    def __init__(self, conversation_logger: ConversationLogger):
        self.conversation_logger = conversation_logger
        self.logger = structlog.get_logger("performance")
        self.active_timers = {}
    
    async def start_timer(self, session_id: str, operation: str) -> str:
        """Start a performance timer."""
        timer_id = f"{session_id}_{operation}_{datetime.utcnow().timestamp()}"
        self.active_timers[timer_id] = {
            "session_id": session_id,
            "operation": operation,
            "start_time": datetime.utcnow(),
            "start_timestamp": datetime.utcnow().timestamp()
        }
        return timer_id
    
    async def end_timer(
        self,
        timer_id: str,
        client_id: str,
        success: bool = True,
        metadata: Dict[str, Any] = None
    ):
        """End a performance timer and log the metric."""
        if timer_id not in self.active_timers:
            return
        
        timer_data = self.active_timers.pop(timer_id)
        end_time = datetime.utcnow()
        duration = (end_time - timer_data["start_time"]).total_seconds()
        
        performance_data = {
            "operation": timer_data["operation"],
            "duration_seconds": duration,
            "success": success,
            "start_time": timer_data["start_time"].isoformat(),
            "end_time": end_time.isoformat(),
            "metadata": metadata or {}
        }
        
        await self.conversation_logger.log_conversation_event(
            EventType.PERFORMANCE_METRIC,
            timer_data["session_id"],
            client_id,
            performance_data,
            PrivacyLevel.INTERNAL
        )
        
        self.logger.info(
            f"Performance metric: {timer_data['operation']}",
            duration=duration,
            success=success,
            **performance_data
        )
    
    async def log_response_time(
        self,
        session_id: str,
        client_id: str,
        handler: str,
        response_time: float,
        success: bool = True
    ):
        """Log handler response time."""
        performance_data = {
            "operation": f"{handler}_response",
            "response_time_seconds": response_time,
            "handler": handler,
            "success": success,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.conversation_logger.log_conversation_event(
            EventType.PERFORMANCE_METRIC,
            session_id,
            client_id,
            performance_data,
            PrivacyLevel.INTERNAL
        )


class SystemLogger:
    """Handles system-level logging and monitoring."""
    
    def __init__(self, conversation_logger: ConversationLogger):
        self.conversation_logger = conversation_logger
        self.logger = structlog.get_logger("system")
    
    async def log_system_startup(self, config: Dict[str, Any]):
        """Log system startup event."""
        startup_data = {
            "event": "system_startup",
            "config": config,
            "startup_time": datetime.utcnow().isoformat()
        }
        
        await self.conversation_logger.log_conversation_event(
            EventType.SYSTEM_EVENT,
            "system",
            "system",
            startup_data,
            PrivacyLevel.INTERNAL
        )
        
        self.logger.info("System startup", **startup_data)
    
    async def log_system_shutdown(self, reason: str = "normal"):
        """Log system shutdown event."""
        shutdown_data = {
            "event": "system_shutdown",
            "reason": reason,
            "shutdown_time": datetime.utcnow().isoformat()
        }
        
        await self.conversation_logger.log_conversation_event(
            EventType.SYSTEM_EVENT,
            "system",
            "system",
            shutdown_data,
            PrivacyLevel.INTERNAL
        )
        
        self.logger.info("System shutdown", **shutdown_data)
    
    async def log_configuration_change(
        self,
        client_id: str,
        changes: Dict[str, Any],
        changed_by: str = "system"
    ):
        """Log configuration changes."""
        config_data = {
            "event": "configuration_change",
            "client_id": client_id,
            "changes": changes,
            "changed_by": changed_by,
            "change_time": datetime.utcnow().isoformat()
        }
        
        await self.conversation_logger.log_conversation_event(
            EventType.SYSTEM_EVENT,
            "system",
            client_id,
            config_data,
            PrivacyLevel.INTERNAL
        )
        
        self.logger.info("Configuration change", **config_data)


class LoggingManager:
    """Central logging manager that coordinates all logging components."""
    
    def __init__(self, log_directory: str = "logs", retention_days: int = 90):
        self.conversation_logger = ConversationLogger(log_directory, retention_days)
        self.performance_logger = PerformanceLogger(self.conversation_logger)
        self.system_logger = SystemLogger(self.conversation_logger)
        
        self.initialized = False
    
    async def initialize(self):
        """Initialize the logging system."""
        self.initialized = True
        
        # Log system startup
        await self.system_logger.log_system_startup({
            "log_directory": str(self.conversation_logger.log_directory),
            "retention_days": self.conversation_logger.retention_days,
            "privacy_enabled": True
        })
    
    async def cleanup_and_shutdown(self):
        """Clean up and shutdown logging system."""
        if self.initialized:
            await self.system_logger.log_system_shutdown()
            await self.conversation_logger.cleanup_old_logs()
    
    def get_conversation_logger(self) -> ConversationLogger:
        """Get the conversation logger."""
        return self.conversation_logger
    
    def get_performance_logger(self) -> PerformanceLogger:
        """Get the performance logger."""
        return self.performance_logger
    
    def get_system_logger(self) -> SystemLogger:
        """Get the system logger."""
        return self.system_logger


# Global logging manager instance
_logging_manager: Optional[LoggingManager] = None


def get_logging_manager() -> LoggingManager:
    """Get the global logging manager instance."""
    global _logging_manager
    if _logging_manager is None:
        _logging_manager = LoggingManager()
    return _logging_manager


async def initialize_logging(log_directory: str = "logs", retention_days: int = 90):
    """Initialize the global logging system."""
    global _logging_manager
    _logging_manager = LoggingManager(log_directory, retention_days)
    await _logging_manager.initialize()
    return _logging_manager