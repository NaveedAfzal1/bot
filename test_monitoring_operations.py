#!/usr/bin/env python3
"""
Test script for monitoring and operational management systems.
"""

import asyncio
import os
import json
import time
from datetime import datetime, timedelta

from app.services.monitoring import (
    MetricsCollector, HealthCheckManager, HealthCheck, HealthStatus,
    get_metrics_collector, get_health_check_manager, initialize_monitoring
)
from app.services.operations import (
    ServiceManager, MaintenanceModeManager, GracefulShutdownManager,
    MaintenanceMode, MaintenanceWindow, get_service_manager, initialize_operations
)


async def test_metrics_collector():
    """Test metrics collection functionality."""
    print("Testing Metrics Collector...")
    
    metrics = get_metrics_collector()
    
    # Test request metrics
    metrics.record_request("test_client", "order_handler", "success", 1.23)
    metrics.record_request("test_client", "faq_handler", "success", 0.45)
    metrics.record_request("test_client", "order_handler", "error", 2.1)
    
    # Test conversation metrics
    metrics.record_conversation("test_client")
    metrics.record_message("test_client", "user")
    metrics.record_message("test_client", "bot")
    
    # Test intent classification metrics
    metrics.record_intent_classification("test_client", "order", 0.95)
    metrics.record_intent_classification("test_client", "faq", 0.78)
    metrics.record_intent_classification("test_client", "support", 0.62)
    
    # Test error metrics
    metrics.record_error("test_client", "validation_error", "low")
    metrics.record_error("test_client", "system_error", "high")
    
    # Test business metrics
    metrics.record_order("test_client", "completed", 25.99)
    metrics.record_order("test_client", "pending", 18.50)
    metrics.record_satisfaction("test_client", 4.5)
    metrics.record_satisfaction("test_client", 3.8)
    
    # Update system metrics
    metrics.update_system_metrics()
    
    # Get metrics output
    metrics_output = metrics.get_metrics()
    print(f"Generated {len(metrics_output.split('\\n'))} lines of Prometheus metrics")
    
    # Check for specific metrics
    assert "bot_requests_total" in metrics_output
    assert "bot_conversations_total" in metrics_output
    assert "bot_intent_classifications_total" in metrics_output
    assert "bot_system_cpu_usage_percent" in metrics_output
    
    print("Metrics collector test completed!")


async def test_health_check_manager():
    """Test health check management."""
    print("\\nTesting Health Check Manager...")
    
    health_manager = get_health_check_manager()
    
    # Add custom health check
    async def custom_health_check():
        """Custom health check that alternates between healthy and unhealthy."""
        import random
        if random.random() > 0.3:
            return {
                "status": "healthy",
                "message": "Custom check passed",
                "metadata": {"random_value": random.random()}
            }
        else:
            return {
                "status": "degraded",
                "message": "Custom check shows degraded performance"
            }
    
    custom_check = HealthCheck(
        name="custom_test_check",
        check_function=custom_health_check,
        interval=2,  # Check every 2 seconds
        timeout=5
    )
    
    health_manager.register_health_check(custom_check)
    
    # Start monitoring
    await health_manager.start_monitoring()
    print("Health monitoring started")
    
    # Let it run for a few seconds
    await asyncio.sleep(8)
    
    # Get health status
    health_status = health_manager.get_health_status()
    print(f"Overall health status: {health_status['status']}")
    print(f"Number of checks: {health_status['summary']['total_checks']}")
    
    # Get check history
    history = health_manager.get_check_history("custom_test_check", limit=5)
    print(f"Custom check history: {len(history)} entries")
    
    # Check specific health check results
    for check_name, result in health_status["checks"].items():
        print(f"  {check_name}: {result['status']} ({result['response_time']:.3f}s)")
    
    # Stop monitoring
    await health_manager.stop_monitoring()
    print("Health monitoring stopped")
    
    print("Health check manager test completed!")


