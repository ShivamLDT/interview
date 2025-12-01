# Semantic Endpoint Discovery Architecture

## Overview

DevGuardian now uses a **hybrid multi-strategy approach** for endpoint discovery that combines:
1. **Static Analysis** (framework-specific parsers)
2. **Semantic Search** (vector embeddings + similarity search)
3. **Pattern-Based Discovery** (from example endpoints)
4. **HTTP Probing** (validation and discovery)

## Architecture Components

### 1. Semantic Discovery Module (`semantic_discovery.py`)

**Purpose**: Framework-independent endpoint discovery using semantic search.

**Key Features**:
- Uses OpenAI `text-embedding-3-small` for embeddings
- ChromaDB for vector storage (free, local, persistent)
- LangChain for integration
- Similarity search to find endpoints by meaning, not just syntax

**Components**:
- `SemanticEndpointDiscovery`: Main discovery class
- `DiscoveredEndpoint`: Data class for discovered endpoints

**Storage**:
- Vector DB: `.devguardian/vector_db/` (ChromaDB)
- Embeddings: Stored in ChromaDB collection "endpoint_discovery"
- Indexed chunks: Route definitions from codebase

### 2. Codebase Chunker (`codebase_chunker.py`)

**Purpose**: Extracts route definitions from codebase for indexing.

**Supported Frameworks**:
- **Python**: Django, Flask, FastAPI
- **JavaScript/TypeScript**: Express, NestJS
- **Java**: Spring Boot
- **Go**: Gin, Echo
- **Ruby**: Rails

**Extraction Methods**:
- **Django**: Parses `urls.py` files using AST
- **Flask**: Finds `@app.route()` decorators
- **FastAPI**: Finds `@app.get()`, `@app.post()`, etc.
- **Express**: Regex patterns for `app.get()`, `router.get()`
- **Spring**: Finds `@GetMapping`, `@PostMapping` annotations
- **Go**: Finds `router.GET()`, `router.POST()` patterns
- **Rails**: Finds `get`, `post` route definitions

**Output**: `RouteChunk` objects with:
- Code content
- Route path
- HTTP method
- File location
- Framework type

### 3. Dependency Graph (`dependency_graph.py`)

**Purpose**: Maps relationships between endpoints.

**Storage**:
- **File**: `.devguardian/dependency_graph.json`
- **Format**: JSON with nodes, dependencies, and folder graphs
- **Persistence**: Saved after discovery, loaded on startup

**Graph Structure**:
```json
{
  "nodes": {
    "GET|/api/users": {
      "method": "GET",
      "path": "/api/users",
      "dependencies": ["POST|/api/login"],
      "dependents": ["GET|/api/users/{id}"]
    }
  },
  "reverse_dependencies": {...},
  "folder_graphs": {...}
}
```

**Uses**:
- Test ordering (test dependencies before dependents)
- Related endpoint discovery
- Impact analysis

### 4. Database Schema Updates

**Endpoint Model** (`models.py`):
- Added `discovery_source`: `static_analysis`, `semantic_search`, `http_probing`, `pattern_based`, `documentation`
- Added `discovery_metadata`: JSON with confidence, source_file, context, etc.

**Repository** (`endpoint_repo.py`):
- Updated `create()` and `get_or_create()` to accept `discovery_source` and `discovery_metadata`
- Endpoints are stored with their discovery source for reporting

## Discovery Flow

```
┌─────────────────────────────────────┐
│  1. Check Existing Endpoints        │
│     (Avoid re-searching)            │
└──────────────┬──────────────────────┘
               │
       ┌───────┴────────┐
       │                 │
    Found            Not Found
       │                 │
       ▼                 ▼
┌─────────────┐   ┌──────────────────┐
│ Return      │   │ 2. Get Hints     │
│ Existing    │   │    from Multiple │
│ Endpoints   │   │    Sources       │
└─────────────┘   └────────┬─────────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
              ▼            ▼            ▼
    ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
    │ Static      │ │ Semantic    │ │ Pattern    │
    │ Analysis    │ │ Search      │ │ Based      │
    └──────┬──────┘ └──────┬──────┘ └──────┬─────┘
           │                │                │
           └────────────────┼────────────────┘
                            │
                            ▼
                  ┌──────────────────┐
                  │ 3. HTTP Probing   │
                  │    (Validation)   │
                  └─────────┬─────────┘
                            │
                            ▼
                  ┌──────────────────┐
                  │ 4. Store in DB    │
                  │    (with source)  │
                  └─────────┬─────────┘
                            │
                            ▼
                  ┌──────────────────┐
                  │ 5. Build          │
                  │    Dependency     │
                  │    Graph          │
                  └───────────────────┘
```

## Discovery Strategies

### Strategy 1: Static Analysis
- **When**: Framework is supported (Django, Flask, FastAPI, etc.)
- **How**: AST parsing of route files
- **Source**: `static_analysis`
- **Speed**: Fast
- **Accuracy**: High (exact matches)

