"""
Google Sheets integration for order persistence and customer data management.

This module handles writing orders, order items, and customer information
to Google Sheets with idempotent operations and error handling.
"""

import logging
import json
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
import asyncio
import os

import gspread
from google.oauth2.service_account import Credentials

logger = logging.getLogger(__name__)


class SheetsManager:
    """Manages Google Sheets operations for order persistence."""
    
    def __init__(self, spreadsheet_id: str, credentials_file: str = "credentials.json"):
        self.spreadsheet_id = spreadsheet_id
        self.credentials_file = credentials_file
        self.client = None
        self.spreadsheet = None
        
        # Sheet names
        self.orders_sheet_name = "Orders"
        self.order_items_sheet_name = "OrderItems"
        self.customers_sheet_name = "Customers"
        
        # Cache for preventing duplicate writes
        self.order_cache = {}
        self.cache_ttl_minutes = 2
        
        self.initialized = False
    
    async def initialize(self) -> bool:
        """Initialize Google Sheets client."""
        try:
            # Check if credentials file exists
            if not os.path.exists(self.credentials_file):
                logger.warning(f"Google Sheets credentials file not found: {self.credentials_file}")
                return False
            
            # Set up credentials
            scopes = [
                'https://www.googleapis.com/auth/spreadsheets',
                'https://www.googleapis.com/auth/drive'
            ]
            
            credentials = Credentials.from_service_account_file(
                self.credentials_file, 
                scopes=scopes
            )
            
            # Initialize client
            self.client = gspread.authorize(credentials)
            
            # Open spreadsheet
            self.spreadsheet = self.client.open_by_key(self.spreadsheet_id)
            
            # Ensure required sheets exist
            await self._ensure_sheets_exist()
            
            self.initialized = True
            logger.info(f"Google Sheets initialized successfully: {self.spreadsheet_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize Google Sheets: {e}")
            return False
    
    async def _ensure_sheets_exist(self):
        """Ensure all required sheets exist with proper headers."""
        try:
            # Orders sheet
            try:
                orders_sheet = self.spreadsheet.worksheet(self.orders_sheet_name)
            except gspread.WorksheetNotFound:
                orders_sheet = self.spreadsheet.add_worksheet(
                    title=self.orders_sheet_name, 
                    rows=1000, 
                    cols=20
                )
                
                # Add headers
                headers = [
                    'order_id', 'session_id', 'client_id', 'user_id', 'user_name', 'phone', 
                    'address', 'delivery_type', 'schedule', 'payment_method', 'subtotal', 
                    'tax_amount', 'delivery_fee', 'grand_total', 'currency', 'status', 
                    'created_at', 'updated_at', 'notes', 'special_instructions'
                ]
                orders_sheet.append_row(headers)
            
            # Order Items sheet
            try:
                items_sheet = self.spreadsheet.worksheet(self.order_items_sheet_name)
            except gspread.WorksheetNotFound:
                items_sheet = self.spreadsheet.add_worksheet(
                    title=self.order_items_sheet_name, 
                    rows=1000, 
                    cols=15
                )
                
                # Add headers
                headers = [
                    'order_id', 'line_no', 'sku', 'item_name', 'quantity', 'unit_price', 
                    'add_ons', 'special_instructions', 'line_total', 'category', 
                    'created_at', 'updated_at', 'status', 'notes', 'metadata'
                ]
                items_sheet.append_row(headers)
            
            # Customers sheet
            try:
                customers_sheet = self.spreadsheet.worksheet(self.customers_sheet_name)
            except gspread.WorksheetNotFound:
                customers_sheet = self.spreadsheet.add_worksheet(
                    title=self.customers_sheet_name, 
                    rows=1000, 
                    cols=15
                )
                
                # Add headers
                headers = [
                    'user_id', 'session_id', 'client_id', 'name', 'phone', 'email', 
                    'preferred_address', 'total_orders', 'total_spent', 'last_order_date', 
                    'created_at', 'updated_at', 'preferences', 'notes', 'status'
                ]
                customers_sheet.append_row(headers)
            
            logger.info("All required sheets exist with proper headers")
            
        except Exception as e:
            logger.error(f"Error ensuring sheets exist: {e}")
            raise
    
    async def write_order(self, order_data: Dict[str, Any]) -> bool:
        """
        Write order data to Google Sheets with idempotency.
        
        Args:
            order_data: Complete order information
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.initialized:
                logger.error("Sheets manager not initialized")
                return False
            
            order_id = order_data.get('order_id')
            if not order_id:
                logger.error("Order ID is required")
                return False
            
            # Check for duplicate orders (idempotency)
            if self._is_duplicate_order(order_id):
                logger.info(f"Order {order_id} already processed recently, skipping")
                return True
            
            # Write to Orders sheet
            success = await self._write_order_record(order_data)
            if not success:
                return False
            
            # Write to Order Items sheet
            success = await self._write_order_items(order_data)
            if not success:
                return False
            
            # Update customer record
            success = await self._update_customer_record(order_data)
            if not success:
                logger.warning("Failed to update customer record, but order was saved")
            
            # Cache this order to prevent duplicates
            self._cache_order(order_id)
            
            logger.info(f"Successfully wrote order {order_id} to Google Sheets")
            return True
            
        except Exception as e:
            logger.error(f"Error writing order to sheets: {e}")
            return False
    
    async def _write_order_record(self, order_data: Dict[str, Any]) -> bool:
        """Write main order record to Orders sheet."""
        try:
            orders_sheet = self.spreadsheet.worksheet(self.orders_sheet_name)
            
            # Prepare order row data
            now = datetime.now().isoformat()
            
            row_data = [
                order_data.get('order_id', ''),
                order_data.get('session_id', ''),
                order_data.get('client_id', ''),
                order_data.get('user_id', ''),
                order_data.get('user_name', ''),
                order_data.get('phone', ''),
                order_data.get('address', ''),
                order_data.get('delivery_type', 'delivery'),
                order_data.get('schedule', 'now'),
                order_data.get('payment_method', 'cod'),
                order_data.get('subtotal', 0),
                order_data.get('tax_amount', 0),
                order_data.get('delivery_fee', 0),
                order_data.get('grand_total', 0),
                order_data.get('currency', '₹'),
                order_data.get('status', 'pending'),
                order_data.get('created_at', now),
                now,  # updated_at
                order_data.get('notes', ''),
                order_data.get('special_instructions', '')
            ]
            
            # Check if order already exists
            existing_row = self._find_order_row(orders_sheet, order_data['order_id'])
            
            if existing_row:
                # Update existing row
                orders_sheet.update(f'A{existing_row}:T{existing_row}', [row_data])
                logger.info(f"Updated existing order row {existing_row}")
            else:
                # Add new row
                orders_sheet.append_row(row_data)
                logger.info("Added new order row")
            
            return True
            
        except Exception as e:
            logger.error(f"Error writing order record: {e}")
            return False
    
    async def _write_order_items(self, order_data: Dict[str, Any]) -> bool:
        """Write order items to OrderItems sheet."""
        try:
            items_sheet = self.spreadsheet.worksheet(self.order_items_sheet_name)
            order_id = order_data['order_id']
            
            # Delete existing items for this order (for updates)
            self._delete_order_items(items_sheet, order_id)
            
            # Write new items
            items = order_data.get('items', [])
            now = datetime.now().isoformat()
            
            for line_no, item in enumerate(items, 1):
                row_data = [
                    order_id,
                    line_no,
                    item.get('sku', ''),
                    item.get('name', ''),
                    item.get('quantity', 1),
                    item.get('unit_price', 0),
                    json.dumps(item.get('add_ons', [])),
                    item.get('special_instructions', ''),
                    item.get('line_total', 0),
                    item.get('category', ''),
                    order_data.get('created_at', now),
                    now,  # updated_at
                    'active',
                    '',  # notes
                    json.dumps(item.get('metadata', {}))
                ]
                
                items_sheet.append_row(row_data)
            
            logger.info(f"Wrote {len(items)} order items for order {order_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error writing order items: {e}")
            return False
    
    async def _update_customer_record(self, order_data: Dict[str, Any]) -> bool:
        """Update or create customer record."""
        try:
            customers_sheet = self.spreadsheet.worksheet(self.customers_sheet_name)
            
            user_id = order_data.get('user_id')
            if not user_id:
                return True  # Skip if no user ID
            
            # Find existing customer
            existing_row = self._find_customer_row(customers_sheet, user_id)
            
            now = datetime.now().isoformat()
            grand_total = order_data.get('grand_total', 0)
            
            if existing_row:
                # Update existing customer
                # Get current values
                current_data = customers_sheet.row_values(existing_row)
                
                # Update totals (assuming columns are in order)
                try:
                    current_orders = int(current_data[7]) if len(current_data) > 7 and current_data[7] else 0
                    current_spent = float(current_data[8]) if len(current_data) > 8 and current_data[8] else 0
                except (ValueError, IndexError):
                    current_orders = 0
                    current_spent = 0
                
                new_total_orders = current_orders + 1
                new_total_spent = current_spent + grand_total
                
                # Update specific columns
                updates = [
                    (f'D{existing_row}', order_data.get('user_name', '')),  # name
                    (f'E{existing_row}', order_data.get('phone', '')),  # phone
                    (f'G{existing_row}', order_data.get('address', '')),  # preferred_address
                    (f'H{existing_row}', new_total_orders),  # total_orders
                    (f'I{existing_row}', new_total_spent),  # total_spent
                    (f'J{existing_row}', now),  # last_order_date
                    (f'L{existing_row}', now),  # updated_at
                ]
                
                for cell, value in updates:
                    if value:  # Only update non-empty values
                        customers_sheet.update(cell, value)
                
            else:
                # Create new customer record
                row_data = [
                    user_id,
                    order_data.get('session_id', ''),
                    order_data.get('client_id', ''),
                    order_data.get('user_name', ''),
                    order_data.get('phone', ''),
                    '',  # email
                    order_data.get('address', ''),
                    1,  # total_orders
                    grand_total,  # total_spent
                    now,  # last_order_date
                    now,  # created_at
                    now,  # updated_at
                    '',  # preferences
                    '',  # notes
                    'active'  # status
                ]
                
                customers_sheet.append_row(row_data)
            
            return True
            
        except Exception as e:
            logger.error(f"Error updating customer record: {e}")
            return False
    
    def _find_order_row(self, sheet, order_id: str) -> Optional[int]:
        """Find the row number for an existing order."""
        try:
            # Get all order IDs (column A)
            order_ids = sheet.col_values(1)
            
            for i, existing_id in enumerate(order_ids[1:], 2):  # Skip header row
                if existing_id == order_id:
                    return i
            
            return None
            
        except Exception as e:
            logger.error(f"Error finding order row: {e}")
            return None
    
    def _find_customer_row(self, sheet, user_id: str) -> Optional[int]:
        """Find the row number for an existing customer."""
        try:
            # Get all user IDs (column A)
            user_ids = sheet.col_values(1)
            
            for i, existing_id in enumerate(user_ids[1:], 2):  # Skip header row
                if existing_id == user_id:
                    return i
            
            return None
            
        except Exception as e:
            logger.error(f"Error finding customer row: {e}")
            return None
    
    def _delete_order_items(self, sheet, order_id: str):
        """Delete existing order items for an order (for updates)."""
        try:
            # Get all order IDs from items sheet
            order_ids = sheet.col_values(1)
            
            # Find rows to delete (in reverse order to avoid index shifting)
            rows_to_delete = []
            for i, existing_id in enumerate(order_ids[1:], 2):  # Skip header row
                if existing_id == order_id:
                    rows_to_delete.append(i)
            
            # Delete rows in reverse order
            for row_num in reversed(rows_to_delete):
                sheet.delete_rows(row_num)
            
            if rows_to_delete:
                logger.info(f"Deleted {len(rows_to_delete)} existing order items for order {order_id}")
            
        except Exception as e:
            logger.error(f"Error deleting order items: {e}")
    
    def _is_duplicate_order(self, order_id: str) -> bool:
        """Check if order was recently processed (idempotency check)."""
        if order_id not in self.order_cache:
            return False
        
        cached_time = self.order_cache[order_id]
        time_diff = (datetime.now() - cached_time).total_seconds() / 60
        
        return time_diff < self.cache_ttl_minutes
    
    def _cache_order(self, order_id: str):
        """Cache order to prevent duplicate processing."""
        self.order_cache[order_id] = datetime.now()
        
        # Clean old cache entries
        cutoff_time = datetime.now()
        self.order_cache = {
            oid: timestamp for oid, timestamp in self.order_cache.items()
            if (cutoff_time - timestamp).total_seconds() / 60 < self.cache_ttl_minutes
        }
    
    async def get_order_by_id(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve order data by order ID."""
        try:
            if not self.initialized:
                return None
            
            orders_sheet = self.spreadsheet.worksheet(self.orders_sheet_name)
            
            # Find the order row
            row_num = self._find_order_row(orders_sheet, order_id)
            if not row_num:
                return None
            
            # Get order data
            row_data = orders_sheet.row_values(row_num)
            headers = orders_sheet.row_values(1)
            
            # Convert to dictionary
            order_data = {}
            for i, header in enumerate(headers):
                if i < len(row_data):
                    order_data[header] = row_data[i]
            
            # Get order items
            items_sheet = self.spreadsheet.worksheet(self.order_items_sheet_name)
            items_data = []
            
            all_items = items_sheet.get_all_records()
            for item in all_items:
                if item.get('order_id') == order_id:
                    items_data.append(item)
            
            order_data['items'] = items_data
            
            return order_data
            
        except Exception as e:
            logger.error(f"Error retrieving order {order_id}: {e}")
            return None
    
    async def get_customer_orders(self, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent orders for a customer."""
        try:
            if not self.initialized:
                return []
            
            orders_sheet = self.spreadsheet.worksheet(self.orders_sheet_name)
            all_orders = orders_sheet.get_all_records()
            
            # Filter orders for this user
            user_orders = [
                order for order in all_orders 
                if order.get('user_id') == user_id
            ]
            
            # Sort by created_at (most recent first)
            user_orders.sort(key=lambda x: x.get('created_at', ''), reverse=True)
            
            return user_orders[:limit]
            
        except Exception as e:
            logger.error(f"Error getting customer orders: {e}")
            return []
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get statistics about orders and customers."""
        try:
            if not self.initialized:
                return {"error": "Not initialized"}
            
            orders_sheet = self.spreadsheet.worksheet(self.orders_sheet_name)
            customers_sheet = self.spreadsheet.worksheet(self.customers_sheet_name)
            items_sheet = self.spreadsheet.worksheet(self.order_items_sheet_name)
            
            # Get counts (subtract 1 for header row)
            total_orders = len(orders_sheet.get_all_values()) - 1
            total_customers = len(customers_sheet.get_all_values()) - 1
            total_items = len(items_sheet.get_all_values()) - 1
            
            return {
                "total_orders": max(0, total_orders),
                "total_customers": max(0, total_customers),
                "total_order_items": max(0, total_items),
                "spreadsheet_id": self.spreadsheet_id,
                "initialized": self.initialized,
                "cache_size": len(self.order_cache)
            }
            
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return {"error": str(e)}