async def test_maintenance_mode_manager():
    """Test maintenance mode management."""
    print("\\nTesting Maintenance Mode Manager...")
    
    maintenance_manager = MaintenanceModeManager()
    
    # Test initial state
    assert not maintenance_manager.is_maintenance_mode()
    assert maintenance_manager.can_accept_requests()
    
    # Enable maintenance mode
    await maintenance_manager.enable_maintenance_mode(
        MaintenanceMode.SCHEDULED,
        "Testing maintenance mode",
        duration_minutes=5,
        message="System is under test maintenance"
    )
    
    print(f"Maintenance mode enabled: {maintenance_manager.current_mode.value}")
    assert maintenance_manager.is_maintenance_mode()
    
    # Test request acceptance
    can_accept_new = maintenance_manager.can_accept_requests(is_existing_session=False)
    can_accept_existing = maintenance_manager.can_accept_requests(is_existing_session=True)
    
    print(f"Can accept new requests: {can_accept_new}")
    print(f"Can accept existing sessions: {can_accept_existing}")
    
    # Get maintenance response
    maintenance_response = maintenance_manager.get_maintenance_response()
    print(f"Maintenance response: {maintenance_response}")
    
    # Test scheduled maintenance window
    future_window = MaintenanceWindow(
        start_time=datetime.utcnow() + timedelta(minutes=1),
        end_time=datetime.utcnow() + timedelta(minutes=3),
        mode=MaintenanceMode.READ_ONLY,
        reason="Scheduled database maintenance"
    )
    
    maintenance_manager.schedule_maintenance_window(future_window)
    print(f"Scheduled maintenance windows: {len(maintenance_manager.scheduled_windows)}")
    
    # Disable maintenance mode
    await maintenance_manager.disable_maintenance_mode()
    print(f"Maintenance mode disabled: {maintenance_manager.current_mode.value}")
    
    assert not maintenance_manager.is_maintenance_mode()
    
    print("Maintenance mode manager test completed!")


async def test_graceful_shutdown_manager():
    """Test graceful shutdown management."""
    print("\\nTesting Graceful Shutdown Manager...")
    
    shutdown_manager = GracefulShutdownManager(shutdown_timeout=10)
    
    # Register test shutdown handlers
    shutdown_order = []
    
    async def high_priority_handler():
        shutdown_order.append("high_priority")
        print("High priority shutdown handler executed")
        await asyncio.sleep(0.1)
    
    async def medium_priority_handler():
        shutdown_order.append("medium_priority")
        print("Medium priority shutdown handler executed")
        await asyncio.sleep(0.1)
    
    def low_priority_handler():
        shutdown_order.append("low_priority")
        print("Low priority shutdown handler executed")
    
    # Register handlers with different priorities
    shutdown_manager.register_shutdown_handler(medium_priority_handler, priority=50)
    shutdown_manager.register_shutdown_handler(high_priority_handler, priority=100)
    shutdown_manager.register_shutdown_handler(low_priority_handler, priority=10)
    
    # Test shutdown (but don't actually exit)
    original_exit = os._exit
    exit_called = False
    
    def mock_exit(code):
        nonlocal exit_called
        exit_called = True
        print(f"Mock exit called with code: {code}")
    
    os._exit = mock_exit
    
    try:
        # Simulate shutdown
        await shutdown_manager.shutdown("Test shutdown")
        
        # Check that handlers were called in correct order
        expected_order = ["high_priority", "medium_priority", "low_priority"]
        assert shutdown_order == expected_order, f"Expected {expected_order}, got {shutdown_order}"
        
        print(f"Shutdown handlers executed in correct order: {shutdown_order}")
        
    finally:
        os._exit = original_exit
    
    print("Graceful shutdown manager test completed!")


