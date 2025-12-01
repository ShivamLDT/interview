# Backend Endpoint Dependency Graph

## Current Status

**No, we are NOT currently building a dependency graph for backend endpoints at the beginning.**

We do have a dependency graph for **frontend components** (`devguardian/frontend/analysis/dependency_graph.py`), but not for backend API endpoints.

## Why We Need It

A dependency graph for backend endpoints would enable:

1. **Test Ordering**: Test authentication endpoints before protected endpoints
2. **Relationship Mapping**: Understand which endpoints depend on others (e.g., POST /users depends on authentication)
3. **Impact Analysis**: See which tests break when an endpoint changes
4. **Smart Discovery**: Discover related endpoints based on dependencies
5. **Sequential Testing**: Test endpoints in the correct order (create before read, login before protected)

## What It Would Look Like

```python
# Example dependency graph structure
{
    "POST /login": [],  # No dependencies
    "GET /profile": ["POST /login"],  # Depends on login
    "POST /users": ["POST /login"],  # Depends on login
    "GET /users/{id}": ["POST /users"],  # Depends on user creation
    "PUT /users/{id}": ["POST /users", "POST /login"],  # Multiple dependencies
}
```

## Implementation Plan

### Phase 1: Basic Dependency Detection
- Detect authentication dependencies (endpoints that return 401/403)
- Detect resource dependencies (GET /users/{id} depends on POST /users)
- Detect path parameter dependencies (endpoints with {id} depend on creation endpoints)

### Phase 2: Static Analysis Integration
- Parse URL patterns to detect relationships
- Analyze response schemas to find resource IDs
- Map path parameters to creation endpoints

### Phase 3: Runtime Discovery
- Track which endpoints create resources used by others
- Monitor response headers for resource locations
- Build graph from actual API calls during testing

### Phase 4: Test Ordering
- Topological sort of endpoints for test execution
- Group independent endpoints for parallel execution
- Ensure dependencies are tested before dependents

## Files to Create

1. `devguardian/backend/analysis/dependency_graph.py` - Main dependency graph builder
2. `devguardian/backend/analysis/endpoint_analyzer.py` - Analyzes endpoints for dependencies
3. `devguardian/backend/testing/test_planner.py` - Plans test execution order based on graph

## Integration Points

- **Endpoint Discovery**: Build graph during discovery phase
- **Test Runner**: Use graph to order test execution
- **Schema Discovery**: Use graph to understand relationships
- **Contract Checking**: Use graph for impact analysis

## Example Usage

```python
# Build dependency graph
graph = EndpointDependencyGraph()
await graph.build_from_endpoints(endpoints)

# Get test order (topological sort)
test_order = graph.get_execution_order()
# Returns: ["POST /login", "POST /users", "GET /users/{id}", ...]

# Get dependents of an endpoint
dependents = graph.get_dependents("POST /users")
# Returns: ["GET /users/{id}", "PUT /users/{id}", "DELETE /users/{id}"]

# Check if endpoint has dependencies
has_deps = graph.has_dependencies("GET /profile")
# Returns: True (depends on POST /login)
```

## Benefits

1. **Faster Test Execution**: Test endpoints in parallel when possible
2. **Better Error Messages**: Know which dependency failed
3. **Smarter Discovery**: Discover endpoints based on dependencies
4. **Impact Analysis**: Understand breaking changes better
5. **Documentation**: Visualize API relationships

