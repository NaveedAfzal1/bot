"""
FastAPI application for the unified customer support bot.
"""

import uuid
import logging
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)

from app.core.state import StateManager
from app.core.types import UnifiedBotState, HandlerResponse
from app.core.orchestrator import ConversationOrchestrator
from app.core.router import IntentRouter
from app.services.config_api import (
    ConfigurationAPI, ConfigUpdateRequest, ConfigResponse, 
    ConfigListResponse, ConfigValidationResponse, get_config_api, 
    get_client_config, get_config_template
)
from app.services.config import ClientConfig


# Request/Response Models
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    user_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    session_id: str
    intent: Optional[str] = None
    handler: str
    requires_followup: bool = False
    escalate_to_human: bool = False


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    version: str
    components: Dict[str, str]


# Initialize FastAPI app
app = FastAPI(
    title="Unified Customer Support Bot",
    description="Comprehensive conversational AI for customer support with FAQ and order-taking capabilities",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global components (will be properly initialized with dependency injection)
state_manager = StateManager()
intent_router = IntentRouter()
orchestrator = ConversationOrchestrator(state_manager)

# Register the intent router with the orchestrator
orchestrator.register_intent_router(intent_router)

# Register handlers
from app.handlers.placeholder_handler import PlaceholderHandler
from app.handlers.faq_handler import FAQHandler

# Create handler instances (will be created per client in production)
placeholder_handler = PlaceholderHandler()

# Register placeholder handlers for order and support (to be replaced)
orchestrator.register_handler("order", placeholder_handler)
orchestrator.register_handler("support", placeholder_handler)

# FAQ handler will be registered dynamically per client


# Dependencies
async def get_state_manager() -> StateManager:
    return state_manager

async def get_orchestrator() -> ConversationOrchestrator:
    return orchestrator

# Cache for FAQ handlers per client
faq_handlers_cache = {}

async def get_faq_handler(client_id: str, client_config: ClientConfig) -> FAQHandler:
    """Get or create FAQ handler for a client."""
    if client_id not in faq_handlers_cache:
        faq_handler = FAQHandler(client_id, client_config)
        await faq_handler.initialize_context({})
        faq_handlers_cache[client_id] = faq_handler
        
        # Register with orchestrator
        orchestrator.register_handler("faq", faq_handler)
        
        logger.info(f"Created and registered FAQ handler for client: {client_id}")
    
    return faq_handlers_cache[client_id]


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """System health check endpoint."""
    try:
        # Test Redis connection
        redis_status = "healthy"
        try:
            state_manager.redis_client.ping()
        except Exception:
            redis_status = "unhealthy"
        
        return HealthResponse(
            status="healthy" if redis_status == "healthy" else "degraded",
            timestamp=datetime.now(),
            version="1.0.0",
            components={
                "redis": redis_status,
                "api": "healthy"
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")


@app.post("/chat/{client_id}", response_model=ChatResponse)
async def chat_endpoint(
    client_id: str,
    request: ChatRequest,
    orchestrator_instance: ConversationOrchestrator = Depends(get_orchestrator),
    client_config: ClientConfig = Depends(get_client_config)
):
    """
    Main chat endpoint for processing customer messages.
    
    This endpoint uses the orchestrator to:
    1. Load client configuration
    2. Initialize appropriate handlers
    3. Classify message intent
    4. Route to appropriate handler
    5. Process the message and update state
    6. Return response to user
    """
    try:
        # Generate session ID if not provided
        session_id = request.session_id or str(uuid.uuid4())
        
        # Ensure FAQ handler is initialized for this client
        await get_faq_handler(client_id, client_config)
        
        # Process message through orchestrator
        handler_response = await orchestrator_instance.process_message(
            client_id=client_id,
            session_id=session_id,
            message=request.message,
            client_config=client_config
        )
        
        # Extract intent from the updated state
        state = handler_response["updated_state"]
        intent = state.get("last_intent", "unknown")
        current_handler = state.get("current_handler", "unknown")
        
        return ChatResponse(
            response=handler_response["response"],
            session_id=session_id,
            intent=intent,
            handler=current_handler,
            requires_followup=handler_response.get("requires_followup", False),
            escalate_to_human=handler_response.get("escalate_to_human", False)
        )
        
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}")
        raise HTTPException(status_code=500, detail=f"Chat processing failed: {str(e)}")


@app.delete("/session/{client_id}/{session_id}")
async def clear_session(
    client_id: str,
    session_id: str,
    state_mgr: StateManager = Depends(get_state_manager)
):
    """Clear a conversation session."""
    try:
        success = await state_mgr.clear_session(session_id, client_id)
        if success:
            return {"message": "Session cleared successfully"}
        else:
            raise HTTPException(status_code=404, detail="Session not found")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to clear session: {str(e)}")


@app.get("/sessions/{client_id}")
async def get_active_sessions(
    client_id: str,
    state_mgr: StateManager = Depends(get_state_manager)
):
    """Get list of active sessions for a client."""
    try:
        sessions = await state_mgr.get_active_sessions(client_id)
        return {"client_id": client_id, "active_sessions": sessions, "count": len(sessions)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get sessions: {str(e)}")


@app.get("/metrics")
async def get_metrics():
    """Get system performance metrics."""
    # TODO: Implement comprehensive metrics collection
    return {
        "timestamp": datetime.now(),
        "metrics": {
            "total_requests": "TODO",
            "average_response_time": "TODO",
            "active_sessions": "TODO",
            "error_rate": "TODO"
        }
    }


# Configuration Management Endpoints
@app.get("/config/{client_id}", response_model=ConfigResponse)
async def get_client_config_endpoint(
    client_id: str,
    force_reload: bool = False,
    config_api: ConfigurationAPI = Depends(get_config_api)
):
    """Get configuration for a specific client."""
    return await config_api.get_config(client_id, force_reload)


@app.post("/config/{client_id}", response_model=ConfigResponse)
async def update_client_config(
    client_id: str, 
    request: ConfigUpdateRequest,
    config_api: ConfigurationAPI = Depends(get_config_api)
):
    """Update configuration for a specific client."""
    return await config_api.update_config(client_id, request)


@app.delete("/config/{client_id}", response_model=ConfigResponse)
async def delete_client_config(
    client_id: str,
    config_api: ConfigurationAPI = Depends(get_config_api)
):
    """Delete configuration for a specific client."""
    return await config_api.delete_config(client_id)


@app.post("/config/{client_id}/validate", response_model=ConfigValidationResponse)
async def validate_client_config(
    client_id: str,
    config_data: Dict[str, Any],
    config_api: ConfigurationAPI = Depends(get_config_api)
):
    """Validate configuration data for a client."""
    return await config_api.validate_config(config_data)


@app.get("/config", response_model=ConfigListResponse)
async def list_all_clients(
    config_api: ConfigurationAPI = Depends(get_config_api)
):
    """List all configured clients."""
    return await config_api.list_clients()


@app.post("/config/cache/clear", response_model=ConfigResponse)
async def clear_config_cache(
    client_id: Optional[str] = None,
    config_api: ConfigurationAPI = Depends(get_config_api)
):
    """Clear configuration cache for a client or all clients."""
    return await config_api.clear_cache(client_id)


@app.get("/config/schema")
async def get_config_schema(
    config_api: ConfigurationAPI = Depends(get_config_api)
):
    """Get the configuration schema for documentation."""
    return await config_api.get_config_schema()


@app.get("/config/template/{business_type}")
async def get_config_template_endpoint(business_type: str):
    """Get a configuration template for a specific business type."""
    if business_type not in ["restaurant", "retail", "service"]:
        raise HTTPException(status_code=400, detail="Invalid business type")
    return get_config_template(business_type)


# Orchestrator Management Endpoints
@app.get("/orchestrator/status")
async def get_orchestrator_status(
    orchestrator_instance: ConversationOrchestrator = Depends(get_orchestrator)
):
    """Get orchestrator and handler status."""
    try:
        status = await orchestrator_instance.get_handler_status()
        return {
            "orchestrator": "healthy",
            "timestamp": datetime.now(),
            **status
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get orchestrator status: {str(e)}")


@app.post("/orchestrator/reset/{client_id}/{session_id}")
async def reset_conversation(
    client_id: str,
    session_id: str,
    orchestrator_instance: ConversationOrchestrator = Depends(get_orchestrator)
):
    """Reset a conversation to initial state."""
    try:
        success = await orchestrator_instance.reset_conversation(session_id, client_id)
        if success:
            return {"message": "Conversation reset successfully", "session_id": session_id}
        else:
            raise HTTPException(status_code=404, detail="Session not found")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to reset conversation: {str(e)}")


@app.get("/sessions/{client_id}/stats")
async def get_session_statistics(
    client_id: str,
    state_mgr: StateManager = Depends(get_state_manager)
):
    """Get detailed session statistics for a client."""
    try:
        stats = await state_mgr.get_session_statistics(client_id)
        return {
            "client_id": client_id,
            "timestamp": datetime.now(),
            **stats
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get session statistics: {str(e)}")


@app.post("/sessions/cleanup")
async def cleanup_expired_sessions(
    client_id: Optional[str] = None,
    state_mgr: StateManager = Depends(get_state_manager)
):
    """Clean up expired sessions."""
    try:
        cleaned_count = await state_mgr.cleanup_expired_sessions(client_id)
        return {
            "message": f"Cleaned up {cleaned_count} expired sessions",
            "cleaned_count": cleaned_count,
            "client_id": client_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to cleanup sessions: {str(e)}")


@app.get("/intent/cache/stats")
async def get_intent_cache_stats():
    """Get intent classification cache statistics."""
    try:
        stats = intent_router.get_cache_stats()
        return {
            "timestamp": datetime.now(),
            **stats
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get cache stats: {str(e)}")


@app.post("/intent/cache/clear")
async def clear_intent_cache():
    """Clear intent classification cache."""
    try:
        intent_router.clear_cache()
        return {"message": "Intent classification cache cleared"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to clear cache: {str(e)}")


# Document Management Endpoints
@app.post("/documents/{client_id}/ingest")
async def ingest_documents(
    client_id: str,
    directory_path: Optional[str] = None,
    client_config: ClientConfig = Depends(get_client_config)
):
    """Ingest documents for a client's knowledge base."""
    try:
        # Get or create FAQ handler
        faq_handler = await get_faq_handler(client_id, client_config)
        
        # Use default document directory if not specified
        if not directory_path:
            directory_path = f"data/documents"
        
        # Ingest documents
        result = await faq_handler.ingest_documents(directory_path)
        
        return {
            "message": f"Document ingestion completed for client: {client_id}",
            "client_id": client_id,
            "directory_path": directory_path,
            "ingestion_stats": result
        }
        
    except Exception as e:
        logger.error(f"Document ingestion failed for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Document ingestion failed: {str(e)}")


@app.get("/documents/{client_id}/stats")
async def get_document_stats(
    client_id: str,
    client_config: ClientConfig = Depends(get_client_config)
):
    """Get document statistics for a client."""
    try:
        # Get FAQ handler
        faq_handler = await get_faq_handler(client_id, client_config)
        
        # Get stats
        stats = await faq_handler.get_status()
        
        return {
            "client_id": client_id,
            "timestamp": datetime.now(),
            **stats
        }
        
    except Exception as e:
        logger.error(f"Failed to get document stats for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get document stats: {str(e)}")


@app.post("/documents/{client_id}/search")
async def search_documents(
    client_id: str,
    query: str,
    top_k: int = 5,
    similarity_threshold: float = 0.7,
    client_config: ClientConfig = Depends(get_client_config)
):
    """Search documents in a client's knowledge base."""
    try:
        # Get FAQ handler
        faq_handler = await get_faq_handler(client_id, client_config)
        
        # Search documents
        results = await faq_handler.rag_system.doc_service.search_documents(
            query=query,
            top_k=top_k,
            similarity_threshold=similarity_threshold
        )
        
        return {
            "client_id": client_id,
            "query": query,
            "results": results,
            "num_results": len(results)
        }
        
    except Exception as e:
        logger.error(f"Document search failed for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Document search failed: {str(e)}")


@app.post("/documents/{client_id}/ask")
async def ask_question(
    client_id: str,
    question: str,
    client_config: ClientConfig = Depends(get_client_config)
):
    """Ask a question directly to the RAG system (for testing)."""
    try:
        # Get FAQ handler
        faq_handler = await get_faq_handler(client_id, client_config)
        
        # Get RAG response
        rag_response = await faq_handler.rag_system.answer_question(question)
        
        return {
            "client_id": client_id,
            "question": question,
            "rag_response": rag_response.to_dict()
        }
        
    except Exception as e:
        logger.error(f"RAG question failed for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=f"RAG question failed: {str(e)}")


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )