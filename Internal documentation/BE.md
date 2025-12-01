DevGuardian Backend Engine

The Backend Engine is the heart of DevGuardian's universal, language-agnostic API testing and documentation system. It works entirely via HTTP, without parsing source code, and can operate against any backend stack (Python, Node.js, Go, Rust, Java, PHP, Ruby, .NET, etc.).


1. Goals


Discover API endpoints automatically (black-box, via HTTP)

Infer request and response schemas through runtime probing

Generate comprehensive test suites (valid, invalid, edge, security)

Run tests continuously during development

Maintain baselines and detect breaking changes

Generate API documentation (OpenAPI/Swagger, HTML, Postman)


2. Backend Engine Architecture

Backend Testing Engine

Endpoint Discovery

Schema Discovery

Payload Generator

Test Runner

Response Analyzer

Doc Generator

Page
1



Page 2

3. Data Flow (Backend Mode)


Server Setup

DevGuardian ensures the backend server is running (via start_command or manual).

Health check endpoint is probed (/health or configured path).


4. Endpoint Discovery


Probing engine hits candidate URLs with multiple HTTP methods.



Any non-404 response is treated as an existing endpoint.



Endpoints are stored in the endpoints table.




8. Schema Discovery (per endpoint)


Start with empty payload for write methods (POST/PUT/PATCH).



Analyze error messages and status codes.



Incrementally add fields to discover required ones.



Try common fields and variants to find optional fields and types.



Save inferred request and response schemas.




14. Test Generation


Build valid payloads (minimal + complete).



Build invalid payloads (missing required, wrong types, constraint violations).



Build edge-case payloads (long strings, boundary numbers, nulls).



Build security payloads (SQLi, XSS, command injection, unicode).




19. Test Execution


For each test case, send HTTP request via HTTP client.



Capture status, headers, body, latency, and errors.



Compare results against expectations and baselines.




23. Baseline & Contract Checking


Compare current schemas and responses to previous versions.



Detect breaking contract changes (removed fields, type changes).



Record schema evolution in schema_changes.




27. Documentation Generation


Use known endpoints and schemas to generate OpenAPI/Swagger.



Render HTML documentation and Postman collections.



Persist docs under docs/ and in documentation table.




Page
2



Page 3


Continuous Mode (watch)



Poll endpoints periodically or trigger on file/commit changes.



Rediscover new endpoints.



Re-test impacted endpoints.



Update docs and reports automatically.





4. Modules & Responsibilities

4.1 HTTP Client ( backend/http_client.py )

Responsibilities: - Provide a thin abstraction over HTTP (GET, POST, PUT, PATCH, DELETE). - Handle base URL, timeouts, retries, headers (auth, content-type). - Log request and response metadata. - Support pluggable authentication strategies.


Key Behaviors: - Merge global headers (e.g., Authorization) with per-request headers. - Respect test-level timeouts. - Provide structured response objects (status, headers, JSON/body, duration).



4.2 Endpoint Discovery ( backend/discovery.py )

Goal: Discover existing API endpoints without code parsing.


