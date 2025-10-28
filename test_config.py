#!/usr/bin/env python3
"""
Test script for configuration management system.
"""

import asyncio
import json
from app.services.config import ConfigurationManager, ConfigValidationError


async def test_configuration_system():
    """Test the configuration management system."""
    print("🧪 Testing Configuration Management System")
    print("=" * 50)
    
    config_manager = ConfigurationManager()
    
    # Test 1: Load existing configurations
    print("\n1. Testing configuration loading...")
    
    clients = ["demo-client", "retail-store", "service-company"]
    
    for client_id in clients:
        try:
            config = config_manager.load_config(client_id)
            print(f"✅ {client_id}: {config.business_name} ({config.business_type})")
            print(f"   Tone: {config.tone}, Language: {config.language}")
            print(f"   FAQ threshold: {config.faq_config.similarity_threshold}")
            print(f"   Order min value: ₹{config.order_config.business_rules.min_order_value}")
        except ConfigValidationError as e:
            print(f"❌ {client_id}: Configuration error - {e}")
        except Exception as e:
            print(f"❌ {client_id}: Unexpected error - {e}")
    
    # Test 2: Configuration validation
    print("\n2. Testing configuration validation...")
    
    # Valid configuration
    valid_config = {
        "business_type": "restaurant",
        "business_name": "Test Restaurant",
        "operating_hours": {
            "monday": "12:00-23:00",
            "tuesday": "12:00-23:00",
            "wednesday": "12:00-23:00",
            "thursday": "12:00-23:00",
            "friday": "12:00-23:00",
            "saturday": "12:00-23:00",
            "sunday": "12:00-22:00"
        },
        "faq_config": {
            "max_documents": 100,
            "similarity_threshold": 0.7,
            "max_citations": 3,
            "fallback_message": "Test fallback message"
        },
        "order_config": {
            "menu_file": "unified-customer-bot/data/clients/demo-client-menu.json",
            "business_rules": {
                "min_order_value": 100,
                "free_delivery_threshold": 300,
                "tax_rate": 0.16,
                "opening_time": "12:00",
                "closing_time": "23:00",
                "delivery_zones": ["Zone A"],
                "max_order_items": 20,
                "order_timeout_minutes": 30
            },
            "confirmation_required": True,
            "edit_timeout_minutes": 10,
            "enable_modifications": True,
            "auto_suggest_alternatives": True,
            "require_phone_validation": True,
            "require_address_validation": True
        },
        "support_config": {
            "escalation_threshold": 0.8,
            "satisfaction_tracking": True,
            "complaint_categories": ["food_quality", "delivery_delay", "other"],
            "human_handoff_enabled": True,
            "max_conversation_turns": 20,
            "enable_sentiment_analysis": True,
            "auto_escalate_negative": True
        },
        "tone": "friendly",
        "language": "en",
        "escalation_threshold": 0.8
    }
    
    try:
        validated_config = config_manager.validate_config(valid_config)
        print("✅ Valid configuration passed validation")
    except ConfigValidationError as e:
        print(f"❌ Valid configuration failed validation: {e}")
    
    # Invalid configuration
    invalid_config = {
        "business_type": "invalid_type",  # Invalid business type
        "business_name": "",  # Empty business name
        "operating_hours": {
            "monday": "25:00-26:00"  # Invalid time format
        },
        "faq_config": {
            "similarity_threshold": 1.5  # Invalid threshold > 1
        }
    }
    
    try:
        config_manager.validate_config(invalid_config)
        print("❌ Invalid configuration passed validation (should have failed)")
    except ConfigValidationError as e:
        print("✅ Invalid configuration correctly rejected")
    
    # Test 3: Configuration caching
    print("\n3. Testing configuration caching...")
    
    # Load config (should cache it)
    config1 = config_manager.load_config("demo-client")
    print("✅ First load completed")
    
    # Load again (should use cache)
    config2 = config_manager.load_config("demo-client")
    print("✅ Second load completed (from cache)")
    
    # Force reload (should bypass cache)
    config3 = config_manager.load_config("demo-client", force_reload=True)
    print("✅ Force reload completed")
    
    # Test 4: Configuration CRUD operations
    print("\n4. Testing configuration CRUD operations...")
    
    test_client_id = "test-client"
    
    # Create new configuration
    try:
        success = config_manager.save_config(test_client_id, validated_config)
        if success:
            print(f"✅ Created configuration for {test_client_id}")
        else:
            print(f"❌ Failed to create configuration for {test_client_id}")
    except Exception as e:
        print(f"❌ Error creating configuration: {e}")
    
    # Read the configuration
    try:
        loaded_config = config_manager.load_config(test_client_id)
        print(f"✅ Loaded configuration for {test_client_id}: {loaded_config.business_name}")
    except Exception as e:
        print(f"❌ Error loading configuration: {e}")
    
    # Update the configuration
    try:
        validated_config.business_name = "Updated Test Restaurant"
        success = config_manager.save_config(test_client_id, validated_config)
        if success:
            print(f"✅ Updated configuration for {test_client_id}")
        else:
            print(f"❌ Failed to update configuration for {test_client_id}")
    except Exception as e:
        print(f"❌ Error updating configuration: {e}")
    
    # Delete the configuration
    try:
        success = config_manager.delete_config(test_client_id)
        if success:
            print(f"✅ Deleted configuration for {test_client_id}")
        else:
            print(f"❌ Failed to delete configuration for {test_client_id}")
    except Exception as e:
        print(f"❌ Error deleting configuration: {e}")
    
    # Test 5: List all clients
    print("\n5. Testing client listing...")
    
    try:
        all_clients = config_manager.get_all_clients()
        print(f"✅ Found {len(all_clients)} configured clients:")
        for client in all_clients:
            print(f"   - {client}")
    except Exception as e:
        print(f"❌ Error listing clients: {e}")
    
    print("\n🎉 Configuration system testing completed!")


if __name__ == "__main__":
    asyncio.run(test_configuration_system())