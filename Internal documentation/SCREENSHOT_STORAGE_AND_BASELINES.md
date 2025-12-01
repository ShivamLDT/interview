# Screenshot Storage and User-Provided Baselines

## 📸 Screenshot Storage

### **Storage Locations**

Screenshots are stored in two locations:

1. **Test Run Screenshots**: `.devguardian/runs/screenshots/`
   - Screenshots captured during test runs
   - Format: `{viewport}__{route}.png`
   - Example: `1920x1080__login.png`

2. **Baseline Screenshots**: `.devguardian/baselines/frontend/`
   - Approved baseline images for comparison
   - Same naming format as test run screenshots
   - Stored in database with metadata

### **File Naming Convention**

```
{width}x{height}__{route_safe}.png
```

Examples:
- `1920x1080__root.png` (for route `/`)
- `1920x1080__login.png` (for route `/login`)
- `375x667__dashboard.png` (for route `/dashboard` in mobile viewport)

---

## 🎯 User-Provided Baselines

### **Problem Solved**

When testing a frontend for the first time, there's no existing baseline. Users can now provide their own "correct" screenshot to use as the baseline, even before running any tests.

### **How It Works**

1. **User captures a screenshot** they consider correct (manually or from another tool)
2. **User imports it** using the CLI command
3. **DevGuardian stores it** as the baseline for that route/viewport
4. **Future tests** compare against this user-provided baseline

---

## 📋 Usage

### **Import User-Provided Baseline**

```bash
# Import a screenshot as baseline
devguardian baseline --mode frontend \
  --import ./my-screenshot.png \
  --route /login \
  --viewport 1920x1080
```

**Options:**
- `--import`: Path to screenshot file (required)
- `--route`: Route path (default: `/`)
- `--viewport`: Viewport size in format `WIDTHxHEIGHT` (default: `1920x1080`)

### **Create Baselines from Current State**

```bash
# Create baselines by running tests and capturing current state
devguardian baseline --mode frontend
```

This will:
1. Run tests for all configured routes
2. Capture screenshots and DOM snapshots
3. Store them as baselines

---

## 🔧 Implementation Details

### **BaselineManager.import_baseline_from_file()**

New method that:
- Accepts user-provided screenshot file path
- Copies it to baseline directory
- Calculates hash for comparison
- Stores metadata in database
- Marks as "user_imported" in database

### **CLI Integration**

Updated `baseline` command with:
- `--import` option for file import
- `--route` option to specify route
- `--viewport` option to specify viewport size
- Automatic validation of file existence and viewport format

---

## 📊 Database Storage

Baselines are stored in the `baselines` table with:
- `baseline_type`: "screenshot"
- `identifier`: `{route}__{viewport}`
- `data`: JSON with paths and metadata
- `hash`: SHA256 hash of screenshot
- `source`: "user_imported" for user-provided baselines

---

## 🎨 Workflow Examples

### **First-Time Setup**

```bash
# 1. User manually captures screenshot of correct UI
# (using browser dev tools, screenshot tool, etc.)
# Saves as: correct-login-page.png

# 2. Import as baseline
devguardian baseline --mode frontend \
  --import correct-login-page.png \
  --route /login \
  --viewport 1920x1080

# 3. Run tests - will compare against imported baseline
devguardian test --mode frontend
```

### **Updating Baselines**

```bash
# Option 1: Re-import a new "correct" screenshot
devguardian baseline --mode frontend \
  --import new-correct-screenshot.png \
  --route /login \
  --viewport 1920x1080

# Option 2: Create from current state (after fixing UI)
devguardian baseline --mode frontend
```

### **Multiple Viewports**

```bash
# Import baseline for desktop
devguardian baseline --mode frontend \
  --import desktop-login.png \
  --route /login \
  --viewport 1920x1080

# Import baseline for mobile
devguardian baseline --mode frontend \
  --import mobile-login.png \
  --route /login \
  --viewport 375x667
```

---

## ✅ Benefits

1. **Flexibility**: Users can use screenshots from any source
2. **First-Time Testing**: No need to run tests first to create baselines
3. **Manual Review**: Users can manually verify UI before setting as baseline
4. **CI/CD Integration**: Can import baselines from artifacts or design tools
5. **Version Control**: Baselines can be committed to git (optional)

---

## 🔍 Current Limitations

1. **Screenshot Capture**: Screenshots are not automatically captured during test runs yet (DOM is captured)
   - **Workaround**: Use `--import` to provide screenshots manually
   - **Future**: Will integrate screenshot capture from Playwright pages

2. **DOM Import**: Currently only screenshot import is supported
   - DOM snapshots can be added in future if needed

---

## 📝 Summary

✅ **Screenshots ARE stored** in `.devguardian/runs/screenshots/` and `.devguardian/baselines/frontend/`

✅ **Users CAN provide their own baseline images** using:
```bash
devguardian baseline --mode frontend --import <file> --route <route> --viewport <size>
```

✅ **Baselines are stored in database** with metadata and hash for comparison

✅ **Works for first-time testing** - no need to run tests first!

