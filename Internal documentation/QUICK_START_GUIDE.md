# DevGuardian Quick Start Guide

## 🚀 Installation

### 1. Install Dependencies

```bash
# Make sure you're in the DevGuardian project directory
cd "C:\Users\LDT\dev guardian"

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers (required for frontend/fullstack testing)
playwright install chromium
```

### 2. Install DevGuardian (Development Mode)

```bash
# Install in editable mode
pip install -e .
```

---

## 📋 Initial Setup

### 1. Initialize DevGuardian in Your Full-Stack Project

Navigate to your full-stack project directory and run:

```bash
devguardian init
```

This will:
- Create a `devguardian.yaml` configuration file
- Set up the project structure

### 2. Configure Your Project

Edit `devguardian.yaml` with your project details:

```yaml
project_name: "my-fullstack-app"
version: "1.0.0"

# Full-Stack Configuration
fullstack:
  frontend_url: "http://localhost:5173"  # Your frontend dev server
  backend_url: "http://localhost:3000"     # Your backend API server
  run_backend_tests: true
  run_frontend_tests: true
  
  # Define user flows to test
  flows:
    - name: user_registration
      description: "Complete user registration flow"
      steps:
        - action: navigate
          url: /signup
        
        - action: fill_form
          fields:
            name: "Test User"
            email: "test@example.com"
            password: "SecurePass123"
        
        - action: click
          selector: "button[type='submit']"
        
        - action: assert_api
          method: POST
          endpoint: /api/users
          expected_status: 201
        
        - action: assert_redirect
          expected_url: /dashboard
    
    - name: user_login
      description: "User login flow"
      steps:
        - action: navigate
          url: /login
        
        - action: fill_form
          fields:
            email: "test@example.com"
            password: "SecurePass123"
        
        - action: click
          selector: "button[type='submit']"
        
        - action: assert_redirect
          expected_url: /dashboard

  # Define frontend-backend contracts
  contracts:
    - name: user_profile_contract
      frontend_expects:
        user:
          id: number
          name: string
          email: string
      backend_provides:
        endpoint: GET /api/users/:id
        response_shape: auto

# Backend Configuration (for API testing)
backend:
  base_url: "http://localhost:3000"
  timeout: 30
  headers: {}
  discovery:
    patterns:
      - "/api/*"
      - "/v1/*"
  ai_enabled: true

# Frontend Configuration (for visual testing)
frontend:
  server_url: "http://localhost:5173"
  routes:
    - path: /
    - path: /login
    - path: /dashboard
    - path: /signup
  viewports:
    - width: 1920
      height: 1080
    - width: 375
      height: 667
  headless: true
  max_concurrent: 3
  git_analysis: true
  visual_testing:
    ssim_threshold: 0.85
    phash_threshold: 10
  storage_retention:
    keep_last_n_runs: 5
    keep_failed_only: false
    auto_cleanup: true

# AI Configuration (for payload generation)
ai:
  enabled: true
  provider: "openai"
  api_key: "${OPENAI_API_KEY}"  # Set in environment
  model: "gpt-3.5-turbo"

# Database Configuration
database:
  url: "sqlite:///.devguardian/devguardian.db"
  echo: false
```

---

## 🎯 Running Tests

### 1. Start Your Full-Stack Application

**Terminal 1 - Backend:**
```bash
cd /path/to/your/backend
npm run dev  # or python manage.py runserver, etc.
```

**Terminal 2 - Frontend:**
```bash
cd /path/to/your/frontend
npm run dev  # or yarn dev, etc.
```

### 2. Run DevGuardian Tests

**Terminal 3 - DevGuardian:**

```bash
# Full-stack mode (recommended for E2E testing)
devguardian test --mode fullstack

# Or test individual modes
devguardian test --mode backend    # API testing only
devguardian test --mode frontend   # Visual testing only
devguardian test --mode auto       # Auto-detect from config
```

---

## 📊 Test Execution Flow

### Full-Stack Mode:

1. **Health Checks** - Verifies backend and frontend are running
2. **Flow Execution** - Runs each configured user flow:
   - Opens browser
   - Executes steps (navigate, fill forms, click, etc.)
   - Intercepts API calls
   - Validates responses
3. **Contract Validation** - Checks frontend-backend contracts
4. **Backend Tests** (optional) - Runs API discovery and testing
5. **Frontend Tests** (optional) - Runs visual regression tests
6. **Report Generation** - Creates unified report

---

## 📝 Common Commands

### Initialize Project
```bash
devguardian init
```

