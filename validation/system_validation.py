#!/usr/bin/env python3
"""
Comprehensive system validation suite for the unified customer bot.

This module performs end-to-end validation of the complete system including
performance benchmarks, accuracy testing, multi-client scenarios, and
real-world workflow validation.
"""

import asyncio
import time
import json
import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import statistics

from app.core.orchestrator import UnifiedOrchestrator
from app.services.config import ConfigurationManager
from app.services.memory_manager import IntegratedMemoryManager
from app.services.analytics_system import BusinessAnalyticsManager
from integration.component_integration import ComponentMigrator, IntegrationTester, SystemValidator

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of a validation test."""
    test_name: str
    success: bool
    score: float
    benchmark: float
    duration: float
    details: Dict[str, Any]
    issues: List[str]


@dataclass
class SystemValidationReport:
    """Comprehensive system validation report."""
    validation_date: str
    overall_success: bool
    overall_score: float
    performance_results: List[ValidationResult]
    accuracy_results: List[ValidationResult]
    integration_results: List[ValidationResult]
    workflow_results: List[ValidationResult]
    recommendations: List[str]
    summary: Dict[str, Any]


class ComprehensiveSystemValidator:
    """Comprehensive system validation orchestrator."""
    
    def __init__(self):
        self.validation_results = []
        self.test_data = self._load_test_data()
        self.benchmarks = self._load_benchmarks()
    
    def _load_test_data(self) -> Dict[str, Any]:
        """Load test data for validation scenarios."""
        return {
            "intent_test_cases": [
                {"message": "I want to order a large pepperoni pizza", "expected_intent": "order", "confidence_threshold": 0.9},
                {"message": "What are your business hours today?", "expected_intent": "faq", "confidence_threshold": 0.85},
                {"message": "I have a complaint about my last order", "expected_intent": "support", "confidence_threshold": 0.9},
                {"message": "Can you help me track my delivery?", "expected_intent": "support", "confidence_threshold": 0.8},
                {"message": "Do you have vegetarian options?", "expected_intent": "faq", "confidence_threshold": 0.85},
                {"message": "I'd like to place an order for pickup", "expected_intent": "order", "confidence_threshold": 0.9},
                {"message": "What's your refund policy?", "expected_intent": "faq", "confidence_threshold": 0.8},
                {"message": "My food was cold when it arrived", "expected_intent": "support", "confidence_threshold": 0.9},
                {"message": "Hello, how are you today?", "expected_intent": "general", "confidence_threshold": 0.7},
                {"message": "Thank you for your help", "expected_intent": "general", "confidence_threshold": 0.7}
            ],
            "workflow_scenarios": [
                {
                    "name": "complete_pizza_order",
                    "steps": [
                        {"message": "Hello", "expected_handler": "support_handler"},
                        {"message": "I want to order a pizza", "expected_handler": "order_handler"},
                        {"message": "Large pepperoni pizza", "expected_handler": "order_handler"},
                        {"message": "123 Main Street", "expected_handler": "order_handler"},
                        {"message": "Credit card", "expected_handler": "order_handler"}
                    ]
                },
                {
                    "name": "faq_to_order_transition",
                    "steps": [
                        {"message": "What's on your menu?", "expected_handler": "faq_handler"},
                        {"message": "I'll take a burger", "expected_handler": "order_handler"},
                        {"message": "Make it a large", "expected_handler": "order_handler"}
                    ]
                },
                {
                    "name": "support_escalation",
                    "steps": [
                        {"message": "I want to order food", "expected_handler": "order_handler"},
                        {"message": "This is taking too long", "expected_handler": "support_handler"},
                        {"message": "I want to speak to a manager", "expected_handler": "support_handler"}
                    ]
                }
            ],
            "multi_client_scenarios": [
                {
                    "client_id": "restaurant_abc",
                    "business_type": "restaurant",
                    "test_messages": [
                        "I want to order pizza",
                        "What are your hours?",
                        "Do you deliver?"
                    ]
                },
                {
                    "client_id": "retail_store_xyz",
                    "business_type": "retail",
                    "test_messages": [
                        "Do you have this item in stock?",
                        "What's your return policy?",
                        "Can I place an order?"
                    ]
                },
                {
                    "client_id": "service_company_123",
                    "business_type": "service",
                    "test_messages": [
                        "I need to schedule an appointment",
                        "What services do you offer?",
                        "How much does it cost?"
                    ]
                }
            ]
        }
    
    def _load_benchmarks(self) -> Dict[str, Any]:
        """Load performance and accuracy benchmarks."""
        return {
            "performance": {
                "max_response_time": 2.0,  # seconds
                "max_concurrent_response_time": 5.0,  # seconds for 10 concurrent requests
                "min_throughput": 50,  # requests per minute
                "max_memory_usage": 512,  # MB
                "max_cpu_usage": 80  # percentage
            },
            "accuracy": {
                "min_intent_accuracy": 0.95,  # 95%
                "min_confidence_threshold": 0.8,
                "max_false_positive_rate": 0.05,  # 5%
                "min_workflow_completion_rate": 0.90  # 90%
            },
            "integration": {
                "min_component_compatibility": 0.95,
                "max_integration_errors": 2,
                "min_data_consistency": 0.98
            }
        }
    
    async def run_comprehensive_validation(
        self,
        orchestrator: UnifiedOrchestrator,
        config_manager: ConfigurationManager,
        memory_manager: IntegratedMemoryManager,
        analytics_manager: BusinessAnalyticsManager
    ) -> SystemValidationReport:
        """Run comprehensive system validation."""
        logger.info("Starting comprehensive system validation")
        start_time = time.time()
        
        validation_results = []
        
        # Performance validation
        logger.info("Running performance validation...")
        performance_results = await self._validate_performance(orchestrator)
        validation_results.extend(performance_results)
        
        # Accuracy validation
        logger.info("Running accuracy validation...")
        accuracy_results = await self._validate_accuracy(orchestrator)
        validation_results.extend(accuracy_results)
        
        # Integration validation
        logger.info("Running integration validation...")
        integration_results = await self._validate_integration(
            orchestrator, config_manager, memory_manager, analytics_manager
        )
        validation_results.extend(integration_results)
        
        # Workflow validation
        logger.info("Running workflow validation...")
        workflow_results = await self._validate_workflows(orchestrator)
        validation_results.extend(workflow_results)
        
        # Multi-client validation
        logger.info("Running multi-client validation...")
        multi_client_results = await self._validate_multi_client(orchestrator)
        validation_results.extend(multi_client_results)
        
        total_duration = time.time() - start_time
        
        # Generate report
        report = self._generate_validation_report(validation_results, total_duration)
        
        logger.info(f"System validation completed in {total_duration:.2f}s")
        logger.info(f"Overall success: {report.overall_success}")
        logger.info(f"Overall score: {report.overall_score:.2f}")
        
        return report
    
    async def _validate_performance(self, orchestrator: UnifiedOrchestrator) -> List[ValidationResult]:
        """Validate system performance benchmarks."""
        results = []
        
        # Test 1: Response time
        try:
            start_time = time.time()
            response = await orchestrator.process_message(
                "Hello, I want to order food",
                session_id="perf_test_response_time",
                client_id="test_client"
            )
            response_time = time.time() - start_time
            
            benchmark = self.benchmarks["performance"]["max_response_time"]
            success = response_time <= benchmark and response.get("success", False)
            
            results.append(ValidationResult(
                test_name="response_time",
                success=success,
                score=min(1.0, benchmark / response_time) if response_time > 0 else 1.0,
                benchmark=benchmark,
                duration=response_time,
                details={"response_time": response_time, "response_valid": bool(response)},
                issues=[] if success else [f"Response time {response_time:.2f}s exceeds {benchmark}s benchmark"]
            ))
            
        except Exception as e:
            results.append(ValidationResult(
                test_name="response_time",
                success=False,
                score=0.0,
                benchmark=self.benchmarks["performance"]["max_response_time"],
                duration=0.0,
                details={"error": str(e)},
                issues=[f"Response time test failed: {str(e)}"]
            ))
        
        # Test 2: Concurrent handling
        try:
            concurrent_count = 10
            tasks = []
            
            start_time = time.time()
            for i in range(concurrent_count):
                task = orchestrator.process_message(
                    f"Test concurrent message {i}",
                    session_id=f"perf_test_concurrent_{i}",
                    client_id="test_client"
                )
                tasks.append(task)
            
            responses = await asyncio.gather(*tasks, return_exceptions=True)
            concurrent_time = time.time() - start_time
            
            successful_responses = sum(1 for r in responses if not isinstance(r, Exception) and r.get("success"))
            success_rate = successful_responses / concurrent_count
            
            benchmark = self.benchmarks["performance"]["max_concurrent_response_time"]
            success = concurrent_time <= benchmark and success_rate >= 0.9
            
            results.append(ValidationResult(
                test_name="concurrent_handling",
                success=success,
                score=min(1.0, (benchmark / concurrent_time) * success_rate) if concurrent_time > 0 else 0.0,
                benchmark=benchmark,
                duration=concurrent_time,
                details={
                    "concurrent_time": concurrent_time,
                    "success_rate": success_rate,
                    "concurrent_count": concurrent_count
                },
                issues=[] if success else [
                    f"Concurrent handling time {concurrent_time:.2f}s exceeds {benchmark}s benchmark",
                    f"Success rate {success_rate:.2%} below 90%"
                ]
            ))
            
        except Exception as e:
            results.append(ValidationResult(
                test_name="concurrent_handling",
                success=False,
                score=0.0,
                benchmark=self.benchmarks["performance"]["max_concurrent_response_time"],
                duration=0.0,
                details={"error": str(e)},
                issues=[f"Concurrent handling test failed: {str(e)}"]
            ))
        
        # Test 3: Throughput
        try:
            throughput_duration = 60  # 1 minute test
            request_count = 0
            start_time = time.time()
            
            while (time.time() - start_time) < throughput_duration:
                try:
                    await orchestrator.process_message(
                        f"Throughput test message {request_count}",
                        session_id=f"throughput_test_{request_count}",
                        client_id="test_client"
                    )
                    request_count += 1
                except Exception:
                    pass  # Continue testing even if individual requests fail
            
            actual_duration = time.time() - start_time
            throughput = (request_count / actual_duration) * 60  # requests per minute
            
            benchmark = self.benchmarks["performance"]["min_throughput"]
            success = throughput >= benchmark
            
            results.append(ValidationResult(
                test_name="throughput",
                success=success,
                score=min(1.0, throughput / benchmark) if benchmark > 0 else 1.0,
                benchmark=benchmark,
                duration=actual_duration,
                details={
                    "throughput": throughput,
                    "request_count": request_count,
                    "test_duration": actual_duration
                },
                issues=[] if success else [f"Throughput {throughput:.1f} req/min below {benchmark} req/min benchmark"]
            ))
            
        except Exception as e:
            results.append(ValidationResult(
                test_name="throughput",
                success=False,
                score=0.0,
                benchmark=self.benchmarks["performance"]["min_throughput"],
                duration=0.0,
                details={"error": str(e)},
                issues=[f"Throughput test failed: {str(e)}"]
            ))
        
        return results
    
    async def _validate_accuracy(self, orchestrator: UnifiedOrchestrator) -> List[ValidationResult]:
        """Validate system accuracy benchmarks."""
        results = []
        
        # Test 1: Intent classification accuracy
        try:
            test_cases = self.test_data["intent_test_cases"]
            correct_classifications = 0
            confidence_scores = []
            classification_details = []
            
            for test_case in test_cases:
                try:
                    response = await orchestrator.process_message(
                        test_case["message"],
                        session_id="accuracy_test_intent",
                        client_id="test_client"
                    )
                    
                    predicted_intent = response.get("intent", "unknown")
                    confidence = response.get("confidence", 0.0)
                    expected_intent = test_case["expected_intent"]
                    
                    is_correct = predicted_intent == expected_intent
                    meets_confidence = confidence >= test_case["confidence_threshold"]
                    
                    if is_correct and meets_confidence:
                        correct_classifications += 1
                    
                    confidence_scores.append(confidence)
                    classification_details.append({
                        "message": test_case["message"],
                        "expected": expected_intent,
                        "predicted": predicted_intent,
                        "confidence": confidence,
                        "correct": is_correct,
                        "meets_confidence": meets_confidence
                    })
                    
                except Exception as e:
                    classification_details.append({
                        "message": test_case["message"],
                        "error": str(e),
                        "correct": False
                    })
            
            accuracy = correct_classifications / len(test_cases)
            avg_confidence = statistics.mean(confidence_scores) if confidence_scores else 0.0
            
            benchmark = self.benchmarks["accuracy"]["min_intent_accuracy"]
            success = accuracy >= benchmark
            
            results.append(ValidationResult(
                test_name="intent_classification_accuracy",
                success=success,
                score=accuracy,
                benchmark=benchmark,
                duration=0.0,
                details={
                    "accuracy": accuracy,
                    "correct_classifications": correct_classifications,
                    "total_test_cases": len(test_cases),
                    "average_confidence": avg_confidence,
                    "classification_details": classification_details
                },
                issues=[] if success else [f"Intent accuracy {accuracy:.2%} below {benchmark:.2%} benchmark"]
            ))
            
        except Exception as e:
            results.append(ValidationResult(
                test_name="intent_classification_accuracy",
                success=False,
                score=0.0,
                benchmark=self.benchmarks["accuracy"]["min_intent_accuracy"],
                duration=0.0,
                details={"error": str(e)},
                issues=[f"Intent classification accuracy test failed: {str(e)}"]
            ))
        
        return results
    
    async def _validate_integration(
        self,
        orchestrator: UnifiedOrchestrator,
        config_manager: ConfigurationManager,
        memory_manager: IntegratedMemoryManager,
        analytics_manager: BusinessAnalyticsManager
    ) -> List[ValidationResult]:
        """Validate system integration."""
        results = []
        
        # Test 1: Component integration
        try:
            integration_tester = IntegrationTester()
            
            # Test orchestrator integration
            orchestrator_test = await integration_tester.test_component_interoperability({
                "orchestrator": orchestrator
            })
            
            success = orchestrator_test["tests_passed"] > orchestrator_test["tests_failed"]
            score = orchestrator_test["tests_passed"] / max(1, orchestrator_test["tests_passed"] + orchestrator_test["tests_failed"])
            
            results.append(ValidationResult(
                test_name="component_integration",
                success=success,
                score=score,
                benchmark=0.95,
                duration=0.0,
                details=orchestrator_test,
                issues=orchestrator_test.get("issues", [])
            ))
            
        except Exception as e:
            results.append(ValidationResult(
                test_name="component_integration",
                success=False,
                score=0.0,
                benchmark=0.95,
                duration=0.0,
                details={"error": str(e)},
                issues=[f"Component integration test failed: {str(e)}"]
            ))
        
        # Test 2: Memory consistency
        try:
            session_id = "integration_memory_test"
            client_id = "test_client"
            
            # Send multiple messages to build conversation history
            messages = [
                "Hello",
                "I want to order pizza",
                "Large pepperoni",
                "123 Main Street"
            ]
            
            for i, message in enumerate(messages):
                await orchestrator.process_message(message, session_id, client_id)
            
            # Check memory consistency
            context = await memory_manager.get_enhanced_conversation_context(
                session_id, "What's my order status?"
            )
            
            # Verify context contains conversation history
            has_context = bool(context and len(context) > 0)
            contains_pizza = "pizza" in context.lower() if context else False
            contains_address = "main" in context.lower() if context else False
            
            consistency_score = sum([has_context, contains_pizza, contains_address]) / 3
            success = consistency_score >= 0.8
            
            results.append(ValidationResult(
                test_name="memory_consistency",
                success=success,
                score=consistency_score,
                benchmark=0.8,
                duration=0.0,
                details={
                    "has_context": has_context,
                    "contains_pizza": contains_pizza,
                    "contains_address": contains_address,
                    "context_length": len(context) if context else 0
                },
                issues=[] if success else ["Memory consistency below 80% threshold"]
            ))
            
        except Exception as e:
            results.append(ValidationResult(
                test_name="memory_consistency",
                success=False,
                score=0.0,
                benchmark=0.8,
                duration=0.0,
                details={"error": str(e)},
                issues=[f"Memory consistency test failed: {str(e)}"]
            ))
        
        return results
    
    async def _validate_workflows(self, orchestrator: UnifiedOrchestrator) -> List[ValidationResult]:
        """Validate complete workflow scenarios."""
        results = []
        
        for scenario in self.test_data["workflow_scenarios"]:
            try:
                scenario_name = scenario["name"]
                steps = scenario["steps"]
                session_id = f"workflow_test_{scenario_name}"
                
                successful_steps = 0
                step_details = []
                
                for i, step in enumerate(steps):
                    try:
                        response = await orchestrator.process_message(
                            step["message"],
                            session_id=session_id,
                            client_id="test_client"
                        )
                        
                        expected_handler = step.get("expected_handler")
                        actual_handler = response.get("handler")
                        
                        step_success = (
                            response.get("success", False) and
                            (not expected_handler or actual_handler == expected_handler)
                        )
                        
                        if step_success:
                            successful_steps += 1
                        
                        step_details.append({
                            "step": i + 1,
                            "message": step["message"],
                            "expected_handler": expected_handler,
                            "actual_handler": actual_handler,
                            "success": step_success,
                            "response": response.get("response", "")[:100]  # First 100 chars
                        })
                        
                    except Exception as e:
                        step_details.append({
                            "step": i + 1,
                            "message": step["message"],
                            "error": str(e),
                            "success": False
                        })
                
                completion_rate = successful_steps / len(steps)
                benchmark = self.benchmarks["accuracy"]["min_workflow_completion_rate"]
                success = completion_rate >= benchmark
                
                results.append(ValidationResult(
                    test_name=f"workflow_{scenario_name}",
                    success=success,
                    score=completion_rate,
                    benchmark=benchmark,
                    duration=0.0,
                    details={
                        "scenario": scenario_name,
                        "completion_rate": completion_rate,
                        "successful_steps": successful_steps,
                        "total_steps": len(steps),
                        "step_details": step_details
                    },
                    issues=[] if success else [f"Workflow completion rate {completion_rate:.2%} below {benchmark:.2%}"]
                ))
                
            except Exception as e:
                results.append(ValidationResult(
                    test_name=f"workflow_{scenario['name']}",
                    success=False,
                    score=0.0,
                    benchmark=self.benchmarks["accuracy"]["min_workflow_completion_rate"],
                    duration=0.0,
                    details={"error": str(e)},
                    issues=[f"Workflow test failed: {str(e)}"]
                ))
        
        return results
    
    async def _validate_multi_client(self, orchestrator: UnifiedOrchestrator) -> List[ValidationResult]:
        """Validate multi-client support."""
        results = []
        
        for client_scenario in self.test_data["multi_client_scenarios"]:
            try:
                client_id = client_scenario["client_id"]
                business_type = client_scenario["business_type"]
                test_messages = client_scenario["test_messages"]
                
                successful_responses = 0
                response_details = []
                
                for message in test_messages:
                    try:
                        response = await orchestrator.process_message(
                            message,
                            session_id=f"multi_client_test_{client_id}",
                            client_id=client_id
                        )
                        
                        response_success = response.get("success", False)
                        if response_success:
                            successful_responses += 1
                        
                        response_details.append({
                            "message": message,
                            "success": response_success,
                            "handler": response.get("handler"),
                            "intent": response.get("intent")
                        })
                        
                    except Exception as e:
                        response_details.append({
                            "message": message,
                            "error": str(e),
                            "success": False
                        })
                
                success_rate = successful_responses / len(test_messages)
                success = success_rate >= 0.8  # 80% success rate
                
                results.append(ValidationResult(
                    test_name=f"multi_client_{client_id}",
                    success=success,
                    score=success_rate,
                    benchmark=0.8,
                    duration=0.0,
                    details={
                        "client_id": client_id,
                        "business_type": business_type,
                        "success_rate": success_rate,
                        "successful_responses": successful_responses,
                        "total_messages": len(test_messages),
                        "response_details": response_details
                    },
                    issues=[] if success else [f"Multi-client success rate {success_rate:.2%} below 80%"]
                ))
                
            except Exception as e:
                results.append(ValidationResult(
                    test_name=f"multi_client_{client_scenario['client_id']}",
                    success=False,
                    score=0.0,
                    benchmark=0.8,
                    duration=0.0,
                    details={"error": str(e)},
                    issues=[f"Multi-client test failed: {str(e)}"]
                ))
        
        return results
    
    def _generate_validation_report(
        self,
        validation_results: List[ValidationResult],
        total_duration: float
    ) -> SystemValidationReport:
        """Generate comprehensive validation report."""
        
        # Categorize results
        performance_results = [r for r in validation_results if r.test_name in ["response_time", "concurrent_handling", "throughput"]]
        accuracy_results = [r for r in validation_results if "accuracy" in r.test_name or "intent" in r.test_name]
        integration_results = [r for r in validation_results if "integration" in r.test_name or "consistency" in r.test_name]
        workflow_results = [r for r in validation_results if "workflow" in r.test_name]
        
        # Calculate overall metrics
        overall_success = all(r.success for r in validation_results)
        overall_score = statistics.mean([r.score for r in validation_results]) if validation_results else 0.0
        
        # Generate recommendations
        recommendations = []
        
        failed_tests = [r for r in validation_results if not r.success]
        if failed_tests:
            recommendations.append(f"Address {len(failed_tests)} failed validation tests")
        
        low_score_tests = [r for r in validation_results if r.score < 0.8]
        if low_score_tests:
            recommendations.append(f"Improve {len(low_score_tests)} tests with scores below 80%")
        
        if not performance_results or not all(r.success for r in performance_results):
            recommendations.append("Optimize system performance for better response times")
        
        if not accuracy_results or not all(r.success for r in accuracy_results):
            recommendations.append("Improve intent classification accuracy and confidence")
        
        if not integration_results or not all(r.success for r in integration_results):
            recommendations.append("Enhance component integration and data consistency")
        
        # Create summary
        summary = {
            "total_tests": len(validation_results),
            "passed_tests": sum(1 for r in validation_results if r.success),
            "failed_tests": sum(1 for r in validation_results if not r.success),
            "average_score": overall_score,
            "total_duration": total_duration,
            "performance_score": statistics.mean([r.score for r in performance_results]) if performance_results else 0.0,
            "accuracy_score": statistics.mean([r.score for r in accuracy_results]) if accuracy_results else 0.0,
            "integration_score": statistics.mean([r.score for r in integration_results]) if integration_results else 0.0,
            "workflow_score": statistics.mean([r.score for r in workflow_results]) if workflow_results else 0.0
        }
        
        return SystemValidationReport(
            validation_date=datetime.utcnow().isoformat(),
            overall_success=overall_success,
            overall_score=overall_score,
            performance_results=performance_results,
            accuracy_results=accuracy_results,
            integration_results=integration_results,
            workflow_results=workflow_results,
            recommendations=recommendations,
            summary=summary
        )


async def main():
    """Run comprehensive system validation."""
    print("=== Comprehensive System Validation ===")
    
    try:
        # This would normally initialize the actual system components
        # For testing purposes, we'll create mock components
        
        from unittest.mock import AsyncMock, MagicMock
        
        # Mock orchestrator
        mock_orchestrator = AsyncMock()
        mock_orchestrator.process_message.return_value = {
            "success": True,
            "response": "Test response",
            "handler": "test_handler",
            "intent": "order",
            "confidence": 0.95
        }
        
        # Mock other components
        mock_config_manager = AsyncMock()
        mock_memory_manager = AsyncMock()
        mock_memory_manager.get_enhanced_conversation_context.return_value = "Test conversation context with pizza and main street"
        mock_analytics_manager = AsyncMock()
        
        # Run validation
        validator = ComprehensiveSystemValidator()
        
        report = await validator.run_comprehensive_validation(
            mock_orchestrator,
            mock_config_manager,
            mock_memory_manager,
            mock_analytics_manager
        )
        
        # Print results
        print(f"\nValidation completed!")
        print(f"Overall Success: {report.overall_success}")
        print(f"Overall Score: {report.overall_score:.2%}")
        print(f"Total Tests: {report.summary['total_tests']}")
        print(f"Passed: {report.summary['passed_tests']}")
        print(f"Failed: {report.summary['failed_tests']}")
        
        print(f"\nCategory Scores:")
        print(f"Performance: {report.summary['performance_score']:.2%}")
        print(f"Accuracy: {report.summary['accuracy_score']:.2%}")
        print(f"Integration: {report.summary['integration_score']:.2%}")
        print(f"Workflows: {report.summary['workflow_score']:.2%}")
        
        if report.recommendations:
            print(f"\nRecommendations:")
            for rec in report.recommendations:
                print(f"- {rec}")
        
        # Save report
        report_data = asdict(report)
        with open("system_validation_report.json", "w") as f:
            json.dump(report_data, f, indent=2, default=str)
        
        print(f"\nDetailed report saved to: system_validation_report.json")
        
    except Exception as e:
        print(f"Validation failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())