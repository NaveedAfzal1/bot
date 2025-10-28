"""
Menu management and validation system.

This module handles menu loading, item validation, pricing calculations,
and business rules enforcement for order processing.
"""

import logging
import json
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
from datetime import datetime, time
import re

from app.services.config import ClientConfig

logger = logging.getLogger(__name__)


class MenuItem:
    """Represents a menu item with pricing and availability."""
    
    def __init__(self, sku: str, name: str, description: str, price: float, 
                 category: str, available: bool = True, compatible_addons: List[str] = None):
        self.sku = sku
        self.name = name
        self.description = description
        self.price = price
        self.category = category
        self.available = available
        self.compatible_addons = compatible_addons or []
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'sku': self.sku,
            'name': self.name,
            'description': self.description,
            'price': self.price,
            'category': self.category,
            'available': self.available,
            'compatible_addons': self.compatible_addons
        }


class MenuAddon:
    """Represents a menu add-on or modification."""
    
    def __init__(self, addon_id: str, name: str, price: float, available: bool = True):
        self.addon_id = addon_id
        self.name = name
        self.price = price
        self.available = available
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'addon_id': self.addon_id,
            'name': self.name,
            'price': self.price,
            'available': self.available
        }


class BusinessRules:
    """Business rules for order validation."""
    
    def __init__(self, rules_data: Dict[str, Any]):
        self.min_order_value = rules_data.get('min_order_value', 0)
        self.free_delivery_threshold = rules_data.get('free_delivery_threshold', 0)
        self.tax_rate = rules_data.get('tax_rate', 0)
        self.opening_time = rules_data.get('opening_time', '00:00')
        self.closing_time = rules_data.get('closing_time', '23:59')
        self.delivery_zones = rules_data.get('delivery_zones', [])
        self.max_order_items = rules_data.get('max_order_items', 50)
        self.order_timeout_minutes = rules_data.get('order_timeout_minutes', 30)
        self.delivery_fee = rules_data.get('delivery_fee', 0)


