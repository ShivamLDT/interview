# DevGuardian Full-Stack Engine

The Full-Stack Engine is the integration layer that coordinates the Backend Engine and Frontend Engine to validate complete user journeys, API contracts, and cross-layer regressions. It focuses on how the system behaves as a whole rather than treating backend and frontend in isolation.

It is designed to:
- Execute end-to-end (E2E) user flows in a real browser against a real backend
- Validate that frontend expectations match backend behavior (contract testing)
- Correlate API-level changes with UI-level effects
- Produce a unified report for full-stack health

---

## 1. Goals

- Support **user journey testing** using declarative flow definitions
- Validate **frontend ↔ backend contracts** (request/response schemas vs UI usage)
- Detect **breaking changes** that might not appear in backend-only or frontend-only runs
- Provide a **single, integrated view** of system health
- Be framework-agnostic on both sides (HTTP + browser only)

---

## 2. Full-Stack Engine Architecture

```
┌──────────────────────────────────────────┐
│           Full-Stack Testing Engine      │
└──────────────────────────────────────────┘
                    │
       ┌────────────┼─────────────┐
       ▼            ▼             ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────────────┐
│ User Flow    │ │ Contract     │ │ Impact / Dependency  │
│ Manager      │ │ Validator    │ │ Analysis (Optional)  │
└──────────────┘ └──────────────┘ └──────────────────────┘
       │            │             │
       └────────────┴─────────────┘
                    │
                    ▼
       ┌────────────────────────────┐
       │ Orchestrator (BE + FE)     │
       └────────────────────────────┘
                    │
                    ▼
       ┌────────────────────────────┐
       │ Unified Report Generator   │
       └────────────────────────────┘
```

The Full-Stack Engine uses the Backend Engine and Frontend Engine as building blocks:
- Backend Engine → API discovery, schema inference, and validation
- Frontend Engine → Browser automation, visual and DOM analysis
- Full-Stack Engine → Sequences them according to flow definitions and cross-checks contracts

---

## 3. Data Flow (Full-Stack Mode)

1. **Configuration & Flow Loading**
   - Load `fullstack.user_flows` from `devguardian.yaml` (YAML-based flow definitions).
   - Load any defined contracts from `fullstack.contracts`.

2. **Environment Setup**
   - Ensure backend server is running (or start via `backend.server.start_command`).
   - Ensure frontend dev/prod server is running (or start via `frontend.server.start_command`).
   - Wait for both health checks to pass.

3. **User Flow Execution**
   - For each configured flow:
     - Open browser (via Frontend Engine / Playwright Runner).
     - Step through actions: navigate, fill forms, click, wait, etc.
     - Intercept API calls made by the frontend during the flow.

4. **Backend & Contract Validation**
   - For each intercepted API call:
     - Compare request shape with known backend schema (if available).
     - Compare response shape with frontend expectations (contracts).
     - Optionally re-run the same request via Backend Engine HTTP client to validate behavior directly.

5. **Visual & DOM Verification**
   - At key steps, capture screenshots and DOM snapshots.
   - Compare against baselines (using Frontend Engine visual diff logic).
   - Mark visual pass/fail for each step.

6. **Result Aggregation**
   - Aggregate:
     - Flow-level success/failure.
     - Step-level details (API failures, visual regressions, contract violations).
     - Performance metrics (API latency, page load times).

7. **Unified Reporting**
   - Generate a full-stack HTML report summarizing all flows.
   - Tag failures as originating from BE, FE, or contract issues.
   - Link into underlying BE/FE reports for drill-down.

---

## 4. Modules & Responsibilities

### 4.1 Flow Definitions & Manager (`fullstack/dependency_graph.py` / `fullstack/orchestrator.py`)

**Flow Definition Format (YAML):**

```yaml
fullstack:
  user_flows:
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

        - action: screenshot
          name: dashboard_after_signup
```

**Flow Manager Responsibilities:**
- Parse flow definitions from config.
- Validate steps and required parameters.
- Provide a neutral representation of flows for the orchestrator.

---

### 4.2 Orchestrator (`fullstack/orchestrator.py`)

**Goal:**
Coordinate frontend browser actions and backend API validations according to each user flow.

**Responsibilities:**
- Create a test context for each flow (browser, cookies, session state).
- Step through actions sequentially:
  - `navigate`: use Frontend Engine/Playwright to go to URL.
  - `fill_form`: fill multiple fields (by name/selector mapping).
  - `click`: trigger button clicks, links, etc.
  - `wait_for`: wait for specific selectors, URLs, or time.
  - `assert_api`: verify that certain API calls were made and responses valid.
  - `assert_redirect`: verify final URL.
  - `screenshot`: capture visual baselines/actuals.
- Track intermediate state, such as:
  - Which API calls were made.
  - What responses were received.
  - What errors occurred.

