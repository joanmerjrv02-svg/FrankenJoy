# Requirements Document

## Introduction

## Overview

FrankenJoy v0.0 is a hybrid intelligence engine combining deterministic computation, Bayesian reasoning, probabilistic recommendations, and multi-model AI fallback for SEO and Generative Engine Optimization (GEO) applications. The system must support multi-tenant isolation, early-exit paths, human approval gates for sensitive operations, and complete audit trails with independent reasoning and verification status tracking.

**Core Principles:**
1. Cascade execution: deterministic → probabilistic → AI fallback
2. Early exit when confidence exceeds threshold at any stage
3. Human approval REQUIRED before ALL sensitive operations
4. Independent reasoning_method and verification_status attributes
5. Multi-provider orchestration with configurable, validated models and pricing
6. Acyclic dependencies for HumanApproval system integration
7. Bounded retries, cumulative deadlines, budget enforcement
8. Full explainability through evidence provenance and audit trails

## Requirements

### Functional Requirements

### REQ-TENANT-001: Multi-Tenant Isolation
Data from one tenant cannot be accessed or leaked to another tenant.

**Acceptance Criteria:**
- All database queries include mandatory tenant_id filtering in WHERE clause
- Cross-tenant reads are impossible by design
- Tenant validation occurs before every request
- Tenant-scoped data, evidence, and execution history enforced

### REQ-TENANT-002: Tenant Quota Management
Tenants have configurable, enforced quotas for requests and AI tokens.

**Acceptance Criteria:**
- Quota configuration stored per tenant
- Usage tracking against quotas before operation execution
- Operations rejected if quota exceeded
- Usage records immutable and auditable

### REQ-REQUEST-001: Request Profiling
RequestProfiler analyzes incoming requests for complexity and optimal strategy selection.

**Acceptance Criteria:**
- Request type classification (deterministic, probabilistic, ai_required)
- Complexity score computation (0.0-1.0)
- Execution strategy selection based on complexity
- Resource budget allocation based on strategy
- Early exit threshold determination

### REQ-REQUEST-002: Request Deadline Management
Every request has a global deadline set at entry time.

**Acceptance Criteria:**
- Deadline set from request start time + configurable timeout
- Deadline never extended by retries or stage transitions
- All stages aware of remaining time
- Best current result returned if deadline approached

### REQ-CASCADE-001: Cascade Execution Flow
CascadeOrchestrator orchestrates the deterministic → probabilistic → AI fallback sequence.

**Acceptance Criteria:**
- Deterministic stage executes first with early-exit check
- Bayesian stage executes second with early-exit check
- AI fallback stage executes third if needed
- Validation stage executes before final output
- All stages respect global deadline
- Stage transitions logged in audit trail

### REQ-CASCADE-002: Early Exit After Deterministic Stage
Early exit is available after deterministic tool execution.

**Acceptance Criteria:**
- Confidence score computed from deterministic results
- If confidence > configurable threshold, return appropriate verification_status result immediately
- If threshold not met, continue to Bayesian stage
- Early exit logged in execution trace

### REQ-CASCADE-003: Early Exit After Bayesian Stage
Early exit is available after Bayesian inference.

**Acceptance Criteria:**
- Posterior confidence computed from Bayesian inference
- If confidence > configurable threshold, return TESTED result immediately
- If threshold not met, continue to AI fallback
- Early exit logged in execution trace

### REQ-BELIEF-001: Beta-Bernoulli Bayesian Inference
BeliefEngine implements Beta-Bernoulli conjugate prior inference.

**Acceptance Criteria:**
- Posterior computed from evidence with configurable prior (default: alpha=1, beta=1)
- Posterior calculation mathematically correct: alpha += evidence.reliability if outcome, else beta +=
- No randomness in posterior computation
- Identical evidence + priors + current time = identical posterior

### REQ-BELIEF-002: Credible Intervals
BeliefEngine computes 95% credible intervals for uncertainty quantification.

**Acceptance Criteria:**
- Credible interval lower bound: 2.5th percentile of beta distribution
- Credible interval upper bound: 97.5th percentile of beta distribution
- Interval stored with posterior snapshot
- Interval used for confidence threshold evaluation

### REQ-BELIEF-003: Temporal Evidence Decay
Evidence weight decreases with age via exponential decay.

