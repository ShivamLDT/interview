# Codebase Graph and Endpoint Storage

## Overview

The system now:
1. **Stores endpoints from dependency graph in database** - So they can be tested even if HTTP probing fails
2. **Builds comprehensive codebase graph** - Indexes entire codebase structure (controllers, models, services) for navigation and analysis

## Changes Made

### 1. Endpoint Storage from Dependency Graph

**Problem**: Endpoints were detected in the dependency graph (18 endpoints found) but weren't being tested because they weren't in the database.

**Solution**: Added `_store_dependency_graph_endpoints()` method that:
- Extracts all endpoints from the dependency graph
- Stores them in the database with `discovery_source="codebase_analysis"`
- Includes metadata (folder, auth_required, dependencies, etc.)
- Makes them available for testing

**Location**: `devguardian/backend/engine.py` (line 477)

**When it runs**: After dependency graph is built and if no endpoints were discovered via HTTP probing

### 2. Comprehensive Codebase Structure Extraction

**Problem**: Only route definitions were being indexed, limiting navigation and understanding of the codebase.

**Solution**: Expanded `CodebaseChunker` to extract:
- **Controllers**: View classes, route handlers, API controllers
- **Models**: Data models, schemas, entities
- **Services**: Business logic, utility classes, service layers

**New Methods**:
- `extract_codebase_structure()` - Extracts entire codebase structure
- `_extract_python_structure()` - Extracts Python classes, functions, imports
- `_extract_js_structure()` - Extracts JavaScript/TypeScript classes, functions
- `_extract_java_structure()` - Extracts Java classes, interfaces

**Location**: `devguardian/backend/discovery/codebase_chunker.py`

### 3. Enhanced Semantic Indexing

**Updated**: `SemanticEndpointDiscovery.index_codebase()` now:
- Indexes route definitions (as before)
- **Also indexes entire codebase structure** (controllers, models, services)
- Stores metadata about chunk types, class names, function names, imports
- Enables semantic search across entire codebase

**Location**: `devguardian/backend/discovery/semantic_discovery.py`

## Codebase Structure Patterns

The system now recognizes and indexes:

### Controllers
- Django: `**/views.py`, `**/*view*.py`
- Flask: `**/views.py`, `**/routes.py`
- FastAPI: `**/*router*.py`, `**/api/*.py`
- Express: `**/controllers/**/*.js`, `**/*controller*.js`
- NestJS: `**/*.controller.ts`
- Spring: `**/*Controller.java`
- Rails: `**/*_controller.rb`

### Models
- Django: `**/models.py`
- Flask: `**/models.py`
- FastAPI: `**/models.py`, `**/schemas.py`
- Express: `**/models/**/*.js`
- NestJS: `**/*.entity.ts`, `**/*.model.ts`
- Spring: `**/*Entity.java`, `**/*Model.java`
- Rails: `**/*.rb` (in app/models/)

### Services
- Django: `**/services.py`, `**/utils.py`
- Flask: `**/services.py`
- FastAPI: `**/services.py`
- Express: `**/services/**/*.js`
- NestJS: `**/*.service.ts`
- Spring: `**/*Service.java`
- Rails: `**/*_service.rb`

## Usage

### For Endpoint Testing

Endpoints from the dependency graph are automatically stored in the database and will be:
- Tested during test execution
- Included in schema discovery
- Available for contract checking
- Shown in reports

### For Codebase Navigation

The indexed codebase structure enables:
- **Semantic search** across controllers, models, services
- **Finding related code** (e.g., "user authentication controller")
- **Understanding code relationships** (imports, dependencies)
- **Prompt building** for AI-assisted testing
- **Payload building** by understanding model structures
- **Navigation** to different sections of the codebase

## Example Output

```
INFO - Indexing codebase for semantic endpoint discovery...
INFO - Extracted 18 route chunks
INFO - Extracting full codebase structure (controllers, models, services)...
INFO - Found 25 controller files
INFO - Found 12 model files
INFO - Found 8 service files
INFO - Extracted 156 code structure chunks
INFO - Indexed 234 code chunks from 174 source chunks (18 routes, 156 structure)
INFO - Building dependency graph from codebase structure...
INFO - Built dependency graph from codebase: 18 endpoints, 5 with dependencies
INFO - Storing dependency graph endpoints in database...
INFO - Stored 18 endpoints from dependency graph in database
```

## Benefits

1. **Endpoints are tested** even if HTTP probing fails
2. **Full codebase understanding** for better test generation
3. **Navigation capabilities** to find controllers, models, services
4. **AI-ready** codebase structure for prompt building
5. **Comprehensive analysis** of entire project structure

