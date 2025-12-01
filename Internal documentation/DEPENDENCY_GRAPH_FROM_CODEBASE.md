# Dependency Graph Built from Embedded Codebase

## Overview

The dependency graph is now built from the **embedded codebase structure** (route chunks extracted during semantic indexing), not just from discovered endpoints. This ensures the graph reflects the entire codebase architecture even if HTTP probing fails.

## Architecture

### Flow

1. **Codebase Indexing** (during semantic search initialization):
   - `CodebaseChunker` extracts route definitions from codebase
   - Routes are embedded using OpenAI embeddings
   - Stored in ChromaDB vector database

2. **Dependency Graph Building** (right after indexing):
   - Route chunks are analyzed to extract:
     - Endpoint paths and methods
     - Folder/app structure
     - Authentication requirements (from code analysis)
     - Resource types
     - Dependencies between endpoints
   - Graph is built from code structure, not HTTP responses

3. **Graph Persistence**:
   - Saved to `.devguardian/dependency_graph.json`
   - Available even if no endpoints are discovered via HTTP probing

## Implementation Details

### `build_from_codebase()` Method

Located in `devguardian/backend/analysis/dependency_graph.py`:

```python
def build_from_codebase(
    self,
    route_chunks: List[RouteChunk],
    base_url: str = "",
) -> None:
```

**What it does:**
- Takes route chunks from codebase analysis
- Extracts folder/app structure from file paths
- Detects authentication requirements from code content
- Identifies resource types from paths
- Builds dependency relationships:
  - Auth dependencies (endpoints requiring login)
  - Resource dependencies (GET depends on POST)
  - Nested resource dependencies
  - Path-based dependencies

### Integration Points

1. **During Semantic Search Initialization** (`_get_semantic_search_hints`):
   ```python
   # Index codebase
   indexed_count = await semantic_discovery.index_codebase()
   
   # Build dependency graph from codebase
   await self._build_dependency_graph_from_codebase(semantic_discovery)
   ```

2. **After Endpoint Discovery** (fallback):
   ```python
   if endpoints and not self.dependency_graph:
       await self._build_dependency_graph(endpoints)
   elif not self.dependency_graph:
       # Try to build from codebase if available
       await self._build_dependency_graph_from_codebase_if_available()
   ```

## Benefits

1. **Framework-Independent**: Works with any framework (Django, Flask, FastAPI, Express, etc.)
2. **No HTTP Required**: Graph is built from code structure, not HTTP responses
3. **Complete Coverage**: Reflects entire codebase, not just discovered endpoints
4. **Early Availability**: Graph is available immediately after indexing
5. **Code-Aware**: Analyzes actual code to detect auth requirements, resource types, etc.

## Graph Structure

The dependency graph includes:

- **Nodes**: Endpoints with:
  - Method and path
  - Folder/app location
  - Authentication requirements
  - Resource type
  - Dependencies and dependents

- **Relationships**:
  - Auth dependencies (protected endpoints → login endpoints)
  - Resource dependencies (GET /users/{id} → POST /users)
  - Nested dependencies (child resources → parent resources)

- **Folder Organization**: Endpoints grouped by app/folder for better organization

## Usage

The dependency graph is automatically built when:
1. Semantic search is initialized (if OpenAI API key is available)
2. Codebase is indexed for embeddings
3. Route chunks are extracted

The graph is saved to `.devguardian/dependency_graph.json` and can be:
- Used for test execution ordering
- Displayed in reports
- Analyzed for endpoint relationships
- Used to discover related endpoints

## Example Output

```
INFO - Building dependency graph from embedded codebase structure...
INFO - Building dependency graph from 18 route chunks in codebase
INFO - Built dependency graph from codebase: 18 nodes, 5 with dependencies
INFO - Graph spans 3 folders/apps: users, posts, auth
INFO - Dependency graph saved to .devguardian/dependency_graph.json
```

