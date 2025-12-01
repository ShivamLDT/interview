# DevGuardian Database Schema
## Overview
DevGuardian uses a structured relational schema to store everything it learns, tests, analyzes, or documents. The database powers:

- API endpoint discovery
- Schema evolution tracking
- Test generation & results
- Visual regression snapshots
- Full-stack user flow results
- Contract validation
- Documentation generation

This document defines the **complete database schema** for DevGuardian v2.0.

---

## Database Engine
DevGuardian supports two modes:

### **1. SQLite (Default — local development)**
- Zero setup
- Single-file DB (`.devguardian/db.sqlite`)
- Ideal for individual developer machines

### **2. PostgreSQL (Team / Enterprise mode)**
- Centralized data storage
- Multi-user concurrency
- Persistent CI/CD reporting
- Required for large organizations

The schema defined below is compatible with both engines.

---

## 1. Core Tables
These tables represent projects, runs, and global metadata.

### **projects**
Stores metadata for each DevGuardian project initialized on a machine or team workspace.

```sql
CREATE TABLE projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    repo_path TEXT,
    mode TEXT CHECK(mode IN ('backend', 'frontend', 'fullstack')),
    server_url TEXT,
    config JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### **runs**
Represents a single execution of tests (backend, frontend, or fullstack).

```sql
CREATE TABLE runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    mode TEXT,
    commit_hash TEXT,
    branch TEXT,
    user TEXT,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP,
    status TEXT CHECK(status IN ('running', 'passed', 'failed', 'warning')),
    summary JSON,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

---

## 2. Backend Testing Tables
These power universal API discovery, schema tracking, and test execution.

### **endpoints**
Each discovered API endpoint is stored here.
```sql
CREATE TABLE endpoints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    discovered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_tested_at TIMESTAMP,
    auth_required BOOLEAN DEFAULT FALSE,
    status TEXT DEFAULT 'active',
    UNIQUE(project_id, method, path),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

### **request_schemas**
Stores learned schema for each endpoint (BEFORE request is sent).
```sql
CREATE TABLE request_schemas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint_id INTEGER NOT NULL,
    version INTEGER DEFAULT 1,
    required_fields JSON,
    optional_fields JSON,
    constraints JSON,
    examples JSON,
    discovered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_current BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id)
);
```

### **response_schemas**
Stores learned structure of backend responses.
```sql
CREATE TABLE response_schemas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint_id INTEGER NOT NULL,
    status_code INTEGER NOT NULL,
    schema JSON,
    examples JSON,
    discovered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_current BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id)
);
```

### **api_test_results**
Stores the results of every API test generated.
```sql
CREATE TABLE api_test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    endpoint_id INTEGER NOT NULL,
    test_type TEXT,          -- valid | invalid | edge | security
    payload JSON,
    expected_status INTEGER,
    actual_status INTEGER,
    response_body JSON,
    response_time_ms INTEGER,
    passed BOOLEAN,
    error_message TEXT,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (run_id) REFERENCES runs(id),
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id)
);
```

### **schema_changes**
Tracks API schema evolution and breaking changes.
```sql
CREATE TABLE schema_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint_id INTEGER NOT NULL,
    change_type TEXT,        -- field_added | field_removed | type_changed
    field_name TEXT,
    old_value JSON,
    new_value JSON,
    is_breaking BOOLEAN DEFAULT FALSE,
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id)
);
```

---

## 3. Frontend Testing Tables
These support visual regression testing, baselines, component mapping, and AST analysis.

### **routes**
Stores the list of pages/routes to test.
```sql
CREATE TABLE routes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    title TEXT,
    component_path TEXT,
    UNIQUE(project_id, path),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

### **component_dependencies**
Represents the dependency graph (component → other components).
```sql
CREATE TABLE component_dependencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    component_path TEXT NOT NULL,
    depends_on TEXT NOT NULL,
    dependency_type TEXT,
    last_analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

### **route_components**
Maps which components appear on which routes.
```sql
CREATE TABLE route_components (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route_id INTEGER NOT NULL,
    component_path TEXT NOT NULL,
    last_analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (route_id) REFERENCES routes(id)
);
```

### **baseline_snapshots**
Stores visual baselines for regression.
```sql
CREATE TABLE baseline_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    route_id INTEGER NOT NULL,
    viewport TEXT,           -- desktop | mobile | tablet
    screenshot_path TEXT,
    dom_path TEXT,
    screenshot_hash TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_current BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (route_id) REFERENCES routes(id)
);
```

### **visual_test_results**
Stores screenshot-based comparison results.
```sql
CREATE TABLE visual_test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    route_id INTEGER NOT NULL,
    viewport TEXT,
    screenshot_path TEXT,
    dom_path TEXT,
    ssim_score REAL,
    phash_difference INTEGER,
    dom_changes JSON,
    console_errors JSON,
    network_errors JSON,
    passed BOOLEAN,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (run_id) REFERENCES runs(id),
    FOREIGN KEY (route_id) REFERENCES routes(id)
);
```

---

## 4. Full Stack Testing Tables
For user flows, integration tests, and frontend-backend contract validation.

### **user_flows**
Stores YAML-defined user journey tests.
```sql
CREATE TABLE user_flows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    steps JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

### **flow_test_results**
Execution results for each user flow.
```sql
CREATE TABLE flow_test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    flow_id INTEGER NOT NULL,
    step_results JSON,
    total_duration_ms INTEGER,
    passed BOOLEAN,
    failure_step INTEGER,
    error_message TEXT,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (run_id) REFERENCES runs(id),
    FOREIGN KEY (flow_id) REFERENCES user_flows(id)
);
```

### **contracts**
Tracks expected frontend ↔ backend API shapes.
```sql
CREATE TABLE contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    frontend_expectation JSON,
    backend_contract JSON,
    is_valid BOOLEAN DEFAULT TRUE,
    last_validated_at TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

### **contract_violations**
Records mismatches when frontend and backend diverge.
```sql
CREATE TABLE contract_violations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    contract_id INTEGER NOT NULL,
    violation_type TEXT,     -- missing_field ≠ type_mismatch ≠ extra_field
    field_path TEXT,
    expected JSON,
    actual JSON,
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (run_id) REFERENCES runs(id),
    FOREIGN KEY (contract_id) REFERENCES contracts(id)
);
```

---

## 5. Documentation Tables
Generated files and their versions.

### **documentation**
```sql
CREATE TABLE documentation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    format TEXT,             -- swagger | html | postman | markdown
    file_path TEXT,
    content TEXT,
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    version TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

### **artifacts**
Generic storage for screenshots, DOM dumps, logs, etc.
```sql
CREATE TABLE artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    type TEXT,               -- screenshot | dom | network | console
    path TEXT,
    size_bytes INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (run_id) REFERENCES runs(id)
);
```

---

## 6. Indexes (Performance)

```sql
CREATE INDEX idx_runs_project ON runs(project_id);
CREATE INDEX idx_endpoints_project ON endpoints(project_id);
CREATE INDEX idx_endpoints_path ON endpoints(method, path);
CREATE INDEX idx_test_results_run ON api_test_results(run_id);
CREATE INDEX idx_visual_results_run ON visual_test_results(run_id);
