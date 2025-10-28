#!/usr/bin/env python3
"""
Comprehensive test suite for the intent classification router.

This script tests the intent router with a large dataset to ensure ≥95% accuracy
across different business types and conversation scenarios.
"""

import asyncio
import json
import sys
import time
from typing import List, Dict, Any, Tuple
from datetime import datetime
import statistics
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from app.core.router import IntentRouter
from app.services.config import ConfigurationManager


class IntentTestSuite:
    """Comprehensive test suite for intent classification."""
    
    def __init__(self):
        self.router = IntentRouter()
        self.config_manager = ConfigurationManager()
        self.test_results = []
        self.accuracy_threshold = 0.95  # 95% accuracy requirement
        
        # Comprehensive test dataset with expected intents
        self.test_dataset = self._create_test_dataset()
    
    def _create_test_dataset(self) -> List[Dict[str, Any]]:
        """Create a comprehensive test dataset with labeled examples."""
        return [
            # ORDER INTENT TESTS (25 examples)
            {"message": "I want to order 2 burgers", "expected": "order", "business_type": "restaurant"},
            {"message": "Can I see your menu please?", "expected": "order", "business_type": "restaurant"},
            {"message": "I'd like to place an order for delivery", "expected": "order", "business_type": "restaurant"},
            {"message": "How much is the pizza?", "expected": "order", "business_type": "restaurant"},
            {"message": "I want to buy a chicken burger with fries", "expected": "order", "business_type": "restaurant"},
            {"message": "Add 3 cokes to my cart", "expected": "order", "business_type": "restaurant"},
            {"message": "I need to order food for 5 people", "expected": "order", "business_type": "restaurant"},
            {"message": "What's available for delivery right now?", "expected": "order", "business_type": "restaurant"},
            {"message": "Can I get the veggie burger without cheese?", "expected": "order", "business_type": "restaurant"},
            {"message": "I want to purchase this laptop", "expected": "order", "business_type": "retail"},
            {"message": "Can I buy this product online?", "expected": "order", "business_type": "retail"},
            {"message": "I'd like to add this to my shopping cart", "expected": "order", "business_type": "retail"},
            {"message": "How much does this phone cost?", "expected": "order", "business_type": "retail"},
            {"message": "I want to checkout with these items", "expected": "order", "business_type": "retail"},
            {"message": "Is this product in stock?", "expected": "order", "business_type": "retail"},
            {"message": "I need to book a cleaning service", "expected": "order", "business_type": "service"},
            {"message": "Can I schedule an appointment for next week?", "expected": "order", "business_type": "service"},
            {"message": "I want to hire your services", "expected": "order", "business_type": "service"},
            {"message": "What are your service packages?", "expected": "order", "business_type": "service"},
            {"message": "I need a quote for house cleaning", "expected": "order", "business_type": "service"},
            {"message": "Can you provide service in my area?", "expected": "order", "business_type": "service"},
            {"message": "I want to book your premium package", "expected": "order", "business_type": "service"},
            {"message": "Let me order the basic cleaning service", "expected": "order", "business_type": "service"},
            {"message": "I need to purchase gift cards", "expected": "order", "business_type": "retail"},
            {"message": "Can I order this for pickup?", "expected": "order", "business_type": "restaurant"},
            
            # FAQ INTENT TESTS (25 examples)
            {"message": "What are your business hours?", "expected": "faq", "business_type": "restaurant"},
            {"message": "Where are you located?", "expected": "faq", "business_type": "restaurant"},
            {"message": "Do you deliver to my area?", "expected": "faq", "business_type": "restaurant"},
            {"message": "What's your phone number?", "expected": "faq", "business_type": "restaurant"},
            {"message": "Do you have vegetarian options?", "expected": "faq", "business_type": "restaurant"},
            {"message": "What payment methods do you accept?", "expected": "faq", "business_type": "restaurant"},
            {"message": "How long does delivery take?", "expected": "faq", "business_type": "restaurant"},
            {"message": "Do you have gluten-free options?", "expected": "faq", "business_type": "restaurant"},
            {"message": "What's your return policy?", "expected": "faq", "business_type": "retail"},
            {"message": "Do you offer warranties?", "expected": "faq", "business_type": "retail"},
            {"message": "What are your store hours?", "expected": "faq", "business_type": "retail"},
            {"message": "Do you have a physical store?", "expected": "faq", "business_type": "retail"},
            {"message": "How can I contact customer service?", "expected": "faq", "business_type": "retail"},
            {"message": "What's your shipping policy?", "expected": "faq", "business_type": "retail"},
            {"message": "Do you price match?", "expected": "faq", "business_type": "retail"},
            {"message": "What areas do you service?", "expected": "faq", "business_type": "service"},
            {"message": "How do I prepare for your visit?", "expected": "faq", "business_type": "service"},
            {"message": "What's included in your basic package?", "expected": "faq", "business_type": "service"},
            {"message": "Do you provide your own equipment?", "expected": "faq", "business_type": "service"},
            {"message": "How far in advance should I book?", "expected": "faq", "business_type": "service"},
            {"message": "Are you licensed and insured?", "expected": "faq", "business_type": "service"},
            {"message": "What's your cancellation policy?", "expected": "faq", "business_type": "service"},
            {"message": "Do you work on weekends?", "expected": "faq", "business_type": "service"},
            {"message": "Tell me about your company", "expected": "faq", "business_type": "retail"},
            {"message": "How long have you been in business?", "expected": "faq", "business_type": "restaurant"},
            
            # SUPPORT INTENT TESTS (20 examples)
            {"message": "I need help with my order", "expected": "support", "business_type": "restaurant"},
            {"message": "Can you track my delivery?", "expected": "support", "business_type": "restaurant"},
            {"message": "I have a question about my recent order", "expected": "support", "business_type": "restaurant"},
            {"message": "My order is taking too long", "expected": "support", "business_type": "restaurant"},
            {"message": "I need to change my delivery address", "expected": "support", "business_type": "restaurant"},
            {"message": "Can you help me with my account?", "expected": "support", "business_type": "retail"},
            {"message": "I'm having trouble with the website", "expected": "support", "business_type": "retail"},
            {"message": "I need assistance with my purchase", "expected": "support", "business_type": "retail"},
            {"message": "Can you help me find my order?", "expected": "support", "business_type": "retail"},
            {"message": "I need help returning an item", "expected": "support", "business_type": "retail"},
            {"message": "I have a problem with my booking", "expected": "support", "business_type": "service"},
            {"message": "I need to reschedule my appointment", "expected": "support", "business_type": "service"},
            {"message": "Can you help me with billing?", "expected": "support", "business_type": "service"},
            {"message": "I need assistance with my service request", "expected": "support", "business_type": "service"},
            {"message": "Something went wrong with my order", "expected": "support", "business_type": "restaurant"},
            {"message": "I need technical support", "expected": "support", "business_type": "retail"},
            {"message": "Can someone help me please?", "expected": "support", "business_type": "restaurant"},
            {"message": "I'm confused about my bill", "expected": "support", "business_type": "service"},
            {"message": "I need help understanding this", "expected": "support", "business_type": "retail"},
            {"message": "Can you assist me with this issue?", "expected": "support", "business_type": "restaurant"},
            
            # COMPLAINT INTENT TESTS (15 examples)
            {"message": "My food was cold and terrible", "expected": "complaint", "business_type": "restaurant"},
            {"message": "This is the worst service I've ever had", "expected": "complaint", "business_type": "restaurant"},
            {"message": "I'm very disappointed with my order", "expected": "complaint", "business_type": "restaurant"},
            {"message": "The delivery was 2 hours late", "expected": "complaint", "business_type": "restaurant"},
            {"message": "I want a full refund, this is unacceptable", "expected": "complaint", "business_type": "restaurant"},
            {"message": "This product is defective", "expected": "complaint", "business_type": "retail"},
            {"message": "I'm angry about the poor quality", "expected": "complaint", "business_type": "retail"},
            {"message": "This is not what I ordered", "expected": "complaint", "business_type": "retail"},
            {"message": "Your staff was very rude to me", "expected": "complaint", "business_type": "service"},
            {"message": "The service was awful and unprofessional", "expected": "complaint", "business_type": "service"},
            {"message": "I'm filing a complaint about your service", "expected": "complaint", "business_type": "service"},
            {"message": "This is completely unacceptable", "expected": "complaint", "business_type": "restaurant"},
            {"message": "I demand to speak to a manager", "expected": "complaint", "business_type": "retail"},
            {"message": "You ruined my special occasion", "expected": "complaint", "business_type": "restaurant"},
            {"message": "I'm never using your service again", "expected": "complaint", "business_type": "service"},
            
            # GENERAL INTENT TESTS (15 examples)
            {"message": "Hello", "expected": "general", "business_type": "restaurant"},
            {"message": "Hi there", "expected": "general", "business_type": "retail"},
            {"message": "Good morning", "expected": "general", "business_type": "service"},
            {"message": "How are you?", "expected": "general", "business_type": "restaurant"},
            {"message": "Thank you", "expected": "general", "business_type": "retail"},
            {"message": "Thanks for your help", "expected": "general", "business_type": "service"},
            {"message": "Have a great day", "expected": "general", "business_type": "restaurant"},
            {"message": "Goodbye", "expected": "general", "business_type": "retail"},
            {"message": "Nice to meet you", "expected": "general", "business_type": "service"},
            {"message": "I appreciate your assistance", "expected": "general", "business_type": "restaurant"},
            {"message": "You're welcome", "expected": "general", "business_type": "retail"},
            {"message": "No problem", "expected": "general", "business_type": "service"},
            {"message": "See you later", "expected": "general", "business_type": "restaurant"},
            {"message": "Take care", "expected": "general", "business_type": "retail"},
            {"message": "Okay, sounds good", "expected": "general", "business_type": "service"},
        ]
    
    async def run_comprehensive_test(self) -> Dict[str, Any]:
        """Run the comprehensive intent classification test suite."""
        print("🧪 Running Comprehensive Intent Classification Test Suite")
        print("=" * 60)
        print(f"Total test cases: {len(self.test_dataset)}")
        print(f"Accuracy threshold: {self.accuracy_threshold * 100}%")
        print()
        
        # Load client configurations
        client_configs = {}
        for business_type in ["restaurant", "retail", "service"]:
            try:
                if business_type == "restaurant":
                    client_configs[business_type] = self.config_manager.load_config("demo-client")
                elif business_type == "retail":
                    client_configs[business_type] = self.config_manager.load_config("retail-store")
                elif business_type == "service":
                    client_configs[business_type] = self.config_manager.load_config("service-company")
            except Exception as e:
                print(f"⚠️  Could not load config for {business_type}: {e}")
        
        # Run tests
        start_time = time.time()
        results = []
        
        for i, test_case in enumerate(self.test_dataset):
            try:
                message = test_case["message"]
                expected_intent = test_case["expected"]
                business_type = test_case["business_type"]
                
                # Get client config
                client_config = client_configs.get(business_type)
                
                # Classify intent
                classification_start = time.time()
                result = await self.router.classify_intent(
                    message=message,
                    client_config=client_config
                )
                classification_time = time.time() - classification_start
                
                # Check if classification is correct
                is_correct = result["intent"] == expected_intent
                
                # Store result
                test_result = {
                    "test_id": i + 1,
                    "message": message,
                    "expected_intent": expected_intent,
                    "classified_intent": result["intent"],
                    "confidence": result["confidence"],
                    "is_correct": is_correct,
                    "business_type": business_type,
                    "classification_time": classification_time,
                    "reasoning": result["reasoning"],
                    "requires_clarification": result["requires_clarification"]
                }
                
                results.append(test_result)
                
                # Print progress
                if (i + 1) % 20 == 0:
                    accuracy_so_far = sum(1 for r in results if r["is_correct"]) / len(results)
                    print(f"Progress: {i + 1}/{len(self.test_dataset)} tests completed "
                          f"(Accuracy so far: {accuracy_so_far:.1%})")
                
            except Exception as e:
                print(f"❌ Test {i + 1} failed: {e}")
                results.append({
                    "test_id": i + 1,
                    "message": test_case["message"],
                    "expected_intent": test_case["expected"],
                    "classified_intent": "error",
                    "confidence": 0.0,
                    "is_correct": False,
                    "business_type": test_case["business_type"],
                    "classification_time": 0.0,
                    "reasoning": f"Error: {str(e)}",
                    "requires_clarification": True
                })
        
        total_time = time.time() - start_time
        
        # Analyze results
        analysis = self._analyze_results(results, total_time)
        
        # Print detailed results
        self._print_results(analysis)
        
        # Save results to file
        self._save_results(results, analysis)
        
        return analysis
    
    def _analyze_results(self, results: List[Dict[str, Any]], total_time: float) -> Dict[str, Any]:
        """Analyze test results and compute metrics."""
        total_tests = len(results)
        correct_predictions = sum(1 for r in results if r["is_correct"])
        overall_accuracy = correct_predictions / total_tests if total_tests > 0 else 0
        
        # Accuracy by intent
        intent_stats = {}
        for intent in ["order", "faq", "support", "complaint", "general"]:
            intent_results = [r for r in results if r["expected_intent"] == intent]
            if intent_results:
                intent_correct = sum(1 for r in intent_results if r["is_correct"])
                intent_stats[intent] = {
                    "total": len(intent_results),
                    "correct": intent_correct,
                    "accuracy": intent_correct / len(intent_results),
                    "avg_confidence": statistics.mean([r["confidence"] for r in intent_results])
                }
        
        # Accuracy by business type
        business_stats = {}
        for business_type in ["restaurant", "retail", "service"]:
            business_results = [r for r in results if r["business_type"] == business_type]
            if business_results:
                business_correct = sum(1 for r in business_results if r["is_correct"])
                business_stats[business_type] = {
                    "total": len(business_results),
                    "correct": business_correct,
                    "accuracy": business_correct / len(business_results),
                    "avg_confidence": statistics.mean([r["confidence"] for r in business_results])
                }
        
        # Performance metrics
        classification_times = [r["classification_time"] for r in results if r["classification_time"] > 0]
        performance_stats = {
            "total_time": total_time,
            "avg_time_per_classification": statistics.mean(classification_times) if classification_times else 0,
            "median_time": statistics.median(classification_times) if classification_times else 0,
            "max_time": max(classification_times) if classification_times else 0,
            "min_time": min(classification_times) if classification_times else 0
        }
        
        # Confidence analysis
        confidences = [r["confidence"] for r in results]
        confidence_stats = {
            "avg_confidence": statistics.mean(confidences),
            "median_confidence": statistics.median(confidences),
            "high_confidence_count": sum(1 for c in confidences if c >= 0.8),
            "low_confidence_count": sum(1 for c in confidences if c < 0.6),
            "clarification_needed": sum(1 for r in results if r["requires_clarification"])
        }
        
        # Error analysis
        errors = [r for r in results if not r["is_correct"]]
        error_patterns = {}
        for error in errors:
            pattern = f"{error['expected_intent']} -> {error['classified_intent']}"
            error_patterns[pattern] = error_patterns.get(pattern, 0) + 1
        
        return {
            "overall": {
                "total_tests": total_tests,
                "correct_predictions": correct_predictions,
                "accuracy": overall_accuracy,
                "meets_threshold": overall_accuracy >= self.accuracy_threshold
            },
            "by_intent": intent_stats,
            "by_business_type": business_stats,
            "performance": performance_stats,
            "confidence": confidence_stats,
            "errors": {
                "total_errors": len(errors),
                "error_patterns": error_patterns,
                "error_details": errors[:10]  # First 10 errors for analysis
            }
        }
    
    def _print_results(self, analysis: Dict[str, Any]):
        """Print detailed test results."""
        print("\n📊 Test Results Summary")
        print("=" * 40)
        
        overall = analysis["overall"]
        print(f"Overall Accuracy: {overall['accuracy']:.1%} ({overall['correct_predictions']}/{overall['total_tests']})")
        print(f"Meets Threshold: {'✅ YES' if overall['meets_threshold'] else '❌ NO'} (≥{self.accuracy_threshold:.1%})")
        
        print("\n📈 Accuracy by Intent:")
        for intent, stats in analysis["by_intent"].items():
            print(f"  {intent.upper()}: {stats['accuracy']:.1%} ({stats['correct']}/{stats['total']}) "
                  f"- Avg Confidence: {stats['avg_confidence']:.2f}")
        
        print("\n🏢 Accuracy by Business Type:")
        for business_type, stats in analysis["by_business_type"].items():
            print(f"  {business_type.title()}: {stats['accuracy']:.1%} ({stats['correct']}/{stats['total']}) "
                  f"- Avg Confidence: {stats['avg_confidence']:.2f}")
        
        print("\n⚡ Performance Metrics:")
        perf = analysis["performance"]
        print(f"  Total Time: {perf['total_time']:.1f}s")
        print(f"  Avg Time per Classification: {perf['avg_time_per_classification']:.3f}s")
        print(f"  Median Time: {perf['median_time']:.3f}s")
        print(f"  Min/Max Time: {perf['min_time']:.3f}s / {perf['max_time']:.3f}s")
        
        print("\n🎯 Confidence Analysis:")
        conf = analysis["confidence"]
        print(f"  Average Confidence: {conf['avg_confidence']:.2f}")
        print(f"  High Confidence (≥0.8): {conf['high_confidence_count']}")
        print(f"  Low Confidence (<0.6): {conf['low_confidence_count']}")
        print(f"  Requires Clarification: {conf['clarification_needed']}")
        
        print("\n❌ Error Analysis:")
        errors = analysis["errors"]
        print(f"  Total Errors: {errors['total_errors']}")
        if errors["error_patterns"]:
            print("  Most Common Error Patterns:")
            for pattern, count in sorted(errors["error_patterns"].items(), key=lambda x: x[1], reverse=True)[:5]:
                print(f"    {pattern}: {count} times")
    
    def _save_results(self, results: List[Dict[str, Any]], analysis: Dict[str, Any]):
        """Save test results to JSON file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"intent_test_results_{timestamp}.json"
        
        output = {
            "timestamp": datetime.now().isoformat(),
            "test_config": {
                "total_tests": len(results),
                "accuracy_threshold": self.accuracy_threshold,
                "model": self.router.model
            },
            "analysis": analysis,
            "detailed_results": results
        }
        
        try:
            with open(filename, 'w') as f:
                json.dump(output, f, indent=2, default=str)
            print(f"\n💾 Results saved to: {filename}")
        except Exception as e:
            print(f"\n⚠️  Could not save results: {e}")
    
    async def test_conversation_context(self):
        """Test intent classification with conversation context."""
        print("\n🔄 Testing Conversation Context Impact")
        print("=" * 40)
        
        # Test cases with context
        context_tests = [
            {
                "context": "USER: What are your hours?\nBOT: We're open 12:00-23:30 daily.",
                "message": "Great, I want to order 2 burgers",
                "expected": "order"
            },
            {
                "context": "USER: I want to order food\nBOT: Great! What would you like?",
                "message": "What do you have?",
                "expected": "order"  # Should maintain order context
            },
            {
                "context": "USER: My order was wrong\nBOT: I'm sorry to hear that.",
                "message": "The food was also cold",
                "expected": "complaint"  # Should escalate to complaint
            }
        ]
        
        client_config = self.config_manager.load_config("demo-client")
        
        for i, test in enumerate(context_tests):
            try:
                result = await self.router.classify_intent(
                    message=test["message"],
                    context=test["context"],
                    client_config=client_config
                )
                
                is_correct = result["intent"] == test["expected"]
                status = "✅" if is_correct else "❌"
                
                print(f"{status} Test {i+1}: '{test['message']}'")
                print(f"   Expected: {test['expected']}, Got: {result['intent']} (confidence: {result['confidence']:.2f})")
                print(f"   Context helped: {result['reasoning']}")
                print()
                
            except Exception as e:
                print(f"❌ Context test {i+1} failed: {e}")
    
    async def test_edge_cases(self):
        """Test edge cases and ambiguous messages."""
        print("\n🎭 Testing Edge Cases")
        print("=" * 25)
        
        edge_cases = [
            {"message": "", "description": "Empty message"},
            {"message": "a", "description": "Single character"},
            {"message": "???", "description": "Only punctuation"},
            {"message": "I want to order but I don't know what", "description": "Ambiguous order intent"},
            {"message": "Help me order help support complaint", "description": "Multiple intents"},
            {"message": "This is a very long message that contains multiple sentences and talks about ordering food but also mentions problems with previous orders and asks questions about business hours and policies and complains about service quality", "description": "Very long message"},
        ]
        
        client_config = self.config_manager.load_config("demo-client")
        
        for test in edge_cases:
            try:
                result = await self.router.classify_intent(
                    message=test["message"],
                    client_config=client_config
                )
                
                print(f"📝 {test['description']}")
                print(f"   Message: '{test['message'][:50]}{'...' if len(test['message']) > 50 else ''}'")
                print(f"   Intent: {result['intent']} (confidence: {result['confidence']:.2f})")
                print(f"   Requires clarification: {result['requires_clarification']}")
                print(f"   Reasoning: {result['reasoning'][:100]}...")
                print()
                
            except Exception as e:
                print(f"❌ Edge case failed: {e}")


async def main():
    """Main test function."""
    test_suite = IntentTestSuite()
    
    try:
        # Run comprehensive test
        analysis = await test_suite.run_comprehensive_test()
        
        # Run additional tests
        await test_suite.test_conversation_context()
        await test_suite.test_edge_cases()
        
        # Final assessment
        print("\n🎯 Final Assessment")
        print("=" * 20)
        
        if analysis["overall"]["meets_threshold"]:
            print("✅ PASSED: Intent router meets accuracy requirements!")
            print(f"   Achieved: {analysis['overall']['accuracy']:.1%} (Required: ≥{test_suite.accuracy_threshold:.1%})")
        else:
            print("❌ FAILED: Intent router does not meet accuracy requirements")
            print(f"   Achieved: {analysis['overall']['accuracy']:.1%} (Required: ≥{test_suite.accuracy_threshold:.1%})")
        
        print(f"\nAverage response time: {analysis['performance']['avg_time_per_classification']:.3f}s")
        print(f"Total test cases: {analysis['overall']['total_tests']}")
        
        return analysis["overall"]["meets_threshold"]
        
    except Exception as e:
        print(f"❌ Test suite failed: {e}")
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)