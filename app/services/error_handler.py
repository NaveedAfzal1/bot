"""
Comprehensive error handling and edge case management for the unified customer bot.

This module provides robust error handling, business logic validation,
graceful degradation, and recovery mechanisms for various failure scenarios.
"""

import logging
import json
from typing import Dict, Any, List, Optional, Union, Callable
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass
import asyncio
import traceback
from functools import wraps

from ..services.logging_system import get_logging_manager, EventType
from ..core.types import UnifiedBotState

logger = logging.getLogger(__name__)


class ErrorSeverity(Enum):
    """Error severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ErrorCategory(Enum):
    """Categories of errors."""
    BUSINESS_LOGIC = "business_logic"
    SYSTEM_ERROR = "system_error"
    VALIDATION_ERROR = "validation_error"
    EXTERNAL_API = "external_api"
    CONFIGURATION = "configuration"
    NETWORK = "network"
    TIMEOUT = "timeout"
    AUTHENTICATION = "authentication"
    RATE_LIMIT = "rate_limit"


@dataclass
class ErrorContext:
    """Context information for error handling."""
    session_id: str
    client_id: str
    user_id: Optional[str] = None
    handler: Optional[str] = None
    operation: Optional[str] = None
    request_data: Optional[Dict[str, Any]] = None
    timestamp: Optional[datetime] = None


@dataclass
class ErrorResponse:
    """Standardized error response."""
    error_code: str
    message: str
    user_message: str
    severity: ErrorSeverity
    category: ErrorCategory
    recoverable: bool
    suggested_action: Optional[str] = None
    retry_after: Optional[int] = None
    context: Optional[Dict[str, Any]] = None


class BusinessLogicError(Exception):
    """Custom exception for business logic errors."""
    
    def __init__(
        self, 
        message: str, 
        error_code: str = "BUSINESS_ERROR",
        user_message: str = None,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        recoverable: bool = True,
        context: Dict[str, Any] = None
    ):
        super().__init__(message)
        self.error_code = error_code
        self.user_message = user_message or "I encountered an issue processing your request."
        self.severity = severity
        self.recoverable = recoverable
        self.context = context or {}


class ValidationError(BusinessLogicError):
    """Custom exception for validation errors."""
    
    def __init__(self, message: str, field: str = None, **kwargs):
        super().__init__(message, error_code="VALIDATION_ERROR", **kwargs)
        self.field = field


class BusinessHoursValidator:
    """Validates business hours and scheduling constraints."""
    
    def __init__(self, config: Dict[str, Any]):
        self.business_hours = config.get("business_hours", {})
        self.timezone = config.get("timezone", "UTC")
        self.holiday_dates = set(config.get("holidays", []))
        self.special_hours = config.get("special_hours", {})
    
    def is_business_hours(self, check_time: datetime = None) -> bool:
        """Check if current time is within business hours."""
        if check_time is None:
            check_time = datetime.now()
        
        # Check if it's a holiday
        date_str = check_time.strftime("%Y-%m-%d")
        if date_str in self.holiday_dates:
            return False
        
        # Check special hours first
        if date_str in self.special_hours:
            hours = self.special_hours[date_str]
        else:
            # Get regular business hours for the day
            day_name = check_time.strftime("%A").lower()
            hours = self.business_hours.get(day_name)
        
        if not hours or hours.get("closed", False):
            return False
        
        current_time = check_time.time()
        open_time = datetime.strptime(hours["open"], "%H:%M").time()
        close_time = datetime.strptime(hours["close"], "%H:%M").time()
        
        return open_time <= current_time <= close_time
    
    def get_next_business_hours(self) -> Optional[datetime]:
        """Get the next time business will be open."""
        now = datetime.now()
        
        # Check next 7 days
        for days_ahead in range(1, 8):
            check_date = now + timedelta(days=days_ahead)
            date_str = check_date.strftime("%Y-%m-%d")
            
            # Skip holidays
            if date_str in self.holiday_dates:
                continue
            
            # Check special hours
            if date_str in self.special_hours:
                hours = self.special_hours[date_str]
            else:
                day_name = check_date.strftime("%A").lower()
                hours = self.business_hours.get(day_name)
            
            if hours and not hours.get("closed", False):
                open_time = datetime.strptime(hours["open"], "%H:%M").time()
                next_open = datetime.combine(check_date.date(), open_time)
                return next_open
        
        return None
    
    def validate_business_hours(self, operation: str = "general") -> None:
        """Validate that operation can be performed during business hours."""
        if not self.is_business_hours():
            next_open = self.get_next_business_hours()
            next_open_str = next_open.strftime("%A at %I:%M %p") if next_open else "soon"
            
            raise BusinessLogicError(
                f"Operation '{operation}' attempted outside business hours",
                error_code="OUTSIDE_BUSINESS_HOURS",
                user_message=f"We're currently closed. We'll be open again {next_open_str}. "
                           f"You can still browse our menu or leave a message!",
                severity=ErrorSeverity.LOW,
                recoverable=True,
                context={"next_open": next_open.isoformat() if next_open else None}
            )


class InventoryValidator:
    """Validates inventory and stock availability."""
    
    def __init__(self, menu_manager):
        self.menu_manager = menu_manager
        self.stock_cache = {}
        self.cache_ttl = 300  # 5 minutes
        self.last_cache_update = 0
    
    async def check_item_availability(self, item_id: str, quantity: int = 1) -> bool:
        """Check if item is available in requested quantity."""
        try:
            # Get current stock levels
            stock_info = await self._get_stock_info(item_id)
            
            if not stock_info:
                return False
            
            available_quantity = stock_info.get("available", 0)
            return available_quantity >= quantity
            
        except Exception as e:
            logger.error(f"Error checking item availability: {e}")
            # Assume available if we can't check (graceful degradation)
            return True
    
    async def validate_order_items(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Validate all items in an order and return availability status."""
        validation_results = []
        
        for item in items:
            item_id = item.get("id") or item.get("name")
            quantity = item.get("quantity", 1)
            
            try:
                is_available = await self.check_item_availability(item_id, quantity)
                
                result = {
                    "item": item,
                    "available": is_available,
                    "message": None
                }
                
                if not is_available:
                    stock_info = await self._get_stock_info(item_id)
                    available_qty = stock_info.get("available", 0) if stock_info else 0
                    
                    if available_qty == 0:
                        result["message"] = f"{item.get('name', item_id)} is currently out of stock."
                    else:
                        result["message"] = f"Only {available_qty} {item.get('name', item_id)} available (requested {quantity})."
                
                validation_results.append(result)
                
            except Exception as e:
                logger.error(f"Error validating item {item_id}: {e}")
                # Assume available on error
                validation_results.append({
                    "item": item,
                    "available": True,
                    "message": None
                })
        
        return validation_results
    
    async def _get_stock_info(self, item_id: str) -> Optional[Dict[str, Any]]:
        """Get stock information for an item."""
        # Check cache first
        now = datetime.now().timestamp()
        if (now - self.last_cache_update) < self.cache_ttl and item_id in self.stock_cache:
            return self.stock_cache[item_id]
        
        try:
            # In a real implementation, this would query an inventory system
            # For now, simulate stock levels
            menu_item = await self.menu_manager.get_item_by_id(item_id)
            if not menu_item:
                return None
            
            # Simulate stock levels (in real implementation, query inventory DB)
            import random
            stock_info = {
                "item_id": item_id,
                "available": random.randint(0, 50),
                "reserved": random.randint(0, 10),
                "last_updated": now
            }
            
            # Cache the result
            self.stock_cache[item_id] = stock_info
            self.last_cache_update = now
            
            return stock_info
            
        except Exception as e:
            logger.error(f"Error getting stock info for {item_id}: {e}")
            return None


