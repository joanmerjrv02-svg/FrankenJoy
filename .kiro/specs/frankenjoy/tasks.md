# Implementation Plan: FrankenJoy v0.0

## Overview

FrankenJoy v0.0 is implemented in six ordered phases: Foundation → Deterministic Engine → Bayesian Core → AI Orchestration → Validation & Output → Optional Modules & Polish. Each phase builds on the previous. Property-based tests use `hypothesis` and are co-located with their implementation tasks so invariants are validated incrementally.

## Tasks

- [ ] 1. Set up project structure and persistence layer
  - Create directory layout: `frankenjoy/`, `frankenjoy/core/`, `frankenjoy/adapters/`, `frankenjoy/domain/`, `frankenjoy/api/`, `frankenjoy/tests/`
  - Create `pyproject.toml` with dependencies: `fastapi`, `uvicorn`, `sqlalchemy`, `pydantic`, `structlog`, `numpy`, `scipy`, `hypothesis`, `pytest`, `pytest-asyncio`, `pytest-mock`, `openai`, `anthropic`, `httpx`
  - Create `frankenjoy/db.py`: SQLite engine, `get_session` async factory, connection pooling config
  - Create `frankenjoy/schema.sql`: `tenants`, `evidence`, `posterior_snapshots`, `audit_log`, `approval_decisions`, `execution_contexts` tables as specified in design
  - Create `frankenjoy/models.py`: SQLAlchemy ORM models for all tables with correct column types and constraints
  - Create `frankenjoy/config.py`: `AppConfig` Pydantic model loaded from `config.json`; fail at startup if required fields missing
  - _Requirements: REQ-TENANT-001, REQ-EVIDENCE-001, REQ-AUDIT-001, REQ-ADAPTER-004, REQ-ADAPTER-005_

- [ ] 2. Implement TenantLedger and multi-tenant isolation
  - [ ] 2.1 Implement `TenantLedger` class in `frankenjoy/core/tenant.py`
    - `validate_tenant(tenant_id)` → `TenantInfo` (raises if unknown or disabled)
    - `check_quota(tenant_id, operation_type)` → `QuotaStatus`
    - `record_usage(tenant_id, record)` → appends immutable usage row
    - `get_data_scope(tenant_id)` → `DataScope` with `tenant_id` for WHERE filters
    - `enforce_isolation(tenant_id, resource)` → raises `CrossTenantAccessError` if mismatch
    - All queries unconditionally include `WHERE tenant_id = :tenant_id`
    - _Requirements: REQ-TENANT-001, REQ-TENANT-002_

  - [ ]* 2.2 Write property test for tenant isolation
    - **Property 1: Tenant Isolation** — no query path returns rows from a different tenant
    - **Validates: REQ-CORRECT-001, REQ-TENANT-001**
    - Generate two tenants; store evidence for tenant A; verify `get_data_scope` for tenant B returns empty
    - Attempt `enforce_isolation` with mismatched tenant; verify `CrossTenantAccessError` always raised

- [ ] 3. Implement AuditLog
  - [ ] 3.1 Implement `AuditLog` class in `frankenjoy/core/audit.py`
    - `record(tenant_id, request_id, operation_id, actor, result, error=None)` → inserts immutable row with auto-timestamp
    - `get_trace(request_id)` → ordered list of audit entries for a request
    - Rows are INSERT-only; no UPDATE or DELETE paths exist
    - structlog integration for structured output alongside DB writes
    - _Requirements: REQ-AUDIT-001, REQ-AUDIT-002_

  - [ ]* 3.2 Write property test for audit trail completeness
    - **Property 10: Audit Trail Completeness** — every recorded operation appears in `get_trace`
    - **Validates: REQ-CORRECT-010, REQ-AUDIT-001**
    - Generate arbitrary sequences of operations; verify every operation_id appears exactly once in trace
    - Attempt to delete an audit row; verify `OperationNotPermittedError` or equivalent guard raised

