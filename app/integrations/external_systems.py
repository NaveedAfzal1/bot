"""
External system integrations for the unified customer bot.

This module provides integrations with external systems including enhanced Google Sheets,
webhook management, database connection pooling, and third-party service integrations.
"""

import logging
import json
import asyncio
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timedelta
import hashlib
import hmac
from dataclasses import dataclass
from enum import Enum

import httpx
import asyncpg
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from ..services.logging_system import get_logging_manager, EventType
from ..services.error_handler import get_error_handler, ErrorContext, BusinessLogicError

logger = logging.getLogger(__name__)


class IntegrationType(Enum):
    """Types of external integrations."""
    GOOGLE_SHEETS = "google_sheets"
    WEBHOOK = "webhook"
    DATABASE = "database"
    EMAIL = "email"
    SMS = "sms"
    PAYMENT = "payment"
    INVENTORY = "inventory"
    CRM = "crm"


@dataclass
class WebhookConfig:
    """Configuration for webhook endpoints."""
    url: str
    secret: Optional[str] = None
    headers: Optional[Dict[str, str]] = None
    timeout: int = 30
    retry_attempts: int = 3
    retry_delay: float = 1.0


@dataclass
class DatabaseConfig:
    """Configuration for database connections."""
    url: str
    pool_size: int = 10
    max_overflow: int = 20
    pool_timeout: int = 30
    pool_recycle: int = 3600
    echo: bool = False


class DatabaseConnectionManager:
    """Manages database connections with connection pooling."""
    
    def __init__(self, config: DatabaseConfig):
        self.config = config
        self.engine = None
        self.session_factory = None
        self.initialized = False
    
    async def initialize(self):
        """Initialize database connection pool."""
        try:
            self.engine = create_async_engine(
                self.config.url,
                poolclass=QueuePool,
                pool_size=self.config.pool_size,
                max_overflow=self.config.max_overflow,
                pool_timeout=self.config.pool_timeout,
                pool_recycle=self.config.pool_recycle,
                echo=self.config.echo
            )
            
            self.session_factory = sessionmaker(
                self.engine,
                class_=AsyncSession,
                expire_on_commit=False
            )
            
            # Test connection
            async with self.engine.begin() as conn:
                await conn.execute("SELECT 1")
            
            self.initialized = True
            logger.info("Database connection pool initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize database connection pool: {e}")
            raise
    
    async def get_session(self) -> AsyncSession:
        """Get a database session from the pool."""
        if not self.initialized:
            await self.initialize()
        
        return self.session_factory()
    
    async def execute_query(self, query: str, params: List[Any] = None) -> List[Dict[str, Any]]:
        """Execute a query and return results."""
        async with self.get_session() as session:
            result = await session.execute(query, params or [])
            return [dict(row) for row in result.fetchall()]
    
    async def execute_transaction(self, operations: List[Callable]) -> bool:
        """Execute multiple operations in a transaction."""
        async with self.get_session() as session:
            try:
                async with session.begin():
                    for operation in operations:
                        await operation(session)
                
                await session.commit()
                return True
                
            except Exception as e:
                await session.rollback()
                logger.error(f"Transaction failed: {e}")
                return False
    
    async def close(self):
        """Close database connections."""
        if self.engine:
            await self.engine.dispose()
            logger.info("Database connections closed")


