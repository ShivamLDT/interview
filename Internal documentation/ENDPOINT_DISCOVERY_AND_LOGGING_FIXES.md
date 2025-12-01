# Endpoint Discovery and Logging Fixes

## Issues Fixed

### 1. Pattern Conversion Issues

**Problem**: Django URL patterns like `update/<int:pk>` and `like/<int:pk>` were being probed directly, causing timeouts. Some paths were malformed (e.g., `PUT <int:pk>/1`).

**Solution**: 
- Improved `URLPatternConverter` to handle edge cases:
  - Patterns at the start of paths
  - Multiple patterns in one path
  - Invalid/malformed patterns
- Added validation to skip invalid paths
- Better pattern replacement logic using reverse iteration

### 2. Endpoints Being Lost

**Problem**: Endpoints were discovered (18 initially) but then 0 endpoints were found at the end.

**Solution**:
- Added detailed logging to track endpoint discovery through the entire pipeline
- Added verification step after storage
- Added diagnostic logging when no endpoints are discovered
- Improved error handling in storage logic

### 3. File Logging

**Problem**: Terminal logs were truncated and not saved for later review.

**Solution**:
- Added `setup_file_logging()` function in `logger.py`
- Automatically creates log file in `.devguardian/runs/run-{timestamp}/execution.log`
- All logs (DEBUG, INFO, WARNING, ERROR) are saved to file
- Log file path is logged at the start of execution

## Files Changed

1. **`devguardian/utils/logger.py`**
   - Added `setup_file_logging()` function
   - File handler captures all log levels
   - Logs saved to `.devguardian/runs/run-{timestamp}/execution.log`

2. **`devguardian/core/orchestrator.py`**
   - Automatically sets up file logging when creating run directory
   - Log file path is logged for user reference

3. **`devguardian/backend/discovery/url_pattern_converter.py`**
   - Improved pattern conversion logic
   - Better handling of edge cases (patterns at start, multiple patterns)
   - Validation to skip invalid paths
   - Returns empty list if conversion fails

4. **`devguardian/backend/discovery/endpoint_discovery.py`**
   - Better logging for pattern conversion
   - Diagnostic logging when no endpoints discovered
   - Verification step after storage
   - More detailed endpoint discovery logging

## How to Use

### View Logs

After running `devguardian test`, check the log file:
```
.devguardian/runs/run-{timestamp}/execution.log
```

This file contains:
- All log messages (DEBUG, INFO, WARNING, ERROR)
- Pattern conversion details
- Endpoint discovery progress
- HTTP probe results
- Storage verification

### Pattern Conversion

The system now:
1. Detects URL patterns in static analysis hints
2. Converts them to concrete paths (e.g., `update/<int:pk>` → `update/1`, `update/123`)
3. Probes the concrete paths
4. Logs conversion details

### Endpoint Discovery Tracking

The logs now show:
- How many static hints were found
- Which patterns were converted
- Which endpoints were discovered
- Which endpoints were stored
- Verification of stored endpoints

## Expected Behavior

After these fixes:
1. ✅ Patterns are properly converted before probing
2. ✅ All logs are saved to file for review
3. ✅ Better diagnostics when endpoints aren't discovered
4. ✅ Endpoints are tracked through the entire pipeline
5. ✅ Dependency graph is built after endpoint discovery

## Troubleshooting

If endpoints still aren't discovered:

1. **Check the log file** (`.devguardian/runs/run-{timestamp}/execution.log`):
   - Look for "Converted pattern" messages
   - Check for "Endpoint candidate found" messages
   - Verify "Stored endpoint" messages

2. **Check server connection**:
   - Verify server is running
   - Check base_url in config
   - Look for connection errors in logs

3. **Check pattern conversion**:
   - Look for "Failed to convert pattern" warnings
   - Verify patterns are being detected correctly
   - Check if converted paths are valid

4. **Check HTTP responses**:
   - All responses with status_code != 404 and != 0 are considered valid
   - Timeouts (status_code=0) are filtered out
   - Check if server is responding to probes

