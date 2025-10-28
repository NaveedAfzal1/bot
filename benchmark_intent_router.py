#!/usr/bin/env python3
"""
Performance benchmark for the intent classification router.

This script tests the router's performance under various load conditions
and measures response times, throughput, and accuracy under stress.
"""

import asyncio
import time
import statistics
import sys
from typing import List, Dict, Any
from concurrent.futures import ThreadPoolExecutor
import random

from app.core.router import IntentRouter
from app.services.config import ConfigurationManager


class IntentRouterBenchmark:
    """Performance benchmark suite for the intent router."""
    
    def __init__(self):
        self.router = IntentRouter()
        self.config_manager = ConfigurationManager()
        
        # Sample messages for benchmarking
        self.sample_messages = [
            "I want to order 2 burgers",
            "What are your business hours?",
            "I need help with my order",
            "My food was terrible",
            "Hello, how are you?",
            "Can I see your menu?",
            "I have a complaint",
            "Where are you located?",
            "I need support",
            "Thank you for your help",
            "I'd like to place an order for delivery",
            "What's your return policy?",
            "My order is taking too long",
            "This service is unacceptable",
            "Good morning",
            "How much does this cost?",
            "I need assistance",
            "The product is defective",
            "Nice to meet you",
            "Can you help me?"
        ]
    
    async def benchmark_single_requests(self, num_requests: int = 100) -> Dict[str, Any]:
        """Benchmark single sequential requests."""
        print(f"🚀 Benchmarking {num_requests} sequential requests...")
        
        client_config = self.config_manager.load_config("demo-client")
        response_times = []
        successful_requests = 0
        
        start_time = time.time()
        
        for i in range(num_requests):
            message = random.choice(self.sample_messages)
            
            try:
                request_start = time.time()
                result = await self.router.classify_intent(
                    message=message,
                    client_config=client_config
                )
                request_time = time.time() - request_start
                
                response_times.append(request_time)
                successful_requests += 1
                
                if (i + 1) % 25 == 0:
                    print(f"  Progress: {i + 1}/{num_requests} requests completed")
                
            except Exception as e:
                print(f"  ❌ Request {i + 1} failed: {e}")
        
        total_time = time.time() - start_time
        
        return {
            "test_type": "sequential",
            "total_requests": num_requests,
            "successful_requests": successful_requests,
            "failed_requests": num_requests - successful_requests,
            "total_time": total_time,
            "requests_per_second": successful_requests / total_time,
            "response_times": {
                "mean": statistics.mean(response_times) if response_times else 0,
                "median": statistics.median(response_times) if response_times else 0,
                "min": min(response_times) if response_times else 0,
                "max": max(response_times) if response_times else 0,
                "p95": statistics.quantiles(response_times, n=20)[18] if len(response_times) >= 20 else 0,
                "p99": statistics.quantiles(response_times, n=100)[98] if len(response_times) >= 100 else 0
            }
        }
    
    async def benchmark_concurrent_requests(self, num_requests: int = 50, concurrency: int = 10) -> Dict[str, Any]:
        """Benchmark concurrent requests."""
        print(f"🔄 Benchmarking {num_requests} concurrent requests (concurrency: {concurrency})...")
        
        client_config = self.config_manager.load_config("demo-client")
        
        async def single_request():
            message = random.choice(self.sample_messages)
            start_time = time.time()
            try:
                result = await self.router.classify_intent(
                    message=message,
                    client_config=client_config
                )
                return {
                    "success": True,
                    "response_time": time.time() - start_time,
                    "intent": result["intent"],
                    "confidence": result["confidence"]
                }
            except Exception as e:
                return {
                    "success": False,
                    "response_time": time.time() - start_time,
                    "error": str(e)
                }
        
        # Create semaphore to limit concurrency
        semaphore = asyncio.Semaphore(concurrency)
        
        async def limited_request():
            async with semaphore:
                return await single_request()
        
        # Execute concurrent requests
        start_time = time.time()
        tasks = [limited_request() for _ in range(num_requests)]
        results = await asyncio.gather(*tasks)
        total_time = time.time() - start_time
        
        # Analyze results
        successful_results = [r for r in results if r["success"]]
        failed_results = [r for r in results if not r["success"]]
        
        response_times = [r["response_time"] for r in successful_results]
        
        return {
            "test_type": "concurrent",
            "total_requests": num_requests,
            "concurrency": concurrency,
            "successful_requests": len(successful_results),
            "failed_requests": len(failed_results),
            "total_time": total_time,
            "requests_per_second": len(successful_results) / total_time,
            "response_times": {
                "mean": statistics.mean(response_times) if response_times else 0,
                "median": statistics.median(response_times) if response_times else 0,
                "min": min(response_times) if response_times else 0,
                "max": max(response_times) if response_times else 0,
                "p95": statistics.quantiles(response_times, n=20)[18] if len(response_times) >= 20 else 0,
                "p99": statistics.quantiles(response_times, n=100)[98] if len(response_times) >= 100 else 0
            },
            "errors": [r["error"] for r in failed_results]
        }
    
    async def benchmark_cache_performance(self, num_requests: int = 200) -> Dict[str, Any]:
        """Benchmark cache performance with repeated messages."""
        print(f"💾 Benchmarking cache performance with {num_requests} requests...")
        
        client_config = self.config_manager.load_config("demo-client")
        
        # Use a smaller set of messages to test cache hits
        cache_test_messages = self.sample_messages[:5]  # Only 5 unique messages
        
        cache_hits = 0
        cache_misses = 0
        response_times = []
        
        start_time = time.time()
        
        for i in range(num_requests):
            message = random.choice(cache_test_messages)
            
            # Check if this would be a cache hit (simple approximation)
            cache_key = self.router._get_cache_key(message, None)
            is_cache_hit = cache_key in self.router.classification_cache
            
            try:
                request_start = time.time()
                result = await self.router.classify_intent(
                    message=message,
                    client_config=client_config
                )
                request_time = time.time() - request_start
                
                response_times.append(request_time)
                
                if is_cache_hit:
                    cache_hits += 1
                else:
                    cache_misses += 1
                
            except Exception as e:
                print(f"  ❌ Cache test request {i + 1} failed: {e}")
        
        total_time = time.time() - start_time
        
        # Get cache statistics
        cache_stats = self.router.get_cache_stats()
        
        return {
            "test_type": "cache_performance",
            "total_requests": num_requests,
            "unique_messages": len(cache_test_messages),
            "cache_hits": cache_hits,
            "cache_misses": cache_misses,
            "cache_hit_rate": cache_hits / num_requests if num_requests > 0 else 0,
            "total_time": total_time,
            "requests_per_second": num_requests / total_time,
            "avg_response_time": statistics.mean(response_times) if response_times else 0,
            "cache_stats": cache_stats
        }
    
    async def benchmark_business_types(self) -> Dict[str, Any]:
        """Benchmark performance across different business types."""
        print("🏢 Benchmarking across business types...")
        
        business_configs = {}
        try:
            business_configs["restaurant"] = self.config_manager.load_config("demo-client")
            business_configs["retail"] = self.config_manager.load_config("retail-store")
            business_configs["service"] = self.config_manager.load_config("service-company")
        except Exception as e:
            print(f"⚠️  Could not load all business configs: {e}")
        
        results = {}
        
        for business_type, config in business_configs.items():
            print(f"  Testing {business_type}...")
            
            response_times = []
            successful_requests = 0
            
            start_time = time.time()
            
            # Test 30 requests per business type
            for _ in range(30):
                message = random.choice(self.sample_messages)
                
                try:
                    request_start = time.time()
                    result = await self.router.classify_intent(
                        message=message,
                        client_config=config
                    )
                    request_time = time.time() - request_start
                    
                    response_times.append(request_time)
                    successful_requests += 1
                    
                except Exception as e:
                    print(f"    ❌ Request failed: {e}")
            
            total_time = time.time() - start_time
            
            results[business_type] = {
                "successful_requests": successful_requests,
                "total_time": total_time,
                "avg_response_time": statistics.mean(response_times) if response_times else 0,
                "requests_per_second": successful_requests / total_time if total_time > 0 else 0
            }
        
        return {
            "test_type": "business_types",
            "results": results
        }
    
    async def stress_test(self, duration_seconds: int = 60, max_concurrency: int = 20) -> Dict[str, Any]:
        """Run a stress test for a specified duration."""
        print(f"💪 Running stress test for {duration_seconds} seconds (max concurrency: {max_concurrency})...")
        
        client_config = self.config_manager.load_config("demo-client")
        
        start_time = time.time()
        end_time = start_time + duration_seconds
        
        total_requests = 0
        successful_requests = 0
        failed_requests = 0
        response_times = []
        
        semaphore = asyncio.Semaphore(max_concurrency)
        
        async def stress_request():
            nonlocal total_requests, successful_requests, failed_requests
            
            async with semaphore:
                total_requests += 1
                message = random.choice(self.sample_messages)
                
                request_start = time.time()
                try:
                    result = await self.router.classify_intent(
                        message=message,
                        client_config=client_config
                    )
                    request_time = time.time() - request_start
                    response_times.append(request_time)
                    successful_requests += 1
                    
                except Exception as e:
                    failed_requests += 1
        
        # Keep sending requests until time is up
        tasks = []
        while time.time() < end_time:
            if len(tasks) < max_concurrency:
                task = asyncio.create_task(stress_request())
                tasks.append(task)
            
            # Clean up completed tasks
            tasks = [t for t in tasks if not t.done()]
            
            # Small delay to prevent overwhelming
            await asyncio.sleep(0.01)
        
        # Wait for remaining tasks to complete
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        
        actual_duration = time.time() - start_time
        
        return {
            "test_type": "stress_test",
            "duration_seconds": actual_duration,
            "max_concurrency": max_concurrency,
            "total_requests": total_requests,
            "successful_requests": successful_requests,
            "failed_requests": failed_requests,
            "success_rate": successful_requests / total_requests if total_requests > 0 else 0,
            "requests_per_second": total_requests / actual_duration,
            "avg_response_time": statistics.mean(response_times) if response_times else 0,
            "max_response_time": max(response_times) if response_times else 0
        }
    
    def print_benchmark_results(self, results: List[Dict[str, Any]]):
        """Print formatted benchmark results."""
        print("\n📊 Benchmark Results Summary")
        print("=" * 50)
        
        for result in results:
            test_type = result["test_type"]
            print(f"\n🔍 {test_type.upper()} TEST:")
            
            if test_type == "sequential":
                print(f"  Total Requests: {result['total_requests']}")
                print(f"  Successful: {result['successful_requests']}")
                print(f"  Failed: {result['failed_requests']}")
                print(f"  Requests/sec: {result['requests_per_second']:.2f}")
                print(f"  Response Times:")
                rt = result['response_times']
                print(f"    Mean: {rt['mean']:.3f}s")
                print(f"    Median: {rt['median']:.3f}s")
                print(f"    P95: {rt['p95']:.3f}s")
                print(f"    P99: {rt['p99']:.3f}s")
                print(f"    Min/Max: {rt['min']:.3f}s / {rt['max']:.3f}s")
            
            elif test_type == "concurrent":
                print(f"  Concurrency: {result['concurrency']}")
                print(f"  Total Requests: {result['total_requests']}")
                print(f"  Successful: {result['successful_requests']}")
                print(f"  Failed: {result['failed_requests']}")
                print(f"  Requests/sec: {result['requests_per_second']:.2f}")
                rt = result['response_times']
                print(f"  Avg Response Time: {rt['mean']:.3f}s")
                print(f"  P95 Response Time: {rt['p95']:.3f}s")
            
            elif test_type == "cache_performance":
                print(f"  Total Requests: {result['total_requests']}")
                print(f"  Cache Hit Rate: {result['cache_hit_rate']:.1%}")
                print(f"  Requests/sec: {result['requests_per_second']:.2f}")
                print(f"  Avg Response Time: {result['avg_response_time']:.3f}s")
            
            elif test_type == "business_types":
                for business_type, stats in result['results'].items():
                    print(f"  {business_type.title()}:")
                    print(f"    Requests/sec: {stats['requests_per_second']:.2f}")
                    print(f"    Avg Response Time: {stats['avg_response_time']:.3f}s")
            
            elif test_type == "stress_test":
                print(f"  Duration: {result['duration_seconds']:.1f}s")
                print(f"  Total Requests: {result['total_requests']}")
                print(f"  Success Rate: {result['success_rate']:.1%}")
                print(f"  Requests/sec: {result['requests_per_second']:.2f}")
                print(f"  Avg Response Time: {result['avg_response_time']:.3f}s")
                print(f"  Max Response Time: {result['max_response_time']:.3f}s")


