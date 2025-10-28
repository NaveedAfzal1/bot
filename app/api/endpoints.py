"""
Comprehensive REST API endpoints for the unified customer bot.

This module provides all required API endpoints including chat, health checks,
metrics, configuration management, and administrative functions.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
import json

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import httpx

from ..core.orchestrator import UnifiedOrchestrator
from ..services.config import ConfigurationManager
from ..services.analytics_system import BusinessAnalyticsManager
from ..services.memory_manager import IntegratedMemoryManager
from ..services.error_handler import get_error_handler, ErrorContext
from ..services.recovery_manager import get_recovery_manager
from ..services.logging_system import get_logging_manager

logger = logging.getLogger(__name__)

# Create API router
api_router = APIRouter()

# Request/Response Models
class ChatRequest(BaseModel):
    """Chat request model."""
    message: str = Field(..., description="User message")
    session_id: str = Field(..., description="Session identifier")
    client_id: str = Field(..., description="Client identifier")
    user_id: Optional[str] = Field(None, description="User identifier")
    context: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional context")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Request metadata")


class ChatResponse(BaseModel):
    """Chat response model."""
    response: str = Field(..., description="Bot response")
    session_id: str = Field(..., description="Session identifier")
    handler: Optional[str] = Field(None, description="Handler that processed the request")
    intent: Optional[str] = Field(None, description="Detected intent")
    confidence: Optional[float] = Field(None, description="Intent confidence score")
    suggestions: Optional[List[str]] = Field(default_factory=list, description="Suggested responses")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Response metadata")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Response timestamp")


class HealthResponse(BaseModel):
    """Health check response model."""
    status: str = Field(..., description="Overall health status")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Check timestamp")
    version: str = Field(..., description="Application version")
    services: Dict[str, Any] = Field(..., description="Service health details")
    uptime: float = Field(..., description="Uptime in seconds")


class MetricsResponse(BaseModel):
    """Metrics response model."""
    client_id: str = Field(..., description="Client identifier")
    period: str = Field(..., description="Metrics period")
    conversation_metrics: Dict[str, Any] = Field(..., description="Conversation metrics")
    order_metrics: Dict[str, Any] = Field(..., description="Order metrics")
    customer_metrics: Dict[str, Any] = Field(..., description="Customer metrics")
    performance_metrics: Dict[str, Any] = Field(..., description="Performance metrics")
    generated_at: datetime = Field(default_factory=datetime.utcnow, description="Generation timestamp")


class ConfigUpdateRequest(BaseModel):
    """Configuration update request model."""
    client_id: str = Field(..., description="Client identifier")
    config_updates: Dict[str, Any] = Field(..., description="Configuration updates")
    updated_by: Optional[str] = Field(None, description="User making the update")


# Dependency injection
async def get_orchestrator() -> UnifiedOrchestrator:
    """Get orchestrator instance."""
    # This would be injected from the main application
    from ..main import get_app_orchestrator
    return get_app_orchestrator()


async def get_config_manager() -> ConfigurationManager:
    """Get configuration manager instance."""
    from ..main import get_app_config_manager
    return get_app_config_manager()


async def get_analytics_manager() -> BusinessAnalyticsManager:
    """Get analytics manager instance."""
    from ..main import get_app_analytics_manager
    return get_app_analytics_manager()


async def get_memory_manager() -> IntegratedMemoryManager:
    """Get memory manager instance."""
    from ..main import get_app_memory_manager
    return get_app_memory_manager()


# Chat Endpoints
@api_router.post("/chat", response_model=ChatResponse, tags=["Chat"])
async def chat_endpoint(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    orchestrator: UnifiedOrchestrator = Depends(get_orchestrator),
    memory_manager: IntegratedMemoryManager = Depends(get_memory_manager)
):
    """
    Process a chat message and return bot response.
    
    This is the main chat endpoint that processes user messages through
    the unified orchestrator and returns appropriate responses.
    """
    try:
        # Log the incoming request
        logging_manager = get_logging_manager()
        conv_logger = logging_manager.get_conversation_logger()
        
        await conv_logger.log_message(
            request.session_id,
            request.client_id,
            "user",
            request.message,
            user_id=request.user_id
        )
        
        # Process the message through orchestrator
        response_data = await orchestrator.process_message(
            message=request.message,
            session_id=request.session_id,
            client_id=request.client_id,
            user_id=request.user_id,
            context=request.context
        )
        
        # Log the bot response
        await conv_logger.log_message(
            request.session_id,
            request.client_id,
            "bot",
            response_data.get("response", ""),
            handler=response_data.get("handler"),
            user_id=request.user_id
        )
        
        # Save to memory in background
        background_tasks.add_task(
            memory_manager.save_conversation_message,
            request.session_id,
            {
                "sender": "user",
                "content": request.message,
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": request.metadata
            },
            request.user_id,
            request.client_id
        )
        
        background_tasks.add_task(
            memory_manager.save_conversation_message,
            request.session_id,
            {
                "sender": "bot",
                "content": response_data.get("response", ""),
                "timestamp": datetime.utcnow().isoformat(),
                "handler": response_data.get("handler"),
                "metadata": response_data.get("metadata", {})
            },
            request.user_id,
            request.client_id
        )
        
        return ChatResponse(
            response=response_data.get("response", "I'm sorry, I couldn't process your request."),
            session_id=request.session_id,
            handler=response_data.get("handler"),
            intent=response_data.get("intent"),
            confidence=response_data.get("confidence"),
            suggestions=response_data.get("suggestions", []),
            metadata=response_data.get("metadata", {})
        )
        
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}")
        
        # Handle error through error handler
        error_handler = get_error_handler()
        context = ErrorContext(
            session_id=request.session_id,
            client_id=request.client_id,
            user_id=request.user_id,
            handler="chat_endpoint",
            operation="process_message",
            request_data=request.dict()
        )
        
        error_response = await error_handler.handle_error(e, context)
        
        return ChatResponse(
            response=error_response.user_message,
            session_id=request.session_id,
            metadata={"error": True, "error_code": error_response.error_code}
        )


@api_router.get("/chat/history/{session_id}", tags=["Chat"])
async def get_chat_history(
    session_id: str,
    client_id: str,
    limit: int = 50,
    memory_manager: IntegratedMemoryManager = Depends(get_memory_manager)
):
    """Get chat history for a session."""
    try:
        # Get conversation context (which includes history)
        context = await memory_manager.get_enhanced_conversation_context(
            session_id, "", max_length=10000  # Large limit for history
        )
        
        return {
            "session_id": session_id,
            "client_id": client_id,
            "history": context,
            "retrieved_at": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error retrieving chat history: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve chat history")


# Health Check Endpoints
@api_router.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    """
    Comprehensive health check endpoint.
    
    Returns the overall health status of the system and all its components.
    """
    try:
        recovery_manager = get_recovery_manager()
        system_health = recovery_manager.get_system_health()
        
        # Calculate uptime (placeholder - would be tracked from app start)
        uptime = 3600.0  # 1 hour placeholder
        
        return HealthResponse(
            status=system_health["overall_health"],
            version="1.0.0",  # Would come from config
            services=system_health["service_details"],
            uptime=uptime
        )
        
    except Exception as e:
        logger.error(f"Health check error: {e}")
        return HealthResponse(
            status="unhealthy",
            version="1.0.0",
            services={"error": str(e)},
            uptime=0.0
        )


@api_router.get("/health/detailed", tags=["Health"])
async def detailed_health_check():
    """Detailed health check with component-specific information."""
    try:
        recovery_manager = get_recovery_manager()
        system_health = recovery_manager.get_system_health()
        
        # Add more detailed information
        detailed_health = {
            **system_health,
            "memory_usage": "N/A",  # Would implement actual memory monitoring
            "disk_usage": "N/A",
            "cpu_usage": "N/A",
            "active_sessions": "N/A",
            "error_rates": recovery_manager.get_recovery_stats()
        }
        
        return detailed_health
        
    except Exception as e:
        logger.error(f"Detailed health check error: {e}")
        raise HTTPException(status_code=500, detail="Health check failed")


# Metrics Endpoints
@api_router.get("/metrics/{client_id}", response_model=MetricsResponse, tags=["Metrics"])
async def get_metrics(
    client_id: str,
    period: str = "daily",
    analytics_manager: BusinessAnalyticsManager = Depends(get_analytics_manager)
):
    """
    Get business metrics for a client.
    
    Supports daily, weekly, and monthly reporting periods.
    """
    try:
        if period == "daily":
            report = await analytics_manager.generate_daily_report(client_id)
        elif period == "weekly":
            report = await analytics_manager.generate_weekly_report(client_id)
        elif period == "monthly":
            report = await analytics_manager.generate_monthly_report(client_id)
        else:
            raise HTTPException(status_code=400, detail="Invalid period. Use: daily, weekly, monthly")
        
        return MetricsResponse(
            client_id=client_id,
            period=period,
            conversation_metrics=report.get("conversation_metrics", {}),
            order_metrics=report.get("order_metrics", {}),
            customer_metrics=report.get("customer_metrics", {}),
            performance_metrics=report.get("performance_metrics", {})
        )
        
    except Exception as e:
        logger.error(f"Metrics endpoint error: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate metrics")


@api_router.post("/metrics/{client_id}/export", tags=["Metrics"])
async def export_metrics_to_sheets(
    client_id: str,
    period: str = "weekly",
    spreadsheet_id: Optional[str] = None,
    analytics_manager: BusinessAnalyticsManager = Depends(get_analytics_manager)
):
    """Export metrics to Google Sheets."""
    try:
        exported_id = await analytics_manager.export_report_to_sheets(
            client_id, period, spreadsheet_id
        )
        
        if exported_id:
            return {
                "success": True,
                "spreadsheet_id": exported_id,
                "message": "Metrics exported successfully"
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to export metrics")
            
    except Exception as e:
        logger.error(f"Metrics export error: {e}")
        raise HTTPException(status_code=500, detail="Export failed")


# Configuration Endpoints
@api_router.get("/config/{client_id}", tags=["Configuration"])
async def get_client_config(
    client_id: str,
    config_manager: ConfigurationManager = Depends(get_config_manager)
):
    """Get configuration for a client."""
    try:
        config = await config_manager.get_client_config(client_id)
        
        if not config:
            raise HTTPException(status_code=404, detail="Client configuration not found")
        
        return {
            "client_id": client_id,
            "config": config.dict(),
            "retrieved_at": datetime.utcnow().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Config retrieval error: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve configuration")


@api_router.put("/config/{client_id}", tags=["Configuration"])
async def update_client_config(
    client_id: str,
    request: ConfigUpdateRequest,
    config_manager: ConfigurationManager = Depends(get_config_manager)
):
    """Update configuration for a client."""
    try:
        success = await config_manager.update_client_config(
            client_id, request.config_updates
        )
        
        if success:
            # Log configuration change
            logging_manager = get_logging_manager()
            system_logger = logging_manager.get_system_logger()
            
            await system_logger.log_configuration_change(
                client_id, request.config_updates, request.updated_by or "api"
            )
            
            return {
                "success": True,
                "client_id": client_id,
                "message": "Configuration updated successfully",
                "updated_at": datetime.utcnow().isoformat()
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to update configuration")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Config update error: {e}")
        raise HTTPException(status_code=500, detail="Configuration update failed")


@api_router.post("/config/{client_id}/validate", tags=["Configuration"])
async def validate_client_config(
    client_id: str,
    config_data: Dict[str, Any],
    config_manager: ConfigurationManager = Depends(get_config_manager)
):
    """Validate client configuration without applying it."""
    try:
        validation_result = await config_manager.validate_config(config_data)
        
        return {
            "valid": validation_result.get("valid", False),
            "errors": validation_result.get("errors", []),
            "warnings": validation_result.get("warnings", []),
            "validated_at": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Config validation error: {e}")
        raise HTTPException(status_code=500, detail="Configuration validation failed")


# Session Management Endpoints
@api_router.delete("/sessions/{session_id}", tags=["Sessions"])
async def end_session(
    session_id: str,
    client_id: str,
    user_id: Optional[str] = None,
    satisfaction_rating: Optional[int] = None,
    memory_manager: IntegratedMemoryManager = Depends(get_memory_manager)
):
    """End a conversation session and save to long-term memory."""
    try:
        success = await memory_manager.end_conversation_session(
            session_id, user_id, client_id, satisfaction_rating
        )
        
        return {
            "success": success,
            "session_id": session_id,
            "message": "Session ended successfully" if success else "Failed to end session",
            "ended_at": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Session end error: {e}")
        raise HTTPException(status_code=500, detail="Failed to end session")


@api_router.get("/sessions/{session_id}/summary", tags=["Sessions"])
async def get_session_summary(
    session_id: str,
    memory_manager: IntegratedMemoryManager = Depends(get_memory_manager)
):
    """Get summary information for a session."""
    try:
        summary = await memory_manager.session_memory.get_session_summary(session_id)
        return summary
        
    except Exception as e:
        logger.error(f"Session summary error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get session summary")


# Administrative Endpoints
@api_router.post("/admin/cleanup", tags=["Administration"])
async def cleanup_old_data(
    days_to_keep: int = 30,
    memory_manager: IntegratedMemoryManager = Depends(get_memory_manager)
):
    """Clean up old data based on retention policies."""
    try:
        cleanup_results = await memory_manager.cleanup_old_data(days_to_keep)
        
        return {
            "success": True,
            "cleanup_results": cleanup_results,
            "days_kept": days_to_keep,
            "cleaned_at": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Cleanup error: {e}")
        raise HTTPException(status_code=500, detail="Cleanup failed")


@api_router.get("/admin/stats", tags=["Administration"])
async def get_system_stats(
    memory_manager: IntegratedMemoryManager = Depends(get_memory_manager)
):
    """Get comprehensive system statistics."""
    try:
        stats = await memory_manager.get_comprehensive_analytics("system")
        recovery_manager = get_recovery_manager()
        
        system_stats = {
            "memory_stats": stats,
            "system_health": recovery_manager.get_system_health(),
            "recovery_stats": recovery_manager.get_recovery_stats(),
            "generated_at": datetime.utcnow().isoformat()
        }
        
        return system_stats
        
    except Exception as e:
        logger.error(f"System stats error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get system stats")


# Webhook Endpoints
@api_router.post("/webhooks/{client_id}/order-update", tags=["Webhooks"])
async def order_update_webhook(
    client_id: str,
    order_data: Dict[str, Any],
    request: Request
):
    """Webhook endpoint for order status updates."""
    try:
        # Log the webhook
        logging_manager = get_logging_manager()
        conv_logger = logging_manager.get_conversation_logger()
        
        await conv_logger.log_conversation_event(
            "webhook_received",
            "webhook",
            client_id,
            {
                "webhook_type": "order_update",
                "order_data": order_data,
                "source_ip": request.client.host
            }
        )
        
        # Process order update (would integrate with order management system)
        # This is a placeholder for actual order processing logic
        
        return {
            "success": True,
            "message": "Order update processed",
            "processed_at": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Order webhook error: {e}")
        raise HTTPException(status_code=500, detail="Webhook processing failed")


# Error handling middleware
@api_router.middleware("http")
async def error_handling_middleware(request: Request, call_next):
    """Global error handling middleware."""
    try:
        response = await call_next(request)
        return response
    except Exception as e:
        logger.error(f"Unhandled API error: {e}")
        
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "message": "An unexpected error occurred",
                "timestamp": datetime.utcnow().isoformat()
            }
        )