class InputValidator:
    """Validates user inputs and request data."""
    
    @staticmethod
    def validate_phone_number(phone: str) -> str:
        """Validate and normalize phone number."""
        if not phone:
            raise ValidationError("Phone number is required", field="phone")
        
        # Remove all non-digit characters
        digits_only = ''.join(filter(str.isdigit, phone))
        
        if len(digits_only) < 10:
            raise ValidationError(
                "Phone number must be at least 10 digits",
                field="phone",
                user_message="Please provide a valid phone number with at least 10 digits."
            )
        
        if len(digits_only) == 10:
            # US number without country code
            return f"+1{digits_only}"
        elif len(digits_only) == 11 and digits_only.startswith('1'):
            # US number with country code
            return f"+{digits_only}"
        else:
            # International number
            return f"+{digits_only}"
    
    @staticmethod
    def validate_email(email: str) -> str:
        """Validate email address."""
        if not email:
            raise ValidationError("Email address is required", field="email")
        
        import re
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        
        if not re.match(email_pattern, email):
            raise ValidationError(
                "Invalid email format",
                field="email",
                user_message="Please provide a valid email address."
            )
        
        return email.lower().strip()
    
    @staticmethod
    def validate_address(address: Dict[str, Any]) -> Dict[str, Any]:
        """Validate delivery address."""
        required_fields = ["street", "city"]
        
        for field in required_fields:
            if not address.get(field):
                raise ValidationError(
                    f"Address {field} is required",
                    field=f"address.{field}",
                    user_message=f"Please provide a valid {field} for delivery."
                )
        
        # Validate street address length
        street = address.get("street", "").strip()
        if len(street) < 5:
            raise ValidationError(
                "Street address too short",
                field="address.street",
                user_message="Please provide a complete street address."
            )
        
        return {
            "street": street,
            "city": address.get("city", "").strip(),
            "state": address.get("state", "").strip(),
            "zip_code": address.get("zip_code", "").strip(),
            "apartment": address.get("apartment", "").strip()
        }
    
    @staticmethod
    def validate_order_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Validate order items structure."""
        if not items:
            raise ValidationError(
                "Order must contain at least one item",
                field="items",
                user_message="Please add at least one item to your order."
            )
        
        validated_items = []
        
        for i, item in enumerate(items):
            if not item.get("name"):
                raise ValidationError(
                    f"Item {i+1} missing name",
                    field=f"items[{i}].name",
                    user_message="Each item must have a name."
                )
            
            quantity = item.get("quantity", 1)
            if not isinstance(quantity, int) or quantity < 1:
                raise ValidationError(
                    f"Invalid quantity for {item.get('name')}",
                    field=f"items[{i}].quantity",
                    user_message="Item quantities must be positive numbers."
                )
            
            if quantity > 50:  # Reasonable limit
                raise ValidationError(
                    f"Quantity too high for {item.get('name')}",
                    field=f"items[{i}].quantity",
                    user_message="Please contact us directly for large orders (50+ items)."
                )
            
            validated_items.append({
                "name": item["name"],
                "quantity": quantity,
                "price": item.get("price", 0.0),
                "customizations": item.get("customizations", [])
            })
        
        return validated_items


class ErrorHandler:
    """Central error handler for the unified customer bot."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logging_manager = get_logging_manager()
        self.business_hours_validator = BusinessHoursValidator(config.get("business_hours", {}))
        self.retry_config = config.get("retry", {
            "max_attempts": 3,
            "base_delay": 1.0,
            "max_delay": 30.0,
            "exponential_base": 2.0
        })
        
        # Error message templates
        self.error_messages = {
            "OUTSIDE_BUSINESS_HOURS": "We're currently closed. We'll be back {next_open}!",
            "ITEM_OUT_OF_STOCK": "Sorry, {item_name} is currently out of stock.",
            "VALIDATION_ERROR": "Please check your information and try again.",
            "SYSTEM_ERROR": "I'm experiencing technical difficulties. Please try again in a moment.",
            "NETWORK_ERROR": "I'm having trouble connecting to our systems. Please try again.",
            "TIMEOUT_ERROR": "That's taking longer than expected. Let me try a different approach.",
            "RATE_LIMIT": "You're sending messages too quickly. Please wait a moment and try again.",
            "CONFIGURATION_ERROR": "There's a configuration issue. Please contact support.",
            "AUTHENTICATION_ERROR": "There was an authentication problem. Please try again."
        }
    
    async def handle_error(
        self,
        error: Exception,
        context: ErrorContext,
        fallback_handler: Optional[Callable] = None
    ) -> ErrorResponse:
        """Handle any error and return appropriate response."""
        try:
            # Log the error
            await self._log_error(error, context)
            
            # Determine error type and create response
            if isinstance(error, BusinessLogicError):
                response = await self._handle_business_logic_error(error, context)
            elif isinstance(error, ValidationError):
                response = await self._handle_validation_error(error, context)
            else:
                response = await self._handle_system_error(error, context)
            
            # Try fallback handler if available and error is recoverable
            if response.recoverable and fallback_handler:
                try:
                    fallback_result = await fallback_handler(error, context)
                    if fallback_result:
                        response.suggested_action = "Trying alternative approach..."
                        response.context = response.context or {}
                        response.context["fallback_used"] = True
                except Exception as fallback_error:
                    logger.error(f"Fallback handler failed: {fallback_error}")
            
            return response
            
        except Exception as handler_error:
            logger.critical(f"Error handler itself failed: {handler_error}")
            return ErrorResponse(
                error_code="HANDLER_ERROR",
                message="Error handler failed",
                user_message="I'm experiencing technical difficulties. Please try again later.",
                severity=ErrorSeverity.CRITICAL,
                category=ErrorCategory.SYSTEM_ERROR,
                recoverable=False
            )
    
    async def _handle_business_logic_error(
        self, 
        error: BusinessLogicError, 
        context: ErrorContext
    ) -> ErrorResponse:
        """Handle business logic errors."""
        return ErrorResponse(
            error_code=error.error_code,
            message=str(error),
            user_message=error.user_message,
            severity=error.severity,
            category=ErrorCategory.BUSINESS_LOGIC,
            recoverable=error.recoverable,
            context=error.context
        )
    
    async def _handle_validation_error(
        self, 
        error: ValidationError, 
        context: ErrorContext
    ) -> ErrorResponse:
        """Handle validation errors."""
        return ErrorResponse(
            error_code=error.error_code,
            message=str(error),
            user_message=error.user_message,
            severity=ErrorSeverity.LOW,
            category=ErrorCategory.VALIDATION_ERROR,
            recoverable=True,
            context={"field": getattr(error, "field", None)}
        )
    
    async def _handle_system_error(
        self, 
        error: Exception, 
        context: ErrorContext
    ) -> ErrorResponse:
        """Handle system/unexpected errors."""
        error_type = type(error).__name__
        
        # Categorize system errors
        if "timeout" in str(error).lower():
            category = ErrorCategory.TIMEOUT
            error_code = "TIMEOUT_ERROR"
            severity = ErrorSeverity.MEDIUM
            user_message = "That's taking longer than expected. Please try again."
        elif "connection" in str(error).lower() or "network" in str(error).lower():
            category = ErrorCategory.NETWORK
            error_code = "NETWORK_ERROR"
            severity = ErrorSeverity.HIGH
            user_message = "I'm having trouble connecting. Please try again in a moment."
        elif "rate limit" in str(error).lower():
            category = ErrorCategory.RATE_LIMIT
            error_code = "RATE_LIMIT"
            severity = ErrorSeverity.LOW
            user_message = "Please wait a moment before trying again."
        else:
            category = ErrorCategory.SYSTEM_ERROR
            error_code = "SYSTEM_ERROR"
            severity = ErrorSeverity.HIGH
            user_message = "I'm experiencing technical difficulties. Please try again."
        
        return ErrorResponse(
            error_code=error_code,
            message=str(error),
            user_message=user_message,
            severity=severity,
            category=category,
            recoverable=True,
            retry_after=30 if category == ErrorCategory.RATE_LIMIT else None
        )
    
    async def _log_error(self, error: Exception, context: ErrorContext):
        """Log error with context."""
        try:
            conv_logger = self.logging_manager.get_conversation_logger()
            
            error_data = {
                "error_type": type(error).__name__,
                "error_message": str(error),
                "traceback": traceback.format_exc(),
                "context": {
                    "handler": context.handler,
                    "operation": context.operation,
                    "request_data": context.request_data
                }
            }
            
            await conv_logger.log_error(
                context.session_id,
                context.client_id,
                error,
                error_data,
                context.user_id
            )
            
        except Exception as log_error:
            logger.error(f"Failed to log error: {log_error}")