**Acceptance Criteria:**
- Decay function: weight(t) = exp(-ln(2) * hours_elapsed / (90 * 24))
- 90-day half-life: evidence at day 90 has weight 0.5
- Older evidence always has weight <= newer evidence
- Decay weights deterministic and reproducible

### REQ-BELIEF-004: Expected Loss Computation
BeliefEngine computes expected loss for decision-making under uncertainty.

**Acceptance Criteria:**
- Expected loss = sum(probability(action_outcome) * loss_value(outcome)) for all outcomes
- Loss function specified by calling component
- Used by ModelRouter for provider selection decisions

### REQ-EVIDENCE-001: Evidence Storage with Provenance
Evidence stored with full provenance and reliability tracking.

**Acceptance Criteria:**
- Evidence fields: id, tenant_id, hypothesis_id, observation_type, outcome, reliability, timestamp, provenance, metadata
- Provenance includes source (tool/external_api/manual/bayesian_update/ai_provider)
- Reliability score (0.0-1.0) stored with each evidence
- Evidence immutable after storage

### REQ-EVIDENCE-002: Evidence Deduplication
Identical evidence is not stored multiple times.

**Acceptance Criteria:**
- Deduplication key: (tenant_id, hypothesis_id, observation_type, timestamp, provenance)
- Duplicate detection before storage
- Duplicate evidence returns existing evidence_id
- Deduplication enforced at tenant boundary (no cross-tenant deduplication)

### REQ-EVIDENCE-003: Posterior Snapshots
Posterior distributions stored separately from evidence with full reproducibility.

**Acceptance Criteria:**
- Posterior snapshot fields: id, tenant_id, hypothesis_id, model_version, alpha, beta, prior_alpha, prior_beta, evidence_ids, credible_interval_lower/upper, credible_level, computed_at
- evidence_ids JSON array contains exact evidence IDs used in calculation
- Posterior reproducible by recalculating with stored evidence_ids and priors
- Multiple snapshots per hypothesis tracked over time

### REQ-ROUTER-001: Multi-Provider Orchestration
ModelRouter selects AI providers based on expected utility.

**Acceptance Criteria:**
- Support for >=2 real AI providers (OpenAI, Anthropic minimum)
- Provider selection based on expected utility calculation
- Expected utility includes: P_success, Value, Cost, Latency_penalty, Risk
- Sequential fallback: attempt primary provider, then fallback, then next
- Bounded fallback: max 2 attempts per provider type

### REQ-ROUTER-002: Expected Utility Routing with Latency
Provider selection includes latency as a penalty factor.

**Acceptance Criteria:**
- Latency_penalty = max(0, (measured_latency_ms - budget_ms) * 0.001)
- Providers with high latency and tight deadlines deprioritized
- Expected utility formula: (P_success * Value) - Cost - Latency_penalty - (Risk * Penalty)
- Routing decisions logged with utility scores for each provider

### REQ-ROUTER-003: Quality vs Operational Failure Distinction
Router distinguishes between result quality failures and operational failures.

**Acceptance Criteria:**
- Quality failure: Provider returned invalid/inaccurate response (try next provider)
- Operational failure: Timeout/network error/unavailable (may retry same provider)
- Different retry strategies for each failure type
- Both logged with distinct failure classification

### REQ-ADAPTER-001: Provider Adapter Contract
ProviderAdapter defines standardized interface for all providers.

**Acceptance Criteria:**
- Abstract base class with required methods: execute, get_capabilities, estimate_cost, validate_response, health_check
- All providers inherit from ProviderAdapter
- Interface enforces consistent behavior across providers

### REQ-ADAPTER-002: OpenAI Provider Implementation
OpenAI adapter implements GPT-4 Turbo integration.

**Acceptance Criteria:**
- Model ID configurable via config file (not hardcoded)
- Pricing (input/output per 1K tokens) configurable
- API key from environment variable
- Cost estimation before API call
- Token counting for accurate billing
- Timeout enforcement
- Response validation

### REQ-ADAPTER-003: Anthropic Provider Implementation
Anthropic adapter implements Claude 3 integration.

**Acceptance Criteria:**
- Model ID configurable via config file (not hardcoded)
- Pricing (input/output per 1K tokens) configurable
- API key from environment variable
- Cost estimation before API call
- Token counting for accurate billing
- Timeout enforcement
- Response validation

