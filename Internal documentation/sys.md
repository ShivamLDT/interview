DevGuardian System Design (v2.0)
1. Overview
DevGuardian is a universal, language‑agnostic testing and documentation framework designed to
support Backend, Frontend, and Full‑Stack testing. It operates through runtime inspection, intelligent
probing, and optional AI assistance. The system captures API behavior, visual UI changes, and full user
flows—automating documentation, regression detection, and contract validation.

2. Core Philosophy
Language & Framework Agnostic
DevGuardian works purely through HTTP probing and browser automation—no code parsing required.

Zero‑Config First Run
DevGuardian can discover endpoints, schemas, routes, and flows without configuration, while allowing
overrides via YAML.

Black‑Box Intelligence
Instead of analyzing source code, DevGuardian: - Discovers endpoints via probing - Learns schemas
from errors & responses - Generates tests automatically - Produces OpenAPI/HTML/Postman docs -
Watches for regressions continuously

Equal‑Weight Dual Engines
Backend Engine → API discovery, schema inference, payload generation, documentation
Frontend Engine → Visual diffing, DOM diffing, component mapping
Full Stack Engine → E2E workflows, contract validation, integrated reporting
3. Execution Modes
Backend Mode
For API developers. - Auto‑discover endpoints - Learn request/response schemas - Generate valid/
invalid/edge/security tests - Auto‑create Swagger/HTML/Postman docs - Run continuous API testing

Frontend Mode
For UI developers. - Git diff → AST → dependency graph - Visual regression testing (SSIM, pHash, DOM
diff) - Multi‑browser, multi‑viewport screenshots - HTML reports for regressions

•
•
•
Full Stack Mode
For complete systems. - Backend + Frontend tests - User journey flows - Contract validation between
frontend usage and backend responses - Integrated HTML reports

4. High‑Level Architecture
┌──────────────────────────────┐
│ DevGuardian CLI │
│ (Core Orchestrator) │
└──────────────────────────────┘
│
┌───────────┼───────────┐
│ │ │
▼ ▼ ▼
Backend Frontend Full‑Stack
Engine Engine Engine
│ │ │
└───────────┴───────────┘
│
▼
┌──────────────────────────────────┐
│ Shared Subsystems │
│ • Config Manager │
│ • Database Layer │
│ • Baseline Storage │
│ • Report Generator │
│ • Documentation Generator │
│ • AI Integration (Optional) │
└──────────────────────────────────┘
5. Data Flow Summary
Backend Testing Flow
1. Discover endpoints via HTTP probing
2. Learn request schema through error messages
3. Learn response schema through successful calls
4. Generate test suites (valid, invalid, edge, security)
5. Execute tests
6. Compare against baselines
7. Generate documentation
8. Persist results to DB

Frontend Testing Flow
Detect changed components via git diff
AST → dependency graph → affected routes
Launch Playwright browser
Capture screenshots & DOM snapshots
Compute SSIM/pHash/DOM differences
Flag visual regressions
Generate HTML visual reports
Full‑Stack Testing Flow
Identify affected full‑stack flows
Replay flows using the browser
Intercept API calls
Validate API contract
Perform visual checks at milestones
Produce integrated pass/fail reports
6. Component Responsibilities
Core CLI
Runs commands (init, test, watch, baseline)
Loads config
Spawns engines
Displays terminal output
Config Manager
Loads devguardian.yaml
Merges environment overrides
Validates required fields
Database Layer
Stores project metadata, schemas, baselines, test results
Tracks version evolution
Documentation Generator
Produces Swagger JSON/YAML
Renders HTML docs
Generates Postman collections
Report Generator
Builds HTML reports for: API tests, Visual tests, E2E flows
Provides JSON outputs for CI/CD
1.
2.
3.
4.
5.
6.
7.
1.
2.
3.
4.
5.
6.
• • • • • • • • • • • • • •
7. Architecture Diagrams
Backend Engine
Endpoint Discovery → Schema Discovery → Payload Generator
│ │ │
└──────────┬─────┴────┬──────────┘
▼ ▼
Test Runner Response Analyzer
▼ ▼
Documentation Generator
Frontend Engine
Git Diff → AST Parser → Dependency Graph
│
▼
Playwright Test Runner
│
┌──────────┴──────────┐
▼ ▼
Screenshot Engine DOM Analysis
│ │
└──────────┬──────────┘
▼
Visual Diff Engine
Full‑Stack Engine
Frontend Engine ↔ Backend Engine
│
▼
E2E Flow Manager
│
▼
Contract Validator
│
▼
Integrated Reporting
8. Implementation Roadmap (Summary)
Phase 1: CLI + Config + DB
Phase 2: Endpoint Discovery
Phase 3: API Test Generation
Phase 4: Documentation Engine
Phase 5: Backend Watch Mode
Phase 6: AI Enhancements
Phase 7: Git Diff + AST
Phase 8: Visual Regression Engine
Phase 9: Full‑Stack Testing
Phase 10: Reporting + CI/CD
9. File Structure (High‑Level)
/devguardian
/core
/backend
/frontend
/fullstack
/config
/docs
/reports
/database