### Run Tests
```bash
# Full-stack (all flows + contracts)
devguardian test --mode fullstack

# Backend only (API discovery + testing)
devguardian test --mode backend

# Frontend only (visual regression)
devguardian test --mode frontend

# Auto-detect from config
devguardian test --mode auto
```

### Create Baselines
```bash
# Create baselines for frontend visual tests
devguardian baseline --mode frontend

# Import your own screenshot as baseline
devguardian baseline --mode frontend \
  --import ./my-screenshot.png \
  --route /login \
  --viewport 1920x1080
```

### Generate Reports
```bash
# HTML report
devguardian report --format html --output ./reports

# JSON report
devguardian report --format json

# JUnit XML (for CI)
devguardian report --format junit

# Terminal output
devguardian report --format terminal
```

### Watch Mode (Continuous Testing)
```bash
# Watch for changes and auto-run tests
devguardian watch --mode fullstack --interval 5
```

---

## 🔧 Configuration Examples

### Minimal Full-Stack Config

```yaml
project_name: "my-app"
version: "1.0.0"

fullstack:
  frontend_url: "http://localhost:5173"
  backend_url: "http://localhost:3000"
  flows:
    - name: login_flow
      steps:
        - action: navigate
          url: /login
        - action: fill_form
          fields:
            email: "test@example.com"
            password: "password123"
        - action: click
          selector: "button[type='submit']"
```

### Backend-Only Config

```yaml
project_name: "api-project"
version: "1.0.0"

backend:
  base_url: "http://localhost:3000"
  discovery:
    patterns:
      - "/api/*"
```

### Frontend-Only Config

```yaml
project_name: "frontend-project"
version: "1.0.0"

frontend:
  server_url: "http://localhost:5173"
  routes:
    - path: /
    - path: /about
  viewports:
    - width: 1920
      height: 1080
```

---

## 🐛 Troubleshooting

### Issue: "Backend health check failed"
**Solution:** Make sure your backend server is running and accessible at the configured URL.

### Issue: "Frontend health check failed"
**Solution:** Make sure your frontend dev server is running. SPA apps returning 404 for root is OK.

### Issue: "No flows configured"
**Solution:** Add flows to `fullstack.flows` in `devguardian.yaml`.

### Issue: "Playwright browser not installed"
**Solution:** Run `playwright install chromium`

### Issue: "OpenAI API key not found"
**Solution:** Set environment variable:
```bash
# Windows PowerShell
$env:OPENAI_API_KEY="your-key-here"

# Windows CMD
set OPENAI_API_KEY=your-key-here

# Linux/Mac
export OPENAI_API_KEY="your-key-here"
```

### Issue: "Database connection error"
**Solution:** Check database URL in config. SQLite should work out of the box.

---

## 📁 Project Structure After Running

After running tests, you'll see:

```
your-project/
├── devguardian.yaml          # Configuration
├── .devguardian/
│   ├── devguardian.db        # SQLite database
│   ├── baselines/            # Baseline screenshots
│   │   └── frontend/
│   ├── runs/                 # Test run artifacts
│   │   └── run-2025-01-15_10-30-45/
│   │       ├── screenshots/
│   │       └── dom_snapshots/
│   └── reports/              # Generated reports
```

---

## 🎯 Example Workflow

### 1. First-Time Setup

```bash
# 1. Initialize
cd /path/to/your/fullstack-project
devguardian init

# 2. Edit devguardian.yaml with your URLs and flows

# 3. Start your servers
# Terminal 1: npm run dev (backend)
# Terminal 2: npm run dev (frontend)

# 4. Create baselines (for visual tests)
devguardian baseline --mode frontend

# 5. Run tests
devguardian test --mode fullstack
```

### 2. Development Workflow

```bash
# Watch mode - automatically runs tests on changes
devguardian watch --mode fullstack

# Or run manually after making changes
devguardian test --mode fullstack

# Generate report
devguardian report --format html
```

### 3. CI/CD Integration

```bash
# In your CI pipeline
devguardian test --mode fullstack
devguardian report --format junit --output ./test-results
```

---

## ✅ Verification

After running tests, check:

1. **Database**: `.devguardian/devguardian.db` should contain:
   - Projects
   - Endpoints (if backend mode)
   - Test results
   - Baselines

2. **Reports**: `.devguardian/reports/` should contain:
   - HTML/JSON/JUnit reports

3. **Console Output**: Should show:
   - Test execution progress
   - Pass/fail status
   - Summary statistics

---

## 🎉 You're Ready!

Your DevGuardian setup is complete. Start testing your full-stack application!

**Next Steps:**
1. Configure your flows in `devguardian.yaml`
2. Start your servers
3. Run `devguardian test --mode fullstack`
4. Review the generated reports

Happy testing! 🚀

