import random
import string
from typing import Dict, List, Optional, Any
from devguardian.integrations.ai.openai_client import AIClient, PayloadTestSuite
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class PayloadGenerator:
    """Generates comprehensive test payloads for endpoints."""
    
    SQL_INJECTION_PATTERNS = [
        "' OR '1'='1",
        "'; DROP TABLE users; --",
        "1' UNION SELECT NULL--",
        "admin'--",
    ]
    
    XSS_PATTERNS = [
        "<script>alert('XSS')</script>",
        "<img src=x onerror=alert('XSS')>",
        "javascript:alert('XSS')",
        "<svg onload=alert('XSS')>",
    ]
    
    COMMAND_INJECTION_PATTERNS = [
        "; ls -la",
        "| cat /etc/passwd",
        "&& rm -rf /",
        "`whoami`",
    ]
    
    def __init__(self, ai_client: Optional[AIClient] = None, use_ai: bool = True):
        """Initialize payload generator.
        
        Args:
            ai_client: Optional AI client for payload generation.
            use_ai: Whether to use AI assistance.
        """
        self.ai_client = ai_client
        self.use_ai = use_ai and ai_client is not None
    
    async def generate_test_payloads(
        self,
        endpoint_path: str,
        method: str,
        schema: Dict[str, Any],
        test_types: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Generate comprehensive test payloads.
        
        Args:
            endpoint_path: Endpoint path.
            method: HTTP method.
            schema: Request schema.
            test_types: Types of tests to generate.
            
        Returns:
            List of test payload dictionaries.
        """
        if test_types is None:
            test_types = ["valid", "invalid", "edge", "security"]
        
        payloads = []
        
        if self.use_ai and self.ai_client and ("valid" in test_types or "invalid" in test_types):
            try:
                from devguardian.integrations.ai.openai_client import InferredSchema, SchemaField
                
                required_fields = [
                    SchemaField(name=k, type=v.get("type", "string"), required=True, description=None)
                    for k, v in schema.get("required", {}).items()
                ]
                optional_fields = [
                    SchemaField(name=k, type=v.get("type", "string"), required=False, description=None)
                    for k, v in schema.get("optional", {}).items()
                ]
                
                ai_schema = InferredSchema(
                    required_fields=required_fields,
                    optional_fields=optional_fields,
                )
                
                test_suite = await self.ai_client.generate_test_payloads(
                    endpoint_path=endpoint_path,
                    method=method,
                    schema=ai_schema,
                    test_types=test_types,
                )
                
                # Convert AI test cases to payload format
                for test_case in test_suite.test_cases:
                    payloads.append({
                        "name": test_case.name,
                        "payload": test_case.payload,
                        "expected_status": test_case.expected_status,
                        "test_type": test_case.test_type,
                        "description": test_case.description,
                    })
                
                logger.info(f"Generated {len(payloads)} AI-powered test payloads")
            except Exception as e:
                logger.warning(f"AI payload generation failed, falling back to rule-based: {e}")
        
        # Generate rule-based payloads
        rule_based = self._generate_rule_based_payloads(schema, test_types)
        payloads.extend(rule_based)
        
        return payloads
    
    def _generate_rule_based_payloads(self, schema: Dict, test_types: List[str]) -> List[Dict[str, Any]]:
        """Generate rule-based test payloads.
        
        Args:
            schema: Request schema.
            test_types: Types of tests to generate.
            
        Returns:
            List of test payload dictionaries.
        """
        payloads = []
        required = schema.get("required", {})
        optional = schema.get("optional", {})
        
        if "valid" in test_types:
            # Valid minimal payload
            minimal = {field: self._generate_valid_value(field, info) for field, info in required.items()}
            payloads.append({
                "name": "valid_minimal",
                "payload": minimal,
                "expected_status": 200,
                "test_type": "valid",
                "description": "Minimal valid payload with only required fields",
            })
            
            # Valid complete payload
            complete = {**minimal}
            complete.update({field: self._generate_valid_value(field, info) for field, info in optional.items()})
            payloads.append({
                "name": "valid_complete",
                "payload": complete,
                "expected_status": 200,
                "test_type": "valid",
                "description": "Complete valid payload with all fields",
            })
        
        if "invalid" in test_types:
            # Missing required fields
            for field_name in required.keys():
                invalid = {k: v for k, v in minimal.items() if k != field_name}
                payloads.append({
                    "name": f"missing_required_{field_name}",
                    "payload": invalid,
                    "expected_status": 400,
                    "test_type": "invalid",
                    "description": f"Missing required field: {field_name}",
                })
            
            # Wrong types
            for field_name, field_info in required.items():
                wrong_type = self._generate_wrong_type_value(field_info.get("type", "string"))
                invalid = {**minimal, field_name: wrong_type}
                payloads.append({
                    "name": f"wrong_type_{field_name}",
                    "payload": invalid,
                    "expected_status": 400,
                    "test_type": "invalid",
                    "description": f"Wrong type for field: {field_name}",
                })
        
        if "edge" in test_types:
            # Edge cases
            edge_cases = [
                ("empty_strings", {field: "" for field in required.keys()}),
                ("null_values", {field: None for field in required.keys()}),
                ("very_long_strings", {field: "x" * 10000 for field in required.keys() if required[field].get("type") == "string"}),
                ("boundary_numbers", {field: 0 if required[field].get("type") == "integer" else field for field in required.keys()}),
            ]
            
            for name, payload in edge_cases:
                if payload:
                    payloads.append({
                        "name": f"edge_{name}",
                        "payload": payload,
                        "expected_status": [200, 400, 422],
                        "test_type": "edge",
                        "description": f"Edge case: {name}",
                    })
        
        if "security" in test_types:
            # Security tests
            for field_name in required.keys():
                field_info = required[field_name]
                if field_info.get("type") == "string":
                    # SQL injection
                    for pattern in self.SQL_INJECTION_PATTERNS[:2]:  # Limit to avoid too many tests
                        payloads.append({
                            "name": f"security_sqli_{field_name}",
                            "payload": {**minimal, field_name: pattern},
                            "expected_status": [200, 400, 500],
                            "test_type": "security",
                            "description": f"SQL injection test on {field_name}",
                        })
                    
                    # XSS
                    for pattern in self.XSS_PATTERNS[:2]:
                        payloads.append({
                            "name": f"security_xss_{field_name}",
                            "payload": {**minimal, field_name: pattern},
                            "expected_status": [200, 400, 500],
                            "test_type": "security",
                            "description": f"XSS test on {field_name}",
                        })
        
        return payloads
    
    def _generate_valid_value(self, field_name: str, field_info: Dict) -> Any:
        """Generate a valid value for a field.
        
        Args:
            field_name: Field name.
            field_info: Field schema information.
            
        Returns:
            Generated value.
        """
        field_type = field_info.get("type", "string")
        field_lower = field_name.lower()
        
        if field_type == "integer":
            return random.randint(1, 100)
        elif field_type == "number":
            return round(random.uniform(1.0, 100.0), 2)
        elif field_type == "boolean":
            return True
        elif field_type == "array":
            return []
        elif field_type == "object":
            return {}
        else:  # string
            if "email" in field_lower:
                return f"test{random.randint(1000, 9999)}@example.com"
            elif "password" in field_lower:
                return "TestPassword123!"
            elif "name" in field_lower or "title" in field_lower:
                return f"Test {field_name.title()}"
            elif "url" in field_lower:
                return "https://example.com"
            else:
                return f"test_{field_name}"
    
    def _generate_wrong_type_value(self, correct_type: str) -> Any:
        """Generate a wrong type value.
        
        Args:
            correct_type: Correct type.
            
        Returns:
            Wrong type value.
        """
        if correct_type == "string":
            return 123
        elif correct_type == "integer":
            return "not_a_number"
        elif correct_type == "boolean":
            return "not_a_boolean"
        elif correct_type == "array":
            return "not_an_array"
        elif correct_type == "object":
            return "not_an_object"
        else:
            return None