**Integration with Engines:**
- Uses Frontend Engine’s Playwright wrapper to handle browser actions.
- Uses Backend Engine’s HTTP client and schema library for direct API checks if needed.

---

### 4.3 API Interception & Mapping (`fullstack/dependency_graph.py` or helper)

**Goal:**
Understand which frontend actions correspond to which backend API calls.

**Implementation Approach:**
- Attach network listeners in Playwright to capture requests matching `backend.server.url`.
- Record:
  - URL path
  - HTTP method
  - Request body
  - Response status
  - Response body

**Usage:**
- For `assert_api` steps, match expected endpoint/method against captured calls.
- Validate status and shape against backend schemas.

---

### 4.4 Contract Validator (`fullstack/impact_analysis.py` / `fullstack/dependency_graph.py`)

**Goal:**
Ensure that frontend expectations and backend responses remain compatible.

**Contract Definition Format:**

```yaml
fullstack:
  contracts:
    - name: user_profile_contract
      frontend_expects:
        user:
          id: number
          name: string
          email: string
          avatar: string
      backend_provides:
        endpoint: GET /api/users/:id
        response_shape: auto  # Let DevGuardian infer from runtime
```

**Validator Responsibilities:**
- For each contract:
  - Fetch backend schema for the configured endpoint.
  - Compare with `frontend_expects` structure.
- Detect violations:
  - Missing field (frontend expects, backend doesn’t provide).
  - Type mismatch (e.g., frontend expects number, backend returns string).
  - Extra fields (non-breaking but tracked).
- Record contract violations in `contract_violations` table.

**During Flow Execution:**
- When API responses are captured, validate them against known contracts.
- Optionally short-circuit flow on critical contract failures.

---

### 4.5 Unified Reporting (`fullstack/unified_report.py`)

**Goal:**
Provide a single, coherent view of full-stack test results.

**Inputs:**
- Results from Backend Engine (API tests, schema changes).
- Results from Frontend Engine (visual tests, DOM diffs, console/network logs).
- Flow execution results (step-level results, errors, durations).
- Contract violation data.

**Report Structure:**
- High-level summary:
  - Number of flows executed
  - Flows passed/failed
  - Number of API-level issues
  - Number of visual regressions
  - Number of contract violations
- Per-flow breakdown:
  - Narrative-style description of each step
  - Visual snapshots for key steps (before/after, diff if available)
  - Associated API calls and their statuses
  - Any failed assertions (API or visual)
- Per-contract overview:
  - Contracts checked
  - Violations found (with field paths and differences)

**Output Formats:**
- HTML (primary, human-friendly)
- JSON (for CI tools)
- Optional JUnit XML summary for CI integration

---

## 6. Developer Workflows (Full-Stack Mode)

### 6.1 Initial Setup

```bash
devguardian init --mode fullstack

? Backend URL? http://localhost:3000
? Frontend URL? http://localhost:5173
? Health checks? /health (backend), / (frontend)
? Add example flows? (y/n)
```

- DevGuardian writes starter flow definitions into `devguardian.yaml`.
- Optional: generate skeleton contracts based on observed behavior.

---

### 6.2 Running Full-Stack Tests Locally

```bash
# Terminal 1: Backend
npm run server

# Terminal 2: Frontend
npm run dev

# Terminal 3: DevGuardian
devguardian test --mode fullstack
```

Behavior:
- Ensure both servers are reachable.
- Execute all configured flows.
- Run corresponding backend + frontend checks.
- Produce unified report and exit with appropriate status code.

---

### 6.3 Watch Mode (Optional / Future)

```bash
devguardian watch --mode fullstack
```

- Watch backend and frontend source files.
- On relevant change:
  - Re-run only affected flows.
  - Update unified report.

---

### 6.4 CI/CD Integration

```bash
# Example GitHub Actions step
- name: DevGuardian Full-Stack Tests
  run: devguardian test --mode fullstack
```

- Fail pipeline on:
  - Flow failures
  - Contract violations
  - Critical schema changes
  - Security test failures (configurable)

---

## 7. Performance & Resource Considerations

- Full-stack mode is more resource-intensive than BE/FE alone.
- Strategies to keep it practical:
  - Limit number of flows in local dev; run full suite in CI.
  - Run flows sequentially or with limited parallelism.
  - Reuse browser and backend schemas between flows.
  - Allow selective flow execution via CLI flags (e.g., `--flow user_registration`).

---

## 8. Extensibility

- Pluggable flow runners for different interaction models (e.g., mobile, desktop, API-only flows).
- Support for additional contract sources (e.g., TypeScript types for frontend, JSON Schema for backend).
- Advanced impact analysis to auto-select flows based on code changes (dependency-driven E2E).

---

## 9. Summary

The Full-Stack Engine is where DevGuardian truly differentiates itself: by combining backend intelligence, frontend visual awareness, and declarative user flows, it gives developers confidence that the entire system—across layers—continues to work as expected after every change.

