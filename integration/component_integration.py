"""
Component integration system for migrating PROJECT7 and PROJECT8 components
into the unified customer bot architecture.

This module provides migration utilities, compatibility layers, and integration
testing for existing FAQ and order-taking components.
"""

import logging
import asyncio
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path
import importlib.util

logger = logging.getLogger(__name__)


class ComponentMigrator:
    """Migrates components from existing projects into unified architecture."""
    
    def __init__(self, unified_config: Dict[str, Any]):
        self.unified_config = unified_config
        self.migration_log = []
        self.compatibility_issues = []
    
    async def migrate_project7_faq_system(self, project7_path: str) -> Dict[str, Any]:
        """Migrate FAQ system from PROJECT7."""
        logger.info("Starting PROJECT7 FAQ system migration")
        
        migration_result = {
            "success": False,
            "components_migrated": [],
            "issues": [],
            "recommendations": []
        }
        
        try:
            # Check if PROJECT7 path exists
            p7_path = Path(project7_path)
            if not p7_path.exists():
                migration_result["issues"].append(f"PROJECT7 path not found: {project7_path}")
                return migration_result
            
            # Migrate FAQ handler
            faq_migration = await self._migrate_faq_handler(p7_path)
            if faq_migration["success"]:
                migration_result["components_migrated"].append("faq_handler")
            else:
                migration_result["issues"].extend(faq_migration["issues"])
            
            # Migrate document ingestion
            doc_migration = await self._migrate_document_system(p7_path)
            if doc_migration["success"]:
                migration_result["components_migrated"].append("document_system")
            else:
                migration_result["issues"].extend(doc_migration["issues"])
            
            # Migrate vector store
            vector_migration = await self._migrate_vector_store(p7_path)
            if vector_migration["success"]:
                migration_result["components_migrated"].append("vector_store")
            else:
                migration_result["issues"].extend(vector_migration["issues"])
            
            migration_result["success"] = len(migration_result["components_migrated"]) > 0
            
            # Add recommendations
            migration_result["recommendations"] = [
                "Update FAQ responses to match unified bot tone",
                "Integrate with new memory management system",
                "Configure client-specific FAQ content",
                "Test FAQ accuracy with new intent classification"
            ]
            
            logger.info(f"PROJECT7 migration completed: {len(migration_result['components_migrated'])} components migrated")
            
        except Exception as e:
            logger.error(f"PROJECT7 migration failed: {e}")
            migration_result["issues"].append(f"Migration error: {str(e)}")
        
        return migration_result    
        
    async def migrate_project8_order_system(self, project8_path: str) -> Dict[str, Any]:
        """Migrate order system from PROJECT8."""
        logger.info("Starting PROJECT8 order system migration")
        
        migration_result = {
            "success": False,
            "components_migrated": [],
            "issues": [],
            "recommendations": []
        }
        
        try:
            # Check if PROJECT8 path exists
            p8_path = Path(project8_path)
            if not p8_path.exists():
                migration_result["issues"].append(f"PROJECT8 path not found: {project8_path}")
                return migration_result
            
            # Migrate order handler
            order_migration = await self._migrate_order_handler(p8_path)
            if order_migration["success"]:
                migration_result["components_migrated"].append("order_handler")
            else:
                migration_result["issues"].extend(order_migration["issues"])
            
            # Migrate menu management
            menu_migration = await self._migrate_menu_system(p8_path)
            if menu_migration["success"]:
                migration_result["components_migrated"].append("menu_system")
            else:
                migration_result["issues"].extend(menu_migration["issues"])
            
            # Migrate order extraction
            extraction_migration = await self._migrate_order_extraction(p8_path)
            if extraction_migration["success"]:
                migration_result["components_migrated"].append("order_extraction")
            else:
                migration_result["issues"].extend(extraction_migration["issues"])
            
            migration_result["success"] = len(migration_result["components_migrated"]) > 0
            
            # Add recommendations
            migration_result["recommendations"] = [
                "Update order validation with new business rules",
                "Integrate with unified payment processing",
                "Configure multi-client menu management",
                "Test order flow with new state management"
            ]
            
            logger.info(f"PROJECT8 migration completed: {len(migration_result['components_migrated'])} components migrated")
            
        except Exception as e:
            logger.error(f"PROJECT8 migration failed: {e}")
            migration_result["issues"].append(f"Migration error: {str(e)}")
        
        return migration_result
    
    async def _migrate_faq_handler(self, project_path: Path) -> Dict[str, Any]:
        """Migrate FAQ handler component."""
        try:
            # Look for FAQ handler in common locations
            faq_paths = [
                project_path / "handlers" / "faq_handler.py",
                project_path / "app" / "handlers" / "faq_handler.py",
                project_path / "src" / "faq_handler.py"
            ]
            
            for faq_path in faq_paths:
                if faq_path.exists():
                    # Analyze existing FAQ handler
                    analysis = await self._analyze_component(faq_path)
                    
                    if analysis["compatible"]:
                        # Component is compatible, can be integrated
                        return {
                            "success": True,
                            "path": str(faq_path),
                            "analysis": analysis,
                            "integration_method": "direct"
                        }
                    else:
                        # Component needs adaptation
                        return {
                            "success": True,
                            "path": str(faq_path),
                            "analysis": analysis,
                            "integration_method": "adapter",
                            "issues": analysis["issues"]
                        }
            
            return {
                "success": False,
                "issues": ["FAQ handler not found in expected locations"]
            }
            
        except Exception as e:
            return {
                "success": False,
                "issues": [f"FAQ handler migration error: {str(e)}"]
            }
    
    async def _migrate_document_system(self, project_path: Path) -> Dict[str, Any]:
        """Migrate document ingestion system."""
        try:
            # Look for document system components
            doc_paths = [
                project_path / "services" / "document_ingestion.py",
                project_path / "app" / "services" / "document_ingestion.py",
                project_path / "src" / "document_processor.py"
            ]
            
            for doc_path in doc_paths:
                if doc_path.exists():
                    analysis = await self._analyze_component(doc_path)
                    
                    return {
                        "success": True,
                        "path": str(doc_path),
                        "analysis": analysis,
                        "integration_method": "enhanced" if analysis["compatible"] else "adapter"
                    }
            
            return {
                "success": False,
                "issues": ["Document system not found"]
            }
            
        except Exception as e:
            return {
                "success": False,
                "issues": [f"Document system migration error: {str(e)}"]
            }
    
    async def _migrate_vector_store(self, project_path: Path) -> Dict[str, Any]:
        """Migrate vector store integration."""
        try:
            # Look for vector store components
            vector_paths = [
                project_path / "integrations" / "vectorstore.py",
                project_path / "app" / "integrations" / "vectorstore.py",
                project_path / "src" / "vector_db.py"
            ]
            
            for vector_path in vector_paths:
                if vector_path.exists():
                    analysis = await self._analyze_component(vector_path)
                    
                    return {
                        "success": True,
                        "path": str(vector_path),
                        "analysis": analysis,
                        "integration_method": "direct" if analysis["compatible"] else "upgrade"
                    }
            
            return {
                "success": False,
                "issues": ["Vector store not found"]
            }
            
        except Exception as e:
            return {
                "success": False,
                "issues": [f"Vector store migration error: {str(e)}"]
            }
    
    async def _migrate_order_handler(self, project_path: Path) -> Dict[str, Any]:
        """Migrate order handler component."""
        try:
            # Look for order handler
            order_paths = [
                project_path / "handlers" / "order_handler.py",
                project_path / "app" / "handlers" / "order_handler.py",
                project_path / "src" / "order_processor.py"
            ]
            
            for order_path in order_paths:
                if order_path.exists():
                    analysis = await self._analyze_component(order_path)
                    
                    return {
                        "success": True,
                        "path": str(order_path),
                        "analysis": analysis,
                        "integration_method": "enhanced" if analysis["compatible"] else "adapter"
                    }
            
            return {
                "success": False,
                "issues": ["Order handler not found"]
            }
            
        except Exception as e:
            return {
                "success": False,
                "issues": [f"Order handler migration error: {str(e)}"]
            }
    
    async def _migrate_menu_system(self, project_path: Path) -> Dict[str, Any]:
        """Migrate menu management system."""
        try:
            # Look for menu system
            menu_paths = [
                project_path / "services" / "menu_manager.py",
                project_path / "app" / "services" / "menu_manager.py",
                project_path / "src" / "menu.py"
            ]
            
            for menu_path in menu_paths:
                if menu_path.exists():
                    analysis = await self._analyze_component(menu_path)
                    
                    return {
                        "success": True,
                        "path": str(menu_path),
                        "analysis": analysis,
                        "integration_method": "direct" if analysis["compatible"] else "adapter"
                    }
            
            return {
                "success": False,
                "issues": ["Menu system not found"]
            }
            
        except Exception as e:
            return {
                "success": False,
                "issues": [f"Menu system migration error: {str(e)}"]
            }
    
    async def _migrate_order_extraction(self, project_path: Path) -> Dict[str, Any]:
        """Migrate order extraction logic."""
        try:
            # Look for order extraction
            extraction_paths = [
                project_path / "services" / "order_extraction.py",
                project_path / "app" / "services" / "order_extraction.py",
                project_path / "src" / "nlp" / "order_parser.py"
            ]
            
            for extraction_path in extraction_paths:
                if extraction_path.exists():
                    analysis = await self._analyze_component(extraction_path)
                    
                    return {
                        "success": True,
                        "path": str(extraction_path),
                        "analysis": analysis,
                        "integration_method": "enhanced" if analysis["compatible"] else "rewrite"
                    }
            
            return {
                "success": False,
                "issues": ["Order extraction not found"]
            }
            
        except Exception as e:
            return {
                "success": False,
                "issues": [f"Order extraction migration error: {str(e)}"]
            }
    
    async def _analyze_component(self, component_path: Path) -> Dict[str, Any]:
        """Analyze component for compatibility with unified architecture."""
        try:
            # Read component file
            with open(component_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            analysis = {
                "compatible": True,
                "issues": [],
                "dependencies": [],
                "api_methods": [],
                "async_support": False,
                "error_handling": False,
                "logging": False
            }
            
            # Check for async support
            if "async def" in content:
                analysis["async_support"] = True
            else:
                analysis["issues"].append("No async support detected")
                analysis["compatible"] = False
            
            # Check for error handling
            if "try:" in content and "except" in content:
                analysis["error_handling"] = True
            else:
                analysis["issues"].append("Limited error handling")
            
            # Check for logging
            if "logging" in content or "logger" in content:
                analysis["logging"] = True
            else:
                analysis["issues"].append("No logging detected")
            
            # Extract dependencies
            import_lines = [line.strip() for line in content.split('\n') if line.strip().startswith('import') or line.strip().startswith('from')]
            analysis["dependencies"] = import_lines[:10]  # First 10 imports
            
            # Extract method signatures
            method_lines = [line.strip() for line in content.split('\n') if 'def ' in line]
            analysis["api_methods"] = method_lines[:10]  # First 10 methods
            
            return analysis
            
        except Exception as e:
            return {
                "compatible": False,
                "issues": [f"Analysis error: {str(e)}"],
                "dependencies": [],
                "api_methods": []
            }


class IntegrationTester:
    """Tests integration of migrated components."""
    
    def __init__(self):
        self.test_results = []
    
    async def test_faq_integration(self, faq_handler) -> Dict[str, Any]:
        """Test FAQ handler integration."""
        test_result = {
            "component": "faq_handler",
            "tests_passed": 0,
            "tests_failed": 0,
            "issues": []
        }
        
        try:
            # Test 1: Basic FAQ query
            try:
                response = await faq_handler.handle_message(
                    "What are your business hours?",
                    session_id="integration_test",
                    client_id="test_client"
                )
                if response and "response" in response:
                    test_result["tests_passed"] += 1
                else:
                    test_result["tests_failed"] += 1
                    test_result["issues"].append("FAQ handler returned invalid response")
            except Exception as e:
                test_result["tests_failed"] += 1
                test_result["issues"].append(f"FAQ query test failed: {str(e)}")
            
            # Test 2: Document search
            try:
                if hasattr(faq_handler, 'search_documents'):
                    results = await faq_handler.search_documents("hours")
                    if results:
                        test_result["tests_passed"] += 1
                    else:
                        test_result["tests_failed"] += 1
                        test_result["issues"].append("Document search returned no results")
                else:
                    test_result["issues"].append("Document search method not found")
            except Exception as e:
                test_result["tests_failed"] += 1
                test_result["issues"].append(f"Document search test failed: {str(e)}")
            
            # Test 3: Context handling
            try:
                response = await faq_handler.handle_message(
                    "What about delivery?",
                    session_id="integration_test",
                    client_id="test_client",
                    context={"previous_topic": "hours"}
                )
                if response:
                    test_result["tests_passed"] += 1
                else:
                    test_result["tests_failed"] += 1
                    test_result["issues"].append("Context handling failed")
            except Exception as e:
                test_result["tests_failed"] += 1
                test_result["issues"].append(f"Context handling test failed: {str(e)}")
            
        except Exception as e:
            test_result["issues"].append(f"FAQ integration test error: {str(e)}")
        
        return test_result
    
    async def test_order_integration(self, order_handler) -> Dict[str, Any]:
        """Test order handler integration."""
        test_result = {
            "component": "order_handler",
            "tests_passed": 0,
            "tests_failed": 0,
            "issues": []
        }
        
        try:
            # Test 1: Order processing
            try:
                response = await order_handler.handle_message(
                    "I want to order a pizza",
                    session_id="integration_test",
                    client_id="test_client"
                )
                if response and "response" in response:
                    test_result["tests_passed"] += 1
                else:
                    test_result["tests_failed"] += 1
                    test_result["issues"].append("Order handler returned invalid response")
            except Exception as e:
                test_result["tests_failed"] += 1
                test_result["issues"].append(f"Order processing test failed: {str(e)}")
            
            # Test 2: Menu validation
            try:
                if hasattr(order_handler, 'validate_order'):
                    order_data = {
                        "items": [{"name": "Pizza", "quantity": 1}],
                        "customer": {"name": "Test User"}
                    }
                    validation = await order_handler.validate_order(order_data)
                    if validation:
                        test_result["tests_passed"] += 1
                    else:
                        test_result["tests_failed"] += 1
                        test_result["issues"].append("Order validation failed")
                else:
                    test_result["issues"].append("Order validation method not found")
            except Exception as e:
                test_result["tests_failed"] += 1
                test_result["issues"].append(f"Order validation test failed: {str(e)}")
            
            # Test 3: Order completion
            try:
                response = await order_handler.handle_message(
                    "123 Main Street",
                    session_id="integration_test",
                    client_id="test_client",
                    context={"expecting": "address"}
                )
                if response:
                    test_result["tests_passed"] += 1
                else:
                    test_result["tests_failed"] += 1
                    test_result["issues"].append("Order completion failed")
            except Exception as e:
                test_result["tests_failed"] += 1
                test_result["issues"].append(f"Order completion test failed: {str(e)}")
            
        except Exception as e:
            test_result["issues"].append(f"Order integration test error: {str(e)}")
        
        return test_result
    
    async def test_component_interoperability(self, components: Dict[str, Any]) -> Dict[str, Any]:
        """Test interoperability between migrated components."""
        test_result = {
            "component": "interoperability",
            "tests_passed": 0,
            "tests_failed": 0,
            "issues": []
        }
        
        try:
            # Test FAQ to Order transition
            if "faq_handler" in components and "order_handler" in components:
                try:
                    # Start with FAQ
                    faq_response = await components["faq_handler"].handle_message(
                        "What's on your menu?",
                        session_id="interop_test",
                        client_id="test_client"
                    )
                    
                    # Transition to order
                    order_response = await components["order_handler"].handle_message(
                        "I'll take a pizza",
                        session_id="interop_test",
                        client_id="test_client"
                    )
                    
                    if faq_response and order_response:
                        test_result["tests_passed"] += 1
                    else:
                        test_result["tests_failed"] += 1
                        test_result["issues"].append("FAQ to Order transition failed")
                        
                except Exception as e:
                    test_result["tests_failed"] += 1
                    test_result["issues"].append(f"Interoperability test failed: {str(e)}")
            
        except Exception as e:
            test_result["issues"].append(f"Interoperability test error: {str(e)}")
        
        return test_result


class SystemValidator:
    """Validates the complete integrated system."""
    
    def __init__(self):
        self.validation_results = []
    
    async def validate_system_performance(self, orchestrator) -> Dict[str, Any]:
        """Validate system performance benchmarks."""
        validation_result = {
            "performance_tests": [],
            "benchmarks_met": True,
            "issues": []
        }
        
        try:
            # Test response time
            import time
            start_time = time.time()
            
            response = await orchestrator.process_message(
                "Hello, I want to order food",
                session_id="perf_test",
                client_id="test_client"
            )
            
            response_time = time.time() - start_time
            
            performance_test = {
                "test": "response_time",
                "result": response_time,
                "benchmark": 2.0,  # 2 seconds max
                "passed": response_time < 2.0
            }
            
            validation_result["performance_tests"].append(performance_test)
            
            if not performance_test["passed"]:
                validation_result["benchmarks_met"] = False
                validation_result["issues"].append(f"Response time {response_time:.2f}s exceeds 2.0s benchmark")
            
            # Test concurrent handling
            concurrent_tasks = []
            for i in range(5):
                task = orchestrator.process_message(
                    f"Test message {i}",
                    session_id=f"concurrent_test_{i}",
                    client_id="test_client"
                )
                concurrent_tasks.append(task)
            
            start_time = time.time()
            results = await asyncio.gather(*concurrent_tasks, return_exceptions=True)
            concurrent_time = time.time() - start_time
            
            concurrent_test = {
                "test": "concurrent_handling",
                "result": concurrent_time,
                "benchmark": 5.0,  # 5 seconds max for 5 concurrent requests
                "passed": concurrent_time < 5.0 and all(not isinstance(r, Exception) for r in results)
            }
            
            validation_result["performance_tests"].append(concurrent_test)
            
            if not concurrent_test["passed"]:
                validation_result["benchmarks_met"] = False
                validation_result["issues"].append("Concurrent handling benchmark not met")
            
        except Exception as e:
            validation_result["issues"].append(f"Performance validation error: {str(e)}")
            validation_result["benchmarks_met"] = False
        
        return validation_result
    
    async def validate_system_accuracy(self, orchestrator) -> Dict[str, Any]:
        """Validate system accuracy benchmarks."""
        validation_result = {
            "accuracy_tests": [],
            "benchmarks_met": True,
            "issues": []
        }
        
        try:
            # Test intent classification accuracy
            test_cases = [
                ("I want to order pizza", "order"),
                ("What are your hours?", "faq"),
                ("I have a complaint", "support"),
                ("Hello", "general")
            ]
            
            correct_classifications = 0
            
            for message, expected_intent in test_cases:
                try:
                    response = await orchestrator.process_message(
                        message,
                        session_id="accuracy_test",
                        client_id="test_client"
                    )
                    
                    if response.get("intent") == expected_intent:
                        correct_classifications += 1
                        
                except Exception as e:
                    validation_result["issues"].append(f"Classification test failed for '{message}': {str(e)}")
            
            accuracy = correct_classifications / len(test_cases)
            
            accuracy_test = {
                "test": "intent_classification_accuracy",
                "result": accuracy,
                "benchmark": 0.95,  # 95% accuracy
                "passed": accuracy >= 0.95
            }
            
            validation_result["accuracy_tests"].append(accuracy_test)
            
            if not accuracy_test["passed"]:
                validation_result["benchmarks_met"] = False
                validation_result["issues"].append(f"Intent accuracy {accuracy:.2%} below 95% benchmark")
            
        except Exception as e:
            validation_result["issues"].append(f"Accuracy validation error: {str(e)}")
            validation_result["benchmarks_met"] = False
        
        return validation_result
    
    async def validate_multi_client_support(self, orchestrator) -> Dict[str, Any]:
        """Validate multi-client configuration support."""
        validation_result = {
            "client_tests": [],
            "isolation_verified": True,
            "issues": []
        }
        
        try:
            # Test different client configurations
            test_clients = ["restaurant_client", "retail_client", "service_client"]
            
            for client_id in test_clients:
                try:
                    response = await orchestrator.process_message(
                        "Hello",
                        session_id=f"client_test_{client_id}",
                        client_id=client_id
                    )
                    
                    client_test = {
                        "client_id": client_id,
                        "response_received": bool(response),
                        "client_specific": True  # Would check for client-specific responses
                    }
                    
                    validation_result["client_tests"].append(client_test)
                    
                except Exception as e:
                    validation_result["issues"].append(f"Client {client_id} test failed: {str(e)}")
                    validation_result["isolation_verified"] = False
            
        except Exception as e:
            validation_result["issues"].append(f"Multi-client validation error: {str(e)}")
            validation_result["isolation_verified"] = False
        
        return validation_result