### REQ-ADAPTER-004: Provider Configuration Validation
Provider configuration validated at startup.

**Acceptance Criteria:**
- All required fields present: type, model_id, pricing, timeout
- Model IDs validated against provider specifications
- Pricing validated as non-negative numbers
- Timeouts validated as positive integers
- Invalid configuration causes startup failure
- No silent fallbacks for missing configuration

### REQ-ADAPTER-005: Configurable Provider Models Without Mandatory Defaults
Provider model IDs and pricing require explicit configuration.

**Acceptance Criteria:**
- NO hardcoded model IDs (e.g., gpt-4-turbo-preview)
- NO hardcoded pricing values
- Each provider must explicitly declare type, model_id, and pricing
- Configuration file is source of truth
- Deployment requires explicit provider configuration

### REQ-TOOL-001: Tool Registry
ToolRegistry maintains catalog of available tools.

**Acceptance Criteria:**
- Tool registration with metadata: name, inputs, outputs, cost, timeout
- Tool discovery by name or capability
- Tool metadata queryable
- Tool health/performance tracking
- Tool compatibility validation

### REQ-TOOL-002: Tool Policy Gate
ToolPolicyGate enforces security policies.

**Acceptance Criteria:**
- Input validation and sanitization before tool execution
- Permission checks for restricted tools
- Rate limiting enforcement
- Cost controls and budget checks
- Sensitive operation detection
- Human approval enforcement (see REQ-APPROVAL-*)
- Audit logging of all gate decisions

### REQ-TOOL-003: Tool Executor
ToolExecutor executes tools with bounded resources.

**Acceptance Criteria:**
- Tool execution with timeout enforcement
- Resource monitoring (CPU, memory)
- Failure handling and error classification
- Execution trace generation
- Result validation

### REQ-TOOL-004: Bounded Execution Control
Execution control enforces retries, deadlines, budgets.

**Acceptance Criteria:**
- Operation-specific retries: Tools (3), Providers (2)
- Exponential backoff: 100ms, 500ms, 1000ms
- Cumulative deadline never extended by retries
- Budget enforcement: Operations rejected if predicted cost exceeds remaining
- Circuit breaker: 3 consecutive failures mark provider unhealthy for 5 minutes

### REQ-APPROVAL-001: HumanApproval Interface (Early Integration)
HumanApproval system integrated before all sensitive execution.

**Acceptance Criteria:**
- HumanApprovalSystem as pure interface (no cascade dependencies)
- ToolPolicyGate depends on HumanApprovalSystem
- CascadeOrchestrator does NOT directly depend on approval
- All approval decisions are synchronous blocks
- Acyclic dependency graph verified

### REQ-APPROVAL-002: Approval Required Before Sensitive Operations
Sensitive operations MUST be approved by human before execution.

**Acceptance Criteria:**
- Deterministic Stage: Destructive tools, external APIs, system modifications blocked until approved
- Bayesian Stage: Evidence/belief modifications blocked until approved
- AI Stage: LLM calls exceeding cost threshold blocked until approved
- Validation Stage: State mutations blocked until approved
- Output Stage: External publication blocked until approved
- Cross-tenant access ALWAYS denied (never approved)

### REQ-APPROVAL-003: Approval Workflow
Approval workflow manages request, review, decision, audit.

**Acceptance Criteria:**
- Operation flagged as sensitive by ToolPolicyGate
- Approval request submitted with full context, reasoning, cost estimate
- Human review required (synchronous block)
- Approval decision (approve/deny) logged with timestamp, reviewer_id, reason
- Rejection returns to user with detailed explanation
- All decisions immutable and auditable

### REQ-VERIFY-001: Result Verification
VerifierAndLearner validates results before output.

**Acceptance Criteria:**
- Deterministic result validation: Type checking, schema validation
- Bayesian result validation: Posterior distribution validation, evidence consistency
- AI result validation: Output format checking, response classification
- Quality vs operational failure classification
- Validation logged with reasoning

### REQ-VERIFY-002: Feedback Collection and Learning
VerifierAndLearner collects feedback and updates beliefs.

