"""Rate limiting detection and testing."""
import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from devguardian.utils.http_client import AsyncHttpClient, HttpResponse
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class RateLimiterTester:
    """Detects and tests rate limiting on endpoints."""
    
    RATE_LIMIT_STATUS_CODES = [429, 503]  # Too Many Requests, Service Unavailable
    RATE_LIMIT_HEADERS = [
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
        "Retry-After",
    ]
    
    def __init__(
        self,
        http_client: AsyncHttpClient,
    ):
        """Initialize rate limiter tester.
        
        Args:
            http_client: Async HTTP client.
        """
        self.http_client = http_client
    
    async def detect_rate_limits(
        self,
        endpoint: str,
        method: str = "GET",
        num_requests: int = 20,
        concurrency: int = 5,
        delay_between_batches: float = 0.1,
    ) -> Dict[str, Any]:
        """Detect rate limiting on an endpoint.
        
        Args:
            endpoint: Endpoint path to test.
            method: HTTP method to use.
            num_requests: Number of requests to send.
            concurrency: Number of concurrent requests per batch.
            delay_between_batches: Delay between batches in seconds.
            
        Returns:
            Rate limit detection results.
        """
        logger.info(f"Detecting rate limits for {method} {endpoint}")
        
        results = {
            "endpoint": endpoint,
            "method": method,
            "total_requests": num_requests,
            "responses": [],
            "rate_limit_detected": False,
            "rate_limit_info": {},
        }
        
        # Send requests in batches
        batch_size = concurrency
        num_batches = (num_requests + batch_size - 1) // batch_size
        
        for batch_num in range(num_batches):
            batch_start = batch_num * batch_size
            batch_end = min(batch_start + batch_size, num_requests)
            batch_size_actual = batch_end - batch_start
            
            # Create batch of requests
            tasks = []
            for i in range(batch_size_actual):
                if method == "GET":
                    task = self.http_client.get(endpoint)
                elif method == "POST":
                    task = self.http_client.post(endpoint, json={})
                else:
                    task = self.http_client.request(method, endpoint)
                tasks.append(task)
            
            # Execute batch
            batch_responses = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Process responses
            for response in batch_responses:
                if isinstance(response, Exception):
                    results["responses"].append({
                        "status_code": 0,
                        "error": str(response),
                    })
                else:
                    response_data = {
                        "status_code": response.status_code,
                        "headers": dict(response.headers) if response.headers else {},
                        "timestamp": datetime.now().isoformat(),
                    }
                    results["responses"].append(response_data)
                    
                    # Check for rate limiting
                    if response.status_code in self.RATE_LIMIT_STATUS_CODES:
                        results["rate_limit_detected"] = True
                        results["rate_limit_info"] = self._extract_rate_limit_info(response)
                        logger.warning(f"Rate limit detected at request {len(results['responses'])}")
                        break
            
            # Check if rate limit was hit
            if results["rate_limit_detected"]:
                break
            
            # Delay between batches
            if batch_num < num_batches - 1:
                await asyncio.sleep(delay_between_batches)
        
        # Analyze results
        results["analysis"] = self._analyze_responses(results["responses"])
        
        return results
    
    def _extract_rate_limit_info(self, response: HttpResponse) -> Dict[str, Any]:
        """Extract rate limit information from response.
        
        Args:
            response: HTTP response.
            
        Returns:
            Rate limit information dictionary.
        """
        info = {
            "status_code": response.status_code,
            "headers": {},
        }
        
        if response.headers:
            for header_name in self.RATE_LIMIT_HEADERS:
                header_value = response.headers.get(header_name)
                if header_value:
                    info["headers"][header_name] = header_value
        
        # Check response body for rate limit info
        if isinstance(response.body, dict):
            if "rate_limit" in response.body:
                info["body"] = response.body["rate_limit"]
            elif "message" in response.body:
                info["message"] = response.body["message"]
        
        return info
    
    def _analyze_responses(self, responses: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze response patterns to detect rate limiting.
        
        Args:
            responses: List of response dictionaries.
            
        Returns:
            Analysis results.
        """
        if not responses:
            return {}
        
        status_codes = [r.get("status_code", 0) for r in responses]
        
        analysis = {
            "total_responses": len(responses),
            "successful": len([s for s in status_codes if 200 <= s < 300]),
            "rate_limited": len([s for s in status_codes if s in self.RATE_LIMIT_STATUS_CODES]),
            "errors": len([s for s in status_codes if s >= 500]),
            "status_code_distribution": {},
        }
        
        # Count status codes
        for status_code in status_codes:
            analysis["status_code_distribution"][status_code] = \
                analysis["status_code_distribution"].get(status_code, 0) + 1
        
        # Detect rate limit threshold
        rate_limit_index = None
        for i, response in enumerate(responses):
            if response.get("status_code") in self.RATE_LIMIT_STATUS_CODES:
                rate_limit_index = i + 1
                break
        
        if rate_limit_index:
            analysis["rate_limit_threshold"] = rate_limit_index
            analysis["requests_before_limit"] = rate_limit_index - 1
        
        return analysis
    
    async def test_rate_limit_behavior(
        self,
        endpoint: str,
        method: str = "GET",
        expected_limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Test rate limit behavior and verify limits.
        
        Args:
            endpoint: Endpoint path to test.
            method: HTTP method to use.
            expected_limit: Expected rate limit (requests per window).
            
        Returns:
            Rate limit test results.
        """
        logger.info(f"Testing rate limit behavior for {method} {endpoint}")
        
        # Start with a reasonable number of requests
        num_requests = expected_limit * 2 if expected_limit else 50
        
        detection_results = await self.detect_rate_limits(
            endpoint=endpoint,
            method=method,
            num_requests=num_requests,
        )
        
        test_results = {
            "endpoint": endpoint,
            "method": method,
            "rate_limit_detected": detection_results["rate_limit_detected"],
            "detection_results": detection_results,
        }
        
        if detection_results["rate_limit_detected"]:
            analysis = detection_results["analysis"]
            threshold = analysis.get("rate_limit_threshold")
            
            test_results["rate_limit_threshold"] = threshold
            test_results["rate_limit_info"] = detection_results["rate_limit_info"]
            
            # Verify if expected limit matches
            if expected_limit:
                test_results["expected_limit"] = expected_limit
                test_results["limit_match"] = threshold == expected_limit
                if not test_results["limit_match"]:
                    logger.warning(
                        f"Rate limit mismatch: expected {expected_limit}, "
                        f"detected threshold at {threshold} requests"
                    )
        else:
            test_results["message"] = "No rate limiting detected"
            if expected_limit:
                test_results["warning"] = f"Expected rate limit of {expected_limit} not detected"
        
        return test_results
    
    async def test_rate_limit_recovery(
        self,
        endpoint: str,
        method: str = "GET",
        wait_time: int = 60,
    ) -> Dict[str, Any]:
        """Test rate limit recovery after waiting.
        
        Args:
            endpoint: Endpoint path to test.
            method: HTTP method to use.
            wait_time: Time to wait before retrying (seconds).
            
        Returns:
            Recovery test results.
        """
        logger.info(f"Testing rate limit recovery for {method} {endpoint}")
        
        # First, trigger rate limit
        detection = await self.detect_rate_limits(
            endpoint=endpoint,
            method=method,
            num_requests=100,  # Enough to trigger limit
        )
        
        if not detection["rate_limit_detected"]:
            return {
                "status": "skipped",
                "message": "Rate limit not triggered, cannot test recovery",
            }
        
        # Extract retry-after time if available
        rate_limit_info = detection["rate_limit_info"]
        retry_after = None
        
        if rate_limit_info.get("headers", {}).get("Retry-After"):
            try:
                retry_after = int(rate_limit_info["headers"]["Retry-After"])
            except ValueError:
                pass
        
        # Use provided wait_time or retry-after, whichever is larger
        actual_wait = max(wait_time, retry_after) if retry_after else wait_time
        
        logger.info(f"Waiting {actual_wait} seconds before retry...")
        await asyncio.sleep(actual_wait)
        
        # Try a request after waiting
        try:
            if method == "GET":
                response = await self.http_client.get(endpoint)
            elif method == "POST":
                response = await self.http_client.post(endpoint, json={})
            else:
                response = await self.http_client.request(method, endpoint)
            
            recovered = response.status_code not in self.RATE_LIMIT_STATUS_CODES
            
            return {
                "status": "passed" if recovered else "failed",
                "rate_limit_triggered": True,
                "wait_time": actual_wait,
                "recovery_status_code": response.status_code,
                "recovered": recovered,
            }
        
        except Exception as e:
            return {
                "status": "error",
                "error": str(e),
            }

