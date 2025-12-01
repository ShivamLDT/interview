from typing import Dict, List, Optional, Any, Tuple
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class SchemaValidator:
    """Validates API schemas for correctness and completeness.
    
    Supports multiple schema formats:
    1. OpenAPI/JSON Schema format: {"properties": {...}, "required": ["field1", ...]}
    2. DevGuardian format: {"required": {...}, "optional": {...}}
    3. Properties-only format: {"properties": {...}} (all optional)
    """
    
    VALID_TYPES = ["string", "integer", "number", "boolean", "array", "object", "null"]
    
    def __init__(self):
        """Initialize schema validator."""
        pass
    
    def detect_schema_format(self, schema: Dict[str, Any]) -> str:
        """Detect the schema format.
        
        Args:
            schema: Schema dictionary.
            
        Returns:
            Format name: "openapi", "devguardian", "properties_only", or "unknown".
        """
        if "properties" in schema:
            if "required" in schema and isinstance(schema["required"], list):
                return "openapi"  # OpenAPI/JSON Schema format
            else:
                return "properties_only"  # Properties without required array
        elif "required" in schema or "optional" in schema:
            return "devguardian"  # Our custom format
        else:
            return "unknown"
    
    def normalize_schema(self, schema: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize schema to DevGuardian format.
        
        Args:
            schema: Schema in any supported format.
            
        Returns:
            Normalized schema in DevGuardian format: {"required": {...}, "optional": {...}}.
        """
        format_type = self.detect_schema_format(schema)
        
        if format_type == "devguardian":
            # Already in our format
            return schema
        
        elif format_type == "openapi":
            # Convert OpenAPI format to DevGuardian format
            properties = schema.get("properties", {})
            required_fields = schema.get("required", [])
            
            required = {}
            optional = {}
            
            for field_name, field_def in properties.items():
                if field_name in required_fields:
                    required[field_name] = field_def
                else:
                    optional[field_name] = field_def
            
            return {
                "required": required,
                "optional": optional,
            }
        
        elif format_type == "properties_only":
            # All fields are optional
            properties = schema.get("properties", {})
            return {
                "required": {},
                "optional": properties,
            }
        
        else:
            # Unknown format - try to extract what we can
            logger.warning(f"Unknown schema format, attempting to normalize")
            return {
                "required": schema.get("required", {}),
                "optional": schema.get("optional", {}),
            }
    
    def validate_schema(self, schema: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate a schema structure (supports multiple formats).
        
        Args:
            schema: Schema dictionary to validate (any supported format).
            
        Returns:
            Tuple of (is_valid, list_of_errors).
        """
        errors = []
        
        # Normalize schema first
        normalized = self.normalize_schema(schema)
        
        # Validate required fields
        if "required" in normalized:
            req_errors = self._validate_fields(normalized["required"], "required")
            errors.extend(req_errors)
        
        # Validate optional fields
        if "optional" in normalized:
            opt_errors = self._validate_fields(normalized["optional"], "optional")
            errors.extend(opt_errors)
        
        # If no required or optional, check if it's a valid format
        if not normalized.get("required") and not normalized.get("optional"):
            format_type = self.detect_schema_format(schema)
            if format_type == "unknown":
                errors.append("Schema format not recognized. Expected OpenAPI/JSON Schema or DevGuardian format")
            elif format_type == "properties_only" and not schema.get("properties"):
                errors.append("Schema has no properties defined")
        
        return (len(errors) == 0, errors)
    
    def _validate_fields(self, fields: Dict[str, Any], field_type: str) -> List[str]:
        """Validate a fields dictionary.
        
        Args:
            fields: Dictionary of field definitions.
            field_type: Type of fields (required/optional).
            
        Returns:
            List of validation errors.
        """
        errors = []
        
        if not isinstance(fields, dict):
            errors.append(f"{field_type} fields must be a dictionary")
            return errors
        
        for field_name, field_def in fields.items():
            if not isinstance(field_def, dict):
                errors.append(f"Field '{field_name}' definition must be a dictionary")
                continue
            
            # Check type
            if "type" not in field_def:
                errors.append(f"Field '{field_name}' missing 'type'")
            else:
                field_type_value = field_def["type"]
                if field_type_value not in self.VALID_TYPES:
                    errors.append(f"Field '{field_name}' has invalid type '{field_type_value}'")
            
            # Validate constraints if present
            if "constraints" in field_def:
                constraint_errors = self._validate_constraints(field_name, field_def["constraints"], field_def.get("type"))
                errors.extend(constraint_errors)
            
            # Also check OpenAPI-style constraints (minLength, maxLength, etc.)
            if "minLength" in field_def or "maxLength" in field_def or "pattern" in field_def:
                # These are OpenAPI-style constraints, validate them
                openapi_errors = self._validate_openapi_constraints(field_name, field_def)
                errors.extend(openapi_errors)
        
        return errors
    
    def _validate_openapi_constraints(self, field_name: str, field_def: Dict[str, Any]) -> List[str]:
        """Validate OpenAPI-style constraints.
        
        Args:
            field_name: Name of the field.
            field_def: Field definition.
            
        Returns:
            List of validation errors.
        """
        errors = []
        field_type = field_def.get("type", "string")
        
        if field_type == "string":
            if "minLength" in field_def and not isinstance(field_def["minLength"], int):
                errors.append(f"Field '{field_name}' minLength must be an integer")
            if "maxLength" in field_def and not isinstance(field_def["maxLength"], int):
                errors.append(f"Field '{field_name}' maxLength must be an integer")
            if "pattern" in field_def and not isinstance(field_def["pattern"], str):
                errors.append(f"Field '{field_name}' pattern must be a string")
        
        elif field_type in ["integer", "number"]:
            if "minimum" in field_def:
                if not isinstance(field_def["minimum"], (int, float)):
                    errors.append(f"Field '{field_name}' minimum must be a number")
            if "maximum" in field_def:
                if not isinstance(field_def["maximum"], (int, float)):
                    errors.append(f"Field '{field_name}' maximum must be a number")
        
        return errors
    
    def _validate_constraints(self, field_name: str, constraints: Dict[str, Any], field_type: Optional[str]) -> List[str]:
        """Validate field constraints (DevGuardian format).
        
        Args:
            field_name: Name of the field.
            constraints: Constraints dictionary.
            field_type: Type of the field.
            
        Returns:
            List of validation errors.
        """
        errors = []
        
        if not isinstance(constraints, dict):
            errors.append(f"Field '{field_name}' constraints must be a dictionary")
            return errors
        
        # Type-specific constraint validation
        if field_type == "string":
            if "min_length" in constraints and not isinstance(constraints["min_length"], int):
                errors.append(f"Field '{field_name}' min_length must be an integer")
            if "max_length" in constraints and not isinstance(constraints["max_length"], int):
                errors.append(f"Field '{field_name}' max_length must be an integer")
            if "pattern" in constraints and not isinstance(constraints["pattern"], str):
                errors.append(f"Field '{field_name}' pattern must be a string")
        
        elif field_type in ["integer", "number"]:
            if "minimum" in constraints:
                if not isinstance(constraints["minimum"], (int, float)):
                    errors.append(f"Field '{field_name}' minimum must be a number")
            if "maximum" in constraints:
                if not isinstance(constraints["maximum"], (int, float)):
                    errors.append(f"Field '{field_name}' maximum must be a number")
        
        return errors
    
    def validate_payload_against_schema(self, payload: Dict[str, Any], schema: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate a payload against a schema (supports multiple formats).
        
        Args:
            payload: Payload to validate.
            schema: Schema to validate against (any supported format).
            
        Returns:
            Tuple of (is_valid, list_of_errors).
        """
        # Normalize schema first
        normalized = self.normalize_schema(schema)
        
        errors = []
        
        # Check required fields
        required = normalized.get("required", {})
        for field_name in required.keys():
            if field_name not in payload:
                errors.append(f"Missing required field: {field_name}")
            else:
                # Validate type
                field_def = required[field_name]
                type_errors = self._validate_field_type(field_name, payload[field_name], field_def)
                errors.extend(type_errors)
        
        # Validate optional fields if present
        optional = normalized.get("optional", {})
        for field_name, field_def in optional.items():
            if field_name in payload:
                type_errors = self._validate_field_type(field_name, payload[field_name], field_def)
                errors.extend(type_errors)
        
        return (len(errors) == 0, errors)
    
    def _validate_field_type(self, field_name: str, value: Any, field_def: Dict[str, Any]) -> List[str]:
        """Validate a field value against its definition.
        
        Args:
            field_name: Name of the field.
            value: Value to validate.
            field_def: Field definition.
            
        Returns:
            List of validation errors.
        """
        errors = []
        expected_type = field_def.get("type", "string")
        
        # Type checking
        type_map = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": list,
            "object": dict,
            "null": type(None),
        }
        
        expected_python_type = type_map.get(expected_type)
        if expected_python_type:
            if not isinstance(value, expected_python_type):
                errors.append(f"Field '{field_name}' expected type {expected_type}, got {type(value).__name__}")
        
        # Constraint checking (DevGuardian format)
        if "constraints" in field_def:
            constraint_errors = self._check_constraints(field_name, value, field_def["constraints"], expected_type)
            errors.extend(constraint_errors)
        
        # OpenAPI-style constraint checking
        if expected_type == "string" and isinstance(value, str):
            if "minLength" in field_def and len(value) < field_def["minLength"]:
                errors.append(f"Field '{field_name}' length {len(value)} is less than minimum {field_def['minLength']}")
            if "maxLength" in field_def and len(value) > field_def["maxLength"]:
                errors.append(f"Field '{field_name}' length {len(value)} exceeds maximum {field_def['maxLength']}")
            if "pattern" in field_def:
                import re
                if not re.match(field_def["pattern"], value):
                    errors.append(f"Field '{field_name}' does not match pattern {field_def['pattern']}")
        
        elif expected_type in ["integer", "number"] and isinstance(value, (int, float)):
            if "minimum" in field_def and value < field_def["minimum"]:
                errors.append(f"Field '{field_name}' value {value} is less than minimum {field_def['minimum']}")
            if "maximum" in field_def and value > field_def["maximum"]:
                errors.append(f"Field '{field_name}' value {value} exceeds maximum {field_def['maximum']}")
        
        return errors
    
    def _check_constraints(self, field_name: str, value: Any, constraints: Dict[str, Any], field_type: str) -> List[str]:
        """Check value against constraints (DevGuardian format).
        
        Args:
            field_name: Name of the field.
            value: Value to check.
            constraints: Constraints dictionary.
            field_type: Type of the field.
            
        Returns:
            List of constraint violation errors.
        """
        errors = []
        
        if field_type == "string" and isinstance(value, str):
            if "min_length" in constraints and len(value) < constraints["min_length"]:
                errors.append(f"Field '{field_name}' length {len(value)} is less than minimum {constraints['min_length']}")
            if "max_length" in constraints and len(value) > constraints["max_length"]:
                errors.append(f"Field '{field_name}' length {len(value)} exceeds maximum {constraints['max_length']}")
            if "pattern" in constraints:
                import re
                if not re.match(constraints["pattern"], value):
                    errors.append(f"Field '{field_name}' does not match pattern {constraints['pattern']}")
        
        elif field_type in ["integer", "number"] and isinstance(value, (int, float)):
            if "minimum" in constraints and value < constraints["minimum"]:
                errors.append(f"Field '{field_name}' value {value} is less than minimum {constraints['minimum']}")
            if "maximum" in constraints and value > constraints["maximum"]:
                errors.append(f"Field '{field_name}' value {value} exceeds maximum {constraints['maximum']}")
        
        return errors
