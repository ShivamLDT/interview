# Codebase Analysis Architecture - Pattern-Independent Approach

## Overview

The system now analyzes the **entire codebase** by examining actual code structure and relationships, **not file naming conventions**. This allows it to work with any project structure and reverse engineer the architecture.

## Key Principle

**"Analyze code, not conventions"** - Instead of looking for specific file patterns like `urls.py` or `*Controller.java`, the system:
1. Scans ALL code files in the project
2. Analyzes code content to understand structure
3. Maps endpoints to handlers by analyzing code relationships
4. Builds dependency graph from actual code connections

## Architecture

### 1. Entire Codebase Scanning

**Before**: Looked for specific file patterns
```python
# OLD: Only specific files
ROUTE_FILE_PATTERNS = {
    "django": ["**/urls.py", "**/views.py"],
    "express": ["**/routes/**/*.js"],
    ...
}
```

**Now**: Scans ALL code files
```python
# NEW: All code files
CODE_EXTENSIONS = {
    "python": [".py"],
    "javascript": [".js", ".jsx"],
    "typescript": [".ts", ".tsx"],
    "java": [".java"],
    "go": [".go"],
    "ruby": [".rb"],
    ...
}

# Excludes only build/cache directories
EXCLUDE_DIRS = {
    "__pycache__", ".git", "node_modules", "venv", ...
}
```

### 2. Code Content Analysis (Not File Names)

**Chunk Type Detection**:
- Analyzes code content to detect if it's a route, controller, model, service
- Uses AST parsing to understand code structure
- Detects patterns like `@app.route`, `urlpatterns`, `@GetMapping`, etc.

**Example**:
```python
# Detects route by code content, not file name
if '@app.route' in content or 'urlpatterns' in content:
    chunk_type = "route"
elif 'class.*view' in content or 'def.*view' in content:
    chunk_type = "controller"
```

### 3. Endpoint-to-Handler Mapping

**How it works**:
1. Extract route definitions from code (any file)
2. Analyze route code to find handler function/class name
3. Search entire codebase for that handler
4. Map endpoint to handler by analyzing code relationships

**Example**:
```python
# Django: path('users/', views.list_users)
# Extracts: handler_name = "list_users"
# Finds: views.py -> def list_users(...)
# Maps: GET /users/ -> list_users() in views.py
```

### 4. Relationship Building from Code

**Imports Analysis**:
- Extracts all imports from each file
- Builds import graph showing module dependencies
- Maps endpoints to their imported modules

**Function Call Analysis**:
- Tracks function calls within handlers
- Understands which functions/classes are used
- Builds dependency relationships

**Example**:
```python
# Handler imports User model
# Handler calls UserService.get_user()
# System understands: Endpoint depends on UserService
# System maps: Endpoint -> Handler -> UserService -> User model
```

## Implementation Details

### Codebase Chunker (`codebase_chunker.py`)

**Methods**:
- `_get_all_code_files()` - Scans entire codebase (all code files)
- `_should_exclude_file()` - Excludes only build/cache directories
- `_detect_chunk_type_from_content()` - Detects type by code analysis
- `extract_route_chunks()` - Extracts routes from ALL files
- `extract_codebase_structure()` - Extracts entire codebase structure

**Key Features**:
- No file pattern restrictions
- AST parsing for Python (accurate structure extraction)
- Regex parsing for JS/TS/Java (function/class extraction)
- Import tracking for relationship building

### Dependency Graph (`dependency_graph.py`)

**Methods**:
- `build_from_codebase()` - Builds graph from code analysis
- `_extract_handler_from_route_code()` - Maps routes to handlers
- `_build_code_relationships()` - Builds relationships from code
- `_detect_dependencies_from_code()` - Detects dependencies from imports/calls

**Key Features**:
- Maps endpoints to handler functions/classes
- Tracks imports to understand dependencies
- Analyzes function calls to build relationships
- Stores handler info in endpoint nodes

## Benefits

1. **Framework-Independent**: Works with any structure
2. **Convention-Agnostic**: Doesn't rely on naming conventions
3. **Complete Coverage**: Analyzes entire codebase
4. **Accurate Mapping**: Maps endpoints to actual handlers
5. **Relationship Understanding**: Understands code dependencies
6. **Architecture Reverse Engineering**: Can understand any project structure

## Example Flow

```
1. Scan entire codebase
   → Found 500 code files

2. Analyze each file
   → Detected 18 route definitions (in various files)
   → Detected 45 controller classes
   → Detected 32 model classes
   → Detected 28 service classes

3. Map endpoints to handlers
   → GET /users/ → list_users() in app/users/views.py
   → POST /users/ → create_user() in app/users/views.py
   → GET /users/<id>/ → get_user() in app/users/views.py

4. Build relationships
   → list_users() imports User model
   → list_users() calls UserService.get_all()
   → UserService imports User model
   → Maps: /users/ → UserService → User model

5. Build dependency graph
   → 18 endpoints
   → 45 handlers mapped
   → 156 code relationships
   → Complete architecture understanding
```

## Use Cases

1. **Find Controllers**: Search for "user authentication controller" → finds actual handler
2. **Understand Payloads**: Find model classes to understand request/response structures
3. **Navigate Codebase**: Understand which files are related to which endpoints
4. **Build Prompts**: Use code structure for AI-assisted test generation
5. **Reverse Engineer**: Understand architecture of any project, regardless of conventions

## Output

The dependency graph now includes:
- Endpoint → Handler function/class mapping
- Handler → File location
- Handler → Imports (dependencies)
- Handler → Function calls (relationships)
- Complete codebase structure for navigation