async def test_service_manager():
    """Test service management."""
    print("\\nTesting Service Manager...")
    
    service_manager = get_service_manager()
    
    # Start service
    await service_manager.start_service()
    
    # Get service status
    status = service_manager.get_service_status()
    print(f"Service name: {status['name']}")
    print(f"Service state: {status['state']}")
    print(f"Service version: {status['version']}")
    print(f"Service uptime: {status['uptime']:.2f}s")
    
    # Test maintenance mode through service manager
    maintenance_manager = service_manager.get_maintenance_manager()
    
    await maintenance_manager.enable_maintenance_mode(
        MaintenanceMode.EMERGENCY,
        "Emergency maintenance test"
    )
    
    # Get updated status
    status = service_manager.get_service_status()
    maintenance_info = status.get("maintenance")
    
    if maintenance_info:
        print(f"Maintenance mode: {maintenance_info['mode']}")
        print(f"Maintenance message: {maintenance_info['message']}")
    
    # Disable maintenance
    await maintenance_manager.disable_maintenance_mode()
    
    print("Service manager test completed!")


async def test_integrated_monitoring():
    """Test integrated monitoring system."""
    print("\\nTesting Integrated Monitoring System...")
    
    # Initialize monitoring
    await initialize_monitoring()
    
    # Initialize operations
    await initialize_operations()
    
    # Let the system run for a bit
    print("Running integrated monitoring for 5 seconds...")
    await asyncio.sleep(5)
    
    # Get comprehensive status
    service_manager = get_service_manager()
    health_manager = get_health_check_manager()
    metrics_collector = get_metrics_collector()
    
    service_status = service_manager.get_service_status()
    health_status = health_manager.get_health_status()
    
    print("\\n=== System Status ===")
    print(f"Service State: {service_status['state']}")
    print(f"Overall Health: {health_status['status']}")
    print(f"Uptime: {service_status['uptime']:.2f}s")
    print(f"Health Checks: {health_status['summary']['total_checks']}")
    
    # Test metrics collection during operation
    metrics_collector.record_request("integrated_test", "test_handler", "success", 0.5)
    metrics_collector.record_conversation("integrated_test")
    
    # Get final metrics
    metrics_output = metrics_collector.get_metrics()
    print(f"\\nGenerated metrics: {len(metrics_output.split('\\n'))} lines")
    
    print("Integrated monitoring test completed!")


async def test_prometheus_metrics_format():
    """Test Prometheus metrics format."""
    print("\\nTesting Prometheus Metrics Format...")
    
    metrics = get_metrics_collector()
    
    # Generate some test data
    for i in range(10):
        metrics.record_request(f"client_{i%3}", "order_handler", "success", 0.1 + i*0.05)
        metrics.record_intent_classification(f"client_{i%3}", "order", 0.8 + i*0.02)
        metrics.record_order(f"client_{i%3}", "completed", 20.0 + i*2.5)
    
    # Get metrics
    metrics_output = metrics.get_metrics()
    
    # Validate Prometheus format
    lines = metrics_output.strip().split('\\n')
    
    # Check for required elements
    help_lines = [line for line in lines if line.startswith('# HELP')]
    type_lines = [line for line in lines if line.startswith('# TYPE')]
    metric_lines = [line for line in lines if not line.startswith('#') and line.strip()]
    
    print(f"Help lines: {len(help_lines)}")
    print(f"Type lines: {len(type_lines)}")
    print(f"Metric lines: {len(metric_lines)}")
    
    # Validate specific metrics exist
    required_metrics = [
        'bot_requests_total',
        'bot_request_duration_seconds',
        'bot_conversations_total',
        'bot_intent_classifications_total',
        'bot_orders_total'
    ]
    
    for required_metric in required_metrics:
        found = any(required_metric in line for line in metric_lines)
        assert found, f"Required metric {required_metric} not found"
        print(f"✓ Found metric: {required_metric}")
    
    print("Prometheus metrics format test completed!")


async def main():
    """Run all monitoring and operations tests."""
    print("=== Monitoring and Operations Test Suite ===")
    
    try:
        await test_metrics_collector()
        await test_health_check_manager()
        await test_maintenance_mode_manager()
        await test_graceful_shutdown_manager()
        await test_service_manager()
        await test_integrated_monitoring()
        await test_prometheus_metrics_format()
        
        print("\\n=== All monitoring and operations tests completed successfully! ===")
        
    except Exception as e:
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())