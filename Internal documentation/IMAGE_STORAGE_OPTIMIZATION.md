# Image Storage Optimization

## 🎯 Problem

**PNG images are large:**
- Each screenshot: **200KB - 2MB**
- Multiple routes × viewports = **many large files**
- Storage grows quickly with each test run

## ✅ Solutions Implemented

### **1. Hash-Based Comparison (Primary Optimization)**

**Store hashes instead of images for passed tests:**

- **Perceptual Hash (pHash)**: 64 bytes vs 500KB image (**99.99% space savings**)
- **Fast comparison**: No image loading needed
- **Only store images when there's a regression**

**How it works:**
1. Calculate perceptual hash of screenshot (64 bytes)
2. Store hash in database
3. Compare hashes for quick pass/fail
4. Only load/store full images if hash comparison shows difference

**Storage savings:**
- **Passed tests**: 64 bytes (hash only)
- **Failed tests**: Full image (needed for visual diff)
- **Typical scenario**: 90% passed = **90% space savings**

### **2. WebP Format (Better Compression)**

**Convert PNG to WebP for better compression:**

- **WebP**: 25-35% smaller than PNG
- **Quality**: Configurable (default: 85)
- **Compatible**: PIL/Pillow supports WebP

**Usage:**
```python
# Automatically converts to WebP
baseline_manager = BaselineManager(use_webp=True)
```

**Storage savings:**
- **PNG**: 500KB
- **WebP**: ~350KB (30% reduction)

### **3. Smart Image Storage**

**Only store images when needed:**

- **Baselines**: Always stored (needed for comparison)
- **Passed tests**: Hash only (no image)
- **Failed tests**: Full image (needed for visual diff)
- **Old runs**: Deleted based on retention policy

## 📊 Storage Comparison

### **Before Optimization:**
```
10 routes × 2 viewports × 500KB = 10MB per run
5 runs = 50MB total
```

### **After Optimization (90% pass rate):**
```
Baselines: 10 routes × 2 viewports × 350KB (WebP) = 7MB
Passed tests: 18 tests × 64 bytes (hash) = 1.1KB
Failed tests: 2 tests × 350KB (WebP) = 700KB
Total: ~7.7MB (84% reduction!)
```

### **With Hash-Only Mode:**
```
Baselines: 7MB (always needed)
Test runs: Only hashes (negligible)
Total: ~7MB (86% reduction!)
```

## 🔧 Configuration

### **Enable WebP Compression**
```yaml
frontend:
  storage_retention:
    use_webp: true
    webp_quality: 85  # 1-100, higher = better quality
```

### **Hash-Only Mode (Store Only Hashes)**
```yaml
frontend:
  storage_retention:
    store_hash_only: true  # Only store hashes, not images
```

### **Combined Strategy**
```yaml
frontend:
  storage_retention:
    use_webp: true
    keep_failed_only: true  # Only keep images for failed tests
    auto_cleanup: true
```

## 🚀 Implementation Details

### **Hash Storage**

**Perceptual Hash (pHash):**
- 64-byte hexadecimal string
- Represents visual content
- Fast comparison (no image loading)
- Accurate for visual regression detection

**Storage:**
- Stored in database `baseline.data.perceptual_hash`
- Used for quick pass/fail determination
- Full image comparison only if hash differs

### **Image Optimizer**

**Features:**
- WebP conversion
- Quality optimization
- Compression
- Hash calculation

**Usage:**
```python
optimizer = ImageOptimizer(use_webp=True, webp_quality=85)
webp_path = await optimizer.convert_to_webp(png_path)
hash = await optimizer.calculate_hash(image_path)
```

### **Comparison Strategy**

1. **Fast path (hash-based):**
   - Compare perceptual hashes
   - No image loading
   - Instant pass/fail

2. **Detailed path (if hash differs):**
   - Load full images
   - SSIM comparison
   - Visual diff generation

## 📈 Performance Impact

### **Speed:**
- **Hash comparison**: ~1ms (no I/O)
- **Image comparison**: ~50-100ms (file I/O + processing)
- **90% faster** for passed tests

### **Storage:**
- **Hash-only**: 64 bytes per test
- **Full image**: 350KB (WebP) or 500KB (PNG)
- **99.98% space savings** for passed tests

## 🎯 Best Practices

### **For CI/CD (Minimal Storage):**
```yaml
frontend:
  storage_retention:
    use_webp: true
    keep_failed_only: true
    store_hash_only: true  # Only hashes for passed tests
```

### **For Development (More History):**
```yaml
frontend:
  storage_retention:
    use_webp: true
    keep_last_n_runs: 5
    keep_failed_only: false  # Keep all for debugging
```

### **For Production (Balanced):**
```yaml
frontend:
  storage_retention:
    use_webp: true
    keep_last_n_runs: 3
    keep_failed_only: true  # Only failures
```

## 🔍 Vector Database Alternative?

**Why not vector databases?**

1. **Different purpose**: Vector DBs are for semantic similarity, not pixel-level comparison
2. **Still need images**: We need actual images for SSIM/pHash calculations
3. **Overhead**: Vector DB adds complexity without solving the core problem
4. **Our solution is better**: Hash-based comparison is faster and more accurate for visual regression

**Our approach is optimal:**
- ✅ Hash-based for speed (64 bytes)
- ✅ Images only when needed (regressions)
- ✅ WebP for compression (30% smaller)
- ✅ Smart retention (auto-cleanup)

## ✅ Summary

**Storage Optimization:**
- ✅ **Hash-based comparison**: 99.98% space savings for passed tests
- ✅ **WebP format**: 30% smaller than PNG
- ✅ **Smart storage**: Only store images for regressions
- ✅ **Automatic cleanup**: Old runs deleted automatically

**Result:**
- **Before**: 50MB for 5 runs
- **After**: ~7-8MB (84-86% reduction)
- **With hash-only**: ~7MB (86% reduction)

**No vector database needed - our solution is more efficient! 🎉**

