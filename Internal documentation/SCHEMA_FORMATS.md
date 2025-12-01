# API Schema Formats Support

## Overview

Different API frameworks and languages use different schema formats. The `SchemaValidator` now supports **multiple formats** automatically.

---

## Supported Schema Formats

### **1. OpenAPI/JSON Schema Format** (Most Common)

Used by:
- OpenAPI/Swagger
- JSON Schema standard
- FastAPI (Python)
- Express.js with validation libraries
- Spring Boot (Java)
- ASP.NET Core (C#)

**Structure:**
```json
{
  "properties": {
    "name": {
      "type": "string",
      "minLength": 1,
      "maxLength": 100
    },
    "age": {
      "type": "integer",
      "minimum": 0,
      "maximum": 150
    },
    "email": {
      "type": "string",
      "pattern": "^[\\w\\.-]+@[\\w\\.-]+\\.[a-zA-Z]{2,}$"
    }
  },
  "required": ["name", "email"]
}
```

**Key Characteristics:**
- All fields in `properties` dictionary
- `required` is an **array** of field names (not a dict)
- Optional fields are just not in the `required` array
- Constraints use camelCase: `minLength`, `maxLength`, `minimum`, `maximum`

---

### **2. DevGuardian Format** (Our Custom Format)

Used by:
- DevGuardian's internal schema discovery

**Structure:**
```json
{
  "required": {
    "name": {
      "type": "string",
      "required": true,
      "constraints": {
        "min_length": 1,
        "max_length": 100
      }
    },
    "email": {
      "type": "string",
      "required": true
    }
  },
  "optional": {
    "age": {
      "type": "integer",
      "required": false,
      "constraints": {
        "minimum": 0,
        "maximum": 150
      }
    }
  }
}
```

**Key Characteristics:**
- Separate dictionaries for `required` and `optional` fields
- Each field has a `required` boolean flag
- Constraints use snake_case: `min_length`, `max_length`, `minimum`, `maximum`
- Constraints are nested in a `constraints` object

---

### **3. Properties-Only Format**

Some APIs don't explicitly mark required fields:

**Structure:**
```json
{
  "properties": {
    "name": {"type": "string"},
    "age": {"type": "integer"}
  }
}
```

**Key Characteristics:**
- All fields in `properties`
- No `required` array
- All fields are treated as optional

---

## How SchemaValidator Handles Different Formats

### **Automatic Format Detection**

The validator automatically detects the format:

```python
validator = SchemaValidator()
format_type = validator.detect_schema_format(schema)
# Returns: "openapi", "devguardian", "properties_only", or "unknown"
```

### **Normalization**

All formats are normalized to DevGuardian format internally:

```python
normalized = validator.normalize_schema(schema)
# Always returns: {"required": {...}, "optional": {...}}
```

### **Validation**

Validation works on any format:

```python
# Works with OpenAPI format
schema_openapi = {
    "properties": {"name": {"type": "string"}},
    "required": ["name"]
}
is_valid, errors = validator.validate_schema(schema_openapi)

# Works with DevGuardian format
schema_dg = {
    "required": {"name": {"type": "string"}},
    "optional": {}
}
is_valid, errors = validator.validate_schema(schema_dg)

# Works with properties-only
schema_props = {
    "properties": {"name": {"type": "string"}}
}
is_valid, errors = validator.validate_schema(schema_props)
```

---

## Examples by Language/Framework

### **Python (FastAPI)**
```python
# FastAPI generates OpenAPI format
{
  "properties": {
    "name": {"type": "string"},
    "age": {"type": "integer"}
  },
  "required": ["name"]
}
```

### **Node.js (Express + Joi/Yup)**
```javascript
// Usually OpenAPI/JSON Schema format
{
  "properties": {
    "email": {"type": "string", "format": "email"},
    "age": {"type": "integer"}
  },
  "required": ["email"]
}
```

### **Java (Spring Boot)**
```json
// OpenAPI format
{
  "properties": {
    "username": {"type": "string", "minLength": 3},
    "password": {"type": "string", "minLength": 8}
  },
  "required": ["username", "password"]
}
```

### **Go (Gin/Chi)**
```json
// Often OpenAPI format or custom
{
  "properties": {
    "id": {"type": "integer"},
    "name": {"type": "string"}
  },
  "required": ["id", "name"]
}
```

### **Ruby (Rails)**
```json
// Usually OpenAPI format
{
  "properties": {
    "title": {"type": "string"},
    "body": {"type": "string"}
  },
  "required": ["title"]
}
```

---

## Constraint Format Differences

### **OpenAPI Format:**
- `minLength` (camelCase)
- `maxLength` (camelCase)
- `minimum` (camelCase)
- `maximum` (camelCase)
- `pattern` (directly in field definition)

### **DevGuardian Format:**
- `min_length` (snake_case, in `constraints` object)
- `max_length` (snake_case, in `constraints` object)
- `minimum` (in `constraints` object)
- `maximum` (in `constraints` object)
- `pattern` (in `constraints` object)

**The validator handles both formats automatically!**

---

## Usage in DevGuardian

### **Schema Discovery Output:**
Our schema discovery creates DevGuardian format:
```python
{
  "required": {"name": {"type": "string", "required": True}},
  "optional": {"age": {"type": "integer", "required": False}}
}
```

### **Validating External Schemas:**
If you import an OpenAPI spec, it's automatically converted:
```python
openapi_schema = {
    "properties": {"name": {"type": "string"}},
    "required": ["name"]
}

validator = SchemaValidator()
is_valid, errors = validator.validate_schema(openapi_schema)
# Automatically normalizes and validates
```

### **Payload Validation:**
Works with any format:
```python
payload = {"name": "Test"}
schema = {...}  # Any supported format

is_valid, errors = validator.validate_payload_against_schema(payload, schema)
```

---

## Summary

✅ **The validator now supports:**
- OpenAPI/JSON Schema format (most common)
- DevGuardian format (our internal format)
- Properties-only format
- Automatic format detection
- Automatic normalization
- Both camelCase and snake_case constraints

✅ **Works with APIs from:**
- Python (FastAPI, Django REST)
- Node.js (Express, NestJS)
- Java (Spring Boot)
- Go (Gin, Chi)
- Ruby (Rails)
- C# (ASP.NET Core)
- PHP (Laravel, Symfony)
- And any API that uses OpenAPI/JSON Schema!

---

**No need to worry about format differences - the validator handles them all! 🎉**

