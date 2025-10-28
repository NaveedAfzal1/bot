"""
End-to-end tests for the unified customer bot system.

These tests simulate real user interactions and verify complete workflows
from API endpoints through to final responses.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime
import json
from fastapi.testclient import TestClient

from app.main import create_app
from app.api.endpoints import ChatRequest, ChatResponse


class TestCompleteUserJourneys:
    """End-to-end tests for complete user journeys."""
    
    @pytest.fixture
    def test_app(self, sample_client_config):
        """Create test FastAPI application."""
        with patch('app.main.get_app_orchestrator'), \
             patch('app.main.get_app_config_manager'), \
             patch('app.main.get_app_analytics_manager'), \
             patch('app.main.get_app_memory_manager'):
            
            app = create_app()
            return TestClient(app)
    
    @pytest.fixture
    def mock_orchestrator_response(self):
        """Mock orchestrator response for testing."""
        return {
            "success": True,
            "response": "Thank you for your order! Your pizza will be ready in 20 minutes.",
            "handler": "order_handler",
            "intent": "order",
            "confidence": 0.95,
            "metadata": {
                "order_id": "ord_123456",
                "total": 18.99,
                "estimated_time": 20
            }
        }
    
    def test_complete_pizza_ordering_journey(self, test_app, mock_orchestrator_response):
        """Test complete pizza ordering journey through API."""
        with patch('app.main.get_app_orchestrator') as mock_get_orchestrator:
            # Mock orchestrator
            mock_orchestrator = AsyncMock()
            mock_orchestrator.process_message.return_value = mock_orchestrator_response
            mock_get_orchestrator.return_value = mock_orchestrator
            
            session_id = "e2e_pizza_session"
            client_id = "test_restaurant"
            
            # Step 1: Greeting
            response1 = test_app.post("/chat", json={
                "message": "Hello",
                "session_id": session_id,
                "client_id": client_id,
                "user_id": "test_user"
            })
            
            assert response1.status_code == 200
            data1 = response1.json()
            assert data1["session_id"] == session_id
            assert "response" in data1
            
            # Step 2: Order pizza
            mock_orchestrator.process_message.return_value = {
                **mock_orchestrator_response,
                "response": "I'd be happy to help you order a pizza! What size and toppings would you like?"
            }
            
            response2 = test_app.post("/chat", json={
                "message": "I want to order a pizza",
                "session_id": session_id,
                "client_id": client_id,
                "user_id": "test_user"
            })
            
            assert response2.status_code == 200
            data2 = response2.json()
            assert data2["session_id"] == session_id
            assert "pizza" in data2["response"].lower()
            
            # Step 3: Specify pizza details
            mock_orchestrator.process_message.return_value = {
                **mock_orchestrator_response,
                "response": "Great choice! A large pepperoni pizza. What's your delivery address?"
            }
            
            response3 = test_app.post("/chat", json={
                "message": "Large pepperoni pizza",
                "session_id": session_id,
                "client_id": client_id,
                "user_id": "test_user"
            })
            
            assert response3.status_code == 200
            data3 = response3.json()
            assert "address" in data3["response"].lower()
            
            # Step 4: Provide address and complete order
            response4 = test_app.post("/chat", json={
                "message": "123 Main Street, Anytown",
                "session_id": session_id,
                "client_id": client_id,
                "user_id": "test_user"
            })
            
            assert response4.status_code == 200
            data4 = response4.json()
            assert data4["session_id"] == session_id
            
            # Verify orchestrator was called for each step
            assert mock_orchestrator.process_message.call_count == 4
    
    def test_faq_to_order_journey(self, test_app):
        """Test journey from FAQ inquiry to placing order."""
        with patch('app.main.get_app_orchestrator') as mock_get_orchestrator:
            mock_orchestrator = AsyncMock()
            mock_get_orchestrator.return_value = mock_orchestrator
            
            session_id = "e2e_faq_order_session"
            client_id = "test_restaurant"
            
            # Step 1: Ask about business hours (FAQ)
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "We're open Monday-Sunday, 9 AM to 10 PM. How can I help you today?",
                "handler": "faq_handler",
                "intent": "faq",
                "confidence": 0.88
            }
            
            response1 = test_app.post("/chat", json={
                "message": "What are your hours?",
                "session_id": session_id,
                "client_id": client_id
            })
            
            assert response1.status_code == 200
            data1 = response1.json()
            assert "9 AM" in data1["response"] or "hours" in data1["response"].lower()
            
            # Step 2: Ask about menu (FAQ)
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "We have pizzas, burgers, salads, and more! Would you like to place an order?",
                "handler": "faq_handler",
                "intent": "faq",
                "confidence": 0.85
            }
            
            response2 = test_app.post("/chat", json={
                "message": "What's on your menu?",
                "session_id": session_id,
                "client_id": client_id
            })
            
            assert response2.status_code == 200
            data2 = response2.json()
            assert "pizza" in data2["response"].lower() or "menu" in data2["response"].lower()
            
            # Step 3: Decide to order (transition to order handler)
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "Excellent! I'll help you with your burger order. What size would you like?",
                "handler": "order_handler",
                "intent": "order",
                "confidence": 0.93
            }
            
            response3 = test_app.post("/chat", json={
                "message": "I'll take a burger",
                "session_id": session_id,
                "client_id": client_id
            })
            
            assert response3.status_code == 200
            data3 = response3.json()
            assert "burger" in data3["response"].lower()
            
            # Verify handler transition occurred
            assert mock_orchestrator.process_message.call_count == 3
    
    def test_support_escalation_journey(self, test_app):
        """Test journey with support escalation."""
        with patch('app.main.get_app_orchestrator') as mock_get_orchestrator:
            mock_orchestrator = AsyncMock()
            mock_get_orchestrator.return_value = mock_orchestrator
            
            session_id = "e2e_support_session"
            client_id = "test_restaurant"
            
            # Step 1: Start with order
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "I'd be happy to help you order! What would you like?",
                "handler": "order_handler",
                "intent": "order",
                "confidence": 0.92
            }
            
            response1 = test_app.post("/chat", json={
                "message": "I want to order food",
                "session_id": session_id,
                "client_id": client_id
            })
            
            assert response1.status_code == 200
            
            # Step 2: Express frustration (escalate to support)
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "I understand your frustration. Let me help resolve this issue for you. Can you tell me more about the problem?",
                "handler": "support_handler",
                "intent": "support",
                "confidence": 0.89
            }
            
            response2 = test_app.post("/chat", json={
                "message": "This is taking too long, I'm getting frustrated",
                "session_id": session_id,
                "client_id": client_id
            })
            
            assert response2.status_code == 200
            data2 = response2.json()
            assert "understand" in data2["response"].lower() or "help" in data2["response"].lower()
            
            # Step 3: Provide complaint details
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "I apologize for the inconvenience. I've noted your complaint and will ensure this is resolved. Is there anything else I can help you with?",
                "handler": "support_handler",
                "intent": "support",
                "confidence": 0.94
            }
            
            response3 = test_app.post("/chat", json={
                "message": "My last order was cold when it arrived",
                "session_id": session_id,
                "client_id": client_id
            })
            
            assert response3.status_code == 200
            data3 = response3.json()
            assert "apologize" in data3["response"].lower() or "resolve" in data3["response"].lower()


class TestAPIEndpointsE2E:
    """End-to-end tests for API endpoints."""
    
    @pytest.fixture
    def test_app(self):
        """Create test FastAPI application."""
        with patch('app.main.get_app_orchestrator'), \
             patch('app.main.get_app_config_manager'), \
             patch('app.main.get_app_analytics_manager'), \
             patch('app.main.get_app_memory_manager'):
            
            app = create_app()
            return TestClient(app)
    
    def test_health_check_endpoint(self, test_app):
        """Test health check endpoint."""
        with patch('app.services.recovery_manager.get_recovery_manager') as mock_recovery:
            mock_recovery.return_value.get_system_health.return_value = {
                "overall_health": "healthy",
                "service_details": {
                    "database": {"status": "healthy", "response_time": 0.05},
                    "redis": {"status": "healthy", "response_time": 0.01}
                }
            }
            
            response = test_app.get("/health")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "healthy"
            assert "services" in data
            assert "uptime" in data
    
    def test_metrics_endpoint(self, test_app):
        """Test metrics endpoint."""
        with patch('app.main.get_app_analytics_manager') as mock_analytics:
            mock_analytics.return_value.generate_daily_report.return_value = {
                "conversation_metrics": {"total_conversations": 100},
                "order_metrics": {"total_orders": 50},
                "customer_metrics": {"new_customers": 20},
                "performance_metrics": {"avg_response_time": 1.2}
            }
            
            response = test_app.get("/metrics/test_client?period=daily")
            
            assert response.status_code == 200
            data = response.json()
            assert data["client_id"] == "test_client"
            assert data["period"] == "daily"
            assert "conversation_metrics" in data
    
    def test_configuration_endpoints(self, test_app, sample_client_config):
        """Test configuration management endpoints."""
        with patch('app.main.get_app_config_manager') as mock_config:
            # Mock config manager
            mock_config_manager = AsyncMock()
            mock_config_manager.get_client_config.return_value = MagicMock(
                dict=lambda: sample_client_config
            )
            mock_config_manager.update_client_config.return_value = True
            mock_config_manager.validate_config.return_value = {
                "valid": True,
                "errors": [],
                "warnings": []
            }
            mock_config.return_value = mock_config_manager
            
            client_id = "test_client"
            
            # Test GET config
            response1 = test_app.get(f"/config/{client_id}")
            assert response1.status_code == 200
            data1 = response1.json()
            assert data1["client_id"] == client_id
            assert "config" in data1
            
            # Test PUT config update
            update_data = {
                "client_id": client_id,
                "config_updates": {"welcome_message": "Updated message"},
                "updated_by": "test_user"
            }
            
            response2 = test_app.put(f"/config/{client_id}", json=update_data)
            assert response2.status_code == 200
            data2 = response2.json()
            assert data2["success"] is True
            
            # Test config validation
            validation_data = {"welcome_message": "Test message"}
            
            response3 = test_app.post(f"/config/{client_id}/validate", json=validation_data)
            assert response3.status_code == 200
            data3 = response3.json()
            assert data3["valid"] is True
    
    def test_session_management_endpoints(self, test_app):
        """Test session management endpoints."""
        with patch('app.main.get_app_memory_manager') as mock_memory:
            mock_memory_manager = AsyncMock()
            mock_memory_manager.end_conversation_session.return_value = True
            mock_memory_manager.session_memory.get_session_summary.return_value = {
                "session_id": "test_session",
                "message_count": 5,
                "has_compressed_history": False
            }
            mock_memory.return_value = mock_memory_manager
            
            session_id = "test_session"
            client_id = "test_client"
            
            # Test session summary
            response1 = test_app.get(f"/sessions/{session_id}/summary")
            assert response1.status_code == 200
            data1 = response1.json()
            assert data1["session_id"] == session_id
            
            # Test end session
            response2 = test_app.delete(f"/sessions/{session_id}?client_id={client_id}&satisfaction_rating=5")
            assert response2.status_code == 200
            data2 = response2.json()
            assert data2["success"] is True
    
    def test_admin_endpoints(self, test_app):
        """Test administrative endpoints."""
        with patch('app.main.get_app_memory_manager') as mock_memory:
            mock_memory_manager = AsyncMock()
            mock_memory_manager.cleanup_old_data.return_value = {
                "conversations_cleaned": 10,
                "messages_cleaned": 50
            }
            mock_memory_manager.get_comprehensive_analytics.return_value = {
                "memory_stats": {"active_sessions": 5},
                "system_health": {"overall_health": "healthy"}
            }
            mock_memory.return_value = mock_memory_manager
            
            # Test cleanup
            response1 = test_app.post("/admin/cleanup?days_to_keep=30")
            assert response1.status_code == 200
            data1 = response1.json()
            assert data1["success"] is True
            assert "cleanup_results" in data1
            
            # Test system stats
            response2 = test_app.get("/admin/stats")
            assert response2.status_code == 200
            data2 = response2.json()
            assert "memory_stats" in data2


class TestErrorScenariosE2E:
    """End-to-end tests for error scenarios."""
    
    @pytest.fixture
    def test_app(self):
        """Create test FastAPI application."""
        with patch('app.main.get_app_orchestrator'), \
             patch('app.main.get_app_config_manager'), \
             patch('app.main.get_app_analytics_manager'), \
             patch('app.main.get_app_memory_manager'):
            
            app = create_app()
            return TestClient(app)
    
    def test_chat_endpoint_with_orchestrator_error(self, test_app):
        """Test chat endpoint when orchestrator fails."""
        with patch('app.main.get_app_orchestrator') as mock_get_orchestrator:
            # Mock orchestrator to raise an error
            mock_orchestrator = AsyncMock()
            mock_orchestrator.process_message.side_effect = Exception("Orchestrator failed")
            mock_get_orchestrator.return_value = mock_orchestrator
            
            response = test_app.post("/chat", json={
                "message": "Test message",
                "session_id": "error_test_session",
                "client_id": "test_client"
            })
            
            assert response.status_code == 200  # Should handle error gracefully
            data = response.json()
            assert "error" in data["metadata"]
    
    def test_invalid_request_data(self, test_app):
        """Test API with invalid request data."""
        # Missing required fields
        response1 = test_app.post("/chat", json={
            "message": "Test message"
            # Missing session_id and client_id
        })
        
        assert response1.status_code == 422  # Validation error
        
        # Invalid data types
        response2 = test_app.post("/chat", json={
            "message": 123,  # Should be string
            "session_id": "test_session",
            "client_id": "test_client"
        })
        
        assert response2.status_code == 422  # Validation error
    
    def test_nonexistent_client_config(self, test_app):
        """Test accessing config for nonexistent client."""
        with patch('app.main.get_app_config_manager') as mock_config:
            mock_config_manager = AsyncMock()
            mock_config_manager.get_client_config.return_value = None
            mock_config.return_value = mock_config_manager
            
            response = test_app.get("/config/nonexistent_client")
            
            assert response.status_code == 404
    
    def test_service_unavailable_scenarios(self, test_app):
        """Test scenarios when services are unavailable."""
        with patch('app.main.get_app_analytics_manager') as mock_analytics:
            # Mock analytics manager to raise an error
            mock_analytics.return_value.generate_daily_report.side_effect = Exception("Service unavailable")
            
            response = test_app.get("/metrics/test_client")
            
            assert response.status_code == 500


class TestPerformanceE2E:
    """End-to-end performance tests."""
    
    @pytest.fixture
    def test_app(self):
        """Create test FastAPI application."""
        with patch('app.main.get_app_orchestrator'), \
             patch('app.main.get_app_config_manager'), \
             patch('app.main.get_app_analytics_manager'), \
             patch('app.main.get_app_memory_manager'):
            
            app = create_app()
            return TestClient(app)
    
    def test_concurrent_chat_requests(self, test_app):
        """Test handling concurrent chat requests."""
        with patch('app.main.get_app_orchestrator') as mock_get_orchestrator:
            mock_orchestrator = AsyncMock()
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "Test response",
                "handler": "test_handler",
                "intent": "test",
                "confidence": 0.8
            }
            mock_get_orchestrator.return_value = mock_orchestrator
            
            import concurrent.futures
            import threading
            
            def send_chat_request(session_num):
                return test_app.post("/chat", json={
                    "message": f"Test message {session_num}",
                    "session_id": f"perf_session_{session_num}",
                    "client_id": "test_client"
                })
            
            # Send multiple concurrent requests
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                futures = [executor.submit(send_chat_request, i) for i in range(20)]
                responses = [future.result() for future in concurrent.futures.as_completed(futures)]
            
            # Verify all requests succeeded
            assert len(responses) == 20
            for response in responses:
                assert response.status_code == 200
                data = response.json()
                assert data["response"] == "Test response"
    
    def test_large_message_handling(self, test_app):
        """Test handling of large messages."""
        with patch('app.main.get_app_orchestrator') as mock_get_orchestrator:
            mock_orchestrator = AsyncMock()
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "Processed large message",
                "handler": "test_handler",
                "intent": "test",
                "confidence": 0.8
            }
            mock_get_orchestrator.return_value = mock_orchestrator
            
            # Create large message (but within reasonable limits)
            large_message = "This is a very long message. " * 100  # ~3000 characters
            
            response = test_app.post("/chat", json={
                "message": large_message,
                "session_id": "large_message_session",
                "client_id": "test_client"
            })
            
            assert response.status_code == 200
            data = response.json()
            assert data["response"] == "Processed large message"
    
    def test_rapid_sequential_requests(self, test_app):
        """Test handling rapid sequential requests from same session."""
        with patch('app.main.get_app_orchestrator') as mock_get_orchestrator:
            mock_orchestrator = AsyncMock()
            mock_orchestrator.process_message.return_value = {
                "success": True,
                "response": "Sequential response",
                "handler": "test_handler",
                "intent": "test",
                "confidence": 0.8
            }
            mock_get_orchestrator.return_value = mock_orchestrator
            
            session_id = "rapid_test_session"
            client_id = "test_client"
            
            # Send rapid sequential requests
            responses = []
            for i in range(10):
                response = test_app.post("/chat", json={
                    "message": f"Rapid message {i}",
                    "session_id": session_id,
                    "client_id": client_id
                })
                responses.append(response)
            
            # Verify all requests succeeded
            assert len(responses) == 10
            for response in responses:
                assert response.status_code == 200
                data = response.json()
                assert data["session_id"] == session_id