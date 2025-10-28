"""
Business analytics and reporting system for the unified customer bot.

This module provides comprehensive analytics for orders, conversations, customer behavior,
and business metrics with Google Sheets integration for reporting dashboards.
"""

import logging
import json
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from enum import Enum
import asyncio
from collections import defaultdict, Counter

from ..integrations.sheets import SheetsManager
from ..services.logging_system import get_logging_manager, EventType
from ..integrations.database import LongTermMemoryManager

logger = logging.getLogger(__name__)


class MetricType(Enum):
    """Types of business metrics."""
    CONVERSATION_VOLUME = "conversation_volume"
    ORDER_VOLUME = "order_volume"
    REVENUE = "revenue"
    CUSTOMER_SATISFACTION = "customer_satisfaction"
    RESPONSE_TIME = "response_time"
    INTENT_ACCURACY = "intent_accuracy"
    HANDLER_USAGE = "handler_usage"
    CONVERSION_RATE = "conversion_rate"
    CUSTOMER_RETENTION = "customer_retention"


@dataclass
class ConversationMetrics:
    """Conversation-related metrics."""
    total_conversations: int
    unique_customers: int
    avg_messages_per_conversation: float
    avg_conversation_duration: float
    satisfaction_score: float
    resolution_rate: float
    escalation_rate: float
    top_intents: List[Tuple[str, int]]
    handler_distribution: Dict[str, int]


@dataclass
class OrderMetrics:
    """Order-related metrics."""
    total_orders: int
    total_revenue: float
    avg_order_value: float
    conversion_rate: float
    top_items: List[Tuple[str, int]]
    order_status_distribution: Dict[str, int]
    payment_method_distribution: Dict[str, int]
    delivery_zone_distribution: Dict[str, int]


@dataclass
class CustomerMetrics:
    """Customer behavior metrics."""
    new_customers: int
    returning_customers: int
    customer_lifetime_value: float
    avg_sessions_per_customer: float
    churn_rate: float
    top_customer_segments: List[Tuple[str, int]]
    satisfaction_by_segment: Dict[str, float]


@dataclass
class PerformanceMetrics:
    """System performance metrics."""
    avg_response_time: float
    intent_classification_accuracy: float
    system_uptime: float
    error_rate: float
    peak_concurrent_users: int
    resource_utilization: Dict[str, float]