def with_error_handling(
    error_handler: ErrorHandler,
    fallback_handler: Optional[Callable] = None,
    context_builder: Optional[Callable] = None
):
    """Decorator for automatic error handling."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                # Build context
                if context_builder:
                    context = context_builder(*args, **kwargs)
                else:
                    # Default context building
                    context = ErrorContext(
                        session_id=kwargs.get("session_id", "unknown"),
                        client_id=kwargs.get("client_id", "unknown"),
                        user_id=kwargs.get("user_id"),
                        handler=func.__name__,
                        operation=func.__name__,
                        timestamp=datetime.utcnow()
                    )
                
                error_response = await error_handler.handle_error(e, context, fallback_handler)
                
                # Return error response or re-raise based on severity
                if error_response.severity == ErrorSeverity.CRITICAL:
                    raise e
                
                return {
                    "success": False,
                    "error": error_response,
                    "message": error_response.user_message
                }
        
        return wrapper
    return decorator


class CircuitBreaker:
    """Circuit breaker pattern for external service calls."""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: type = Exception
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
    
    async def call(self, func, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        if self.state == "OPEN":
            if self._should_attempt_reset():
                self.state = "HALF_OPEN"
            else:
                raise BusinessLogicError(
                    "Service temporarily unavailable",
                    error_code="SERVICE_UNAVAILABLE",
                    user_message="This service is temporarily unavailable. Please try again later.",
                    severity=ErrorSeverity.HIGH,
                    recoverable=True,
                    context={"retry_after": self.recovery_timeout}
                )
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise e
    
    def _should_attempt_reset(self) -> bool:
        """Check if we should attempt to reset the circuit breaker."""
        if self.last_failure_time is None:
            return True
        
        return (datetime.utcnow() - self.last_failure_time).seconds >= self.recovery_timeout
    
    def _on_success(self):
        """Handle successful call."""
        self.failure_count = 0
        self.state = "CLOSED"
    
    def _on_failure(self):
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()
        
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"


class RetryManager:
    """Manages retry logic for failed operations."""
    
    def __init__(self, config: Dict[str, Any]):
        self.max_attempts = config.get("max_attempts", 3)
        self.base_delay = config.get("base_delay", 1.0)
        self.max_delay = config.get("max_delay", 30.0)
        self.exponential_base = config.get("exponential_base", 2.0)
        self.retryable_errors = config.get("retryable_errors", [
            "NETWORK_ERROR", "TIMEOUT_ERROR", "SYSTEM_ERROR"
        ])
    
    async def retry_with_backoff(
        self,
        func: Callable,
        error_handler: ErrorHandler,
        context: ErrorContext,
        *args,
        **kwargs
    ):
        """Retry function with exponential backoff."""
        last_error = None
        
        for attempt in range(self.max_attempts):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                last_error = e
                
                # Check if error is retryable
                error_response = await error_handler.handle_error(e, context)
                
                if not error_response.recoverable or error_response.error_code not in self.retryable_errors:
                    raise e
                
                if attempt < self.max_attempts - 1:  # Don't delay on last attempt
                    delay = min(
                        self.base_delay * (self.exponential_base ** attempt),
                        self.max_delay
                    )
                    logger.info(f"Retrying in {delay}s (attempt {attempt + 1}/{self.max_attempts})")
                    await asyncio.sleep(delay)
        
        # All retries exhausted
        raise last_error


class GracefulDegradationManager:
    """Manages graceful degradation when services are unavailable."""
    
    def __init__(self):
        self.fallback_responses = {
            "faq_service_down": "I'm having trouble accessing our FAQ database right now. "
                              "Please try asking your question in a different way, or contact our support team.",
            "order_service_down": "Our ordering system is temporarily unavailable. "
                                "You can still browse our menu, and I'll help you place your order once it's back online.",
            "memory_service_down": "I'm having trouble accessing your conversation history right now, "
                                 "but I can still help you with your current request.",
            "analytics_service_down": "Analytics are temporarily unavailable, but all other services are working normally."
        }
    
    async def get_fallback_response(self, service: str, operation: str) -> str:
        """Get fallback response for unavailable service."""
        fallback_key = f"{service}_service_down"
        return self.fallback_responses.get(
            fallback_key,
            f"The {service} service is temporarily unavailable. Please try again later."
        )
    
    async def can_continue_without_service(self, service: str, operation: str) -> bool:
        """Check if operation can continue without a specific service."""
        critical_services = {
            "config_service": ["all"],
            "intent_router": ["message_processing"],
            "orchestrator": ["all"]
        }
        
        if service in critical_services:
            critical_operations = critical_services[service]
            if "all" in critical_operations or operation in critical_operations:
                return False
        
        return True


# Global error handler instance
_error_handler: Optional[ErrorHandler] = None


def get_error_handler() -> ErrorHandler:
    """Get the global error handler instance."""
    global _error_handler
    if _error_handler is None:
        # Initialize with default config
        _error_handler = ErrorHandler({})
    return _error_handler


def initialize_error_handler(config: Dict[str, Any]) -> ErrorHandler:
    """Initialize the global error handler."""
    global _error_handler
    _error_handler = ErrorHandler(config)
    return _error_handler