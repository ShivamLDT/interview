import asyncio
import re
from typing import Dict, List, Optional, Set, Any
from devguardian.utils.http_client import AsyncHttpClient, HttpResponse
from devguardian.database.models import Endpoint
from devguardian.database.repositories import EndpointRepository
from devguardian.integrations.ai.openai_client import AIClient, InferredSchema
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class SchemaDiscovery:
    """Discovers request and response schemas through runtime probing."""
    
    # Common field names to try
    COMMON_FIELDS = [
        "name", "title", "description", "email", "password", "username",
        "age", "bio", "status", "type", "category", "tags", "price",
        "quantity", "date", "created_at", "updated_at", "id", "uuid",
    ]
    
    def __init__(
        self,
        http_client: AsyncHttpClient,
        endpoint_repo: EndpointRepository,
        ai_client: Optional[AIClient] = None,
        use_ai: bool = True,
    ):
        """Initialize schema discovery.
        
        Args:
            http_client: Async HTTP client.
            endpoint_repo: Endpoint repository.
            ai_client: Optional AI client for schema inference.
            use_ai: Whether to use AI assistance.
        """
        self.http_client = http_client
        self.endpoint_repo = endpoint_repo
        self.ai_client = ai_client
        self.use_ai = use_ai and ai_client is not None
    
    async def discover_schema(self, endpoint: Endpoint) -> Dict[str, Any]:
        """Discover schema for an endpoint.
        
        Args:
            endpoint: Endpoint to discover schema for.
            
        Returns:
            Dictionary with request_schema and response_schema.
        """
        logger.info(f"Discovering schema for {endpoint.method} {endpoint.path}")
        
        # Only discover schemas for write methods
        if endpoint.method not in ["POST", "PUT", "PATCH"]:
            # For read methods, just discover response schema
            response_schema = await self._discover_response_schema(endpoint)
            return {
                "request_schema": None,
                "response_schema": response_schema,
            }
        
        # Discover request schema
        request_schema, error_messages, successful_responses = await self._discover_request_schema(endpoint)
        
        # Discover response schema
        response_schema = await self._discover_response_schema(endpoint)
        
        # Use AI to refine schema if available
        if self.use_ai and (error_messages or successful_responses):
            try:
                ai_schema = await self.ai_client.infer_schema(
                    endpoint_path=endpoint.path,
                    method=endpoint.method,
                    error_messages=error_messages,
                    successful_responses=successful_responses,
                )
                
                # Merge AI-inferred schema with discovered schema
                request_schema = self._merge_schemas(request_schema, ai_schema)
            except Exception as e:
                logger.warning(f"AI schema inference failed: {e}")
        
        return {
            "request_schema": request_schema,
            "response_schema": response_schema,
        }
    
    async def _discover_request_schema(self, endpoint: Endpoint) -> tuple[Dict, List[str], List[Dict]]:
        """Discover request schema through probing.
        
        Args:
            endpoint: Endpoint to probe.
            
        Returns:
            Tuple of (schema, error_messages, successful_responses).
        """
        required_fields = {}
        optional_fields = {}
        error_messages = []
        successful_responses = []
        
        # Start with empty payload
        payload = {}
        response = await self._make_request(endpoint, payload)
        
        if response.status_code in [200, 201, 204]:
            # Empty payload works - no required fields
            if isinstance(response.body, dict):
                successful_responses.append(response.body)
            return ({"required": {}, "optional": {}}, error_messages, successful_responses)
        
        # Extract error message
        error_msg = self._extract_error_message(response)
        if error_msg:
            error_messages.append(error_msg)
        
        # Discover required fields
        required_fields = await self._discover_required_fields(endpoint, error_messages)
        
        # Build minimal valid payload
        minimal_payload = {field: self._generate_value_for_field(field) for field in required_fields.keys()}
        
        # Test minimal payload
        response = await self._make_request(endpoint, minimal_payload)
        if response.status_code in [200, 201, 204]:
            if isinstance(response.body, dict):
                successful_responses.append(response.body)
        
        # Discover optional fields
        optional_fields = await self._discover_optional_fields(endpoint, minimal_payload, successful_responses)
        
        schema = {
            "required": required_fields,
            "optional": optional_fields,
        }
        
        return (schema, error_messages, successful_responses)
    
    async def _discover_required_fields(self, endpoint: Endpoint, error_messages: List[str]) -> Dict[str, Dict]:
        """Discover required fields from error messages.
        
        Args:
            endpoint: Endpoint to probe.
            error_messages: Existing error messages.
            
        Returns:
            Dictionary of required fields with types.
        """
        required_fields = {}
        discovered_fields = set()
        
        # Extract field names from error messages
        for error_msg in error_messages:
            fields = self._extract_field_names_from_error(error_msg)
            discovered_fields.update(fields)
        
        # Try each discovered field
        for field_name in discovered_fields:
            # Try with different types to infer type
            field_type = await self._infer_field_type(endpoint, field_name)
            required_fields[field_name] = {
                "type": field_type,
                "required": True,
            }
        
        return required_fields
    
    async def _discover_optional_fields(self, endpoint: Endpoint, minimal_payload: Dict, successful_responses: List[Dict]) -> Dict[str, Dict]:
        """Discover optional fields.
        
        Args:
            endpoint: Endpoint to probe.
            minimal_payload: Minimal valid payload.
            successful_responses: Successful response bodies.
            
        Returns:
            Dictionary of optional fields.
        """
        optional_fields = {}
        
        # Check response for fields not in payload
        for response in successful_responses:
            if isinstance(response, dict):
                for key, value in response.items():
                    if key not in minimal_payload:
                        if key not in optional_fields:
                            optional_fields[key] = {
                                "type": self._infer_type_from_value(value),
                                "required": False,
                            }
        
        # Try common fields
        for field_name in self.COMMON_FIELDS:
            if field_name not in minimal_payload and field_name not in optional_fields:
                # Try adding this field
                test_payload = {**minimal_payload, field_name: self._generate_value_for_field(field_name)}
                response = await self._make_request(endpoint, test_payload)
                
                if response.status_code in [200, 201, 204]:
                    # Field is accepted
                    optional_fields[field_name] = {
                        "type": self._infer_type_from_value(test_payload[field_name]),
                        "required": False,
                    }
        
        return optional_fields
    
    async def _discover_response_schema(self, endpoint: Endpoint) -> Dict[str, Any]:
        """Discover response schema.
        
        Args:
            endpoint: Endpoint to probe.
            
        Returns:
            Response schema structure.
        """
        # Make a request to get response structure
        if endpoint.method in ["POST", "PUT", "PATCH"]:
            # Use minimal payload if we have request schema
            payload = {}
        else:
            payload = None
        
        response = await self._make_request(endpoint, payload)
        
        if response.status_code in [200, 201] and isinstance(response.body, dict):
            return self._infer_schema_from_value(response.body)
        
        return {}
    
    async def _make_request(self, endpoint: Endpoint, payload: Optional[Dict]) -> HttpResponse:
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
            return await self.http_client.post(endpoint.path, json=payload or {})
        elif endpoint.method == "PUT":
            return await self.http_client.put(endpoint.path, json=payload or {})
        elif endpoint.method == "PATCH":
            return await self.http_client.patch(endpoint.path, json=payload or {})
        else:
            return await self.http_client.request(endpoint.method, endpoint.path, json=payload)
    
    def _extract_error_message(self, response: HttpResponse) -> Optional[str]:
        """Extract error message from response.
        
        Args:
            response: HTTP response.
            
        Returns:
            Error message if found, None otherwise.
        """
        if isinstance(response.body, dict):
            for key in ["error", "message", "msg", "detail", "errors"]:
                if key in response.body:
                    value = response.body[key]
                    if isinstance(value, str):
                        return value
                    elif isinstance(value, list) and value:
                        return str(value[0])
        
        if response.text:
            return response.text[:200]  # Limit length
        
        return None
    
    def _extract_field_names_from_error(self, error_msg: str) -> List[str]:
        """Extract field names from error message.
        
        Args:
            error_msg: Error message text.
            
        Returns:
            List of field names.
        """
        fields = []
        
        # Common patterns
        patterns = [
            r"['\"]([^'\"]+)['\"]\s+(?:is\s+)?required",
            r"missing\s+['\"]([^'\"]+)['\"]",
            r"field\s+['\"]([^'\"]+)['\"]",
            r"['\"]([^'\"]+)['\"]\s+is\s+missing",
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, error_msg, re.IGNORECASE)
            fields.extend(matches)
        
        return list(set(fields))
    
    async def _infer_field_type(self, endpoint: Endpoint, field_name: str) -> str:
        """Infer field type by trying different values.
        
        Args:
            endpoint: Endpoint to probe.
            field_name: Field name.
            
        Returns:
            Inferred type.
        """
        # Try string first (most common)
        test_payload = {field_name: "test"}
        response = await self._make_request(endpoint, test_payload)
        
        if response.status_code not in [400, 422]:
            return "string"
        
        # Try integer
        test_payload = {field_name: 123}
        response = await self._make_request(endpoint, test_payload)
        
        if response.status_code not in [400, 422]:
            return "integer"
        
        # Try boolean
        test_payload = {field_name: True}
        response = await self._make_request(endpoint, test_payload)
        
        if response.status_code not in [400, 422]:
            return "boolean"
        
        # Default to string
        return "string"
    
    def _infer_type_from_value(self, value: Any) -> str:
        """Infer type from Python value.
        
        Args:
            value: Value to infer type from.
            
        Returns:
            Type string.
        """
        if isinstance(value, bool):
            return "boolean"
        elif isinstance(value, int):
            return "integer"
        elif isinstance(value, float):
            return "number"
        elif isinstance(value, list):
            return "array"
        elif isinstance(value, dict):
            return "object"
        else:
            return "string"
    
    def _infer_schema_from_value(self, value: Any, max_depth: int = 5) -> Dict[str, Any]:
        """Infer JSON schema from value.
        
        Args:
            value: Value to infer schema from.
            max_depth: Maximum recursion depth.
            
        Returns:
            Schema dictionary.
        """
        if max_depth <= 0:
            return {"type": "object"}
        
        if isinstance(value, dict):
            schema = {"type": "object", "properties": {}}
            for key, val in value.items():
                schema["properties"][key] = self._infer_schema_from_value(val, max_depth - 1)
            return schema
        elif isinstance(value, list):
            if value:
                item_schema = self._infer_schema_from_value(value[0], max_depth - 1)
                return {"type": "array", "items": item_schema}
            return {"type": "array"}
        else:
            return {"type": self._infer_type_from_value(value)}
    
    def _generate_value_for_field(self, field_name: str) -> Any:
        """Generate a plausible value for a field.
        
        Args:
            field_name: Field name.
            
        Returns:
            Generated value.
        """
        field_lower = field_name.lower()
        
        if "email" in field_lower:
            return "test@example.com"
        elif "password" in field_lower:
            return "TestPassword123!"
        elif "name" in field_lower or "title" in field_lower:
            return "Test Name"
        elif "age" in field_lower or "count" in field_lower or "quantity" in field_lower:
            return 25
        elif "price" in field_lower or "amount" in field_lower:
            return 99.99
        elif "status" in field_lower or "type" in field_lower:
            return "active"
        elif "date" in field_lower or "time" in field_lower:
            return "2024-01-01T00:00:00Z"
        elif "id" in field_lower:
            return 1
        else:
            return "test"
    
    def _merge_schemas(self, discovered: Dict, ai_schema: InferredSchema) -> Dict:
        """Merge discovered schema with AI-inferred schema.
        
        Args:
            discovered: Discovered schema.
            ai_schema: AI-inferred schema.
            
        Returns:
            Merged schema.
        """
        # Convert AI schema to dict format
        required = {}
        for field in ai_schema.required_fields:
            required[field.name] = {
                "type": field.type,
                "required": True,
                "description": field.description,
                "constraints": field.constraints,
            }
        
        optional = {}
        for field in ai_schema.optional_fields:
            optional[field.name] = {
                "type": field.type,
                "required": False,
                "description": field.description,
                "constraints": field.constraints,
            }
        
        # Merge with discovered schema
        merged_required = {**discovered.get("required", {}), **required}
        merged_optional = {**discovered.get("optional", {}), **optional}
        
        return {
            "required": merged_required,
            "optional": merged_optional,
        }