Inputs: - Base server URL (e.g., http://localhost:3000). - Discovery patterns from config (/api/*, /v1/*, /graphql, custom patterns). - HTTP methods to try: GET, POST, PUT, DELETE, PATCH, OPTIONS.


Algorithm (High-Level): 1. Generate candidate paths from patterns. 2. For each path and method: - Perform HTTP request. - If status != 404: - Record endpoint with method, path, status. 3. Optionally parse responses to extract more links (HATEOAS, self-links). 4. Store discovered endpoints in DB.


Edge Cases: - Avoid flooding production servers (rate limiting, concurrency caps). - Respect auth errors (401/403 → still a valid endpoint, may need auth). - Handle redirects as potential endpoint hints.



4.3 Schema Discovery ( backend/schema_discovery.py )

Goal: Learn request and response shapes by interacting with endpoints.


Key Concepts: - Required fields: discovered by missing-field errors. - Optional fields: discovered by experimenting with additional known/common fields. - Types & constraints: discovered by sending wrong types and analyzing error messages.


Workflow:



Initialization:



For each writable endpoint (POST/PUT/PATCH), begin with an empty JSON {}.




Page
3



Page 4


Required Field Discovery:



Observe error messages that mention missing fields ( "Missing 'name'", "name is required").



Add the mentioned field with a default plausible value.



Repeat until the server stops complaining about missing fields and returns success (2xx) or a different type of error.





Optional Field Discovery:



Use a dictionary of common field names (age, bio, title, description, etc.).



Add one optional field at a time to a minimal valid payload.



If server accepts it and shows it in response, mark as optional and record its inferred type.





Type Inference:



For each known field, send payload with deliberately wrong types.



If error message indicates type mismatch ("must be integer", "must be string"), store type.



If no error but response shape changes, infer type from value and response.



Constraint Inference (Basic):



Try boundary values (very short/long strings, min/max numbers).



Observe error messages (e.g., "min length", "max value").



Response Schema Inference:



Inspect successful response bodies.



Traverses JSON to infer structure and types per property.



Record representative example responses.



AI-Assisted Mode (Optional):



When error messages are generic or unstructured, send a summary of attempts + responses to AI.



AI returns structured schema guess (required, optional, types, constraints).





4.4 Payload Generator (backend/payload_generator.py)


Goal: Produce a comprehensive set of payloads for each endpoint based on the discovered schema.


Types of Payloads:



Valid Minimal: Only required fields with plausible values.

Valid Complete: Required + all known optional fields.

Missing Required: Each required field removed one at a time.

Wrong Type: Each field tested with incorrect type.

Boundary/Edge: Very large/small values, empty strings, nulls.

Security: SQL injection patterns, XSS strings, command injection, unicode stress.



Page 5

Example Payload Classes: - Names, emails, passwords (random but realistic). - Numeric ranges (min, max, negative, zero). - Booleans, enums (valid + invalid values).



4.5 Test Runner ( backend/test_runner.py )

Responsibilities: - Execute generated test cases against backend. - Coordinate HTTP client, schema, payload generator. - Respect concurrency and timeouts. - Aggregate results into a run summary.


Steps: 1. Load target endpoints and associated schemas. 2. Ask payload generator for test cases per endpoint. 3. Execute tests (possibly in parallel). 4. For each test: - Call HTTP client. - Validate status vs expected. - Validate response body shape vs schema. 5. Record result rows in api_test_results. 6. Update runs table with summary stats.


Key Metrics: - Pass/fail count per endpoint. - Latency percentiles (p50, p90, p99). - Error distribution by type.



4.6 Response Analyzer ( backend/contract_tester.py )

Goal: Detect contract changes and regressions.


Functions: - Compare current response schema vs stored baseline. - Classify differences: - New field added (usually non-breaking). - Field removed (likely breaking). - Type changed (breaking). - Nullability changed. - Mark changes as breaking or non-breaking. - Insert entries into schema_changes.


Behavior: - For breaking changes, flag test run as failed or warning (configurable). - Expose change details to doc generator and reports.



4.7 Documentation Generator ( backend/docs/* )

Submodules: - swagger_generator.py — builds OpenAPI spec from endpoints, request_schemas, response_schemas. - html_generator.py — renders human-readable docs (curl examples, request/response samples, constraints, test coverage). - postman_exporter.py — exports endpoints and example payloads as Postman collections.


Inputs: - Endpoint metadata (method, path, auth flags). - Request schemas (required/optional/types/constraints). - Response schemas (status codes, structures, examples). - Test coverage data (pass/fail rates, last tested timestamps).


Outputs: - docs/swagger.yaml / docs/openapi.json. - docs/index.html (browsable API docs). - docs/postman_collection.json.




Page 6

9. Developer Workflows (Backend Mode)

9.1 One-Time Init


Run devguardian init --mode backend.

Answer prompts: server URL, start command, health check.

DevGuardian performs initial endpoint and schema discovery.

Initial docs and baselines are created.


9.2 Watch Mode (During Development)


Run devguardian watch --mode backend while backend is running.

DevGuardian periodically:

Re-discovers new endpoints.

Re-runs tests where behavior changed.

Updates docs and reports.




9.3 CI Mode


Run devguardian test --mode backend in CI.

Fail build if:

Contract-breaking changes detected.

Critical endpoints fail.

Security tests fail.





10. Performance & Resource Considerations


Concurrency: Limit number of simultaneous HTTP calls per config.

Rate Limiting: Optional sleeps between requests to avoid stressing services.

Caching: Cache schemas to avoid repeated heavy discovery.

Timeouts: Per-request and global test-suite timeouts.



11. Extensibility


Plug-in architecture for:

New auth mechanisms.

Custom payload generators.

Domain-specific schema hints (e.g., finance, healthcare).

Optional server-side hooks for more hints (e.g., a /devguardian/schema endpoint).