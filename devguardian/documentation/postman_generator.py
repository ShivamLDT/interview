"""Postman collection generator."""
import asyncio
import json
from pathlib import Path
from typing import Dict, Any, List
from devguardian.database.repositories import EndpointRepository
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class PostmanGenerator:
    """Generates Postman collections from discovered endpoints."""
    
    def __init__(self, endpoint_repo: EndpointRepository, base_url: str):
        """Initialize Postman generator.
        
        Args:
            endpoint_repo: Endpoint repository.
            base_url: Base URL for API.
        """
        self.endpoint_repo = endpoint_repo
        self.base_url = base_url
    
    async def generate_collection(
        self,
        project_id: int,
        name: str = "DevGuardian API Collection",
    ) -> Dict[str, Any]:
        """Generate Postman collection.
        
        Args:
            project_id: Project ID.
            name: Collection name.
            
        Returns:
            Postman collection dictionary.
        """
        endpoints = await self.endpoint_repo.list_by_project(project_id)
        
        items = []
        for endpoint in endpoints:
            item = {
                "name": f"{endpoint.method} {endpoint.path}",
                "request": {
                    "method": endpoint.method,
                    "header": [],
                    "url": {
                        "raw": f"{self.base_url}{endpoint.path}",
                        "host": [self.base_url],
                        "path": endpoint.path.split("/")[1:],
                    },
                },
            }
            
            # Add request body if available
            if endpoint.request_schema and endpoint.method in ["POST", "PUT", "PATCH"]:
                # Generate example body from schema
                example_body = self._generate_example_body(endpoint.request_schema)
                item["request"]["body"] = {
                    "mode": "raw",
                    "raw": json.dumps(example_body, indent=2),
                    "options": {
                        "raw": {
                            "language": "json"
                        }
                    }
                }
            
            # Add response schema as documentation
            if endpoint.response_schema:
                item["response"] = [{
                    "name": "Example Response",
                    "originalRequest": item["request"],
                    "status": "OK",
                    "code": 200,
                    "_postman_previewlanguage": "json",
                    "header": [{"key": "Content-Type", "value": "application/json"}],
                    "body": json.dumps(self._generate_example_body(endpoint.response_schema), indent=2),
                }]
            
            items.append(item)
        
        collection = {
            "info": {
                "name": name,
                "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            },
            "item": items,
        }
        
        return collection
    
    async def save_collection(self, collection: Dict[str, Any], output_path: Path) -> Path:
        """Save Postman collection to file.
        
        Args:
            collection: Postman collection.
            output_path: Output file path.
            
        Returns:
            Path to saved file.
        """
        json_content = json.dumps(collection, indent=2, default=str)
        await asyncio.to_thread(output_path.write_text, json_content, encoding="utf-8")
        logger.info(f"Generated Postman collection: {output_path}")
        return output_path
    
    def _generate_example_body(self, schema: Dict[str, Any]) -> Dict[str, Any]:
        """Generate example request/response body from schema.
        
        Args:
            schema: Request or response schema.
            
        Returns:
            Example body dictionary.
        """
        example = {}
        
        # Handle DevGuardian schema format
        required_fields = schema.get("required", {})
        optional_fields = schema.get("optional", {})
        
        # Add required fields
        for field_name, field_schema in required_fields.items():
            example[field_name] = self._generate_example_value(field_schema)
        
        # Add some optional fields (first 3)
        for i, (field_name, field_schema) in enumerate(optional_fields.items()):
            if i < 3:  # Limit optional fields in example
                example[field_name] = self._generate_example_value(field_schema)
        
        return example
    
    def _generate_example_value(self, field_schema: Dict[str, Any]) -> Any:
        """Generate example value for a field based on its schema.
        
        Args:
            field_schema: Field schema dictionary.
            
        Returns:
            Example value.
        """
        if not isinstance(field_schema, dict):
            return "string"
        
        field_type = field_schema.get("type", "string")
        
        if field_type == "string":
            return field_schema.get("example", "string")
        elif field_type == "integer":
            return field_schema.get("example", 0)
        elif field_type == "number":
            return field_schema.get("example", 0.0)
        elif field_type == "boolean":
            return field_schema.get("example", True)
        elif field_type == "array":
            item_type = field_schema.get("items", {}).get("type", "string")
            return [self._generate_example_value({"type": item_type})]
        elif field_type == "object":
            return {}
        else:
            return None