class MenuManager:
    """Manages menu items, pricing, and business rules."""
    
    def __init__(self, client_config: ClientConfig):
        self.client_config = client_config
        self.menu_file = client_config.order_config.menu_file
        self.business_rules = BusinessRules(client_config.order_config.business_rules.dict())
        
        # Menu data
        self.items: Dict[str, MenuItem] = {}
        self.addons: Dict[str, MenuAddon] = {}
        self.categories: Dict[str, List[str]] = {}
        self.inventory_status: Dict[str, Dict[str, Any]] = {}
        
        # Fuzzy matching for item names
        self.name_to_sku_map: Dict[str, str] = {}
        self.fuzzy_name_map: Dict[str, str] = {}
        
        self.loaded = False
        self.last_loaded = None
    
    async def load_menu(self) -> bool:
        """Load menu from the configured file."""
        try:
            menu_path = Path(self.menu_file)
            
            if not menu_path.exists():
                logger.error(f"Menu file not found: {self.menu_file}")
                return False
            
            with open(menu_path, 'r', encoding='utf-8') as f:
                menu_data = json.load(f)
            
            # Load items
            self.items.clear()
            self.categories.clear()
            
            for item_data in menu_data.get('items', []):
                item = MenuItem(
                    sku=item_data['sku'],
                    name=item_data['name'],
                    description=item_data.get('description', ''),
                    price=float(item_data['price']),
                    category=item_data.get('category', 'general'),
                    available=item_data.get('available', True),
                    compatible_addons=item_data.get('compatible_addons', [])
                )
                
                self.items[item.sku] = item
                
                # Build category mapping
                if item.category not in self.categories:
                    self.categories[item.category] = []
                self.categories[item.category].append(item.sku)
                
                # Build name mapping for fuzzy matching
                self.name_to_sku_map[item.name.lower()] = item.sku
                
                # Add variations for fuzzy matching
                name_variations = self._generate_name_variations(item.name)
                for variation in name_variations:
                    self.fuzzy_name_map[variation] = item.sku
            
            # Load add-ons
            self.addons.clear()
            
            for addon_id, addon_data in menu_data.get('addons', {}).items():
                addon = MenuAddon(
                    addon_id=addon_id,
                    name=addon_data['name'],
                    price=float(addon_data['price']),
                    available=addon_data.get('available', True)
                )
                
                self.addons[addon_id] = addon
            
            # Load inventory status
            self.inventory_status = menu_data.get('inventory', {})
            
            self.loaded = True
            self.last_loaded = datetime.now()
            
            logger.info(f"Loaded menu with {len(self.items)} items and {len(self.addons)} add-ons")
            return True
            
        except Exception as e:
            logger.error(f"Error loading menu: {e}")
            return False
    
    def _generate_name_variations(self, name: str) -> List[str]:
        """Generate name variations for fuzzy matching."""
        variations = []
        name_lower = name.lower()
        
        # Add the original name
        variations.append(name_lower)
        
        # Remove common words
        common_words = ['the', 'a', 'an', 'with', 'and', 'or']
        words = name_lower.split()
        filtered_words = [w for w in words if w not in common_words]
        if len(filtered_words) != len(words):
            variations.append(' '.join(filtered_words))
        
        # Add partial matches (first word, last word)
        if len(words) > 1:
            variations.append(words[0])  # First word
            variations.append(words[-1])  # Last word
        
        # Remove punctuation
        clean_name = re.sub(r'[^\w\s]', '', name_lower)
        if clean_name != name_lower:
            variations.append(clean_name)
        
        return list(set(variations))  # Remove duplicates
    
    def find_item_by_name(self, name: str) -> Optional[MenuItem]:
        """Find menu item by name with fuzzy matching."""
        if not self.loaded:
            return None
        
        name_lower = name.lower().strip()
        
        # Exact match first
        if name_lower in self.name_to_sku_map:
            sku = self.name_to_sku_map[name_lower]
            return self.items.get(sku)
        
        # Fuzzy match
        if name_lower in self.fuzzy_name_map:
            sku = self.fuzzy_name_map[name_lower]
            return self.items.get(sku)
        
        # Partial matching
        for item_name, sku in self.name_to_sku_map.items():
            if name_lower in item_name or item_name in name_lower:
                return self.items.get(sku)
        
        return None
    
    def find_similar_items(self, name: str, max_results: int = 3) -> List[Tuple[MenuItem, float]]:
        """Find similar items with similarity scores."""
        if not self.loaded:
            return []
        
        name_lower = name.lower().strip()
        name_words = set(name_lower.split())
        
        similarities = []
        
        for item in self.items.values():
            item_name_lower = item.name.lower()
            item_words = set(item_name_lower.split())
            
            # Calculate similarity based on word overlap
            if name_words and item_words:
                intersection = name_words.intersection(item_words)
                union = name_words.union(item_words)
                similarity = len(intersection) / len(union) if union else 0
                
                # Boost similarity for substring matches
                if name_lower in item_name_lower or item_name_lower in name_lower:
                    similarity += 0.3
                
                if similarity > 0.1:  # Minimum threshold
                    similarities.append((item, similarity))
        
        # Sort by similarity and return top results
        similarities.sort(key=lambda x: x[1], reverse=True)
        return similarities[:max_results]
    
    def validate_item(self, item_name: str) -> Tuple[bool, Optional[MenuItem], List[str]]:
        """Validate if an item exists and is available."""
        errors = []
        
        # Find the item
        item = self.find_item_by_name(item_name)
        
        if not item:
            # Try to find similar items
            similar_items = self.find_similar_items(item_name)
            if similar_items:
                suggestions = [f"{item.name} (₹{item.price})" for item, _ in similar_items]
                errors.append(f"Item '{item_name}' not found. Did you mean: {', '.join(suggestions)}?")
            else:
                errors.append(f"Item '{item_name}' not found in our menu")
            return False, None, errors
        
        # Check availability
        if not item.available:
            errors.append(f"{item.name} is currently unavailable")
            return False, item, errors
        
        # Check inventory status
        if item.sku in self.inventory_status:
            inventory_info = self.inventory_status[item.sku]
            if not inventory_info.get('available', True):
                reason = inventory_info.get('reason', 'temporarily unavailable')
                errors.append(f"{item.name} is {reason}")
                return False, item, errors
        
        return True, item, []
    
    def validate_addon(self, addon_name: str, item_sku: str) -> Tuple[bool, Optional[MenuAddon], List[str]]:
        """Validate if an add-on is compatible with an item."""
        errors = []
        
        # Find addon by name
        addon = None
        addon_name_lower = addon_name.lower()
        
        for addon_obj in self.addons.values():
            if addon_obj.name.lower() == addon_name_lower:
                addon = addon_obj
                break
        
        if not addon:
            errors.append(f"Add-on '{addon_name}' not available")
            return False, None, errors
        
        # Check if addon is available
        if not addon.available:
            errors.append(f"Add-on '{addon.name}' is currently unavailable")
            return False, addon, errors
        
        # Check compatibility with item
        item = self.items.get(item_sku)
        if item and addon.addon_id not in item.compatible_addons:
            errors.append(f"Add-on '{addon.name}' is not compatible with {item.name}")
            return False, addon, errors
        
        return True, addon, []
    
    def calculate_item_price(self, item: MenuItem, quantity: int, addons: List[str]) -> Dict[str, Any]:
        """Calculate total price for an item with add-ons."""
        base_price = item.price * quantity
        addon_price = 0
        addon_details = []
        
        for addon_name in addons:
            is_valid, addon, errors = self.validate_addon(addon_name, item.sku)
            if is_valid and addon:
                addon_price += addon.price * quantity
                addon_details.append({
                    'name': addon.name,
                    'price': addon.price,
                    'total': addon.price * quantity
                })
        
        total_price = base_price + addon_price
        
        return {
            'base_price': base_price,
            'addon_price': addon_price,
            'total_price': total_price,
            'addon_details': addon_details
        }
    
    def calculate_order_totals(self, items: List[Dict[str, Any]], delivery_type: str = "delivery") -> Dict[str, Any]:
        """Calculate complete order totals including tax and fees."""
        subtotal = 0
        item_details = []
        
        # Calculate item totals
        for item_data in items:
            item_name = item_data.get('item_name', '')
            quantity = item_data.get('quantity', 1)
            addons = item_data.get('add_ons', [])
            
            is_valid, item, errors = self.validate_item(item_name)
            if is_valid and item:
                pricing = self.calculate_item_price(item, quantity, addons)
                subtotal += pricing['total_price']
                
                item_details.append({
                    'sku': item.sku,
                    'name': item.name,
                    'quantity': quantity,
                    'unit_price': item.price,
                    'addons': pricing['addon_details'],
                    'line_total': pricing['total_price']
                })
        
        # Calculate tax
        tax_amount = subtotal * self.business_rules.tax_rate
        
        # Calculate delivery fee
        delivery_fee = 0
        if delivery_type == "delivery":
            if subtotal < self.business_rules.free_delivery_threshold:
                delivery_fee = self.business_rules.delivery_fee
        
        # Calculate grand total
        grand_total = subtotal + tax_amount + delivery_fee
        
        return {
            'subtotal': round(subtotal, 2),
            'tax_rate': self.business_rules.tax_rate,
            'tax_amount': round(tax_amount, 2),
            'delivery_fee': round(delivery_fee, 2),
            'grand_total': round(grand_total, 2),
            'item_details': item_details,
            'currency': '₹'
        }
    
    def validate_business_rules(self, order_data: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate order against business rules."""
        errors = []
        is_valid = True
        
        # Check minimum order value
        subtotal = order_data.get('subtotal', 0)
        if subtotal < self.business_rules.min_order_value:
            errors.append(f"Minimum order value is ₹{self.business_rules.min_order_value}. Current order: ₹{subtotal}")
            is_valid = False
        
        # Check maximum items
        total_items = sum(item.get('quantity', 0) for item in order_data.get('item_details', []))
        if total_items > self.business_rules.max_order_items:
            errors.append(f"Maximum {self.business_rules.max_order_items} items allowed per order. Current: {total_items}")
            is_valid = False
        
        # Check business hours
        current_time = datetime.now().time()
        opening_time = time.fromisoformat(self.business_rules.opening_time)
        closing_time = time.fromisoformat(self.business_rules.closing_time)
        
        if not (opening_time <= current_time <= closing_time):
            errors.append(f"We're currently closed. Business hours: {self.business_rules.opening_time} - {self.business_rules.closing_time}")
            is_valid = False
        
        return is_valid, errors
    
    def get_menu_summary(self) -> Dict[str, Any]:
        """Get a summary of the menu for display."""
        if not self.loaded:
            return {"error": "Menu not loaded"}
        
        summary = {
            'total_items': len(self.items),
            'total_addons': len(self.addons),
            'categories': {},
            'business_rules': {
                'min_order_value': self.business_rules.min_order_value,
                'free_delivery_threshold': self.business_rules.free_delivery_threshold,
                'tax_rate': f"{self.business_rules.tax_rate * 100}%",
                'business_hours': f"{self.business_rules.opening_time} - {self.business_rules.closing_time}"
            },
            'last_loaded': self.last_loaded.isoformat() if self.last_loaded else None
        }
        
        # Category breakdown
        for category, item_skus in self.categories.items():
            available_items = [
                {
                    'name': self.items[sku].name,
                    'price': self.items[sku].price,
                    'available': self.items[sku].available
                }
                for sku in item_skus
                if sku in self.items
            ]
            
            summary['categories'][category] = {
                'count': len(available_items),
                'items': available_items[:5]  # Show first 5 items
            }
        
        return summary
    
    def search_menu_items(self, query: str, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search menu items by query and optional category."""
        if not self.loaded:
            return []
        
        query_lower = query.lower()
        results = []
        
        for item in self.items.values():
            # Category filter
            if category and item.category.lower() != category.lower():
                continue
            
            # Text search in name and description
            if (query_lower in item.name.lower() or 
                query_lower in item.description.lower()):
                
                results.append({
                    'sku': item.sku,
                    'name': item.name,
                    'description': item.description,
                    'price': item.price,
                    'category': item.category,
                    'available': item.available
                })
        
        # Sort by relevance (name matches first)
        results.sort(key=lambda x: (
            query_lower not in x['name'].lower(),  # Name matches first
            x['name']  # Then alphabetically
        ))
        
        return results