#!/usr/bin/env python3
"""
Configuration management CLI tool for the unified customer bot.
"""

import argparse
import json
import sys
from pathlib import Path
from app.services.config import ConfigurationManager, ConfigValidationError
from app.services.config_api import get_config_template


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(description="Configuration management for unified customer bot")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # List command
    list_parser = subparsers.add_parser("list", help="List all configured clients")
    
    # Show command
    show_parser = subparsers.add_parser("show", help="Show configuration for a client")
    show_parser.add_argument("client_id", help="Client ID to show")
    show_parser.add_argument("--json", action="store_true", help="Output as JSON")
    
    # Validate command
    validate_parser = subparsers.add_parser("validate", help="Validate a configuration file")
    validate_parser.add_argument("config_file", help="Configuration file to validate")
    
    # Create command
    create_parser = subparsers.add_parser("create", help="Create a new client configuration")
    create_parser.add_argument("client_id", help="Client ID to create")
    create_parser.add_argument("--template", choices=["restaurant", "retail", "service"], 
                              default="restaurant", help="Configuration template to use")
    create_parser.add_argument("--business-name", help="Business name")
    
    # Update command
    update_parser = subparsers.add_parser("update", help="Update client configuration")
    update_parser.add_argument("client_id", help="Client ID to update")
    update_parser.add_argument("config_file", help="Configuration file with updates")
    
    # Delete command
    delete_parser = subparsers.add_parser("delete", help="Delete client configuration")
    delete_parser.add_argument("client_id", help="Client ID to delete")
    delete_parser.add_argument("--confirm", action="store_true", help="Confirm deletion")
    
    # Template command
    template_parser = subparsers.add_parser("template", help="Generate configuration template")
    template_parser.add_argument("business_type", choices=["restaurant", "retail", "service"],
                                help="Business type for template")
    template_parser.add_argument("--output", help="Output file (default: stdout)")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    config_manager = ConfigurationManager()
    
    try:
        if args.command == "list":
            list_clients(config_manager)
        elif args.command == "show":
            show_client(config_manager, args.client_id, args.json)
        elif args.command == "validate":
            validate_config(config_manager, args.config_file)
        elif args.command == "create":
            create_client(config_manager, args.client_id, args.template, args.business_name)
        elif args.command == "update":
            update_client(config_manager, args.client_id, args.config_file)
        elif args.command == "delete":
            delete_client(config_manager, args.client_id, args.confirm)
        elif args.command == "template":
            generate_template(args.business_type, args.output)
    
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


def list_clients(config_manager: ConfigurationManager):
    """List all configured clients."""
    clients = config_manager.get_all_clients()
    
    if not clients:
        print("No clients configured.")
        return
    
    print(f"Found {len(clients)} configured clients:")
    print()
    
    for client_id in clients:
        try:
            config = config_manager.load_config(client_id)
            print(f"📋 {client_id}")
            print(f"   Business: {config.business_name}")
            print(f"   Type: {config.business_type}")
            print(f"   Tone: {config.tone}")
            print(f"   Language: {config.language}")
            print()
        except Exception as e:
            print(f"📋 {client_id}")
            print(f"   ❌ Error loading config: {e}")
            print()


def show_client(config_manager: ConfigurationManager, client_id: str, as_json: bool):
    """Show configuration for a specific client."""
    try:
        config = config_manager.load_config(client_id)
        
        if as_json:
            print(json.dumps(config.dict(), indent=2, default=str))
        else:
            print(f"Configuration for client: {client_id}")
            print("=" * 50)
            print(f"Business Name: {config.business_name}")
            print(f"Business Type: {config.business_type}")
            print(f"Tone: {config.tone}")
            print(f"Language: {config.language}")
            print(f"Escalation Threshold: {config.escalation_threshold}")
            print()
            
            print("Operating Hours:")
            for day, hours in config.operating_hours.items():
                print(f"  {day.capitalize()}: {hours}")
            print()
            
            print("FAQ Configuration:")
            print(f"  Max Documents: {config.faq_config.max_documents}")
            print(f"  Similarity Threshold: {config.faq_config.similarity_threshold}")
            print(f"  Max Citations: {config.faq_config.max_citations}")
            print()
            
            print("Order Configuration:")
            print(f"  Menu File: {config.order_config.menu_file}")
            print(f"  Min Order Value: ₹{config.order_config.business_rules.min_order_value}")
            print(f"  Free Delivery Threshold: ₹{config.order_config.business_rules.free_delivery_threshold}")
            print(f"  Tax Rate: {config.order_config.business_rules.tax_rate * 100}%")
            print()
            
            print("Support Configuration:")
            print(f"  Escalation Threshold: {config.support_config.escalation_threshold}")
            print(f"  Satisfaction Tracking: {config.support_config.satisfaction_tracking}")
            print(f"  Human Handoff: {config.support_config.human_handoff_enabled}")
            
    except ConfigValidationError as e:
        print(f"❌ Configuration error for client {client_id}: {e}")
    except Exception as e:
        print(f"❌ Error loading client {client_id}: {e}")


