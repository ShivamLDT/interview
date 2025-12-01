# DevGuardian - Starting Guide

## ✅ Phase 1 Complete: CLI + Config + DB

You now have a solid foundation! Here's what's been implemented:

### What's Working

1. **Config Manager** (`devguardian/config/`)
   - ✅ YAML config loading with validation
   - ✅ Environment variable overrides
   - ✅ Default configuration values
   - ✅ Pydantic schema validation

2. **Database Layer** (`devguardian/database/`)
   - ✅ SQLAlchemy models (Project, Endpoint, TestResult, Baseline)
   - ✅ Database connection management
   - ✅ Repository pattern for data access
   - ✅ SQLite support (default)

3. **Core CLI** (`devguardian/cli/`)
   - ✅ Main CLI entry point with Click
   - ✅ `init` - Create new project config
   - ✅ `test` - Run tests (skeleton)
   - ✅ `watch` - Watch mode (skeleton)
   - ✅ `baseline` - Create baselines (skeleton)
   - ✅ `report` - Generate reports (skeleton)

4. **Core Orchestrator** (`devguardian/core/`)
   - ✅ Project management
   - ✅ Mode routing (Backend/Frontend/Full-Stack)
   - ✅ Engine orchestration structure

### Next Steps: Phase 2 - Endpoint Discovery

Now you're ready to implement the **Backend Engine**, starting with endpoint discovery:

1. **Implement `devguardian/backend/discovery/endpoint_discovery.py`**
   - HTTP probing to discover endpoints
   - Pattern matching for common routes
   - Store discovered endpoints in database

2. **Implement `devguardian/backend/discovery/schema_discovery.py`**
   - Learn request schemas from error messages
   - Learn response schemas from successful calls
   - Infer data types and structures

3. **Test the discovery flow**
   - Point at a test API
   - Verify endpoints are discovered
   - Verify schemas are learned

### Quick Start

1. **Install dependencies** (after you update `pyproject.toml`):
   ```bash
   pip install -e .
   ```

2. **Initialize a project**:
   ```bash
   devguardian init
   ```

3. **Edit `devguardian.yaml`** to configure your project

4. **Run tests** (once Phase 2 is implemented):
   ```bash
   devguardian test --mode backend
   ```

### Project Structure Status

```
✅ devguardian/
   ✅ config/          - Complete
   ✅ database/        - Complete
   ✅ core/            - Complete
   ✅ cli/             - Complete (skeleton commands)
   ⏳ backend/        - Ready for Phase 2
   ⏳ frontend/        - Ready for Phase 7
   ⏳ fullstack/       - Ready for Phase 9
   ✅ utils/           - Basic utilities
```

### Dependencies Needed

Update your `pyproject.toml` with these dependencies:

```toml
dependencies = [
    "click>=8.1.0",
    "pyyaml>=6.0",
    "sqlalchemy>=2.0",
    "alembic>=1.13",
    "pydantic>=2.0",
    "httpx>=0.25.0",  # For Phase 2
    "playwright>=1.40.0",  # For Phase 7
    "pillow>=10.0.0",  # For Phase 8
    "imagehash>=4.3.0",  # For Phase 8
    "scikit-image>=0.22.0",  # For Phase 8
]
```

### Tips

- Start with **Phase 2: Endpoint Discovery** - it's the foundation of the backend engine
- Test incrementally - implement one component at a time
- Use the database repositories to persist discovered data
- The orchestrator is ready to route to your engines once implemented

Good luck! 🚀

