"""Terminal/console report generator."""
from typing import Dict, Any
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class TerminalReporter:
    """Generates terminal-friendly reports."""
    
    def __init__(self):
        """Initialize terminal reporter."""
        pass
    
    def print_summary(self, results: Dict[str, Any]) -> None:
        """Print summary to terminal.
        
        Args:
            results: Test results.
        """
        from datetime import datetime
        
        print("\n" + "=" * 70)
        print(" " * 20 + "DevGuardian Test Summary")
        print("=" * 70)
        print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        status = results.get("status", "unknown")
        status_icon = "✓" if status == "completed" else "✗"
        print(f"\nOverall Status: {status_icon} {status.upper()}")
        
        if "results" in results:
            total_tests = 0
            total_passed = 0
            total_failed = 0
            total_errors = 0
            
            for mode, mode_results in results["results"].items():
                mode_status = mode_results.get("status", "unknown")
                mode_icon = "✓" if mode_status == "completed" else "✗"
                
                print(f"\n{mode.upper()} Mode: {mode_icon} {mode_status}")
                
                if isinstance(mode_results, dict):
                    # Backend results
                    if "results" in mode_results:
                        backend_results = mode_results["results"]
                        if "test_execution" in backend_results:
                            test_exec = backend_results["test_execution"]
                            tests = test_exec.get("total_tests", 0)
                            passed = test_exec.get("passed", 0)
                            failed = test_exec.get("failed", 0)
                            errors = test_exec.get("errors", 0)
                            
                            total_tests += tests
                            total_passed += passed
                            total_failed += failed
                            total_errors += errors
                            
                            print(f"  Endpoints Tested: {test_exec.get('total_endpoints', 0)}")
                            print(f"  Total Tests: {tests}")
                            print(f"  ✓ Passed: {passed}")
                            print(f"  ✗ Failed: {failed}")
                            if errors > 0:
                                print(f"  ⚠ Errors: {errors}")
                            
                            if "endpoint_discovery" in backend_results:
                                disc = backend_results["endpoint_discovery"]
                                print(f"  Endpoints Discovered: {disc.get('count', 0)}")
                            
                            # Display dependency graph info if available
                            if "dependency_graph" in backend_results:
                                dg = backend_results["dependency_graph"]
                                print(f"\n  Dependency Graph:")
                                print(f"    Total Endpoints: {dg.get('total_endpoints', 0)}")
                                print(f"    Folders/Apps: {dg.get('total_folders', 0)} ({', '.join(dg.get('folders', [])[:5])})")
                                if dg.get('execution_order'):
                                    print(f"    Test Order: {len(dg.get('execution_order', []))} endpoints ordered")
                    
                    # Frontend results
                    elif "test_results" in mode_results:
                        frontend_results = mode_results["test_results"]
                        if isinstance(frontend_results, dict):
                            total = frontend_results.get("total_tests", 0)
                            successful = frontend_results.get("successful", 0)
                            failed = frontend_results.get("failed", 0)
                            
                            total_tests += total
                            total_passed += successful
                            total_failed += failed
                            
                            print(f"  Routes Tested: {total}")
                            print(f"  ✓ Passed: {successful}")
                            print(f"  ✗ Failed: {failed}")
                    
                    if mode_status == "error":
                        print(f"  Error: {mode_results.get('error', 'Unknown error')}")
            
            # Overall summary
            if total_tests > 0:
                print("\n" + "-" * 70)
                print("OVERALL SUMMARY")
                print("-" * 70)
                print(f"Total Tests: {total_tests}")
                print(f"✓ Passed: {total_passed} ({total_passed*100//total_tests if total_tests > 0 else 0}%)")
                print(f"✗ Failed: {total_failed} ({total_failed*100//total_tests if total_tests > 0 else 0}%)")
                if total_errors > 0:
                    print(f"⚠ Errors: {total_errors}")
        
        print("=" * 70 + "\n")

