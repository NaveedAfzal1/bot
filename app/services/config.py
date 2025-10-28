"""
Configuration management system for the unified customer bot.
"""

import json
import os
from typing import Dict, List, Optional, Any, Literal
from datetime import datetime
from pathlib import Path
from pydantic import BaseModel, Field, field_validator, model_validator
import logging

logger = logging.getLogger(__name__)


# Business Rules Configuration
class BusinessRules(BaseModel):
    """Business rules and constraints."""
    min_order_value: float = Field(ge=0, description="Minimum order value")
    free_delivery_threshold: float = Field(ge=0, description="Free delivery threshold")
    tax_rate: float = Field(ge=0, le=1, description="Tax rate (0-1)")
    opening_time: str = Field(pattern=r"^\d{2}:\d{2}$", description="Opening time (HH:MM)")
    closing_time: str = Field(pattern=r"^\d{2}:\d{2}$", description="Closing time (HH:MM)")
    delivery_zones: List[str] = Field(default_factory=list, description="Available delivery zones")
    max_order_items: int = Field(default=20, ge=1, description="Maximum items per order")
    order_timeout_minutes: int = Field(default=30, ge=5, description="Order timeout in minutes")

    @field_validator('closing_time')
    @classmethod
    def validate_business_hours(cls, v, info):
        """Validate that closing time is after opening time."""
        if info.data and 'opening_time' in info.data:
            opening = info.data['opening_time']
            if v <= opening:
                raise ValueError('Closing time must be after opening time')
        return v


# FAQ Handler Configuration
class FAQConfig(BaseModel):
    """Configuration for FAQ handler."""
    max_documents: int = Field(default=100, ge=1, description="Maximum documents to index")
    similarity_threshold: float = Field(default=0.7, ge=0, le=1, description="Similarity threshold for retrieval")
    max_citations: int = Field(default=3, ge=1, le=10, description="Maximum citations per response")
    fallback_message: str = Field(
        default="I don't have information about that. Let me connect you with our support team.",
        description="Message when no relevant documents found"
    )
    enable_followup_questions: bool = Field(default=True, description="Enable follow-up question suggestions")
    max_context_length: int = Field(default=4000, ge=1000, description="Maximum context length for responses")
    rerank_results: bool = Field(default=True, description="Enable result reranking")


# Order Handler Configuration  
class OrderConfig(BaseModel):
    """Configuration for order handler."""
    menu_file: str = Field(description="Path to menu JSON file")
    business_rules: BusinessRules
    confirmation_required: bool = Field(default=True, description="Require order confirmation")
    edit_timeout_minutes: int = Field(default=10, ge=1, description="Time limit for order edits")
    enable_modifications: bool = Field(default=True, description="Allow order modifications")
    auto_suggest_alternatives: bool = Field(default=True, description="Suggest alternatives for unavailable items")
    require_phone_validation: bool = Field(default=True, description="Require phone number validation")
    require_address_validation: bool = Field(default=True, description="Require address validation")

    @field_validator('menu_file')
    @classmethod
    def validate_menu_file(cls, v):
        """Validate that menu file exists."""
        if not os.path.exists(v):
            raise ValueError(f'Menu file not found: {v}')
        return v


# Support Handler Configuration
class SupportConfig(BaseModel):
    """Configuration for support handler."""
    escalation_threshold: float = Field(default=0.8, ge=0, le=1, description="Confidence threshold for escalation")
    satisfaction_tracking: bool = Field(default=True, description="Enable satisfaction tracking")
    complaint_categories: List[str] = Field(
        default=["food_quality", "delivery_delay", "wrong_order", "billing", "other"],
        description="Available complaint categories"
    )
    human_handoff_enabled: bool = Field(default=True, description="Enable human handoff")
    max_conversation_turns: int = Field(default=20, ge=5, description="Maximum turns before escalation")
    enable_sentiment_analysis: bool = Field(default=True, description="Enable sentiment analysis")
    auto_escalate_negative: bool = Field(default=True, description="Auto-escalate negative sentiment")