class WebhookManager:
    """Manages webhook delivery and retry logic."""
    
    def __init__(self):
        self.webhooks = {}
        self.delivery_queue = asyncio.Queue()
        self.worker_tasks = []
        self.running = False
    
    def register_webhook(self, name: str, config: WebhookConfig):
        """Register a webhook endpoint."""
        self.webhooks[name] = config
        logger.info(f"Registered webhook: {name} -> {config.url}")
    
    async def send_webhook(
        self,
        webhook_name: str,
        payload: Dict[str, Any],
        event_type: str = "generic",
        client_id: str = None
    ) -> bool:
        """Send webhook payload to registered endpoint."""
        if webhook_name not in self.webhooks:
            logger.error(f"Webhook not found: {webhook_name}")
            return False
        
        webhook_config = self.webhooks[webhook_name]
        
        # Add to delivery queue
        delivery_item = {
            "webhook_name": webhook_name,
            "config": webhook_config,
            "payload": payload,
            "event_type": event_type,
            "client_id": client_id,
            "timestamp": datetime.utcnow().isoformat(),
            "attempts": 0
        }
        
        await self.delivery_queue.put(delivery_item)
        return True
    
    async def start_workers(self, num_workers: int = 3):
        """Start webhook delivery workers."""
        self.running = True
        
        for i in range(num_workers):
            task = asyncio.create_task(self._webhook_worker(f"worker-{i}"))
            self.worker_tasks.append(task)
        
        logger.info(f"Started {num_workers} webhook workers")
    
    async def stop_workers(self):
        """Stop webhook delivery workers."""
        self.running = False
        
        # Cancel all worker tasks
        for task in self.worker_tasks:
            task.cancel()
        
        # Wait for tasks to complete
        await asyncio.gather(*self.worker_tasks, return_exceptions=True)
        self.worker_tasks.clear()
        
        logger.info("Stopped webhook workers")
    
    async def _webhook_worker(self, worker_name: str):
        """Worker process for delivering webhooks."""
        logger.info(f"Webhook worker {worker_name} started")
        
        while self.running:
            try:
                # Get delivery item from queue
                delivery_item = await asyncio.wait_for(
                    self.delivery_queue.get(), timeout=1.0
                )
                
                success = await self._deliver_webhook(delivery_item)
                
                if not success and delivery_item["attempts"] < delivery_item["config"].retry_attempts:
                    # Retry with exponential backoff
                    delivery_item["attempts"] += 1
                    delay = delivery_item["config"].retry_delay * (2 ** (delivery_item["attempts"] - 1))
                    
                    logger.info(f"Retrying webhook {delivery_item['webhook_name']} in {delay}s")
                    await asyncio.sleep(delay)
                    await self.delivery_queue.put(delivery_item)
                
                self.delivery_queue.task_done()
                
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Webhook worker {worker_name} error: {e}")
    
    async def _deliver_webhook(self, delivery_item: Dict[str, Any]) -> bool:
        """Deliver a single webhook."""
        config = delivery_item["config"]
        payload = delivery_item["payload"]
        
        try:
            # Prepare headers
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "UnifiedCustomerBot/1.0",
                "X-Event-Type": delivery_item["event_type"],
                "X-Timestamp": delivery_item["timestamp"]
            }
            
            if config.headers:
                headers.update(config.headers)
            
            # Add signature if secret is provided
            if config.secret:
                payload_str = json.dumps(payload, sort_keys=True)
                signature = hmac.new(
                    config.secret.encode(),
                    payload_str.encode(),
                    hashlib.sha256
                ).hexdigest()
                headers["X-Signature"] = f"sha256={signature}"
            
            # Send webhook
            async with httpx.AsyncClient(timeout=config.timeout) as client:
                response = await client.post(
                    config.url,
                    json=payload,
                    headers=headers
                )
                
                if response.status_code in [200, 201, 202]:
                    logger.info(f"Webhook delivered successfully: {delivery_item['webhook_name']}")
                    
                    # Log successful delivery
                    logging_manager = get_logging_manager()
                    conv_logger = logging_manager.get_conversation_logger()
                    
                    await conv_logger.log_conversation_event(
                        EventType.SYSTEM_EVENT,
                        "webhook",
                        delivery_item.get("client_id", "system"),
                        {
                            "webhook_name": delivery_item["webhook_name"],
                            "event_type": delivery_item["event_type"],
                            "status": "delivered",
                            "response_code": response.status_code,
                            "attempts": delivery_item["attempts"] + 1
                        }
                    )
                    
                    return True
                else:
                    logger.error(f"Webhook delivery failed: {response.status_code} - {response.text}")
                    return False
                    
        except Exception as e:
            logger.error(f"Webhook delivery error: {e}")
            return False


