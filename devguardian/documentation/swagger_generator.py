"""Swagger/OpenAPI documentation generator."""
import asyncio
import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from devguardian.database.repositories import EndpointRepository
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class SwaggerGenerator:
    """Generates Swagger/OpenAPI documentation from discovered endpoints."""
    
    def __init__(self, endpoint_repo: EndpointRepository, base_url: str):
        """Initialize Swagger generator.
        
        Args:
            endpoint_repo: Endpoint repository.
            base_url: Base URL for API.
        """
        self.endpoint_repo = endpoint_repo
        self.base_url = base_url
    
    async def generate_openapi_spec(
        self,
        project_id: int,
        title: str = "API Documentation",
        version: str = "1.0.0",
    ) -> Dict[str, Any]:
        """Generate OpenAPI specification.
        
        Args:
            project_id: Project ID.
            title: API title.
            version: API version.
            
        Returns:
            OpenAPI specification dictionary.
        """
        endpoints = await self.endpoint_repo.list_by_project(project_id)
        
        paths = {}
        for endpoint in endpoints:
            path = endpoint.path
            method = endpoint.method.lower()
            
            if path not in paths:
                paths[path] = {}
            
            # Convert schema to OpenAPI format
            request_schema = self._convert_schema_to_openapi(endpoint.request_schema)
            response_schema = self._convert_schema_to_openapi(endpoint.response_schema)
            
            paths[path][method] = {
                "summary": f"{method.upper()} {path}",
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": request_schema,
                        }
                    }
                } if request_schema else None,
                "responses": {
                    "200": {
                        "description": "Success",
                        "content": {
                            "application/json": {
                                "schema": response_schema,
                            }
                        }
                    }
                }
            }
        
        spec = {
            "openapi": "3.0.0",
            "info": {
                "title": title,
                "version": version,
            },
            "servers": [
                {"url": self.base_url}
            ],
            "paths": paths,
        }
        
        return spec
    
    def _convert_schema_to_openapi(self, schema: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Convert DevGuardian schema to OpenAPI schema.
        
        Args:
            schema: DevGuardian schema.
            
        Returns:
            OpenAPI schema or None.
        """
        if not schema:
            return None
        
        from devguardian.backend.validation.schema_validator import SchemaValidator
        validator = SchemaValidator()
        normalized = validator.normalize_schema(schema)
        
        properties = {}
        required = []
        
        # Add required fields
        for field_name, field_def in normalized.get("required", {}).items():
            properties[field_name] = {
                "type": field_def.get("type", "string"),
            }
            required.append(field_name)
        
        # Add optional fields
        for field_name, field_def in normalized.get("optional", {}).items():
            properties[field_name] = {
                "type": field_def.get("type", "string"),
            }
        
        return {
            "type": "object",
            "properties": properties,
            "required": required if required else None,
        }
    
    async def save_spec(self, spec: Dict[str, Any], output_path: Path) -> Path:
        """Save OpenAPI spec to file.
        
        Args:
            spec: OpenAPI specification.
            output_path: Output file path.
            
        Returns:
            Path to saved file.
        """
        json_content = json.dumps(spec, indent=2, default=str)
        await asyncio.to_thread(output_path.write_text, json_content, encoding="utf-8")
        logger.info(f"Generated OpenAPI spec: {output_path}")
        return output_path