# Integration Configurations
class SheetsConfig(BaseModel):
    """Google Sheets integration configuration."""
    spreadsheet_id: str = Field(description="Google Sheets spreadsheet ID")
    orders_sheet: str = Field(default="Orders", description="Orders sheet name")
    order_items_sheet: str = Field(default="OrderItems", description="Order items sheet name")
    customers_sheet: str = Field(default="Customers", description="Customers sheet name")
    credentials_file: str = Field(default="credentials.json", description="Google credentials file path")
    enable_real_time_sync: bool = Field(default=True, description="Enable real-time synchronization")

    @field_validator('credentials_file')
    @classmethod
    def validate_credentials_file(cls, v):
        """Validate that credentials file exists."""
        if not os.path.exists(v):
            logger.warning(f'Google credentials file not found: {v}')
        return v


class DatabaseConfig(BaseModel):
    """Database configuration."""
    url: str = Field(description="Database connection URL")
    pool_size: int = Field(default=10, ge=1, description="Connection pool size")
    max_overflow: int = Field(default=20, ge=0, description="Maximum overflow connections")
    pool_timeout: int = Field(default=30, ge=1, description="Pool timeout in seconds")
    enable_logging: bool = Field(default=False, description="Enable SQL query logging")


class WebhookConfig(BaseModel):
    """Webhook configuration."""
    url: str = Field(description="Webhook endpoint URL")
    secret: Optional[str] = Field(description="Webhook secret for verification")
    events: List[str] = Field(
        default=["order_created", "order_completed", "complaint_received"],
        description="Events to send via webhook"
    )
    timeout_seconds: int = Field(default=10, ge=1, description="Webhook timeout")
    retry_attempts: int = Field(default=3, ge=0, description="Number of retry attempts")


# Main Client Configuration
class ClientConfig(BaseModel):
    """Complete client configuration."""
    # Business Information
    business_type: Literal["restaurant", "retail", "service"] = Field(description="Type of business")
    business_name: str = Field(description="Business name")
    operating_hours: Dict[str, str] = Field(
        description="Operating hours by day (monday-sunday)",
        example={"monday": "12:00-23:30", "tuesday": "12:00-23:30"}
    )
    
    # Handler Configurations
    faq_config: FAQConfig
    order_config: OrderConfig
    support_config: SupportConfig
    
    # Integration Settings
    sheets_config: Optional[SheetsConfig] = None
    database_config: Optional[DatabaseConfig] = None
    webhook_config: Optional[WebhookConfig] = None
    
    # Behavior Settings
    tone: Literal["professional", "casual", "friendly"] = Field(default="friendly", description="Bot tone")
    language: str = Field(default="en", description="Primary language")
    escalation_threshold: float = Field(default=0.8, ge=0, le=1, description="Global escalation threshold")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    version: str = Field(default="1.0.0", description="Configuration version")

    @field_validator('operating_hours')
    @classmethod
    def validate_operating_hours(cls, v):
        """Validate operating hours format."""
        valid_days = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
        for day, hours in v.items():
            if day.lower() not in valid_days:
                raise ValueError(f'Invalid day: {day}')
            if not hours or '-' not in hours:
                raise ValueError(f'Invalid hours format for {day}: {hours}')
            try:
                start, end = hours.split('-')
                # Basic time format validation
                for time_str in [start, end]:
                    if not time_str or ':' not in time_str:
                        raise ValueError(f'Invalid time format: {time_str}')
            except ValueError:
                raise ValueError(f'Invalid hours format for {day}: {hours}')
        return v

    @model_validator(mode='after')
    def validate_config_consistency(self):
        """Validate configuration consistency across handlers."""
        # Ensure escalation thresholds are consistent
        global_threshold = self.escalation_threshold
        support_config = self.support_config
        
        if support_config and support_config.escalation_threshold != global_threshold:
            logger.warning(
                f"Support escalation threshold ({support_config.escalation_threshold}) "
                f"differs from global threshold ({global_threshold})"
            )
        
        return self

    def update_timestamp(self):
        """Update the updated_at timestamp."""
        self.updated_at = datetime.now()


# Configuration Validation Errors
class ConfigValidationError(Exception):
    """Configuration validation error."""
    pass