class EnhancedGoogleSheetsIntegration:
    """Enhanced Google Sheets integration with advanced features."""
    
    def __init__(self, credentials_path: str = None):
        self.credentials_path = credentials_path
        self.client = None
        self.initialized = False
        self.sheet_cache = {}
        self.cache_ttl = 300  # 5 minutes
    
    async def initialize(self):
        """Initialize Google Sheets client."""
        try:
            import gspread
            from google.oauth2.service_account import Credentials
            
            if self.credentials_path:
                credentials = Credentials.from_service_account_file(
                    self.credentials_path,
                    scopes=[
                        "https://www.googleapis.com/auth/spreadsheets",
                        "https://www.googleapis.com/auth/drive"
                    ]
                )
                self.client = gspread.authorize(credentials)
            else:
                # Use default credentials
                self.client = gspread.service_account()
            
            self.initialized = True
            logger.info("Google Sheets integration initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize Google Sheets: {e}")
            raise
    
    async def create_order_tracking_sheet(
        self,
        client_id: str,
        sheet_name: str = None
    ) -> str:
        """Create a new sheet for order tracking."""
        if not self.initialized:
            await self.initialize()
        
        sheet_name = sheet_name or f"Orders_{client_id}_{datetime.now().strftime('%Y%m%d')}"
        
        try:
            # Create new spreadsheet
            spreadsheet = self.client.create(sheet_name)
            
            # Set up headers
            headers = [
                "Order ID", "Customer Name", "Phone", "Email", "Items", 
                "Total Amount", "Status", "Order Time", "Delivery Address",
                "Payment Method", "Notes", "Last Updated"
            ]
            
            worksheet = spreadsheet.sheet1
            worksheet.update('A1:L1', [headers])
            
            # Format headers
            worksheet.format('A1:L1', {
                "backgroundColor": {"red": 0.2, "green": 0.6, "blue": 0.9},
                "textFormat": {"bold": True, "foregroundColor": {"red": 1, "green": 1, "blue": 1}}
            })
            
            # Set column widths
            worksheet.columns_auto_resize(0, 11)
            
            logger.info(f"Created order tracking sheet: {spreadsheet.id}")
            return spreadsheet.id
            
        except Exception as e:
            logger.error(f"Failed to create order tracking sheet: {e}")
            raise
    
    async def add_order_to_sheet(
        self,
        spreadsheet_id: str,
        order_data: Dict[str, Any],
        worksheet_name: str = None
    ) -> bool:
        """Add order data to tracking sheet."""
        if not self.initialized:
            await self.initialize()
        
        try:
            spreadsheet = self.client.open_by_key(spreadsheet_id)
            worksheet = spreadsheet.sheet1 if not worksheet_name else spreadsheet.worksheet(worksheet_name)
            
            # Prepare order row
            order_row = [
                order_data.get("order_id", ""),
                order_data.get("customer_name", ""),
                order_data.get("phone", ""),
                order_data.get("email", ""),
                json.dumps(order_data.get("items", [])),
                order_data.get("total_amount", 0),
                order_data.get("status", "pending"),
                order_data.get("order_time", datetime.utcnow().isoformat()),
                order_data.get("delivery_address", ""),
                order_data.get("payment_method", ""),
                order_data.get("notes", ""),
                datetime.utcnow().isoformat()
            ]
            
            # Add row to sheet
            worksheet.append_row(order_row)
            
            logger.info(f"Added order {order_data.get('order_id')} to sheet {spreadsheet_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add order to sheet: {e}")
            return False
    
    async def update_order_status(
        self,
        spreadsheet_id: str,
        order_id: str,
        new_status: str,
        notes: str = None
    ) -> bool:
        """Update order status in tracking sheet."""
        if not self.initialized:
            await self.initialize()
        
        try:
            spreadsheet = self.client.open_by_key(spreadsheet_id)
            worksheet = spreadsheet.sheet1
            
            # Find order row
            orders = worksheet.get_all_records()
            
            for i, order in enumerate(orders, start=2):  # Start from row 2 (after headers)
                if order.get("Order ID") == order_id:
                    # Update status and notes
                    updates = [
                        {"range": f"G{i}", "values": [[new_status]]},  # Status column
                        {"range": f"L{i}", "values": [[datetime.utcnow().isoformat()]]}  # Last Updated
                    ]
                    
                    if notes:
                        updates.append({"range": f"K{i}", "values": [[notes]]})  # Notes column
                    
                    worksheet.batch_update(updates)
                    
                    logger.info(f"Updated order {order_id} status to {new_status}")
                    return True
            
            logger.warning(f"Order {order_id} not found in sheet {spreadsheet_id}")
            return False
            
        except Exception as e:
            logger.error(f"Failed to update order status: {e}")
            return False
    
    async def create_analytics_dashboard(
        self,
        client_id: str,
        analytics_data: Dict[str, Any]
    ) -> str:
        """Create analytics dashboard in Google Sheets."""
        if not self.initialized:
            await self.initialize()
        
        try:
            sheet_name = f"Analytics_Dashboard_{client_id}_{datetime.now().strftime('%Y%m%d')}"
            spreadsheet = self.client.create(sheet_name)
            
            # Create multiple worksheets for different metrics
            worksheets = {
                "Summary": self._create_summary_sheet,
                "Conversations": self._create_conversation_metrics_sheet,
                "Orders": self._create_order_metrics_sheet,
                "Customers": self._create_customer_metrics_sheet
            }
            
            for ws_name, creator_func in worksheets.items():
                if ws_name != "Summary":
                    worksheet = spreadsheet.add_worksheet(title=ws_name, rows=100, cols=20)
                else:
                    worksheet = spreadsheet.sheet1
                    worksheet.update_title("Summary")
                
                await creator_func(worksheet, analytics_data)
            
            logger.info(f"Created analytics dashboard: {spreadsheet.id}")
            return spreadsheet.id
            
        except Exception as e:
            logger.error(f"Failed to create analytics dashboard: {e}")
            raise
    
    async def _create_summary_sheet(self, worksheet, analytics_data: Dict[str, Any]):
        """Create summary metrics sheet."""
        conv_metrics = analytics_data.get("conversation_metrics", {})
        order_metrics = analytics_data.get("order_metrics", {})
        customer_metrics = analytics_data.get("customer_metrics", {})
        
        data = [
            ["Metric", "Value", "Period"],
            ["Total Conversations", conv_metrics.get("total_conversations", 0), analytics_data.get("period", "")],
            ["Unique Customers", conv_metrics.get("unique_customers", 0), ""],
            ["Total Orders", order_metrics.get("total_orders", 0), ""],
            ["Total Revenue", f"${order_metrics.get('total_revenue', 0):.2f}", ""],
            ["Conversion Rate", f"{order_metrics.get('conversion_rate', 0):.2%}", ""],
            ["Avg Order Value", f"${order_metrics.get('avg_order_value', 0):.2f}", ""],
            ["Customer Satisfaction", f"{conv_metrics.get('satisfaction_score', 0):.1f}/5", ""],
            ["Resolution Rate", f"{conv_metrics.get('resolution_rate', 0):.2%}", ""],
            ["New Customers", customer_metrics.get("new_customers", 0), ""],
            ["Returning Customers", customer_metrics.get("returning_customers", 0), ""]
        ]
        
        worksheet.update('A1:C11', data)
        
        # Format headers
        worksheet.format('A1:C1', {
            "backgroundColor": {"red": 0.2, "green": 0.6, "blue": 0.9},
            "textFormat": {"bold": True, "foregroundColor": {"red": 1, "green": 1, "blue": 1}}
        })
    
    async def _create_conversation_metrics_sheet(self, worksheet, analytics_data: Dict[str, Any]):
        """Create conversation metrics sheet."""
        conv_metrics = analytics_data.get("conversation_metrics", {})
        
        data = [
            ["Metric", "Value"],
            ["Total Conversations", conv_metrics.get("total_conversations", 0)],
            ["Unique Customers", conv_metrics.get("unique_customers", 0)],
            ["Avg Messages per Conversation", f"{conv_metrics.get('avg_messages_per_conversation', 0):.1f}"],
            ["Avg Duration (seconds)", f"{conv_metrics.get('avg_conversation_duration', 0):.1f}"],
            ["Satisfaction Score", f"{conv_metrics.get('satisfaction_score', 0):.2f}"],
            ["Resolution Rate", f"{conv_metrics.get('resolution_rate', 0):.2%}"],
            ["Escalation Rate", f"{conv_metrics.get('escalation_rate', 0):.2%}"]
        ]
        
        worksheet.update('A1:B8', data)
        
        # Add top intents if available
        top_intents = conv_metrics.get("top_intents", [])
        if top_intents:
            worksheet.update('D1', [["Top Intents"]])
            worksheet.update('D2', [["Intent", "Count"]])
            
            intent_data = [[intent, count] for intent, count in top_intents[:10]]
            worksheet.update(f'D3:E{3+len(intent_data)-1}', intent_data)
    
    async def _create_order_metrics_sheet(self, worksheet, analytics_data: Dict[str, Any]):
        """Create order metrics sheet."""
        order_metrics = analytics_data.get("order_metrics", {})
        
        data = [
            ["Metric", "Value"],
            ["Total Orders", order_metrics.get("total_orders", 0)],
            ["Total Revenue", f"${order_metrics.get('total_revenue', 0):.2f}"],
            ["Average Order Value", f"${order_metrics.get('avg_order_value', 0):.2f}"],
            ["Conversion Rate", f"{order_metrics.get('conversion_rate', 0):.2%}"]
        ]
        
        worksheet.update('A1:B5', data)
        
        # Add top items if available
        top_items = order_metrics.get("top_items", [])
        if top_items:
            worksheet.update('D1', [["Top Items"]])
            worksheet.update('D2', [["Item", "Quantity"]])
            
            item_data = [[item, quantity] for item, quantity in top_items[:10]]
            worksheet.update(f'D3:E{3+len(item_data)-1}', item_data)
    
    async def _create_customer_metrics_sheet(self, worksheet, analytics_data: Dict[str, Any]):
        """Create customer metrics sheet."""
        customer_metrics = analytics_data.get("customer_metrics", {})
        
        data = [
            ["Metric", "Value"],
            ["New Customers", customer_metrics.get("new_customers", 0)],
            ["Returning Customers", customer_metrics.get("returning_customers", 0)],
            ["Customer Lifetime Value", f"${customer_metrics.get('customer_lifetime_value', 0):.2f}"],
            ["Avg Sessions per Customer", f"{customer_metrics.get('avg_sessions_per_customer', 0):.1f}"],
            ["Churn Rate", f"{customer_metrics.get('churn_rate', 0):.2%}"]
        ]
        
        worksheet.update('A1:B6', data)


