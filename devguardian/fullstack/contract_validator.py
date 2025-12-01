"""Contract validator for frontend-backend contract validation."""
import asyncio
from typing import Dict, List, Any, Optional
from devguardian.database.repositories import EndpointRepository
from devguardian.backend.validation.schema_validator import SchemaValidator
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ContractValidator:
    """Validates contracts between frontend expectations and backend responses."""
    
    def __init__(
        self,
        endpoint_repo: EndpointRepository,
        project_id: int,
    ):
        """Initialize contract validator.
        
        Args:
            endpoint_repo: Endpoint repository.
            project_id: Project ID.
        """
        self.endpoint_repo = endpoint_repo
        self.project_id = project_id
        self.schema_validator = SchemaValidator()
    
    async def validate_contract(
        self,
        contract: Dict[str, Any],
        captured_request: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Validate a contract against backend schema.
        
        Args:
            contract: Contract definition.
            captured_request: Optional captured API request/response.
            
        Returns:
            Contract validation result.
        """
        contract_name = contract.get("name", "unknown")
        frontend_expects = contract.get("frontend_expects", {})
        backend_provides = contract.get("backend_provides", {})
        
        endpoint_path = backend_provides.get("endpoint")
        if not endpoint_path:
            return {
                "contract_name": contract_name,
                "status": "error",
                "error": "No endpoint specified in contract",
            }
        
        # Extract method and path
        method, path = self._parse_endpoint(endpoint_path)
        
        # Get backend schema
        endpoint = await self._get_endpoint(method, path)
        
        if not endpoint:
            return {
                "contract_name": contract_name,
                "status": "error",
                "error": f"Endpoint {method} {path} not found in backend",
            }
        
        backend_schema = endpoint.response_schema or {}
        
        # Validate contract
        violations = []
        
        # Check if frontend expects fields exist in backend
        violations.extend(
            await self._check_missing_fields(frontend_expects, backend_schema, contract_name)
        )
        
        # Check type mismatches
        violations.extend(
            await self._check_type_mismatches(frontend_expects, backend_schema, contract_name)
        )
        
        # Validate against captured response if available
        if captured_request:
            response = captured_request.get("response", {})
            response_body = response.get("body")
            
            if response_body:
                try:
                    import json
                    response_data = json.loads(response_body)
                    validation_result = self.schema_validator.validate_payload_against_schema(
                        response_data,
                        {"required": frontend_expects, "optional": {}},
                    )
                    
                    if not validation_result[0]:
                        violations.extend([
                            {
                                "type": "validation_error",
                                "field": error,
                                "message": error,
                            }
                            for error in validation_result[1]
                        ])
                except json.JSONDecodeError:
                    violations.append({
                        "type": "parse_error",
                        "message": "Failed to parse response body as JSON",
                    })
        
        is_valid = len(violations) == 0
        
        return {
            "contract_name": contract_name,
            "status": "passed" if is_valid else "failed",
            "endpoint": endpoint_path,
            "violations": violations,
            "frontend_expects": frontend_expects,
            "backend_provides": backend_schema,
        }
    
    async def validate_contracts(
        self,
        contracts: List[Dict[str, Any]],
        captured_requests: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Validate multiple contracts.
        
        Args:
            contracts: List of contract definitions.
            captured_requests: Optional list of captured API requests.
            
        Returns:
            Contract validation results.
        """
        logger.info(f"Validating {len(contracts)} contracts")
        
        results = []
        for contract in contracts:
            # Find matching captured request if available
            matching_request = None
            if captured_requests:
                endpoint = contract.get("backend_provides", {}).get("endpoint", "")
                for req in captured_requests:
                    if endpoint in req.get("url", ""):
                        matching_request = req
                        break
            
            result = await self.validate_contract(contract, matching_request)
            results.append(result)
        
        passed = len([r for r in results if r.get("status") == "passed"])
        failed = len([r for r in results if r.get("status") == "failed"])
        
        return {
            "total_contracts": len(contracts),
            "passed": passed,
            "failed": failed,
            "results": results,
        }
    
    def _parse_endpoint(self, endpoint: str) -> tuple[str, str]:
        """Parse endpoint string into method and path.
        
        Args:
            endpoint: Endpoint string (e.g., "GET /api/users" or "/api/users").
            
        Returns:
            Tuple of (method, path).
        """
        parts = endpoint.strip().split(None, 1)
        if len(parts) == 2:
            return (parts[0].upper(), parts[1])
        else:
            return ("GET", parts[0] if parts else "/")
    
    async def _get_endpoint(self, method: str, path: str) -> Optional[Any]:
        """Get endpoint from database.
        
        Args:
            method: HTTP method.
            path: Endpoint path.
            
        Returns:
            Endpoint if found, None otherwise.
        """
        endpoints = await self.endpoint_repo.list_by_project(self.project_id)
        
        for endpoint in endpoints:
            if endpoint.method == method and path in endpoint.path:
                return endpoint
        
        return None
    
    async def _check_missing_fields(
        self,
        frontend_expects: Dict[str, Any],
        backend_schema: Dict[str, Any],
        contract_name: str,
    ) -> List[Dict[str, Any]]:
        """Check for missing fields that frontend expects but backend doesn't provide.
        
        Args:
            frontend_expects: Frontend expectations.
            backend_schema: Backend schema.
            contract_name: Contract name.
            
        Returns:
            List of violations.
        """
        violations = []
        
        # Normalize backend schema
        normalized_backend = self.schema_validator.normalize_schema(backend_schema)
        backend_fields = set()
        
        # Extract all fields from backend schema
        required = normalized_backend.get("required", {})
        optional = normalized_backend.get("optional", {})
        backend_fields.update(required.keys())
        backend_fields.update(optional.keys())
        
        # Check frontend expectations
        def check_fields(expects: Dict[str, Any], path: str = ""):
            for key, value in expects.items():
                field_path = f"{path}.{key}" if path else key
                
                if isinstance(value, dict) and not any(k in value for k in ["type", "required"]):
                    # Nested object
                    check_fields(value, field_path)
                else:
                    # Field
                    if key not in backend_fields:
                        violations.append({
                            "type": "missing_field",
                            "field": field_path,
                            "message": f"Frontend expects '{field_path}' but backend doesn't provide it",
                        })
        
        check_fields(frontend_expects)
        
        return violations
    
    async def _check_type_mismatches(
        self,
        frontend_expects: Dict[str, Any],
        backend_schema: Dict[str, Any],
        contract_name: str,
    ) -> List[Dict[str, Any]]:
        """Check for type mismatches between frontend and backend.
        
        Args:
            frontend_expects: Frontend expectations.
            backend_schema: Backend schema.
            contract_name: Contract name.
            
        Returns:
            List of violations.
        """
        violations = []
        
        # Normalize backend schema
        normalized_backend = self.schema_validator.normalize_schema(backend_schema)
        
        # Check type mismatches
        def check_types(expects: Dict[str, Any], backend: Dict[str, Any], path: str = ""):
            for key, value in expects.items():
                field_path = f"{path}.{key}" if path else key
                
                if isinstance(value, dict) and not any(k in value for k in ["type", "required"]):
                    # Nested object
                    backend_nested = backend.get("required", {}).get(key, {}) or backend.get("optional", {}).get(key, {})
                    if isinstance(backend_nested, dict):
                        check_types(value, backend_nested, field_path)
                else:
                    # Check type
                    frontend_type = value.get("type") if isinstance(value, dict) else type(value).__name__
                    backend_field = (
                        normalized_backend.get("required", {}).get(key) or
                        normalized_backend.get("optional", {}).get(key)
                    )
                    
                    if backend_field:
                        backend_type = backend_field.get("type")
                        if frontend_type and backend_type and frontend_type != backend_type:
                            # Check if types are compatible
                            compatible = self._are_types_compatible(frontend_type, backend_type)
                            if not compatible:
                                violations.append({
                                    "type": "type_mismatch",
                                    "field": field_path,
                                    "message": f"Type mismatch: frontend expects '{frontend_type}', backend provides '{backend_type}'",
                                })
        
        check_types(frontend_expects, normalized_backend)
        
        return violations
    
    @staticmethod
    def _are_types_compatible(frontend_type: str, backend_type: str) -> bool:
        """Check if types are compatible.
        
        Args:
            frontend_type: Frontend expected type.
            backend_type: Backend provided type.
            
        Returns:
            True if compatible, False otherwise.
        """
        # Type compatibility mapping
        compatible_groups = [
            {"integer", "number", "int", "float"},
            {"string", "str", "text"},
            {"boolean", "bool"},
            {"array", "list"},
            {"object", "dict", "json"},
        ]
        
        frontend_type_lower = frontend_type.lower()
        backend_type_lower = backend_type.lower()
        
        for group in compatible_groups:
            if frontend_type_lower in group and backend_type_lower in group:
                return True
        
        return frontend_type_lower == backend_type_lower

