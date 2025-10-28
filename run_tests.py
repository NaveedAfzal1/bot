#!/usr/bin/env python3
"""
Comprehensive test runner for the unified customer bot system.

This script runs all tests with proper configuration, generates reports,
and provides detailed test coverage analysis.
"""

import os
import sys
import subprocess
import argparse
import time
from pathlib import Path
from typing import List, Dict, Any
import json


class TestRunner:
    """Comprehensive test runner with reporting and analysis."""
    
    def __init__(self):
        self.project_root = Path(__file__).parent
        self.test_results = {}
        self.start_time = None
        self.end_time = None
    
    def setup_test_environment(self):
        """Set up test environment variables and dependencies."""
        print("Setting up test environment...")
        
        # Set test environment variables
        os.environ["ENVIRONMENT"] = "test"
        os.environ["LOG_LEVEL"] = "WARNING"  # Reduce log noise during tests
        os.environ["OPENAI_API_KEY"] = "test_key_for_mocking"
        os.environ["REDIS_URL"] = "redis://localhost:6379/1"  # Use test database
        os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
        
        # Ensure test dependencies are available
        try:
            import pytest
            import pytest_asyncio
            import pytest_mock
            print("✓ Test dependencies available")
        except ImportError as e:
            print(f"✗ Missing test dependency: {e}")
            print("Please install test dependencies: pip install -r requirements.txt")
            sys.exit(1)
    
    def run_unit_tests(self, verbose: bool = False, coverage: bool = True) -> Dict[str, Any]:
        """Run unit tests with optional coverage."""
        print("\n" + "="*60)
        print("RUNNING UNIT TESTS")
        print("="*60)
        
        cmd = ["python", "-m", "pytest"]
        
        # Add test directories
        cmd.extend([
            "tests/test_intent_router.py",
            "tests/test_orchestrator.py", 
            "tests/test_memory_manager.py",
            "tests/conftest.py"
        ])
        
        # Add options
        if verbose:
            cmd.append("-v")
        else:
            cmd.append("-q")
        
        if coverage:
            cmd.extend([
                "--cov=app",
                "--cov-report=term-missing",
                "--cov-report=html:htmlcov/unit",
                "--cov-report=json:coverage_unit.json"
            ])
        
        cmd.extend([
            "--tb=short",
            "--strict-markers",
            "-x"  # Stop on first failure for faster feedback
        ])
        
        start_time = time.time()
        result = subprocess.run(cmd, cwd=self.project_root, capture_output=True, text=True)
        duration = time.time() - start_time
        
        return {
            "name": "Unit Tests",
            "success": result.returncode == 0,
            "duration": duration,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "command": " ".join(cmd)
        }
    
    def run_integration_tests(self, verbose: bool = False) -> Dict[str, Any]:
        """Run integration tests."""
        print("\n" + "="*60)
        print("RUNNING INTEGRATION TESTS")
        print("="*60)
        
        cmd = ["python", "-m", "pytest"]
        
        # Add integration test file
        cmd.append("tests/test_integration.py")
        
        # Add options
        if verbose:
            cmd.append("-v")
        else:
            cmd.append("-q")
        
        cmd.extend([
            "--tb=short",
            "--strict-markers",
            "-x"
        ])
        
        start_time = time.time()
        result = subprocess.run(cmd, cwd=self.project_root, capture_output=True, text=True)
        duration = time.time() - start_time
        
        return {
            "name": "Integration Tests",
            "success": result.returncode == 0,
            "duration": duration,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "command": " ".join(cmd)
        }
    
    def run_end_to_end_tests(self, verbose: bool = False) -> Dict[str, Any]:
        """Run end-to-end tests."""
        print("\n" + "="*60)
        print("RUNNING END-TO-END TESTS")
        print("="*60)
        
        cmd = ["python", "-m", "pytest"]
        
        # Add e2e test file
        cmd.append("tests/test_end_to_end.py")
        
        # Add options
        if verbose:
            cmd.append("-v")
        else:
            cmd.append("-q")
        
        cmd.extend([
            "--tb=short",
            "--strict-markers"
        ])
        
        start_time = time.time()
        result = subprocess.run(cmd, cwd=self.project_root, capture_output=True, text=True)
        duration = time.time() - start_time
        
        return {
            "name": "End-to-End Tests",
            "success": result.returncode == 0,
            "duration": duration,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "command": " ".join(cmd)
        }
    
    def run_component_tests(self, verbose: bool = False) -> Dict[str, Any]:
        """Run individual component tests."""
        print("\n" + "="*60)
        print("RUNNING COMPONENT TESTS")
        print("="*60)
        
        component_tests = [
            "test_config.py",
            "test_faq_handler.py", 
            "test_intent_router.py",
            "test_orchestrator.py",
            "test_memory_manager.py",
            "test_analytics_system.py",
            "test_error_recovery.py",
            "test_api_integrations.py",
            "test_monitoring_operations.py"
        ]
        
        results = []
        
        for test_file in component_tests:
            test_path = self.project_root / test_file
            if test_path.exists():
                print(f"\nRunning {test_file}...")
                
                cmd = ["python", test_file]
                start_time = time.time()
                result = subprocess.run(cmd, cwd=self.project_root, capture_output=True, text=True)
                duration = time.time() - start_time
                
                results.append({
                    "test_file": test_file,
                    "success": result.returncode == 0,
                    "duration": duration,
                    "stdout": result.stdout,
                    "stderr": result.stderr
                })
                
                if result.returncode == 0:
                    print(f"✓ {test_file} passed ({duration:.2f}s)")
                else:
                    print(f"✗ {test_file} failed ({duration:.2f}s)")
                    if verbose:
                        print(f"Error: {result.stderr}")
        
        total_duration = sum(r["duration"] for r in results)
        success_count = sum(1 for r in results if r["success"])
        
        return {
            "name": "Component Tests",
            "success": success_count == len(results),
            "duration": total_duration,
            "total_tests": len(results),
            "passed_tests": success_count,
            "failed_tests": len(results) - success_count,
            "results": results
        }
    
    def run_performance_tests(self) -> Dict[str, Any]:
        """Run performance and load tests."""
        print("\n" + "="*60)
        print("RUNNING PERFORMANCE TESTS")
        print("="*60)
        
        # Performance tests would be more complex in a real implementation
        # For now, we'll run a subset of tests with performance focus
        
        cmd = ["python", "-m", "pytest"]
        cmd.extend([
            "tests/test_integration.py::TestPerformanceIntegration",
            "tests/test_end_to_end.py::TestPerformanceE2E",
            "-v",
            "--tb=short"
        ])
        
        start_time = time.time()
        result = subprocess.run(cmd, cwd=self.project_root, capture_output=True, text=True)
        duration = time.time() - start_time
        
        return {
            "name": "Performance Tests",
            "success": result.returncode == 0,
            "duration": duration,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "command": " ".join(cmd)
        }
    
    def generate_coverage_report(self):
        """Generate comprehensive coverage report."""
        print("\n" + "="*60)
        print("GENERATING COVERAGE REPORT")
        print("="*60)
        
        try:
            # Check if coverage data exists
            coverage_file = self.project_root / "coverage_unit.json"
            if coverage_file.exists():
                with open(coverage_file, 'r') as f:
                    coverage_data = json.load(f)
                
                total_coverage = coverage_data.get("totals", {}).get("percent_covered", 0)
                print(f"Overall test coverage: {total_coverage:.1f}%")
                
                # Show coverage by file
                files = coverage_data.get("files", {})
                print("\nCoverage by module:")
                for file_path, file_data in files.items():
                    if "app/" in file_path:
                        module_name = file_path.replace("app/", "").replace(".py", "")
                        coverage_pct = file_data.get("summary", {}).get("percent_covered", 0)
                        print(f"  {module_name}: {coverage_pct:.1f}%")
                
                print(f"\nDetailed HTML coverage report: htmlcov/unit/index.html")
            else:
                print("No coverage data found. Run tests with --coverage flag.")
                
        except Exception as e:
            print(f"Error generating coverage report: {e}")
    
    def run_all_tests(self, verbose: bool = False, coverage: bool = True, skip_slow: bool = False) -> Dict[str, Any]:
        """Run all test suites."""
        print("🚀 Starting comprehensive test suite for Unified Customer Bot")
        print(f"Project root: {self.project_root}")
        
        self.start_time = time.time()
        
        # Setup environment
        self.setup_test_environment()
        
        # Run test suites
        test_suites = []
        
        # Unit tests (always run)
        unit_result = self.run_unit_tests(verbose, coverage)
        test_suites.append(unit_result)
        
        # Integration tests
        if not skip_slow:
            integration_result = self.run_integration_tests(verbose)
            test_suites.append(integration_result)
        
        # End-to-end tests
        if not skip_slow:
            e2e_result = self.run_end_to_end_tests(verbose)
            test_suites.append(e2e_result)
        
        # Component tests
        component_result = self.run_component_tests(verbose)
        test_suites.append(component_result)
        
        # Performance tests (optional)
        if not skip_slow:
            perf_result = self.run_performance_tests()
            test_suites.append(perf_result)
        
        self.end_time = time.time()
        
        # Generate reports
        if coverage:
            self.generate_coverage_report()
        
        return {
            "total_duration": self.end_time - self.start_time,
            "test_suites": test_suites,
            "overall_success": all(suite["success"] for suite in test_suites)
        }
    
    def print_summary(self, results: Dict[str, Any]):
        """Print test summary."""
        print("\n" + "="*60)
        print("TEST SUMMARY")
        print("="*60)
        
        total_duration = results["total_duration"]
        overall_success = results["overall_success"]
        
        print(f"Total execution time: {total_duration:.2f} seconds")
        print(f"Overall result: {'✓ PASSED' if overall_success else '✗ FAILED'}")
        
        print("\nTest Suite Results:")
        for suite in results["test_suites"]:
            status = "✓ PASSED" if suite["success"] else "✗ FAILED"
            duration = suite["duration"]
            print(f"  {suite['name']}: {status} ({duration:.2f}s)")
            
            # Show additional details for component tests
            if suite["name"] == "Component Tests" and "results" in suite:
                for component in suite["results"]:
                    if not component["success"]:
                        print(f"    ✗ {component['test_file']}")
        
        if not overall_success:
            print("\n" + "="*60)
            print("FAILURE DETAILS")
            print("="*60)
            
            for suite in results["test_suites"]:
                if not suite["success"]:
                    print(f"\n{suite['name']} failures:")
                    if suite.get("stderr"):
                        print(suite["stderr"])
        
        print("\n" + "="*60)
        
        return overall_success


