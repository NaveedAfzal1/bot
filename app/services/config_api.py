"""
Configuration management API endpoints and utilities.
"""

from typing import Dict, List, Any, Optional
from fastapi import HTTPException, Depends
from pydantic import BaseModel, ValidationError
import logging

from app.services.config import ConfigurationManager, ClientConfig, ConfigValidationError, config_manager

logger = logging.getLogger(__name__)


# API Models
class ConfigUpdateRequest(BaseModel):
    """Request model for configuration updates."""
    config: Dict[str, Any]
    force_update: bool = False


class ConfigResponse(BaseModel):
    """Response model for configuration operations."""
    success: bool
    message: str
    client_id: str
    config: Optional[Dict[str, Any]] = None


class ConfigListResponse(BaseModel):
    """Response model for listing configurations."""
    clients: List[str]
    count: int


class ConfigValidationResponse(BaseModel):
    """Response model for configuration validation."""
    valid: bool
    errors: List[str] = []
    warnings: List[str] = []


class ConfigurationAPI:
    """API wrapper for configuration management operations."""
    
    def __init__(self, config_manager: ConfigurationManager):
        self.config_manager = config_manager
    
    async def get_config(self, client_id: str, force_reload: bool = False) -> ConfigResponse:
        """Get configuration for a client."""
        try:
            config = self.config_manager.load_config(client_id, force_reload=force_reload)
            return ConfigResponse(
                success=True,
                message=f"Configuration loaded for client: {client_id}",
                client_id=client_id,
                config=config.dict()
            )
        except ConfigValidationError as e:
            logger.error(f"Configuration error for client {client_id}: {e}")
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            logger.error(f"Unexpected error loading config for client {client_id}: {e}")
            raise HTTPException(status_code=500, detail="Internal server error")
    
    async def update_config(self, client_id: str, request: ConfigUpdateRequest) -> ConfigResponse:
        """Update configuration for a client."""
        try:
            # Validate the new configuration
            validation_result = await self.validate_config(request.config)
            if not validation_result.valid:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Configuration validation failed: {'; '.join(validation_result.errors)}"
                )
            
            # Create ClientConfig object
            new_config = ClientConfig(**request.config)
            
            # Save the configuration
            success = self.config_manager.save_config(client_id, new_config)
            
            if success:
                return ConfigResponse(
                    success=True,
                    message=f"Configuration updated for client: {client_id}",
                    client_id=client_id,
                    config=new_config.dict()
                )
            else:
                raise HTTPException(status_code=500, detail="Failed to save configuration")
                
        except ValidationError as e:
            logger.error(f"Validation error for client {client_id}: {e}")
            raise HTTPException(status_code=400, detail=f"Configuration validation failed: {e}")
        except Exception as e:
            logger.error(f"Error updating config for client {client_id}: {e}")
            raise HTTPException(status_code=500, detail="Internal server error")
    
    async def validate_config(self, config_data: Dict[str, Any]) -> ConfigValidationResponse:
        """Validate configuration data."""
        try:
            # Attempt to create ClientConfig object
            self.config_manager.validate_config(config_data)
            return ConfigValidationResponse(valid=True)
            
        except ValidationError as e:
            errors = []
            for error in e.errors():
                field = " -> ".join(str(loc) for loc in error["loc"])
                errors.append(f"{field}: {error['msg']}")
            
            return ConfigValidationResponse(
                valid=False,
                errors=errors
            )
        except Exception as e:
            return ConfigValidationResponse(
                valid=False,
                errors=[str(e)]
            )
    
    async def list_clients(self) -> ConfigListResponse:
        """List all configured clients."""
        try:
            clients = self.config_manager.get_all_clients()
            return ConfigListResponse(
                clients=clients,
                count=len(clients)
            )
        except Exception as e:
            logger.error(f"Error listing clients: {e}")
            raise HTTPException(status_code=500, detail="Failed to list clients")
    
    async def delete_config(self, client_id: str) -> ConfigResponse:
        """Delete configuration for a client."""
        try:
            success = self.config_manager.delete_config(client_id)
            
            if success:
                return ConfigResponse(
                    success=True,
                    message=f"Configuration deleted for client: {client_id}",
                    client_id=client_id
                )
            else:
                raise HTTPException(status_code=404, detail=f"Configuration not found for client: {client_id}")
                
        except Exception as e:
            logger.error(f"Error deleting config for client {client_id}: {e}")
            raise HTTPException(status_code=500, detail="Internal server error")
    
    async def clear_cache(self, client_id: Optional[str] = None) -> ConfigResponse:
        """Clear configuration cache."""
        try:
            self.config_manager.clear_cache(client_id)
            message = f"Cache cleared for client: {client_id}" if client_id else "Cache cleared for all clients"
            
            return ConfigResponse(
                success=True,
                message=message,
                client_id=client_id or "all"
            )
        except Exception as e:
            logger.error(f"Error clearing cache: {e}")
            raise HTTPException(status_code=500, detail="Failed to clear cache")
    
    async def get_config_schema(self) -> Dict[str, Any]:
        """Get the configuration schema for documentation."""
        try:
            return ClientConfig.schema()
        except Exception as e:
            logger.error(f"Error getting config schema: {e}")
            raise HTTPException(status_code=500, detail="Failed to get configuration schema")