class ExternalSystemsManager:
    """Central manager for all external system integrations."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.database_manager = None
        self.webhook_manager = WebhookManager()
        self.sheets_integration = None
        self.integrations = {}
        
        self.initialize_integrations()
    
    def initialize_integrations(self):
        """Initialize all configured integrations."""
        # Initialize database connection manager
        if "database" in self.config:
            db_config = DatabaseConfig(**self.config["database"])
            self.database_manager = DatabaseConnectionManager(db_config)
        
        # Initialize Google Sheets integration
        if "google_sheets" in self.config:
            credentials_path = self.config["google_sheets"].get("credentials_path")
            self.sheets_integration = EnhancedGoogleSheetsIntegration(credentials_path)
        
        # Register webhooks
        if "webhooks" in self.config:
            for name, webhook_config in self.config["webhooks"].items():
                config = WebhookConfig(**webhook_config)
                self.webhook_manager.register_webhook(name, config)
    
    async def initialize_async_components(self):
        """Initialize async components."""
        if self.database_manager:
            await self.database_manager.initialize()
        
        if self.sheets_integration:
            await self.sheets_integration.initialize()
        
        # Start webhook workers
        await self.webhook_manager.start_workers()
        
        logger.info("External systems manager initialized")
    
    async def shutdown(self):
        """Shutdown all integrations."""
        if self.database_manager:
            await self.database_manager.close()
        
        await self.webhook_manager.stop_workers()
        
        logger.info("External systems manager shutdown")
    
    def get_database_manager(self) -> Optional[DatabaseConnectionManager]:
        """Get database connection manager."""
        return self.database_manager
    
    def get_webhook_manager(self) -> WebhookManager:
        """Get webhook manager."""
        return self.webhook_manager
    
    def get_sheets_integration(self) -> Optional[EnhancedGoogleSheetsIntegration]:
        """Get Google Sheets integration."""
        return self.sheets_integration


# Global external systems manager
_external_systems_manager: Optional[ExternalSystemsManager] = None


def get_external_systems_manager() -> ExternalSystemsManager:
    """Get the global external systems manager."""
    global _external_systems_manager
    if _external_systems_manager is None:
        _external_systems_manager = ExternalSystemsManager({})
    return _external_systems_manager


async def initialize_external_systems(config: Dict[str, Any]) -> ExternalSystemsManager:
    """Initialize the global external systems manager."""
    global _external_systems_manager
    _external_systems_manager = ExternalSystemsManager(config)
    await _external_systems_manager.initialize_async_components()
    return _external_systems_manager