**Acceptance Criteria:**
- User feedback collection after recommendations delivered
- Feedback processing: Extract signal for belief updates
- Belief model updates: Alpha/Beta adjusted based on verified outcomes
- Learning logged with evidence chain
- Feedback-to-learning latency minimized

### REQ-RECOVERY-001: Context Recovery
ContextRecovery preserves and restores execution state.

**Acceptance Criteria:**
- Execution context saved at key stages
- Context restoration after provider failures
- Context cleanup for expired requests
- Resumable execution from saved context
- State consistency verified after recovery

### REQ-RESEARCH-001: Research & Discovery Module
Research & Discovery autonomously gathers evidence.

**Acceptance Criteria:**
- Autonomous evidence discovery for hypotheses
- Cross-reference validation across domains
- Investigation depth configurable
- External knowledge source integration
- Investigation results stored as evidence with provenance

### REQ-RECOMMEND-001: Recommendation Generation
RecommendationEngine generates actionable recommendations.

**Acceptance Criteria:**
- Confidence score computed from reasoning chain
- Explanation generated from execution trace
- Verification status assigned (appropriate verification_status/TESTED/VERIFIED)
- Reasoning method recorded (deterministic/bayesian/ai_provider)
- Expected impact estimated
- Recommendations ranked by confidence and impact

### REQ-RECOMMEND-002: Independent Reasoning Method and Verification Status
Reasoning method and verification status are independent attributes.

**Acceptance Criteria:**
- reasoning_method field: DETERMINISTIC, BAYESIAN, LLM, HYBRID
- verification_status field: UNVERIFIED (or other appropriate status), 'TESTED', 'VERIFIED'
- appropriate verification_status: Deterministic stage result only
- TESTED: Result verified as correct
- VERIFIED: Validator confirmation
- Result can have any (reasoning_method, verification_status) combination
- Recommendation records both attributes independently

### REQ-EXTERNAL-001: External API Adapter Interface
External API adapters support integration with external services.

**Acceptance Criteria:**
- Abstract contract: authenticate, fetch_data, normalize_to_evidence, health_check
- Support for Google Search Console API (indexing, queries, coverage)
- Support for Google Analytics 4 API (traffic, behavior, conversions)
- Support for SEO tools APIs (domain authority, backlinks, keywords)
- Support for GEO-specific APIs (search engine visibility, generative results)
- Raw data normalized to evidence records

### REQ-REWARDS-001: Rewards Module (Optional)
Rewards module optimizes recommendations for business goals (optional).

**Acceptance Criteria:**
- Compute rewards for recommendations
- Reorder recommendations by business value
- Track reward outcomes for learning
- Integration optional (can be disabled)
- Does not impact core recommendation generation

### REQ-ADVERTISING-001: Advertising Module (Optional)
Advertising module selects relevant ads (optional).

**Acceptance Criteria:**
- Ad selection based on recommendation context
- Impression tracking
- Relevance scoring
- Integration optional (can be disabled)
- Does not impact core recommendation generation

### REQ-DOCTOR-001: Environment Doctor Diagnostics
Environment Doctor provides development environment diagnostics.

**Acceptance Criteria:**
- Detect installed tools (Python, Node.js, Git, etc.)
- Inspect environment variables and PATH
- Validate IDE integration (Kiro, VS Code)
- Check Git repository status
- Generate diagnostic report
- Standalone operation (no core engine dependencies)

### REQ-AUDIT-001: Complete Audit Trail
Audit log captures all events for explainability.

**Acceptance Criteria:**
- Record execution stages with timestamps
- Track tool executions with inputs/outputs
- Log provider selections and fallback attempts
- Maintain evidence of all decisions
- Full trace for each request
- Immutable audit records
- Include: request_id, operation_id, actor, result, error, timestamp

### REQ-AUDIT-002: Approval Decision Audit
All approval decisions logged in audit trail.

**Acceptance Criteria:**
- Operation ID, decision (approve/deny), reviewer_id, timestamp logged
- Decision reason/explanation captured
- Linked to request and operation context
- Immutable and permanent
- Queryable by operation or reviewer

## Non-Functional Requirements

### REQ-PERF-001: Performance Measurement
Performance targets measured, not assumed.

**Acceptance Criteria:**
- Response time tracked: P50, P90, P99 latency
- Stage-wise latency breakdown recorded
- Provider latency tracking (OpenAI ~0.8s, Anthropic ~1.2s, local <0.5s)
- Memory usage tracked: idle and active footprints
- Metrics exposed for monitoring