class ConfigurationManager:
    """Manages client configurations with validation and caching."""
    
    def __init__(self, config_dir: str = "data/clients"):
        self.config_dir = Path(config_dir)
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self._config_cache: Dict[str, ClientConfig] = {}
        self._cache_timestamps: Dict[str, datetime] = {}
        self.cache_ttl_seconds = 300  # 5 minutes
    
    def load_config(self, client_id: str, force_reload: bool = False) -> ClientConfig:
        """Load configuration for a client with caching."""
        try:
            # Check cache first
            if not force_reload and self._is_cache_valid(client_id):
                return self._config_cache[client_id]
            
            config_file = self.config_dir / f"{client_id}.json"
            
            if not config_file.exists():
                raise ConfigValidationError(f"Configuration file not found for client: {client_id}")
            
            with open(config_file, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            # Validate and create config object
            config = ClientConfig(**config_data)
            
            # Cache the config
            self._config_cache[client_id] = config
            self._cache_timestamps[client_id] = datetime.now()
            
            logger.info(f"Loaded configuration for client: {client_id}")
            return config
            
        except Exception as e:
            logger.error(f"Failed to load configuration for client {client_id}: {e}")
            raise ConfigValidationError(f"Invalid configuration for client {client_id}: {e}")
    
    def save_config(self, client_id: str, config: ClientConfig) -> bool:
        """Save configuration for a client."""
        try:
            config.update_timestamp()
            config_file = self.config_dir / f"{client_id}.json"
            
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(config.dict(), f, indent=2, default=str)
            
            # Update cache
            self._config_cache[client_id] = config
            self._cache_timestamps[client_id] = datetime.now()
            
            logger.info(f"Saved configuration for client: {client_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save configuration for client {client_id}: {e}")
            return False
    
    def validate_config(self, config_data: Dict[str, Any]) -> ClientConfig:
        """Validate configuration data and return ClientConfig object."""
        try:
            return ClientConfig(**config_data)
        except Exception as e:
            raise ConfigValidationError(f"Configuration validation failed: {e}")
    
    def get_all_clients(self) -> List[str]:
        """Get list of all configured clients."""
        try:
            config_files = list(self.config_dir.glob("*.json"))
            return [f.stem for f in config_files]
        except Exception as e:
            logger.error(f"Failed to get client list: {e}")
            return []
    
    def delete_config(self, client_id: str) -> bool:
        """Delete configuration for a client."""
        try:
            config_file = self.config_dir / f"{client_id}.json"
            if config_file.exists():
                config_file.unlink()
                
                # Remove from cache
                self._config_cache.pop(client_id, None)
                self._cache_timestamps.pop(client_id, None)
                
                logger.info(f"Deleted configuration for client: {client_id}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete configuration for client {client_id}: {e}")
            return False
    
    def _is_cache_valid(self, client_id: str) -> bool:
        """Check if cached configuration is still valid."""
        if client_id not in self._config_cache:
            return False
        
        cache_time = self._cache_timestamps.get(client_id)
        if not cache_time:
            return False
        
        age_seconds = (datetime.now() - cache_time).total_seconds()
        return age_seconds < self.cache_ttl_seconds
    
    def clear_cache(self, client_id: Optional[str] = None):
        """Clear configuration cache."""
        if client_id:
            self._config_cache.pop(client_id, None)
            self._cache_timestamps.pop(client_id, None)
        else:
            self._config_cache.clear()
            self._cache_timestamps.clear()
        
        logger.info(f"Cleared configuration cache for: {client_id or 'all clients'}")


# Environment-based configuration loading
def load_env_config() -> Dict[str, Any]:
    """Load configuration from environment variables."""
    return {
        "openai_api_key": os.getenv("OPENAI_API_KEY"),
        "model_name": os.getenv("MODEL_NAME", "gpt-4o-mini"),
        "embedding_model": os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
        "redis_url": os.getenv("REDIS_URL", "redis://localhost:6379"),
        "database_url": os.getenv("DATABASE_URL"),
        "max_context_tokens": int(os.getenv("MAX_CONTEXT_TOKENS", "12000")),
        "response_timeout": int(os.getenv("RESPONSE_TIMEOUT_SECONDS", "30")),
        "log_level": os.getenv("LOG_LEVEL", "INFO"),
    }


# Global configuration manager instance
config_manager = ConfigurationManager()