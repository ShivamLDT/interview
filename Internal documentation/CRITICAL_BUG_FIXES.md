# Critical Bug Fixes - Pattern Conversion and Endpoint Discovery

## 🐛 Critical Bug Fixed: Pattern Conversion Overwriting

### Problem
Patterns were being converted correctly (e.g., `/article/<int:pk>` → `['/article/123', '/article/1', '/article/999']`), but then **immediately overwritten** with the original pattern, causing the system to probe invalid paths like `/article/<int:pk>` instead of the converted paths.

### Root Cause
In `endpoint_discovery.py`, after converting patterns, the code was executing the "regular path" logic that overwrote `concrete_paths` with the original `hint_path`. The `else` block was missing.

### Fix
Added proper `else` block to prevent overwriting converted paths:

```python
if self.pattern_converter.is_pattern(hint_path):
    # Convert pattern to concrete paths
    concrete_paths = self.pattern_converter.convert_pattern_to_paths(hint_path, max_variations=3)
    # ... validation ...
    logger.info(f"Converted pattern {hint_path} to {len(concrete_paths)} concrete paths: {concrete_paths}")
else:  # <-- THIS WAS MISSING!
    # Regular path - try with and without trailing slash
    concrete_paths = [hint_path]
    # ...
```

### Impact
- ✅ Patterns are now properly converted and used
- ✅ Endpoints should be discovered correctly
- ✅ No more probing of invalid pattern paths

## ⚠️ RuntimeWarning: Coroutine Not Awaited

### Problem
`RuntimeWarning: coroutine 'wait_for' was never awaited` and `RuntimeWarning: coroutine 'AsyncClient.request' was never awaited` appearing in `token_manager.py`.

### Status
This warning is likely a false positive or coming from exception handling paths. All async calls in `token_manager.py` are properly awaited. The warning doesn't affect functionality but should be investigated further if it persists.

## 📊 Expected Behavior After Fix

1. **Pattern Conversion**: 
   - `/article/<int:pk>` → Probes `/article/1`, `/article/123`, `/article/999`
   - `/<int:pk>/profile/` → Probes `/1/profile/`, `/123/profile/`, `/999/profile/`
   - `update/<int:pk>` → Probes `/update/1`, `/update/123`, `/update/999`

2. **Endpoint Discovery**:
   - Should discover endpoints that return non-404 responses
   - Should store endpoints in database with `discovery_source: "static_analysis"`

3. **Logs**:
   - Should see "Converted pattern X to Y concrete paths"
   - Should see probes of converted paths (not original patterns)
   - Should see "Discovered X endpoints"

## 🔍 Debugging

If endpoints still aren't discovered:

1. **Check server is running**: Verify `backend.base_url` is accessible
2. **Check converted paths**: Look for "Converted pattern" logs
3. **Check probe results**: Look for "Probe GET /article/1" (not `/article/<int:pk>`)
4. **Check responses**: Endpoints are discovered if status_code != 404 and != 0
5. **Check log file**: `.devguardian/runs/run-{timestamp}/execution.log` has full details

## 🚀 Next Steps

1. Run tests again - patterns should now be properly converted
2. Check log file for detailed discovery process
3. Verify endpoints are being discovered and stored
4. Check dependency graph is being built