### REQ-PERF-002: Resource Consumption
Resource consumption measured and constrained.

**Acceptance Criteria:**
- Memory footprint measured at startup and during operation
- Database connection pooling configured
- Cache hit rates tracked
- Resource budgets per request enforced
- Actual consumption reported with recommendations

### REQ-SECURITY-001: Credential Management
Credentials stored securely, never logged or exposed.

**Acceptance Criteria:**
- API keys from environment variables only (not config files)
- Credentials never logged in audit trail
- Credentials never serialized in context objects
- Validation of credential format before use

### REQ-SECURITY-002: Input Validation
All inputs validated and sanitized.

**Acceptance Criteria:**
- Request inputs validated against schema
- Tenant ID validated on every request
- Tool inputs sanitized before execution
- External API inputs validated
- Invalid input raises clear error (never silent failure)

### REQ-IDEMPOTENCY-001: Idempotent Operations
Idempotent operations produce consistent results.

**Acceptance Criteria:**
- Tool executions with same inputs produce same outputs
- Bayesian updates with same evidence produce same posteriors
- Approval decisions with same context produce same result
- Request retries produce same final result

### REQ-FAULT-001: Fault Tolerance
System recovers gracefully from failures.

**Acceptance Criteria:**
- Provider failures don't crash system
- Context recovery enables resumable execution
- Best current result returned on deadline approach
- Errors logged with resolution suggestions
- Graceful degradation to lower confidence results

### REQ-SEO-001: SEO Domain Module
SEO module provides domain-specific analysis (example implementation).

**Acceptance Criteria:**
- SEO-specific tools: keyword analysis, content optimization, link analysis
- SEO hypotheses: keyword effectiveness, content quality, backlink impact
- SEO-specific evidence types
- SEO recommendations: H1 optimization, keyword placement, metadata
- Integration with core engine without modification

### REQ-GEO-001: Generative Engine Optimization Module
GEO module analyzes visibility in AI-powered search engines (example implementation).

**Acceptance Criteria:**
- GEO-specific tools: visibility detection, generative answer analysis
- GEO hypotheses: discoverability, citation opportunities
- GEO-specific evidence types (AI engine mentions, featured snippets)
- GEO recommendations: visibility improvements, citation opportunities
- Integration with core engine without modification

## Correctness Properties

### REQ-CORRECT-001: Tenant Isolation Property
Data from one tenant cannot be accessed by or leaked to another tenant.

**Acceptance Criteria:**
- All database queries include mandatory tenant_id filtering
- Cross-tenant reads impossible by design
- Testing: Attempt cross-tenant access, verify rejection

### REQ-CORRECT-002: Evidence Authenticity Property
Only verified evidence updates belief models. LLM-generated statements cannot directly influence Bayesian posteriors without verification.

**Acceptance Criteria:**
- Unverified LLM output stored separately
- Only validator-confirmed evidence updates beliefs
- Testing: Inject unverified evidence, verify no posterior change

### REQ-CORRECT-003: Posterior Reproducibility Property
Given identical evidence records with timestamps, identical priors, and identical current time, Bayesian posterior computation produces identical results.

**Acceptance Criteria:**
- Temporal decay weights deterministic: exp(-ln(2) * hours / (90*24))
- No randomness in posterior calculation
- Testing: Compute same posterior twice, verify byte-for-byte equality

### REQ-CORRECT-004: Bayesian Consistency Property
Posterior calculations follow Beta-Bernoulli conjugate prior rules. Alpha/Beta increase monotonically with evidence (pre-decay).

**Acceptance Criteria:**
- For each evidence: if outcome, alpha += reliability, else beta += reliability
- Never decrease alpha or beta
- Testing: Verify alpha/beta non-decreasing with evidence

### REQ-CORRECT-005: Temporal Monotonicity Property
Older evidence receives weight <= newer evidence. Evidence weight never increases with age.

**Acceptance Criteria:**
- decay_weight(t1) <= decay_weight(t2) for t1 < t2
- Testing: Compare weights of evidence at different ages

### REQ-CORRECT-006: Reasoning/Verification Separation Property
reasoning_method and verification_status are independent dimensions. Verification status is NEVER assigned based solely on reasoning method.