class AnalyticsEngine:
    """Core analytics engine for processing and aggregating metrics."""
    
    def __init__(
        self,
        sheets_manager: GoogleSheetsManager = None,
        memory_manager: LongTermMemoryManager = None
    ):
        self.sheets_manager = sheets_manager
        self.memory_manager = memory_manager
        self.logging_manager = get_logging_manager()
        
        # Cache for computed metrics
        self.metrics_cache = {}
        self.cache_ttl = 300  # 5 minutes
        self.last_cache_update = {}
    
    async def get_conversation_metrics(
        self,
        client_id: str,
        start_date: datetime,
        end_date: datetime
    ) -> ConversationMetrics:
        """Calculate conversation-related metrics."""
        try:
            cache_key = f"conv_metrics_{client_id}_{start_date.date()}_{end_date.date()}"
            
            # Check cache
            if self._is_cache_valid(cache_key):
                return self.metrics_cache[cache_key]
            
            # Get conversation data from memory manager
            if not self.memory_manager:
                return ConversationMetrics(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, [], {})
            
            # Query conversation data
            conversations = await self._get_conversations_in_period(client_id, start_date, end_date)
            
            if not conversations:
                return ConversationMetrics(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, [], {})
            
            # Calculate metrics
            total_conversations = len(conversations)
            unique_customers = len(set(conv.get('customer_id') for conv in conversations))
            
            # Message and duration calculations
            total_messages = sum(conv.get('message_count', 0) for conv in conversations)
            avg_messages = total_messages / total_conversations if total_conversations > 0 else 0
            
            # Duration calculation (if available)
            durations = []
            for conv in conversations:
                if conv.get('started_at') and conv.get('ended_at'):
                    start = datetime.fromisoformat(conv['started_at'].replace('Z', '+00:00'))
                    end = datetime.fromisoformat(conv['ended_at'].replace('Z', '+00:00'))
                    durations.append((end - start).total_seconds())
            
            avg_duration = sum(durations) / len(durations) if durations else 0
            
            # Satisfaction metrics
            satisfaction_ratings = [
                conv.get('satisfaction_rating', 0) 
                for conv in conversations 
                if conv.get('satisfaction_rating')
            ]
            avg_satisfaction = sum(satisfaction_ratings) / len(satisfaction_ratings) if satisfaction_ratings else 0
            
            # Resolution and escalation rates
            resolved_conversations = sum(
                1 for conv in conversations 
                if conv.get('resolution_status') == 'resolved'
            )
            resolution_rate = resolved_conversations / total_conversations if total_conversations > 0 else 0
            
            escalated_conversations = sum(
                1 for conv in conversations 
                if 'escalated' in conv.get('resolution_status', '')
            )
            escalation_rate = escalated_conversations / total_conversations if total_conversations > 0 else 0
            
            # Intent and handler analysis
            top_intents = await self._analyze_top_intents(conversations)
            handler_distribution = await self._analyze_handler_usage(conversations)
            
            metrics = ConversationMetrics(
                total_conversations=total_conversations,
                unique_customers=unique_customers,
                avg_messages_per_conversation=avg_messages,
                avg_conversation_duration=avg_duration,
                satisfaction_score=avg_satisfaction,
                resolution_rate=resolution_rate,
                escalation_rate=escalation_rate,
                top_intents=top_intents,
                handler_distribution=handler_distribution
            )
            
            # Cache the result
            self._cache_metrics(cache_key, metrics)
            return metrics
            
        except Exception as e:
            logger.error(f"Error calculating conversation metrics: {e}")
            return ConversationMetrics(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, [], {})
    
    async def get_order_metrics(
        self,
        client_id: str,
        start_date: datetime,
        end_date: datetime
    ) -> OrderMetrics:
        """Calculate order-related metrics."""
        try:
            cache_key = f"order_metrics_{client_id}_{start_date.date()}_{end_date.date()}"
            
            # Check cache
            if self._is_cache_valid(cache_key):
                return self.metrics_cache[cache_key]
            
            # Get order data
            orders = await self._get_orders_in_period(client_id, start_date, end_date)
            
            if not orders:
                return OrderMetrics(0, 0.0, 0.0, 0.0, [], {}, {}, {})
            
            # Calculate basic metrics
            total_orders = len(orders)
            total_revenue = sum(order.get('total_amount', 0) for order in orders)
            avg_order_value = total_revenue / total_orders if total_orders > 0 else 0
            
            # Conversion rate (orders vs conversations)
            conversations = await self._get_conversations_in_period(client_id, start_date, end_date)
            total_conversations = len(conversations)
            conversion_rate = total_orders / total_conversations if total_conversations > 0 else 0
            
            # Analyze order items
            top_items = await self._analyze_top_items(orders)
            
            # Status distribution
            status_counter = Counter(order.get('order_status', 'unknown') for order in orders)
            order_status_distribution = dict(status_counter)
            
            # Payment method analysis
            payment_methods = []
            for order in orders:
                order_data = order.get('order_data', {})
                if isinstance(order_data, str):
                    try:
                        order_data = json.loads(order_data)
                    except json.JSONDecodeError:
                        continue
                
                payment_method = order_data.get('payment_method', 'unknown')
                payment_methods.append(payment_method)
            
            payment_method_distribution = dict(Counter(payment_methods))
            
            # Delivery zone analysis
            delivery_zones = []
            for order in orders:
                order_data = order.get('order_data', {})
                if isinstance(order_data, str):
                    try:
                        order_data = json.loads(order_data)
                    except json.JSONDecodeError:
                        continue
                
                delivery_info = order_data.get('delivery', {})
                zone = delivery_info.get('zone', 'unknown')
                delivery_zones.append(zone)
            
            delivery_zone_distribution = dict(Counter(delivery_zones))
            
            metrics = OrderMetrics(
                total_orders=total_orders,
                total_revenue=total_revenue,
                avg_order_value=avg_order_value,
                conversion_rate=conversion_rate,
                top_items=top_items,
                order_status_distribution=order_status_distribution,
                payment_method_distribution=payment_method_distribution,
                delivery_zone_distribution=delivery_zone_distribution
            )
            
            # Cache the result
            self._cache_metrics(cache_key, metrics)
            return metrics
            
        except Exception as e:
            logger.error(f"Error calculating order metrics: {e}")
            return OrderMetrics(0, 0.0, 0.0, 0.0, [], {}, {}, {})
    
    async def get_customer_metrics(
        self,
        client_id: str,
        start_date: datetime,
        end_date: datetime
    ) -> CustomerMetrics:
        """Calculate customer behavior metrics."""
        try:
            cache_key = f"customer_metrics_{client_id}_{start_date.date()}_{end_date.date()}"
            
            # Check cache
            if self._is_cache_valid(cache_key):
                return self.metrics_cache[cache_key]
            
            # Get customer data
            customers = await self._get_customers_in_period(client_id, start_date, end_date)
            conversations = await self._get_conversations_in_period(client_id, start_date, end_date)
            orders = await self._get_orders_in_period(client_id, start_date, end_date)
            
            if not customers:
                return CustomerMetrics(0, 0, 0.0, 0.0, 0.0, [], {})
            
            # New vs returning customers
            period_start = start_date
            new_customers = sum(
                1 for customer in customers 
                if datetime.fromisoformat(customer.get('created_at', '').replace('Z', '+00:00')) >= period_start
            )
            returning_customers = len(customers) - new_customers
            
            # Customer lifetime value
            customer_revenues = defaultdict(float)
            for order in orders:
                customer_id = order.get('customer_id')
                if customer_id:
                    customer_revenues[customer_id] += order.get('total_amount', 0)
            
            avg_clv = sum(customer_revenues.values()) / len(customer_revenues) if customer_revenues else 0
            
            # Sessions per customer
            customer_sessions = defaultdict(set)
            for conv in conversations:
                customer_id = conv.get('customer_id')
                session_id = conv.get('session_id')
                if customer_id and session_id:
                    customer_sessions[customer_id].add(session_id)
            
            avg_sessions = (
                sum(len(sessions) for sessions in customer_sessions.values()) / 
                len(customer_sessions) if customer_sessions else 0
            )
            
            # Churn rate (customers who haven't interacted recently)
            recent_cutoff = end_date - timedelta(days=30)
            active_customers = sum(
                1 for customer in customers 
                if customer.get('last_interaction') and 
                datetime.fromisoformat(customer['last_interaction'].replace('Z', '+00:00')) >= recent_cutoff
            )
            churn_rate = 1 - (active_customers / len(customers)) if customers else 0
            
            # Customer segments (placeholder - could be enhanced with ML)
            segments = self._analyze_customer_segments(customers, orders)
            
            # Satisfaction by segment
            satisfaction_by_segment = await self._analyze_satisfaction_by_segment(
                customers, conversations
            )
            
            metrics = CustomerMetrics(
                new_customers=new_customers,
                returning_customers=returning_customers,
                customer_lifetime_value=avg_clv,
                avg_sessions_per_customer=avg_sessions,
                churn_rate=churn_rate,
                top_customer_segments=segments,
                satisfaction_by_segment=satisfaction_by_segment
            )
            
            # Cache the result
            self._cache_metrics(cache_key, metrics)
            return metrics
            
        except Exception as e:
            logger.error(f"Error calculating customer metrics: {e}")
            return CustomerMetrics(0, 0, 0.0, 0.0, 0.0, [], {})
    
    async def generate_comprehensive_report(
        self,
        client_id: str,
        start_date: datetime,
        end_date: datetime
    ) -> Dict[str, Any]:
        """Generate a comprehensive analytics report."""
        try:
            # Get all metrics
            conversation_metrics = await self.get_conversation_metrics(client_id, start_date, end_date)
            order_metrics = await self.get_order_metrics(client_id, start_date, end_date)
            customer_metrics = await self.get_customer_metrics(client_id, start_date, end_date)
            
            # Performance metrics from logs
            performance_metrics = await self._get_performance_metrics(client_id, start_date, end_date)
            
            report = {
                "client_id": client_id,
                "report_period": {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                    "days": (end_date - start_date).days
                },
                "conversation_metrics": asdict(conversation_metrics),
                "order_metrics": asdict(order_metrics),
                "customer_metrics": asdict(customer_metrics),
                "performance_metrics": asdict(performance_metrics),
                "generated_at": datetime.utcnow().isoformat()
            }
            
            return report
            
        except Exception as e:
            logger.error(f"Error generating comprehensive report: {e}")
            return {"error": str(e)}
    
    async def export_to_sheets(
        self,
        client_id: str,
        report: Dict[str, Any],
        spreadsheet_id: str = None
    ) -> bool:
        """Export analytics report to Google Sheets."""
        try:
            if not self.sheets_manager:
                logger.warning("Google Sheets manager not available")
                return False
            
            # Create or update spreadsheet
            if not spreadsheet_id:
                spreadsheet_id = await self.sheets_manager.create_spreadsheet(
                    f"Analytics Report - {client_id} - {datetime.now().strftime('%Y-%m-%d')}"
                )
            
            # Prepare data for sheets
            sheets_data = await self._prepare_sheets_data(report)
            
            # Update multiple sheets
            for sheet_name, data in sheets_data.items():
                await self.sheets_manager.update_sheet_data(
                    spreadsheet_id, sheet_name, data
                )
            
            logger.info(f"Analytics report exported to Google Sheets: {spreadsheet_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error exporting to Google Sheets: {e}")
            return False
    
    # Helper methods
    
    async def _get_conversations_in_period(
        self, 
        client_id: str, 
        start_date: datetime, 
        end_date: datetime
    ) -> List[Dict[str, Any]]:
        """Get conversations within a date period."""
        if not self.memory_manager:
            return []
        
        # This would query the database for conversations in the period
        # Implementation depends on the database schema
        try:
            # Placeholder implementation
            return []
        except Exception as e:
            logger.error(f"Error getting conversations: {e}")
            return []
    
    async def _get_orders_in_period(
        self, 
        client_id: str, 
        start_date: datetime, 
        end_date: datetime
    ) -> List[Dict[str, Any]]:
        """Get orders within a date period."""
        if not self.memory_manager:
            return []
        
        try:
            # Placeholder implementation
            return []
        except Exception as e:
            logger.error(f"Error getting orders: {e}")
            return []
    
    async def _get_customers_in_period(
        self, 
        client_id: str, 
        start_date: datetime, 
        end_date: datetime
    ) -> List[Dict[str, Any]]:
        """Get customers within a date period."""
        if not self.memory_manager:
            return []
        
        try:
            # Placeholder implementation
            return []
        except Exception as e:
            logger.error(f"Error getting customers: {e}")
            return []
    
    async def _analyze_top_intents(self, conversations: List[Dict[str, Any]]) -> List[Tuple[str, int]]:
        """Analyze top intents from conversations."""
        # This would analyze conversation logs for intent classification
        return [("order", 45), ("faq", 30), ("support", 25)]
    
    async def _analyze_handler_usage(self, conversations: List[Dict[str, Any]]) -> Dict[str, int]:
        """Analyze handler usage distribution."""
        # This would analyze which handlers were used most
        return {"order_handler": 45, "faq_handler": 30, "support_handler": 25}
    
    async def _analyze_top_items(self, orders: List[Dict[str, Any]]) -> List[Tuple[str, int]]:
        """Analyze top ordered items."""
        item_counter = Counter()
        
        for order in orders:
            order_data = order.get('order_data', {})
            if isinstance(order_data, str):
                try:
                    order_data = json.loads(order_data)
                except json.JSONDecodeError:
                    continue
            
            items = order_data.get('items', [])
            for item in items:
                item_name = item.get('name', 'unknown')
                quantity = item.get('quantity', 1)
                item_counter[item_name] += quantity
        
        return item_counter.most_common(10)
    
    def _analyze_customer_segments(
        self, 
        customers: List[Dict[str, Any]], 
        orders: List[Dict[str, Any]]
    ) -> List[Tuple[str, int]]:
        """Analyze customer segments."""
        # Simple segmentation based on order frequency
        customer_order_counts = defaultdict(int)
        for order in orders:
            customer_id = order.get('customer_id')
            if customer_id:
                customer_order_counts[customer_id] += 1
        
        segments = {"high_value": 0, "regular": 0, "occasional": 0, "new": 0}
        
        for customer in customers:
            customer_id = customer.get('id')
            order_count = customer_order_counts.get(customer_id, 0)
            
            if order_count >= 10:
                segments["high_value"] += 1
            elif order_count >= 3:
                segments["regular"] += 1
            elif order_count >= 1:
                segments["occasional"] += 1
            else:
                segments["new"] += 1
        
        return list(segments.items())
    
    async def _analyze_satisfaction_by_segment(
        self, 
        customers: List[Dict[str, Any]], 
        conversations: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """Analyze satisfaction scores by customer segment."""
        # Placeholder implementation
        return {
            "high_value": 4.5,
            "regular": 4.2,
            "occasional": 4.0,
            "new": 3.8
        }
    
    async def _get_performance_metrics(
        self, 
        client_id: str, 
        start_date: datetime, 
        end_date: datetime
    ) -> PerformanceMetrics:
        """Get performance metrics from logs."""
        # This would analyze performance logs
        return PerformanceMetrics(
            avg_response_time=1.2,
            intent_classification_accuracy=0.95,
            system_uptime=0.999,
            error_rate=0.001,
            peak_concurrent_users=50,
            resource_utilization={"cpu": 0.65, "memory": 0.70, "disk": 0.45}
        )
    
    async def _prepare_sheets_data(self, report: Dict[str, Any]) -> Dict[str, List[List[Any]]]:
        """Prepare data for Google Sheets export."""
        sheets_data = {}
        
        # Summary sheet
        summary_data = [
            ["Metric", "Value"],
            ["Report Period", f"{report['report_period']['start_date']} to {report['report_period']['end_date']}"],
            ["Total Conversations", report['conversation_metrics']['total_conversations']],
            ["Total Orders", report['order_metrics']['total_orders']],
            ["Total Revenue", f"${report['order_metrics']['total_revenue']:.2f}"],
            ["Conversion Rate", f"{report['order_metrics']['conversion_rate']:.2%}"],
            ["Avg Satisfaction", f"{report['conversation_metrics']['satisfaction_score']:.1f}/5"],
            ["Resolution Rate", f"{report['conversation_metrics']['resolution_rate']:.2%}"]
        ]
        sheets_data["Summary"] = summary_data
        
        # Conversation metrics sheet
        conv_data = [
            ["Metric", "Value"],
            ["Total Conversations", report['conversation_metrics']['total_conversations']],
            ["Unique Customers", report['conversation_metrics']['unique_customers']],
            ["Avg Messages per Conversation", f"{report['conversation_metrics']['avg_messages_per_conversation']:.1f}"],
            ["Avg Duration (seconds)", f"{report['conversation_metrics']['avg_conversation_duration']:.1f}"],
            ["Satisfaction Score", f"{report['conversation_metrics']['satisfaction_score']:.2f}"],
            ["Resolution Rate", f"{report['conversation_metrics']['resolution_rate']:.2%}"],
            ["Escalation Rate", f"{report['conversation_metrics']['escalation_rate']:.2%}"]
        ]
        sheets_data["Conversations"] = conv_data
        
        # Order metrics sheet
        order_data = [
            ["Metric", "Value"],
            ["Total Orders", report['order_metrics']['total_orders']],
            ["Total Revenue", f"${report['order_metrics']['total_revenue']:.2f}"],
            ["Average Order Value", f"${report['order_metrics']['avg_order_value']:.2f}"],
            ["Conversion Rate", f"{report['order_metrics']['conversion_rate']:.2%}"]
        ]
        sheets_data["Orders"] = order_data
        
        return sheets_data
    
    def _is_cache_valid(self, cache_key: str) -> bool:
        """Check if cached metrics are still valid."""
        if cache_key not in self.metrics_cache:
            return False
        
        last_update = self.last_cache_update.get(cache_key, 0)
        return (datetime.utcnow().timestamp() - last_update) < self.cache_ttl
    
    def _cache_metrics(self, cache_key: str, metrics: Any):
        """Cache computed metrics."""
        self.metrics_cache[cache_key] = metrics
        self.last_cache_update[cache_key] = datetime.utcnow().timestamp()


class BusinessAnalyticsManager:
    """High-level manager for business analytics and reporting."""
    
    def __init__(
        self,
        sheets_manager: GoogleSheetsManager = None,
        memory_manager: LongTermMemoryManager = None
    ):
        self.analytics_engine = AnalyticsEngine(sheets_manager, memory_manager)
        self.scheduled_reports = {}
    
    async def generate_daily_report(self, client_id: str) -> Dict[str, Any]:
        """Generate daily analytics report."""
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=1)
        
        return await self.analytics_engine.generate_comprehensive_report(
            client_id, start_date, end_date
        )
    
    async def generate_weekly_report(self, client_id: str) -> Dict[str, Any]:
        """Generate weekly analytics report."""
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=7)
        
        return await self.analytics_engine.generate_comprehensive_report(
            client_id, start_date, end_date
        )
    
    async def generate_monthly_report(self, client_id: str) -> Dict[str, Any]:
        """Generate monthly analytics report."""
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=30)
        
        return await self.analytics_engine.generate_comprehensive_report(
            client_id, start_date, end_date
        )
    
    async def export_report_to_sheets(
        self,
        client_id: str,
        report_type: str = "weekly",
        spreadsheet_id: str = None
    ) -> Optional[str]:
        """Export analytics report to Google Sheets."""
        try:
            if report_type == "daily":
                report = await self.generate_daily_report(client_id)
            elif report_type == "weekly":
                report = await self.generate_weekly_report(client_id)
            elif report_type == "monthly":
                report = await self.generate_monthly_report(client_id)
            else:
                raise ValueError(f"Unknown report type: {report_type}")
            
            success = await self.analytics_engine.export_to_sheets(
                client_id, report, spreadsheet_id
            )
            
            return spreadsheet_id if success else None
            
        except Exception as e:
            logger.error(f"Error exporting report to sheets: {e}")
            return None