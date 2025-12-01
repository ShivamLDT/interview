# Endpoint Discovery Fixes

## Issues Fixed

### 1. URL Pattern Conversion
**Problem**: Django URL patterns like `<int:pk>`, `article/<int:pk>`, etc. were being probed directly as HTTP paths, causing all probes to timeout.

**Fix**: 
- Added pattern detection and conversion in the "smart probing" section
- Patterns are now converted to concrete paths (e.g., `article/<int:pk>` → `article/1`, `article/123`)
- Patterns are filtered out before being added to the probe list

**Files Changed**:
- `devguardian/backend/discovery/endpoint_discovery.py` (lines 387-403)

### 2. Timeout Log Messages
**Problem**: Log messages said "timed out after 10 seconds" but actual timeout was 15 seconds.

**Fix**: Updated log messages to reflect the actual timeout value (15 seconds).

**Files Changed**:
- `devguardian/backend/discovery/endpoint_discovery.py` (lines 322, 427)

### 3. Dependency Graph Not Generated
**Problem**: Dependency graph is only built when endpoints are discovered. Since 0 endpoints were found, no graph was created.

**Status**: This is expected behavior - the graph will be created once endpoints are successfully discovered.

## How Pattern Conversion Works

1. **Pattern Detection**: Checks if a path contains Django patterns (`<int:pk>`, `<str:slug>`, etc.), REST patterns (`{id}`), or Express patterns (`:id`)

2. **Pattern Conversion**: Converts patterns to concrete paths:
   - `<int:pk>` → `1`, `123`, `999`
   - `<str:slug>` → `test`, `test-slug`
   - `<uuid:id>` → `123e4567-e89b-12d3-a456-426614174000`

3. **Validation**: Ensures converted paths don't still contain patterns before probing

## Testing

After these fixes, you should see:
1. Patterns being converted: `INFO - Converted pattern article/<int:pk> to 3 concrete paths: ['/article/1', '/article/123', '/article/999']`
2. Successful endpoint discoveries instead of timeouts
3. Dependency graph being built once endpoints are found

## Next Steps

If endpoints are still not being discovered:
1. Verify the Django server is running and accessible
2. Check that the base URL in `devguardian.yaml` is correct
3. Verify that the endpoints actually exist and are accessible
4. Check server logs for any errors or blocked requests