**Acceptance Criteria:**
- reasoning_method: DETERMINISTIC, BAYESIAN, LLM, HYBRID
- verification_status: UNVERIFIED, TESTED, VERIFIED, FAILED
- Each recommendation records both independently
- DETERMINISTIC results can have any verification_status
- BAYESIAN results can have any verification_status
- LLM results can have any verification_status
- Verification status assigned only through explicit validation, not method
- Testing: Verify same method produces different verification statuses with different validation outcomes

### REQ-CORRECT-007: Bounded Execution Property
Every operation has global deadline set at request entry. No operation extends global deadline.

**Acceptance Criteria:**
- Deadline set from start + configurable timeout
- Deadline never extended
- Deadline checked before each operation
- Testing: Verify deadline respected across stage transitions

### REQ-CORRECT-008: Budget Enforcement Property
Total cost across stages <= authorized budget. No operation executes if predicted cost exceeds budget.

**Acceptance Criteria:**
- Cumulative cost tracking across stages
- Pre-execution cost validation
- Operations rejected if exceeding budget
- Testing: Verify cost limits enforced, expensive operations rejected

### REQ-CORRECT-009: Human Approval Property
No sensitive operation executes without prior human approval. Approval decisions logged with metadata.

**Acceptance Criteria:**
- Sensitive operations identified before execution
- Approval request submitted and waits for human decision
- Approval logged with timestamp, reviewer, decision
- Testing: Verify sensitive operations blocked until approved

### REQ-CORRECT-010: Audit Trail Completeness Property
Every execution stage, tool execution, provider attempt, approval decision, and verification recorded in immutable audit log.

**Acceptance Criteria:**
- All operations recorded with: timestamp, tenant_id, operation_id, actor, result, error
- Audit log immutable after recording
- No operations without audit entry
- Testing: Verify every operation appears in audit log

## Acceptance Criteria Summary

Each requirement must satisfy all acceptance criteria before marking complete.

Requirements are traceable to design components via ID prefix (REQ-COMPONENT-NUMBER).

All 16+ architectural components have corresponding requirements.

Correctness properties are formally testable and measurable.

Non-functional requirements include performance, security, and fault tolerance.

Optional modules (Rewards, Advertising) documented as optional and non-blocking.

Domain modules (SEO, GEO) implemented as examples without modifying core engine.


## Glossary

**Alpha/Beta**: Parameters of Beta distribution for Bayesian inference. Alpha = successes, Beta = failures.

**Approval Gate**: Policy enforcement point that blocks sensitive operations until human approval received.

**Audit Trail**: Immutable log of all operations, decisions, and state changes for explainability and compliance.

**Bayesian Inference**: Probabilistic reasoning combining evidence with priors using Beta-Bernoulli conjugate distribution.

**Cascade**: Execution model proceeding through deterministic → probabilistic → AI stages with early exits.

**Credible Interval**: Bayesian uncertainty interval (95% by default) containing true parameter with 95% probability.

**Early Exit**: Return result before attempting more expensive stages, verification status assigned independently.

**Evidence**: Observed fact with provenance, timestamp, reliability, and outcome (true/false).

**Expected Loss**: Weighted sum of potential losses for each action under uncertainty.

**Expected Utility**: Metric for provider selection: (P_success * Value) - Cost - Latency - Risk*Penalty.

**GEO**: Generative Engine Optimization - visibility and citation opportunities in AI-powered search engines.

**Human Approval**: Manual review and decision required before sensitive/destructive operations execute.

**LLM**: Large Language Model (OpenAI GPT-4, Anthropic Claude, etc.).

**Posterior**: Updated probability distribution after incorporating evidence into prior.

**Provenance**: Source and chain of origin for evidence (which tool/API/manual source generated it).



**SEO**: Search Engine Optimization - traditional search engine visibility and optimization.

**Sensitive Operation**: Destructive, expensive, or high-risk operation requiring human approval.

**TESTED**: Result from verified Bayesian inference on validated evidence.

**Temporal Decay**: Evidence weight reduction with age via exponential decay function.

**Tenant**: Isolated customer/user namespace with separate data, quota, and execution history.



**VERIFIED**: Result from validator confirmation or manual human review.