def validate_config(config_manager: ConfigurationManager, config_file: str):
    """Validate a configuration file."""
    try:
        with open(config_file, 'r') as f:
            config_data = json.load(f)
        
        config = config_manager.validate_config(config_data)
        print(f"✅ Configuration file {config_file} is valid")
        print(f"   Business: {config.business_name}")
        print(f"   Type: {config.business_type}")
        
    except FileNotFoundError:
        print(f"❌ Configuration file not found: {config_file}")
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in configuration file: {e}")
    except ConfigValidationError as e:
        print(f"❌ Configuration validation failed: {e}")


def create_client(config_manager: ConfigurationManager, client_id: str, template: str, business_name: str):
    """Create a new client configuration."""
    try:
        # Check if client already exists
        try:
            config_manager.load_config(client_id)
            print(f"❌ Client {client_id} already exists. Use 'update' command to modify.")
            return
        except ConfigValidationError:
            pass  # Client doesn't exist, which is what we want
        
        # Generate template
        config_data = get_config_template(template)
        
        if business_name:
            config_data["business_name"] = business_name
        
        # Validate and save
        config = config_manager.validate_config(config_data)
        success = config_manager.save_config(client_id, config)
        
        if success:
            print(f"✅ Created configuration for client: {client_id}")
            print(f"   Business: {config.business_name}")
            print(f"   Type: {config.business_type}")
            print(f"   Template: {template}")
        else:
            print(f"❌ Failed to save configuration for client: {client_id}")
            
    except Exception as e:
        print(f"❌ Error creating client {client_id}: {e}")


def update_client(config_manager: ConfigurationManager, client_id: str, config_file: str):
    """Update client configuration."""
    try:
        with open(config_file, 'r') as f:
            config_data = json.load(f)
        
        # Validate configuration
        config = config_manager.validate_config(config_data)
        
        # Save configuration
        success = config_manager.save_config(client_id, config)
        
        if success:
            print(f"✅ Updated configuration for client: {client_id}")
            print(f"   Business: {config.business_name}")
        else:
            print(f"❌ Failed to save configuration for client: {client_id}")
            
    except FileNotFoundError:
        print(f"❌ Configuration file not found: {config_file}")
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in configuration file: {e}")
    except ConfigValidationError as e:
        print(f"❌ Configuration validation failed: {e}")


def delete_client(config_manager: ConfigurationManager, client_id: str, confirm: bool):
    """Delete client configuration."""
    try:
        # Check if client exists
        config = config_manager.load_config(client_id)
        
        if not confirm:
            print(f"⚠️  This will delete configuration for: {config.business_name}")
            print("   Use --confirm flag to proceed with deletion.")
            return
        
        success = config_manager.delete_config(client_id)
        
        if success:
            print(f"✅ Deleted configuration for client: {client_id}")
        else:
            print(f"❌ Failed to delete configuration for client: {client_id}")
            
    except ConfigValidationError:
        print(f"❌ Client {client_id} not found")
    except Exception as e:
        print(f"❌ Error deleting client {client_id}: {e}")


def generate_template(business_type: str, output_file: str):
    """Generate configuration template."""
    try:
        template = get_config_template(business_type)
        template_json = json.dumps(template, indent=2)
        
        if output_file:
            with open(output_file, 'w') as f:
                f.write(template_json)
            print(f"✅ Template saved to: {output_file}")
        else:
            print(template_json)
            
    except Exception as e:
        print(f"❌ Error generating template: {e}")


if __name__ == "__main__":
    main()