- [ ] 4. Implement Environment Doctor
  - Create `frankenjoy/doctor.py`: `EnvironmentDoctor` with `run_diagnostics()` → `DiagnosticReport`
  - Detect Python version, Node.js, Git via `shutil.which` and `subprocess`
  - Inspect `PATH` and required env vars (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`)
  - Check Git repo status (clean/dirty/untracked)
  - Standalone — zero imports from core engine
  - _Requirements: REQ-DOCTOR-001_

- [ ] 5. Implement FastAPI application skeleton and Web UI
  - Create `frankenjoy/api/app.py`: FastAPI app with lifespan, DB init, config load, structured logging middleware
  - Create routes: `GET /health`, `GET /api/tenants/{tenant_id}`, `POST /api/analyze`, `GET /api/audit/{request_id}`
  - Create `frankenjoy/api/templates/`: base Jinja2 template with Tailwind CSS CDN, HTMX, Alpine.js
  - Create `GET /ui/diagnose` route that calls `EnvironmentDoctor` and renders HTML report
  - _Requirements: REQ-AUDIT-001, REQ-DOCTOR-001_

- [ ] 6. Checkpoint — Foundation complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 7. Implement RequestProfiler
  - [ ] 7.1 Implement `RequestProfiler` in `frankenjoy/core/profiler.py`
    - `profile(request)` → `RequestProfile` (type, complexity, strategy, budget, early_exit_threshold)
    - `classify_type(request)` → `RequestType`: DETERMINISTIC | PROBABILISTIC | AI_REQUIRED
    - `estimate_complexity(request)` → float 0.0–1.0
    - `select_strategy(profile)` → `ExecutionStrategy`
    - `allocate_budget(strategy)` → `ResourceBudget`
    - _Requirements: REQ-REQUEST-001, REQ-REQUEST-002_

  - [ ]* 7.2 Write unit tests for RequestProfiler
    - Test boundary complexity scores (0.0, 0.5, 1.0)
    - Test deadline is set once and not extended
    - _Requirements: REQ-REQUEST-001, REQ-REQUEST-002_

- [ ] 8. Implement ToolRegistry
  - [ ] 8.1 Implement `ToolRegistry` in `frankenjoy/core/tool_registry.py`
    - `register(tool_metadata)` → stores name, inputs, outputs, cost, timeout
    - `get(tool_id)` → `ToolDefinition`
    - `discover(capability)` → list of matching tools
    - `validate_compatibility(tool_id, request)` → bool
    - `update_health(tool_id, metrics)` → updates performance tracking
    - _Requirements: REQ-TOOL-001_

  - [ ]* 8.2 Write unit tests for ToolRegistry
    - Test registration, discovery, and compatibility validation
    - _Requirements: REQ-TOOL-001_

- [ ] 9. Implement HumanApprovalSystem interface (early integration)
  - [ ] 9.1 Implement `HumanApprovalSystem` ABC in `frankenjoy/core/approval.py`
    - Abstract methods: `requires_approval(operation, context)`, `request_approval(operation_id, details)`, `check_approval_status(operation_id)`, `log_approval_decision(operation_id, decision, reviewer_id, reason)`
    - Implement `SynchronousHumanApproval` concrete class: blocks until decision received
    - Implement `StubApprovalSystem` for testing (auto-approve or auto-deny based on config)
    - `HumanApprovalSystem` has zero imports from cascade components (acyclic dependency enforced)
    - All decisions written to `approval_decisions` table via `AuditLog`
    - _Requirements: REQ-APPROVAL-001, REQ-APPROVAL-002, REQ-APPROVAL-003_

  - [ ]* 9.2 Write property test for human approval precondition
    - **Property 9: Human Approval Precedes Sensitive Operations**
    - **Validates: REQ-CORRECT-009, REQ-APPROVAL-002**
    - Generate sensitive and non-sensitive operations; verify sensitive ones always call `request_approval` before execution
    - Verify approval decision logged with all required fields (timestamp, reviewer_id, decision)

- [ ] 10. Implement ToolPolicyGate and ToolExecutor
  - [ ] 10.1 Implement `ToolPolicyGate` in `frankenjoy/core/policy_gate.py`
    - Inject `HumanApprovalSystem` via constructor
    - `evaluate(tool_id, input_data, context)` → `GateDecision` (allow/deny/require_approval)
    - Input validation and sanitization
    - Permission checks for restricted tools
    - Rate limiting enforcement
    - Sensitive operation detection (destructive, external API, cost threshold, system modification)
    - Calls `HumanApprovalSystem.request_approval` before allowing sensitive operations
    - Logs all gate decisions to `AuditLog`
    - _Requirements: REQ-TOOL-002, REQ-APPROVAL-001, REQ-APPROVAL-002_

  - [ ] 10.2 Implement `ToolExecutor` in `frankenjoy/core/tool_executor.py`
    - `execute_tool(tool_id, input_data, constraints)` → `ToolResult`
    - `asyncio.wait_for` timeout enforcement
    - Resource monitoring (CPU/memory via `psutil`)
    - Failure classification: quality vs operational
    - Execution trace generation
    - Result validation after execution
    - _Requirements: REQ-TOOL-003, REQ-TOOL-004_

  - [ ]* 10.3 Write property test for bounded execution deadline
    - **Property 7: Bounded Execution** — global deadline never extended across stage transitions
    - **Validates: REQ-CORRECT-007, REQ-REQUEST-002, REQ-TOOL-004_
    - Generate arbitrary sequences of tool executions with varying timeouts
    - Verify `context.deadline` is identical before and after each execution
    - Verify total elapsed time never exceeds `deadline - start_time`

  - [ ]* 10.4 Write property test for budget enforcement
    - **Property 8: Budget Enforcement** — no operation executes if predicted cost exceeds remaining budget
    - **Validates: REQ-CORRECT-008, REQ-TOOL-004_
    - Generate sequences of operations with costs; set a total budget
    - Verify operations are rejected once cumulative cost would exceed budget
    - Verify approved operations always leave `remaining_budget >= 0`

- [ ] 11. Implement EvidenceManager
  - [ ] 11.1 Implement `EvidenceManager` in `frankenjoy/core/evidence.py`
    - `store_evidence(record)` → `EvidenceRecord` (deduplicated by `(tenant_id, hypothesis_id, observation_type, timestamp, provenance)`)
    - `get_evidence(tenant_id, hypothesis_id)` → list ordered by timestamp
    - `store_posterior_snapshot(snapshot)` → `PosteriorSnapshot`
    - `get_snapshots(tenant_id, hypothesis_id)` → ordered snapshots
    - All queries unconditionally filter by `tenant_id`
    - Evidence rows INSERT-only (immutable after storage)
    - _Requirements: REQ-EVIDENCE-001, REQ-EVIDENCE-002, REQ-EVIDENCE-003_

  - [ ]* 11.2 Write unit tests for EvidenceManager
    - Test deduplication returns existing `evidence_id` on duplicate
    - Test cross-tenant isolation (no rows from other tenant returned)
    - Test posterior snapshot reproducibility
    - _Requirements: REQ-EVIDENCE-001, REQ-EVIDENCE-002, REQ-EVIDENCE-003_

- [ ] 12. Implement Execution Control (retries, circuit breaker, deadlines)
  - Create `frankenjoy/core/execution_control.py`
  - `RetryPolicy`: operation-specific limits (Tools: 3, Providers: 2), exponential backoff (100ms, 500ms, 1000ms)
  - `DeadlineEnforcer`: checks `remaining_time` before each operation; returns best current result if deadline approached
  - `BudgetEnforcer`: cumulative cost tracking; rejects operations if predicted cost exceeds remaining
  - `CircuitBreaker`: marks provider unhealthy after 3 consecutive failures; 5-minute recovery window
  - _Requirements: REQ-TOOL-004, REQ-REQUEST-002_

- [ ] 13. Checkpoint — Deterministic Engine complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 14. Implement BeliefEngine
  - [ ] 14.1 Implement `BeliefEngine` in `frankenjoy/core/belief_engine.py`
    - `compute_posterior(evidence_records, prior_alpha=1.0, prior_beta=1.0, current_time=None)` → `PosteriorDistribution`
    - `temporal_decay_weight(evidence, current_time, half_life=90days)` → float via `exp(-ln(2) * hours / (90*24))`
    - `credible_interval(posterior, credible_level=0.95)` → `CredibleInterval` using `scipy.stats.beta.ppf`
    - `expected_loss(posterior, actions, loss_function)` → `Dict[Action, float]`
    - Zero randomness: identical inputs + identical `current_time` → identical output
    - _Requirements: REQ-BELIEF-001, REQ-BELIEF-002, REQ-BELIEF-003, REQ-BELIEF-004_

  - [ ]* 14.2 Write property test for posterior reproducibility
    - **Property 3: Posterior Reproducibility** — same evidence + same priors + same current_time → byte-for-byte identical posterior
    - **Validates: REQ-CORRECT-003, REQ-BELIEF-001, REQ-BELIEF-003_
    - Generate arbitrary evidence lists; compute posterior twice at fixed `current_time`; assert exact equality of alpha, beta, mean, variance

  - [ ]* 14.3 Write property test for Bayesian consistency
    - **Property 4: Bayesian Consistency** — alpha/beta increase monotonically as evidence is added (pre-decay at fixed time)
    - **Validates: REQ-CORRECT-004, REQ-BELIEF-001_
    - Generate ordered evidence sequences; verify `alpha_n+1 >= alpha_n` and `beta_n+1 >= beta_n` after each addition

  - [ ]* 14.4 Write property test for temporal monotonicity
    - **Property 5: Temporal Monotonicity** — older evidence receives weight <= newer evidence
    - **Validates: REQ-CORRECT-005, REQ-BELIEF-003_
    - Generate pairs of timestamps `(t1, t2)` where `t1 < t2`; verify `decay_weight(t1) <= decay_weight(t2)`

- [ ] 15. Implement CascadeOrchestrator
  - [ ] 15.1 Implement `CascadeOrchestrator` in `frankenjoy/core/orchestrator.py`
    - `execute_cascade(request, context)` → `CascadeResult`
    - `evaluate_early_exit(stage_result, threshold)` → bool
    - `handle_stage_transition(current_stage, next_stage, context)` → logs to `AuditLog`, checks deadline
    - Inject `ToolPolicyGate` (which injects `HumanApprovalSystem`) — does NOT directly import approval implementation
    - Deterministic stage → early-exit check → Bayesian stage → early-exit check → AI stage → Validation stage → Output
    - All stage transitions logged in audit trail
    - _Requirements: REQ-CASCADE-001, REQ-CASCADE-002, REQ-CASCADE-003, REQ-APPROVAL-001_

  - [ ]* 15.2 Write unit tests for CascadeOrchestrator
    - Test early exit after deterministic stage (confidence > threshold)
    - Test early exit after Bayesian stage
    - Test full cascade execution (no early exit)
    - Test deadline enforcement across stage transitions
    - _Requirements: REQ-CASCADE-001, REQ-CASCADE-002, REQ-CASCADE-003_

- [ ] 16. Checkpoint — Bayesian Core complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 17. Implement ProviderAdapter contract and configuration validation
  - [ ] 17.1 Implement `ProviderAdapter` ABC in `frankenjoy/adapters/base.py`
    - Abstract methods: `execute(task, context)`, `get_capabilities()`, `estimate_cost(task)`, `validate_response(response, task)`, `health_check()`
    - `ProviderConfig` Pydantic model: `type`, `model_id` (required, no default), `api_key_env`, `cost_per_1k_input_tokens` (required, >= 0), `cost_per_1k_output_tokens` (required for remote), `max_tokens` (required, > 0), `temperature`, `timeout_seconds` (required, > 0), `enabled`
    - `validate_provider_config(config)` → raises `ConfigurationError` with message if any required field missing or invalid
    - Called at application startup; invalid config causes immediate startup failure
    - _Requirements: REQ-ADAPTER-001, REQ-ADAPTER-004, REQ-ADAPTER-005_

  - [ ]* 17.2 Write unit tests for provider configuration validation
    - Test missing `model_id` raises `ConfigurationError`
    - Test negative pricing raises `ConfigurationError`
    - Test zero timeout raises `ConfigurationError`
    - Test valid config passes without error
    - _Requirements: REQ-ADAPTER-004, REQ-ADAPTER-005_

- [ ] 18. Implement OpenAI adapter
  - [ ] 18.1 Implement `OpenAIAdapter(ProviderAdapter)` in `frankenjoy/adapters/openai_adapter.py`
    - `model_id` and pricing read from `ProviderConfig` (not hardcoded)
    - API key from env var named in `config.api_key_env`
    - `estimate_cost(task)` → `CostEstimate` using `tiktoken` token count × config pricing
    - `execute(task, context)` → calls OpenAI Chat Completions with `asyncio.wait_for(timeout=config.timeout_seconds)`
    - `validate_response(response, task)` → checks format, non-empty content, finish reason
    - `health_check()` → lightweight model list call
    - _Requirements: REQ-ADAPTER-002, REQ-ADAPTER-005_

  - [ ]* 18.2 Write unit tests for OpenAI adapter
    - Mock `openai.AsyncOpenAI`; test cost estimation, timeout enforcement, response validation
    - Test quality failure vs operational failure classification
    - _Requirements: REQ-ADAPTER-002, REQ-ROUTER-003_

- [ ] 19. Implement Anthropic adapter
  - [ ] 19.1 Implement `AnthropicAdapter(ProviderAdapter)` in `frankenjoy/adapters/anthropic_adapter.py`
    - `model_id` and pricing read from `ProviderConfig` (not hardcoded)
    - API key from env var named in `config.api_key_env`
    - `estimate_cost(task)` → separate input/output token pricing via config
    - `execute(task, context)` → calls Anthropic Messages API with timeout enforcement
    - `validate_response(response, task)` → checks format and content
    - `health_check()` → lightweight ping
    - _Requirements: REQ-ADAPTER-003, REQ-ADAPTER-005_

  - [ ]* 19.2 Write unit tests for Anthropic adapter
    - Mock `anthropic.AsyncAnthropic`; test cost estimation, timeout, response validation
    - Test quality failure vs operational failure classification
    - _Requirements: REQ-ADAPTER-003, REQ-ROUTER-003_

- [ ] 20. Implement ModelRouter
  - [ ] 20.1 Implement `ModelRouter` in `frankenjoy/core/model_router.py`
    - `select_provider(task, constraints)` → `ProviderSelection` based on expected utility
    - `rank_providers(task, providers)` → ranked list with utility scores
    - `handle_failure(failure, context)` → `FallbackStrategy` (quality vs operational distinction)
    - Expected utility: `(P_success * Value) - Cost - max(0, (latency_ms - budget_ms) * 0.001) - (Risk * Penalty)`
    - Sequential fallback: primary → fallback; max 2 attempts per provider type
    - Quality failure → next provider; operational failure → retry same or next
    - Log routing decisions with per-provider utility scores to `AuditLog`
    - _Requirements: REQ-ROUTER-001, REQ-ROUTER-002, REQ-ROUTER-003_

  - [ ]* 20.2 Write unit tests for ModelRouter
    - Test provider ranking with controlled utility values
    - Test quality vs operational failure routing branches
    - Test max-attempts enforcement (no more than 2 per provider)
    - _Requirements: REQ-ROUTER-001, REQ-ROUTER-002, REQ-ROUTER-003_

- [ ] 21. Implement Passenger/Node subsystem
  - Create `frankenjoy/adapters/local_adapter.py`: `LocalModelAdapter(ProviderAdapter)` for local model execution
  - Config-driven model path and resource limits
  - `frankenjoy/passenger/bridge.py`: async subprocess communication with Node.js process for edge model execution
  - _Requirements: REQ-ROUTER-001_

- [ ] 22. Checkpoint — AI Orchestration complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 23. Implement VerifierAndLearner
  - [ ] 23.1 Implement `VerifierAndLearner` in `frankenjoy/core/verifier.py`
    - `validate_result(stage_result, stage_type)` → `ValidationResult` with `verification_status`
    - Deterministic validation: type checking, schema validation
    - Bayesian validation: posterior distribution sanity checks, evidence consistency
    - AI validation: output format checking, response classification
    - Quality vs operational failure classification
    - `collect_feedback(recommendation_id, feedback)` → stores feedback for learning
    - `update_beliefs(feedback)` → creates new evidence records from verified outcomes, calls `EvidenceManager`
    - Logs validation reasoning to `AuditLog`
    - _Requirements: REQ-VERIFY-001, REQ-VERIFY-002_

  - [ ]* 23.2 Write property test for evidence authenticity
    - **Property 2: Evidence Authenticity** — unverified LLM output cannot directly update Bayesian posteriors
    - **Validates: REQ-CORRECT-002, REQ-VERIFY-001_
    - Generate LLM responses marked unverified; call `update_beliefs` without validation; verify posterior unchanged
    - Only call `update_beliefs` after `validate_result` returns `verification_status=VERIFIED`; verify posterior updates

- [ ] 24. Implement RecommendationEngine
  - [ ] 24.1 Implement `RecommendationEngine` in `frankenjoy/core/recommender.py`
    - `generate(cascade_result, context)` → `List[Recommendation]` ranked by confidence × impact
    - Each `Recommendation` has independent `reasoning_method` and `verification_status` fields
    - `reasoning_method` assigned from stage that produced result (DETERMINISTIC/BAYESIAN/LLM/HYBRID)
    - `verification_status` assigned ONLY from explicit `VerifierAndLearner` validation output (never inferred from method)
    - Explanation generated from `execution_trace` entries
    - `expected_impact` estimated from evidence chain
    - _Requirements: REQ-RECOMMEND-001, REQ-RECOMMEND-002_

  - [ ]* 24.2 Write property test for reasoning/verification independence
    - **Property 6: Reasoning Method Separation** — `verification_status` is never assigned based solely on `reasoning_method`
    - **Validates: REQ-CORRECT-006, REQ-RECOMMEND-002_
    - Generate recommendations from DETERMINISTIC, BAYESIAN, and LLM paths
    - For each `reasoning_method`, apply VERIFIED and UNVERIFIED validation outcomes
    - Verify all 4 `(reasoning_method, verification_status)` combinations are constructible
    - Verify no code path sets `verification_status` from `reasoning_method` without explicit validation step

- [ ] 25. Implement HumanApproval system (full workflow)
  - [ ] 25.1 Wire `HumanApproval` into full approval workflow
    - Implement `ApprovalRequest` and `ApprovalResponse` Pydantic models
    - Implement `POST /api/approvals/{operation_id}` route: accepts `{decision: approve|deny, reviewer_id, reason}`
    - `SynchronousHumanApproval.request_approval` polls DB via `asyncio.sleep` until decision row appears
    - Rejection returns structured error to user with operation details and reason
    - All decisions written to `approval_decisions` table and mirrored to `AuditLog`
    - _Requirements: REQ-APPROVAL-002, REQ-APPROVAL-003, REQ-AUDIT-002_

  - [ ]* 25.2 Write unit tests for HumanApproval workflow
    - Test approve path: operation proceeds after approval
    - Test deny path: operation blocked, rejection returned to user
    - Test timeout: blocked operation returns timeout error
    - Test audit entry created for every decision
    - _Requirements: REQ-APPROVAL-003, REQ-AUDIT-002_

- [ ] 26. Implement ContextRecovery
  - Create `frankenjoy/core/context_recovery.py`
  - `save_context(context)` → serializes `ExecutionContext` to `execution_contexts` table at key stage transitions
  - `restore_context(request_id)` → deserializes and returns `ExecutionContext`
  - `cleanup_expired(max_age)` → removes contexts older than `max_age`
  - Consistency check after restore: verifies `deadline` has not passed
  - _Requirements: REQ-RECOVERY-001_

- [ ] 27. Implement Security controls (credential management and input validation)
  - [ ] 27.1 Add credential management guards in `frankenjoy/core/security.py`
    - `get_api_key(env_var_name)` → reads from environment, raises if missing, never logs value
    - Audit log sanitizer: strip any value matching known API key patterns before writing
    - `ExecutionContext` serializer: strip credential fields before DB write
    - _Requirements: REQ-SECURITY-001_

  - [ ] 27.2 Add input validation middleware in `frankenjoy/api/middleware.py`
    - Request body validated against `AnalysisRequest` Pydantic schema on every route
    - `tenant_id` validated against `TenantLedger` on every request
    - Tool inputs sanitized by `ToolPolicyGate` before execution
    - Invalid input raises `HTTP 422` with explicit message; never silent failure
    - _Requirements: REQ-SECURITY-002_

- [ ] 28. Integrate Web UI with execution trace and evidence display
  - Add `GET /ui/analyze` route: renders analysis form with HTMX polling for async result
  - Add `GET /ui/trace/{request_id}` route: renders full execution trace with stage breakdown
  - Add `GET /ui/evidence/{tenant_id}/{hypothesis_id}` route: renders evidence list with decay weights
  - Add `GET /ui/approvals` route: renders pending approval queue with approve/deny buttons
  - _Requirements: REQ-AUDIT-001, REQ-APPROVAL-003_

- [ ] 29. Checkpoint — Validation & Output complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 30. Implement External API adapter interface and integrations
  - [ ] 30.1 Implement `ExternalAPIAdapter` ABC in `frankenjoy/adapters/external_base.py`
    - Abstract methods: `authenticate(config)`, `fetch_data(endpoint, parameters)`, `normalize_to_evidence(raw_data, mapping)`, `health_check()`
    - `normalize_to_evidence` returns `List[EvidenceRecord]` with `provenance=external_api`
    - _Requirements: REQ-EXTERNAL-001_

  - [ ] 30.2 Implement Google Search Console adapter stub in `frankenjoy/adapters/gsc_adapter.py`
    - OAuth2 authentication flow
    - Fetch indexing status, queries, coverage
    - Normalize to evidence records
    - _Requirements: REQ-EXTERNAL-001_

  - [ ]* 30.3 Write unit tests for External API adapters
    - Mock HTTP responses; test `normalize_to_evidence` output structure
    - Test authentication failure handling
    - _Requirements: REQ-EXTERNAL-001_

- [ ] 31. Implement Research & Discovery module
  - Create `frankenjoy/domain/research.py`
  - `ResearchModule.investigate(hypothesis, context)` → discovers evidence via tool execution and external APIs
  - Configurable investigation depth
  - All discovered evidence stored via `EvidenceManager` with `provenance=research_discovery`
  - _Requirements: REQ-RESEARCH-001_

- [ ] 32. Implement SEO domain module
  - Create `frankenjoy/domain/seo/`: `tools.py` (keyword analysis, content optimization, link analysis), `hypotheses.py` (keyword effectiveness, content quality, backlink impact), `recommender.py` (H1 optimization, keyword placement, metadata recommendations)
  - Integrates with core engine via `ToolRegistry.register()` — zero core engine modifications
  - _Requirements: REQ-SEO-001_

- [ ] 33. Implement GEO domain module
  - Create `frankenjoy/domain/geo/`: `tools.py` (visibility detection, generative answer analysis), `hypotheses.py` (discoverability, citation opportunities), `recommender.py` (visibility improvements, citation opportunities)
  - GEO-specific evidence types (AI engine mentions, featured snippets) stored via `EvidenceManager`
  - Integrates with core engine via `ToolRegistry.register()` — zero core engine modifications
  - _Requirements: REQ-GEO-001_

- [ ] 34. Implement optional Rewards and Advertising modules
  - Create `frankenjoy/domain/rewards.py`: `RewardsModule` with `compute_rewards`, `optimize_recommendation_order`, `track_reward_outcomes`
  - Create `frankenjoy/domain/advertising.py`: `AdvertisingModule` with `select_advertisements`, `track_ad_impressions`, `compute_ad_relevance`
  - Both modules disabled by default via config flag; core pipeline unaffected when disabled
  - _Requirements: REQ-REWARDS-001, REQ-ADVERTISING-001_

- [ ] 35. Add performance instrumentation
  - Add `frankenjoy/core/metrics.py`: P50/P90/P99 latency tracking per stage via `time.perf_counter`
  - Stage-wise latency stored in `ExecutionContext.execution_trace`
  - Provider latency tracked per adapter call; stored in `ProviderAttempt`
  - `GET /api/metrics` route exposes aggregated metrics JSON
  - Memory footprint measurement at startup via `psutil.Process.memory_info()`
  - _Requirements: REQ-PERF-001, REQ-PERF-002_

- [ ] 36. Write end-to-end integration tests
  - [ ]* 36.1 Write integration test: full cascade deterministic → Bayesian → AI
    - Use `StubApprovalSystem` (auto-approve), mock OpenAI and Anthropic
    - Verify complete trace in `AuditLog`
    - _Requirements: REQ-CASCADE-001, REQ-AUDIT-001_

  - [ ]* 36.2 Write integration test: early exit after deterministic stage
    - Set confidence threshold below deterministic result; verify Bayesian and AI stages not called
    - _Requirements: REQ-CASCADE-002_

  - [ ]* 36.3 Write integration test: multi-tenant isolation end-to-end
    - Two concurrent tenant requests; verify no evidence cross-contamination
    - _Requirements: REQ-TENANT-001, REQ-CORRECT-001_

  - [ ]* 36.4 Write integration test: provider fallback sequence
    - Mock primary provider failure; verify fallback invoked within retry limits
    - Verify quality failure vs operational failure routing
    - _Requirements: REQ-ROUTER-001, REQ-ROUTER-003_

  - [ ]* 36.5 Write integration test: human approval gate blocks sensitive operation
    - Submit destructive operation; verify it blocks at `ToolPolicyGate`
    - Approve via API; verify operation proceeds and audit entry exists
    - _Requirements: REQ-APPROVAL-002, REQ-APPROVAL-003_

- [ ] 37. Final checkpoint — All phases complete
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP; core pipeline remains functional without them
- Each task references specific requirements for traceability
- Python 3.11+ with `uv` as package manager and runner; `pytest --asyncio-mode=auto` for async tests
- Property-based tests use `hypothesis` with `@given` and `@settings(max_examples=200)` for statistical confidence
- All 10 correctness properties from `requirements.md` are covered: Properties 1–10 map to tasks 2.2, 23.2, 14.2, 14.3, 14.4, 24.2, 10.3, 10.4, 9.2, 3.2 respectively
- Provider model IDs and pricing are NEVER hardcoded; all read from `config.json` via `ProviderConfig`
- `StubApprovalSystem` enables fully deterministic tests without real human interaction
- SEO and GEO modules plug into core via `ToolRegistry` with zero modifications to core engine

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "3.1", "4"] },
    { "id": 2, "tasks": ["2.2", "3.2"] },
    { "id": 3, "tasks": ["5", "9.1"] },
    { "id": 4, "tasks": ["9.2"] },
    { "id": 5, "tasks": ["6"] },
    { "id": 6, "tasks": ["7.1", "8.1", "11.1", "12"] },
    { "id": 7, "tasks": ["7.2", "8.2", "10.1", "11.2"] },
    { "id": 8, "tasks": ["10.2"] },
    { "id": 9, "tasks": ["10.3", "10.4"] },
    { "id": 10, "tasks": ["13"] },
    { "id": 11, "tasks": ["14.1"] },
    { "id": 12, "tasks": ["14.2", "14.3", "14.4", "15.1"] },
    { "id": 13, "tasks": ["15.2"] },
    { "id": 14, "tasks": ["16"] },
    { "id": 15, "tasks": ["17.1", "21"] },
    { "id": 16, "tasks": ["17.2", "18.1", "19.1", "20.1"] },
    { "id": 17, "tasks": ["18.2", "19.2", "20.2"] },
    { "id": 18, "tasks": ["22"] },
    { "id": 19, "tasks": ["23.1", "24.1", "26", "27.1", "27.2"] },
    { "id": 20, "tasks": ["23.2", "24.2", "25.1"] },
    { "id": 21, "tasks": ["25.2"] },
    { "id": 22, "tasks": ["28"] },
    { "id": 23, "tasks": ["29"] },
    { "id": 24, "tasks": ["30.1", "31", "34", "35"] },
    { "id": 25, "tasks": ["30.2", "32", "33"] },
    { "id": 26, "tasks": ["30.3"] },
    { "id": 27, "tasks": ["36.1", "36.2", "36.3", "36.4", "36.5"] },
    { "id": 28, "tasks": ["37"] }
  ]
}
```
