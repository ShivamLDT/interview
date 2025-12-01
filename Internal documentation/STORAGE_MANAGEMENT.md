# Storage Management for Screenshots

## 🎯 Problem Addressed

**Yes, we ARE storing actual PNG image files**, which can take significant space:
- Each screenshot: **~200KB - 2MB** (depending on viewport size and content)
- Multiple routes × multiple viewports = **many screenshots per test run**
- Without cleanup: **storage grows indefinitely** with each test run

## ✅ Solution Implemented

### **1. Timestamped Run Directories**

Each test run now creates a timestamped directory:
```
.devguardian/runs/
  ├── run-2025-01-15_10-30-45/
  │   ├── screenshots/
  │   └── dom_snapshots/
  ├── run-2025-01-15_11-15-20/
  │   ├── screenshots/
  │   └── dom_snapshots/
  └── ...
```

**Benefits:**
- Easy to identify and manage individual test runs
- Can selectively delete old runs
- Better organization

### **2. Automatic Cleanup**

Cleanup runs automatically after each test execution (if enabled).

**Retention Policies:**
- **Keep last N runs**: Default keeps last 5 runs
- **Keep for N days**: Optional time-based retention
- **Keep failed only**: Only keep screenshots for failed/regression tests

### **3. Configurable Retention**

Added `StorageRetentionConfig` to control cleanup behavior:

```yaml
frontend:
  storage_retention:
    keep_last_n_runs: 5          # Keep last 5 test runs
    keep_days: 7                  # Keep runs for 7 days (optional)
    keep_failed_only: false       # Keep all screenshots or only failed
    auto_cleanup: true            # Auto-cleanup after tests
```

## 📊 Storage Scenarios

### **Scenario 1: Default (Keep Last 5 Runs)**

```yaml
storage_retention:
  keep_last_n_runs: 5
  auto_cleanup: true
```

**Result:**
- After 6th test run, oldest run directory is deleted
- Always maintains last 5 runs for comparison
- **Storage**: ~5 runs × screenshots = manageable

### **Scenario 2: Time-Based (Keep 7 Days)**

```yaml
storage_retention:
  keep_days: 7
  auto_cleanup: true
```

**Result:**
- Runs older than 7 days are automatically deleted
- Good for CI/CD where you want recent history
- **Storage**: Varies by test frequency

### **Scenario 3: Failed Tests Only**

```yaml
storage_retention:
  keep_failed_only: true
  auto_cleanup: true
```

**Result:**
- Only screenshots for failed/regression tests are kept
- Successful test screenshots are deleted immediately
- **Storage**: Minimal - only failures saved

### **Scenario 4: Manual Cleanup (Disabled)**

```yaml
storage_retention:
  auto_cleanup: false
```

**Result:**
- No automatic cleanup
- User manually manages storage
- Can use CLI commands for cleanup (future)

## 🔧 Implementation Details

### **CleanupManager**

New class that handles:
- **`cleanup_old_runs()`**: Deletes old run directories based on retention policy
- **`cleanup_screenshots()`**: Optionally keeps only failed test screenshots
- **`get_storage_stats()`**: Reports storage usage

### **Automatic Cleanup**

Runs automatically after test execution:
```python
# In FrontendEngine.run_tests()
if self.config.frontend.storage_retention.auto_cleanup:
    await self._cleanup_old_runs(visual_results)
```

## 📈 Storage Estimates

### **Per Test Run:**
- **10 routes** × **2 viewports** = **20 screenshots**
- **Average screenshot size**: ~500KB
- **Total per run**: ~10MB

### **With Default Retention (5 runs):**
- **Total storage**: ~50MB (5 runs × 10MB)
- **Manageable** for most projects

### **With Failed-Only Mode:**
- **If 10% failure rate**: ~1MB per run
- **Much more efficient** for large test suites

## 🎛️ Configuration Examples

### **Conservative (Keep More)**
```yaml
frontend:
  storage_retention:
    keep_last_n_runs: 10
    keep_days: 14
    keep_failed_only: false
    auto_cleanup: true
```

### **Aggressive (Minimal Storage)**
```yaml
frontend:
  storage_retention:
    keep_last_n_runs: 2
    keep_failed_only: true
    auto_cleanup: true
```

### **CI/CD Friendly**
```yaml
frontend:
  storage_retention:
    keep_days: 3
    keep_failed_only: true
    auto_cleanup: true
```

## 🔍 What's Stored

### **Baselines** (`.devguardian/baselines/frontend/`)
- **Kept permanently** (not cleaned up)
- One per route/viewport combination
- Small, fixed size

### **Test Runs** (`.devguardian/runs/run-*/`)
- **Cleaned up automatically** based on retention policy
- Contains screenshots and DOM snapshots
- Can grow large without cleanup

## ✅ Benefits

1. **Automatic Management**: No manual intervention needed
2. **Configurable**: Adjust retention based on needs
3. **Space Efficient**: Failed-only mode saves significant space
4. **Organized**: Timestamped directories for easy navigation
5. **Flexible**: Multiple retention strategies available

## 🚀 Future Enhancements

Potential improvements:
- **Compression**: Compress old screenshots to save space
- **Cloud Storage**: Move old runs to S3/cloud storage
- **CLI Commands**: Manual cleanup commands (`devguardian cleanup`)
- **Storage Quotas**: Hard limits with warnings
- **Screenshot Optimization**: Reduce quality for old screenshots

---

## 📝 Summary

✅ **Screenshots ARE stored as PNG files** (can be large)

✅ **Automatic cleanup implemented** to prevent storage bloat

✅ **Configurable retention policies**:
- Keep last N runs
- Keep for N days
- Keep failed tests only

✅ **Timestamped run directories** for better organization

✅ **Default keeps last 5 runs** - manageable storage footprint

**Storage is now managed automatically! 🎉**

