import asyncio
from typing import List, Dict, Optional, Any
from datetime import datetime
from devguardian.utils.http_client import AsyncHttpClient, HttpResponse
from devguardian.database.models import Endpoint
from devguardian.database.repositories import TestResultRepository, EndpointRepository
from devguardian.backend.testing.payload_generator import PayloadGenerator
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class TestRunner:
    """Runs tests against discovered endpoints."""
    
    def __init__(
        self,
        http_client: AsyncHttpClient,
        test_result_repo: TestResultRepository,
        endpoint_repo: EndpointRepository,
        payload_generator: PayloadGenerator,
        project_id: int,
        max_concurrent: int = 20,  # Increased from 10
    ):
        """Initialize test runner.
        
        Args:
            http_client: Async HTTP client.
            test_result_repo: Test result repository.
            endpoint_repo: Endpoint repository.
            payload_generator: Payload generator.
            project_id: Project ID.
            max_concurrent: Maximum concurrent test executions.
        """
        self.http_client = http_client
        self.test_result_repo = test_result_repo
        self.endpoint_repo = endpoint_repo
        self.payload_generator = payload_generator
        self.project_id = project_id
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.test_timeout = 30.0  # 30 second timeout per test
    
    async def run_tests(
        self,
        endpoints: List[Endpoint],
        test_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Run tests for multiple endpoints.
        
        Args:
            endpoints: List of endpoints to test.
            test_types: Types of tests to run.
            
        Returns:
            Test execution summary.
        """
        logger.info(f"Running tests for {len(endpoints)} endpoints")
        
        start_time = datetime.now()
        results = []
        
        # Process endpoints in batches to avoid overwhelming the system
        batch_size = 20
        total_batches = (len(endpoints) + batch_size - 1) // batch_size
        
        for batch_num in range(total_batches):
            batch_start = batch_num * batch_size
            batch_end = min(batch_start + batch_size, len(endpoints))
            batch = endpoints[batch_start:batch_end]
            
            logger.info(f"Processing test batch {batch_num + 1}/{total_batches} ({len(batch)} endpoints)")
            
            # Create tasks for batch endpoints
            tasks = [self._run_endpoint_tests(endpoint, test_types) for endpoint in batch]
            
            # Execute batch tests concurrently with timeout protection
            async def run_with_timeout(task):
                """Run endpoint tests with timeout."""
                try:
                    return await asyncio.wait_for(task, timeout=300.0)  # 5 min per endpoint batch
                except asyncio.TimeoutError:
                    logger.warning(f"Endpoint test batch timed out after 5 minutes")
                    return {"total": 0, "passed": 0, "failed": 0, "timeout": True}
                except Exception as e:
                    logger.error(f"Endpoint test error: {e}")
                    return {"total": 0, "passed": 0, "failed": 0, "error": str(e)}
            
            batch_tasks = [run_with_timeout(task) for task in tasks]
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
            
            # Collect batch results
            results.extend(batch_results)
        
        # Note: Test results are committed via flush() in repository.create()
        # The session will be committed when the context manager exits
        
        # Process all results
        total_tests = 0
        passed = 0
        failed = 0
        errors = 0
        
        endpoint_results_list = []
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Test execution error: {result}")
                errors += 1
            elif isinstance(result, dict):
                endpoint_results_list.append(result)
                total_tests += result.get("total", 0)
                passed += result.get("passed", 0)
                failed += result.get("failed", 0)
        
        duration = (datetime.now() - start_time).total_seconds() * 1000
        
        summary = {
            "total_endpoints": len(endpoints),
            "total_tests": total_tests,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "duration_ms": duration,
            "endpoint_results": endpoint_results_list,
        }
        
        logger.info(f"Test execution complete: {passed} passed, {failed} failed, {errors} errors")
        return summary
    
    async def _run_endpoint_tests(
        self,
        endpoint: Endpoint,
        test_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Run tests for a single endpoint.
        
        Args:
            endpoint: Endpoint to test.
            test_types: Types of tests to run.
            
        Returns:
            Endpoint test results summary.
        """
        logger.debug(f"Running tests for {endpoint.method} {endpoint.path}")
        
        # Get schema
        schema = endpoint.request_schema or {}
        
        # Generate test payloads (with timeout)
        try:
            test_payloads = await asyncio.wait_for(
                self.payload_generator.generate_test_payloads(
                    endpoint_path=endpoint.path,
                    method=endpoint.method,
                    schema=schema,
                    test_types=test_types,
                ),
                timeout=10.0  # 10 second timeout for payload generation
            )
        except asyncio.TimeoutError:
            logger.warning(f"Payload generation timed out for {endpoint.path}")
            return {"total": 0, "passed": 0, "failed": 0}
        except Exception as e:
            logger.warning(f"Payload generation failed for {endpoint.path}: {e}")
            return {"total": 0, "passed": 0, "failed": 0}
        
        if not test_payloads:
            logger.warning(f"No test payloads generated for {endpoint.path}")
            return {"total": 0, "passed": 0, "failed": 0}
        
        # Run tests concurrently with timeout protection
        async def run_test_with_timeout(payload):
            """Run single test with timeout."""
            try:
                return await asyncio.wait_for(
                    self._run_single_test(endpoint, payload),
                    timeout=self.test_timeout + 5.0  # Add buffer
                )
            except asyncio.TimeoutError:
                logger.debug(f"Test {payload.get('name')} timed out for {endpoint.path}")
                return {"passed": False, "timeout": True}
            except Exception as e:
                logger.debug(f"Test {payload.get('name')} error for {endpoint.path}: {e}")
                return {"passed": False, "error": str(e)}
        
        tasks = [run_test_with_timeout(payload) for payload in test_payloads]
        test_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        passed = 0
        failed = 0
        
        for result in test_results:
            if isinstance(result, dict):
                if result.get("passed"):
                    passed += 1
                else:
                    failed += 1
            elif isinstance(result, Exception):
                logger.debug(f"Test exception for {endpoint.path}: {result}")
                failed += 1
        
        # Update endpoint last_tested_at (just set the field, commit will happen at session end)
        try:
            endpoint.last_tested_at = datetime.now()
            # Don't commit here - the session context manager will handle it
            # This avoids concurrent commit issues
        except Exception as e:
            logger.debug(f"Failed to update endpoint last_tested_at: {e}")
        
        return {
            "endpoint_id": endpoint.id,
            "endpoint_path": endpoint.path,
            "total": len(test_payloads),
            "passed": passed,
            "failed": failed,
        }
    
    async def _run_single_test(
        self,
        endpoint: Endpoint,
        test_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Run a single test case.
        
        Args:
            endpoint: Endpoint to test.
            test_payload: Test payload dictionary.
            
        Returns:
            Test result dictionary.
        """
        async with self.semaphore:
            start_time = datetime.now()
            
            try:
                # Make request with timeout
                response = await asyncio.wait_for(
                    self._make_request(endpoint, test_payload.get("payload", {})),
                    timeout=self.test_timeout
                )
                
                duration = (datetime.now() - start_time).total_seconds() * 1000
                
                # Check expected status
                expected_status = test_payload.get("expected_status", 200)
                if isinstance(expected_status, list):
                    passed = response.status_code in expected_status
                else:
                    passed = response.status_code == expected_status
                
                # Store result (uses flush, not commit - avoids concurrent commit issues)
                await self.test_result_repo.create(
                    project_id=self.project_id,
                    endpoint_id=endpoint.id,
                    test_type="backend",
                    test_name=test_payload.get("name", "unknown"),
                    status="passed" if passed else "failed",
                    request_data=test_payload.get("payload"),
                    response_data=response.body if isinstance(response.body, dict) else {"text": response.text},
                    error_message=None if passed else f"Expected {expected_status}, got {response.status_code}",
                    execution_time_ms=int(duration),
                )
                
                # Update endpoint last_tested_at (just set field, no commit)
                endpoint.last_tested_at = datetime.now()
                
                return {
                    "passed": passed,
                    "status_code": response.status_code,
                    "expected_status": expected_status,
                    "duration_ms": duration,
                }
            
            except asyncio.TimeoutError:
                duration = (datetime.now() - start_time).total_seconds() * 1000
                error_msg = f"Test timed out after {self.test_timeout}s"
                
                # Store timeout result
                await self.test_result_repo.create(
                    project_id=self.project_id,
                    endpoint_id=endpoint.id,
                    test_type="backend",
                    test_name=test_payload.get("name", "unknown"),
                    status="error",
                    request_data=test_payload.get("payload"),
                    response_data=None,
                    error_message=error_msg,
                    execution_time_ms=int(duration),
                )
                
                return {
                    "passed": False,
                    "error": error_msg,
                    "duration_ms": duration,
                    "timeout": True,
                }
            
            except Exception as e:
                duration = (datetime.now() - start_time).total_seconds() * 1000
                error_msg = str(e)
                
                # Store error result
                await self.test_result_repo.create(
                    project_id=self.project_id,
                    endpoint_id=endpoint.id,
                    test_type="backend",
                    test_name=test_payload.get("name", "unknown"),
                    status="error",
                    request_data=test_payload.get("payload"),
                    response_data=None,
                    error_message=error_msg,
                    execution_time_ms=int(duration),
                )
                
                return {
                    "passed": False,
                    "error": error_msg,
                    "duration_ms": duration,
                }
    
    async def _make_request(self, endpoint: Endpoint, payload: Dict) -> HttpResponse:
        """Make HTTP request to endpoint.
        
        Args:
            endpoint: Endpoint to call.
            payload: Request payload.
            
        Returns:
            HTTP response.
        """
        if endpoint.method == "GET":
            return await self.http_client.get(endpoint.path)
        elif endpoint.method == "POST":
            return await self.http_client.post(endpoint.path, json=payload)
        elif endpoint.method == "PUT":
            return await self.http_client.put(endpoint.path, json=payload)
        elif endpoint.method == "PATCH":
            return await self.http_client.patch(endpoint.path, json=payload)
        elif endpoint.method == "DELETE":
            return await self.http_client.delete(endpoint.path)
        else:
            return await self.http_client.request(endpoint.method, endpoint.path, json=payload)