### Strategy 2: Semantic Search
- **When**: Always (if OpenAI API key available)
- **How**: Vector similarity search on indexed codebase
- **Source**: `semantic_search`
- **Speed**: Medium (requires indexing first)
- **Accuracy**: High (finds by meaning)
- **Framework-Independent**: ✅ Yes

### Strategy 3: Pattern-Based
- **When**: Framework not supported or examples provided
- **How**: Pattern analysis from example endpoints
- **Source**: `pattern_based`
- **Speed**: Fast
- **Accuracy**: Medium (depends on examples)
- **Framework-Independent**: ✅ Yes

### Strategy 4: HTTP Probing
- **When**: Always (final validation)
- **How**: HTTP requests to candidate endpoints
- **Source**: `http_probing`
- **Speed**: Slow (network I/O)
- **Accuracy**: High (validates existence)

## Vector Database (ChromaDB)

**Location**: `.devguardian/vector_db/`

**Collection**: `endpoint_discovery`

**Embeddings**:
- Model: `text-embedding-3-small` (OpenAI)
- Dimensions: 1536
- Cost: ~$0.02 per 1M tokens

**Indexing**:
- Chunks: Route definitions from codebase
- Chunk size: 1000 characters
- Overlap: 200 characters
- Metadata: file_path, framework, route_path, http_method, line numbers

**Search**:
- Query: Natural language (e.g., "user authentication endpoints")
- Top K: 50-100 results
- Min confidence: 0.3 (configurable)

## Dependency Graph Storage

**Location**: `.devguardian/dependency_graph.json`

**Structure**:
```json
{
  "nodes": {
    "METHOD|PATH": {
      "method": "GET",
      "path": "/api/users",
      "dependencies": ["POST|/api/login"],
      "dependents": ["GET|/api/users/{id}"],
      "auth_required": false,
      "creates_resource": false,
      "resource_type": "user"
    }
  },
  "reverse_dependencies": {...},
  "folder_graphs": {...}
}
```

**Persistence**:
- Saved after endpoint discovery
- Loaded on startup (if exists)
- Used for test ordering and related endpoint discovery

## Integration Points

### Backend Engine (`engine.py`)

1. **`discover_endpoints()`**:
   - Checks for existing endpoints (avoids re-searching)
   - Gets hints from all sources
   - Probes endpoints via HTTP
   - Stores with discovery source

2. **`_get_static_analysis_hints()`**:
   - Calls static analysis
   - Calls semantic search
   - Calls pattern-based discovery
   - Returns combined hints

3. **`_get_semantic_search_hints()`**:
   - Initializes semantic discovery
   - Indexes codebase (if needed)
   - Performs semantic search
   - Returns discovered endpoints

4. **`_build_dependency_graph()`**:
   - Builds graph from discovered endpoints
   - Saves to JSON file
   - Used for test ordering

### Endpoint Discovery (`endpoint_discovery.py`)

- Accepts hints from all sources
- Probes endpoints via HTTP
- Stores with `discovery_source` and `discovery_metadata`

### Reports (`html_reporter.py`, `markdown_reporter.py`)

- Shows discovery source breakdown
- Displays endpoints by source
- Shows dependency graph statistics

## Configuration

### Required

1. **OpenAI API Key**:
   ```yaml
   ai:
     openai_api_key: "sk-..."
   ```
   Or set `OPENAI_API_KEY` environment variable.

2. **Dependencies**:
   ```bash
   pip install langchain langchain-openai langchain-community chromadb
   ```

### Optional

1. **Force Reindex**:
   ```python
   await semantic_discovery.index_codebase(force_reindex=True)
   ```

2. **Search Parameters**:
   ```python
   discovered = await semantic_discovery.discover_endpoints(
       query="user management endpoints",
       top_k=100,
       min_confidence=0.3,
   )
   ```

## Benefits

1. **Framework Independence**: Works for any framework, even custom ones
2. **No Re-Searching**: Endpoints stored in DB, checked before discovery
3. **Semantic Understanding**: Finds endpoints by meaning, not just syntax
4. **Dependency Awareness**: Graph helps discover related endpoints
5. **Comprehensive**: Multiple strategies ensure nothing is missed
6. **Fast**: Caching and indexing reduce redundant work

## Performance

- **Indexing**: ~1-5 seconds for typical codebase (one-time)
- **Search**: ~100-500ms per query
- **Storage**: ~1-10MB for typical codebase (ChromaDB)
- **Cost**: ~$0.01-0.10 per discovery run (OpenAI embeddings)

## Future Enhancements

1. **Incremental Indexing**: Only index changed files
2. **Multi-Query Search**: Multiple queries for better coverage
3. **GraphQL Support**: Semantic search for GraphQL schemas
4. **Custom Embeddings**: Support for local models (e.g., sentence-transformers)
5. **Caching**: Cache embeddings to reduce API calls