# Global configuration API instance
config_api = ConfigurationAPI(config_manager)


# Dependency for FastAPI
async def get_config_api() -> ConfigurationAPI:
    """Dependency to get configuration API instance."""
    return config_api


async def get_client_config(client_id: str) -> ClientConfig:
    """Dependency to get client configuration."""
    try:
        return config_manager.load_config(client_id)
    except ConfigValidationError as e:
        raise HTTPException(status_code=400, detail=f"Invalid configuration for client {client_id}: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load configuration for client {client_id}: {e}")


# Configuration validation utilities
def validate_business_hours(hours: Dict[str, str]) -> List[str]:
    """Validate business hours format and logic."""
    errors = []
    valid_days = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
    
    for day, time_range in hours.items():
        if day.lower() not in valid_days:
            errors.append(f"Invalid day: {day}")
            continue
        
        if time_range.lower() == "closed":
            continue
            
        if "-" not in time_range:
            errors.append(f"Invalid time format for {day}: {time_range}")
            continue
        
        try:
            start_time, end_time = time_range.split("-")
            # Basic time format validation
            for time_str in [start_time, end_time]:
                if ":" not in time_str:
                    errors.append(f"Invalid time format for {day}: {time_str}")
                    break
                
                hour, minute = time_str.split(":")
                if not (0 <= int(hour) <= 23 and 0 <= int(minute) <= 59):
                    errors.append(f"Invalid time for {day}: {time_str}")
                    break
        except (ValueError, IndexError):
            errors.append(f"Invalid time format for {day}: {time_range}")
    
    return errors


def get_config_template(business_type: str) -> Dict[str, Any]:
    """Get a configuration template for a specific business type."""
    templates = {
        "restaurant": {
            "business_type": "restaurant",
            "business_name": "Your Restaurant Name",
            "operating_hours": {
                "monday": "12:00-23:00",
                "tuesday": "12:00-23:00",
                "wednesday": "12:00-23:00",
                "thursday": "12:00-23:00",
                "friday": "12:00-23:30",
                "saturday": "12:00-23:30",
                "sunday": "12:00-22:00"
            },
            "faq_config": {
                "max_documents": 100,
                "similarity_threshold": 0.7,
                "max_citations": 3,
                "fallback_message": "I don't have information about that. Let me connect you with our support team."
            },
            "order_config": {
                "menu_file": "data/clients/your-menu.json",
                "business_rules": {
                    "min_order_value": 100,
                    "free_delivery_threshold": 300,
                    "tax_rate": 0.16,
                    "opening_time": "12:00",
                    "closing_time": "23:00"
                },
                "confirmation_required": True
            },
            "support_config": {
                "escalation_threshold": 0.8,
                "satisfaction_tracking": True,
                "complaint_categories": ["food_quality", "delivery_delay", "wrong_order", "billing", "other"]
            },
            "tone": "friendly",
            "language": "en"
        },
        "retail": {
            "business_type": "retail",
            "business_name": "Your Store Name",
            "operating_hours": {
                "monday": "09:00-21:00",
                "tuesday": "09:00-21:00",
                "wednesday": "09:00-21:00",
                "thursday": "09:00-21:00",
                "friday": "09:00-22:00",
                "saturday": "09:00-22:00",
                "sunday": "10:00-20:00"
            },
            "faq_config": {
                "max_documents": 150,
                "similarity_threshold": 0.75,
                "max_citations": 5,
                "fallback_message": "I don't have specific information about that product. Let me connect you with our product specialist."
            },
            "order_config": {
                "menu_file": "data/clients/your-catalog.json",
                "business_rules": {
                    "min_order_value": 500,
                    "free_delivery_threshold": 2000,
                    "tax_rate": 0.18,
                    "opening_time": "09:00",
                    "closing_time": "21:00"
                },
                "confirmation_required": True
            },
            "support_config": {
                "escalation_threshold": 0.75,
                "satisfaction_tracking": True,
                "complaint_categories": ["product_defect", "delivery_delay", "wrong_item", "billing", "warranty", "other"]
            },
            "tone": "professional",
            "language": "en"
        },
        "service": {
            "business_type": "service",
            "business_name": "Your Service Company",
            "operating_hours": {
                "monday": "08:00-18:00",
                "tuesday": "08:00-18:00",
                "wednesday": "08:00-18:00",
                "thursday": "08:00-18:00",
                "friday": "08:00-18:00",
                "saturday": "09:00-17:00",
                "sunday": "closed"
            },
            "faq_config": {
                "max_documents": 80,
                "similarity_threshold": 0.8,
                "max_citations": 2,
                "fallback_message": "For specific service questions, I'll connect you with our service coordinator."
            },
            "order_config": {
                "menu_file": "data/clients/your-services.json",
                "business_rules": {
                    "min_order_value": 200,
                    "free_delivery_threshold": 0,
                    "tax_rate": 0.18,
                    "opening_time": "08:00",
                    "closing_time": "18:00"
                },
                "confirmation_required": True
            },
            "support_config": {
                "escalation_threshold": 0.85,
                "satisfaction_tracking": True,
                "complaint_categories": ["service_quality", "scheduling_issue", "staff_behavior", "billing", "other"]
            },
            "tone": "professional",
            "language": "en"
        }
    }
    
    return templates.get(business_type, templates["restaurant"])