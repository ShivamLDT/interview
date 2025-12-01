"""Test generator for creating comprehensive test suites."""
from typing import Dict, List, Optional, Any
from devguardian.database.models import Endpoint
from devguardian.backend.testing.payload_generator import PayloadGenerator
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class TestGenerator:
    """Generates comprehensive test suites for endpoints."""
    
    def __init__(self, payload_generator: PayloadGenerator):
        """Initialize test generator.
        
        Args:
            payload_generator: Payload generator instance.
        """
        self.payload_generator = payload_generator
    
    async def generate_test_suite(
        self,
        endpoint: Endpoint,
        test_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Generate a complete test suite for an endpoint.
        
        Args:
            endpoint: Endpoint to generate tests for.
            test_types: Types of tests to generate.
            
        Returns:
            Test suite dictionary.
        """
        if test_types is None:
            test_types = ["valid", "invalid", "edge", "security"]
        
        logger.debug(f"Generating test suite for {endpoint.method} {endpoint.path}")
        
        # Get schema
        schema = endpoint.request_schema or {}
        
        # Generate test payloads
        test_payloads = await self.payload_generator.generate_test_payloads(
            endpoint_path=endpoint.path,
            method=endpoint.method,
            schema=schema,
            test_types=test_types,
        )
        
        # Organize tests by type
        tests_by_type = {}
        for payload in test_payloads:
            test_type = payload.get("test_type", "unknown")
            if test_type not in tests_by_type:
                tests_by_type[test_type] = []
            tests_by_type[test_type].append(payload)
        
        # Create test suite
        test_suite = {
            "endpoint_id": endpoint.id,
            "endpoint_path": endpoint.path,
            "method": endpoint.method,
            "total_tests": len(test_payloads),
            "tests_by_type": tests_by_type,
            "test_types": list(tests_by_type.keys()),
        }
        
        return test_suite
    
    async def generate_test_plan(
        self,
        endpoints: List[Endpoint],
        test_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Generate a test plan for multiple endpoints.
        
        Args:
            endpoints: List of endpoints.
            test_types: Types of tests to generate.
            
        Returns:
            Test plan dictionary.
        """
        logger.info(f"Generating test plan for {len(endpoints)} endpoints")
        
        test_suites = []
        total_tests = 0
        
        for endpoint in endpoints:
            suite = await self.generate_test_suite(endpoint, test_types)
            test_suites.append(suite)
            total_tests += suite.get("total_tests", 0)
        
        return {
            "total_endpoints": len(endpoints),
            "total_tests": total_tests,
            "test_suites": test_suites,
        }