async def main():
    """Run all benchmarks."""
    benchmark = IntentRouterBenchmark()
    results = []
    
    try:
        # Sequential requests benchmark
        result = await benchmark.benchmark_single_requests(100)
        results.append(result)
        
        # Concurrent requests benchmark
        result = await benchmark.benchmark_concurrent_requests(50, 10)
        results.append(result)
        
        # Cache performance benchmark
        result = await benchmark.benchmark_cache_performance(200)
        results.append(result)
        
        # Business types benchmark
        result = await benchmark.benchmark_business_types()
        results.append(result)
        
        # Stress test (shorter duration for demo)
        result = await benchmark.stress_test(30, 15)
        results.append(result)
        
        # Print all results
        benchmark.print_benchmark_results(results)
        
        # Performance assessment
        print("\n🎯 Performance Assessment")
        print("=" * 30)
        
        sequential_rps = results[0]['requests_per_second']
        concurrent_rps = results[1]['requests_per_second']
        avg_response_time = results[0]['response_times']['mean']
        
        print(f"Sequential Throughput: {sequential_rps:.2f} requests/sec")
        print(f"Concurrent Throughput: {concurrent_rps:.2f} requests/sec")
        print(f"Average Response Time: {avg_response_time:.3f}s")
        
        # Performance criteria
        if avg_response_time <= 2.5:
            print("✅ Response time meets requirement (≤2.5s)")
        else:
            print("❌ Response time exceeds requirement (≤2.5s)")
        
        if sequential_rps >= 10:
            print("✅ Throughput is acceptable (≥10 requests/sec)")
        else:
            print("⚠️  Throughput may be low (<10 requests/sec)")
        
        return True
        
    except Exception as e:
        print(f"❌ Benchmark failed: {e}")
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)