def main():
    """Main test runner entry point."""
    parser = argparse.ArgumentParser(description="Unified Customer Bot Test Runner")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    parser.add_argument("--no-coverage", action="store_true", help="Skip coverage analysis")
    parser.add_argument("--fast", action="store_true", help="Skip slow tests (integration, e2e, performance)")
    parser.add_argument("--unit-only", action="store_true", help="Run only unit tests")
    parser.add_argument("--integration-only", action="store_true", help="Run only integration tests")
    parser.add_argument("--e2e-only", action="store_true", help="Run only end-to-end tests")
    parser.add_argument("--component-only", action="store_true", help="Run only component tests")
    
    args = parser.parse_args()
    
    runner = TestRunner()
    
    try:
        if args.unit_only:
            results = {"test_suites": [runner.run_unit_tests(args.verbose, not args.no_coverage)]}
        elif args.integration_only:
            results = {"test_suites": [runner.run_integration_tests(args.verbose)]}
        elif args.e2e_only:
            results = {"test_suites": [runner.run_end_to_end_tests(args.verbose)]}
        elif args.component_only:
            results = {"test_suites": [runner.run_component_tests(args.verbose)]}
        else:
            results = runner.run_all_tests(
                verbose=args.verbose,
                coverage=not args.no_coverage,
                skip_slow=args.fast
            )
        
        # Calculate overall success for partial runs
        if "overall_success" not in results:
            results["overall_success"] = all(suite["success"] for suite in results["test_suites"])
            results["total_duration"] = sum(suite["duration"] for suite in results["test_suites"])
        
        success = runner.print_summary(results)
        
        # Exit with appropriate code
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        print("\n\nTest run interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\nTest runner error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()