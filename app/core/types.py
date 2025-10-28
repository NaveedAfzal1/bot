"""
Core type definitions for the unified customer bot system.
"""

from typing import Dict, List, Optional, Any, Literal, TypedDict
from datetime import datetime
from abc import ABC, abstractmethod


# Core State Management Types
class UserProfile(TypedDict):
    """Customer profile information."""
    user_id: str
    name: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    preferred_address: Optional[str]
    order_history: List[str]  # order_ids
    preferences: Dict[str, Any]
    created_at: datetime
    last_active: datetime


class Message(TypedDict):
    """Individual message in a conversation."""
    message_id: str
    session_id: str
    timestamp: datetime
    sender: Literal["user", "bot"]
    content: str
    intent: Optional[str]
    handler: Optional[str]
    metadata: Dict[str, Any]


class ConversationSession(TypedDict):
    """Complete conversation session information."""
    session_id: str
    client_id: str
    user_id: str
    start_time: datetime
    last_activity: datetime
    status: Literal["active", "completed", "escalated"]
    summary: str
    total_messages: int


# Handler-Specific Context Types
class FAQContext(TypedDict):
    """Context for FAQ/knowledge retrieval conversations."""
    last_query: Optional[str]
    retrieved_documents: List[str]
    conversation_topic: Optional[str]
    follow_up_questions: List[str]


class OrderContext(TypedDict):
    """Context for order processing conversations."""
    cart: List[Dict[str, Any]]
    totals: Dict[str, float]
    delivery_info: Dict[str, Any]
    payment_method: Optional[str]
    order_stage: str
    modifications_count: int


class SupportContext(TypedDict):
    """Context for general support conversations."""
    issue_category: Optional[str]
    escalation_level: int
    satisfaction_score: Optional[float]
    resolution_status: str


# Unified Bot State
class UnifiedBotState(TypedDict):
    """Complete state for the unified bot system."""
    # Session management
    session_id: str
    client_id: str
    user_profile: UserProfile
    
    # Conversation state
    current_handler: Literal["faq", "order", "support"]
    conversation_stage: str
    intent_confidence: float
    
    # Handler-specific state
    faq_context: Optional[FAQContext]
    order_context: Optional[OrderContext]
    support_context: Optional[SupportContext]
    
    # Memory and logging
    conversation_memory: List[Message]
    compressed_history: str
    
    # Configuration
    client_config: Dict[str, Any]


# Configuration Types
class BusinessRules(TypedDict):
    """Business rules and constraints."""
    min_order_value: float
    free_delivery_threshold: float
    tax_rate: float
    opening_time: str
    closing_time: str
    delivery_zones: List[str]


class FAQConfig(TypedDict):
    """Configuration for FAQ handler."""
    max_documents: int
    similarity_threshold: float
    max_citations: int
    fallback_message: str


class OrderConfig(TypedDict):
    """Configuration for order handler."""
    menu_file: str
    business_rules: BusinessRules
    confirmation_required: bool
    edit_timeout_minutes: int


class SupportConfig(TypedDict):
    """Configuration for support handler."""
    escalation_threshold: float
    satisfaction_tracking: bool
    complaint_categories: List[str]
    human_handoff_enabled: bool


class ClientConfig(TypedDict):
    """Complete client configuration."""
    # Business information
    business_type: Literal["restaurant", "retail", "service"]
    business_name: str
    operating_hours: Dict[str, str]
    
    # Handler configurations
    faq_config: FAQConfig
    order_config: OrderConfig
    support_config: SupportConfig
    
    # Integration settings
    sheets_config: Optional[Dict[str, Any]]
    database_config: Optional[Dict[str, Any]]
    webhook_config: Optional[Dict[str, Any]]
    
    # Behavior settings
    tone: Literal["professional", "casual", "friendly"]
    language: str
    escalation_threshold: float


# Handler Response Types
class HandlerResponse(TypedDict):
    """Response from a conversation handler."""
    response: str
    updated_state: UnifiedBotState
    requires_followup: bool
    escalate_to_human: bool
    log_data: Dict[str, Any]


# Base Handler Interface
class BaseHandler(ABC):
    """Abstract base class for conversation handlers."""
    
    @abstractmethod
    async def process_message(self, state: UnifiedBotState, message: str) -> HandlerResponse:
        """Process a message and return response with updated state."""
        pass
    
    @abstractmethod
    async def can_handle(self, intent: str, confidence: float) -> bool:
        """Determine if this handler can process the given intent."""
        pass
    
    @abstractmethod
    async def get_context_summary(self, state: UnifiedBotState) -> str:
        """Get a summary of the current context for this handler."""
        pass
    
    @abstractmethod
    async def initialize_context(self, state: UnifiedBotState) -> UnifiedBotState:
        """Initialize handler-specific context in the state."""
        pass


# Intent Classification Types
IntentType = Literal["order", "faq", "support", "complaint", "general"]


class IntentClassification(TypedDict):
    """Result of intent classification."""
    intent: IntentType
    confidence: float
    reasoning: str
    requires_clarification: bool


# Error Types
class BotError(Exception):
    """Base exception for bot errors."""
    pass


class ConfigurationError(BotError):
    """Configuration-related errors."""
    pass


class HandlerError(BotError):
    """Handler processing errors."""
    pass


class IntegrationError(BotError):
    """External integration errors."""
    pass