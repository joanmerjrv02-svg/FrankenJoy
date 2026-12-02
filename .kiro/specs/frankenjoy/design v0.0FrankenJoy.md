# FrankenJoy v0.0 Design Document

## Overview

FrankenJoy v0.0 is a hybrid intelligence engine that orchestrates deterministic computation, Bayesian reasoning, and multi-model AI fallback for SEO and Generative Engine Optimization (GEO) applications. The core architecture remains domain-independent, with SEO and GEO as initial application modules.

**Key Characteristics:**
- Cascade execution model: deterministic → probabilistic → AI fallback
- Multi-tenant isolation with granular quota control
- Full explainability through evidence provenance and execution traces
- Multi-provider AI orchestration with expected utility routing
- Bayesian inference with temporal evidence decay and credible intervals
- Distinction between REASONED (deterministic), TESTED (probabilistic), and VERIFIED (validated) results

**Success Criteria:**
- All 16 architectural components fully functional
- Two real AI providers (OpenAI, Anthropic) with fallback
- Multi-tenant isolation enforced
- Early-exit paths active after deterministic and Bayesian stages
- Human approval gates for sensitive operations
- Complete audit trail and explainability

## Architecture

### Core Execution Model

FrankenJoy executes in a carefully orchestrated cascade:

1. **Deterministic Stage** → ToolRegistry → ToolPolicyGate → ToolExecutor (reasoning_method: DETERMINISTIC)
2. **Early Exit Check** → If confidence exceeds threshold, return early
3. **Bayesian Stage** → EvidenceManager → BeliefEngine (reasoning_method: BAYESIAN)
4. **Early Exit Check** → If confidence exceeds threshold, return early
5. **AI Fallback Stage** → ModelRouter → ProviderAdapter (reasoning_method: LLM) (OpenAI/Anthropic/Local)
6. **Validation Stage** → VerifierAndLearner → HumanApproval
7. **Output Stage** → RecommendationEngine (verification_status: VERIFIED after validation)

### System Architecture Diagram

\\\
┌────────────────────────────────────────────────────┐
│ INPUT: API / CLI / Web UI                          │
└────────────────────┬───────────────────────────────┘
                     │
┌────────────────────▼───────────────────────────────┐
│ EXECUTION CONTROLLER                               │
│ ├─ RequestProfiler: Request analysis & strategy    │
│ ├─ TenantLedger: Multi-tenant isolation & quotas   │
│ └─ CascadeOrchestrator: Flow coordination          │
└────────────────────┬───────────────────────────────┘
                     │
┌────────────────────▼───────────────────────────────┐
│ STAGE 1: DETERMINISTIC (reasoning_method)                  │
│ ├─ ToolRegistry: Tool discovery                    │
│ ├─ ToolPolicyGate: Security & policy gates         │
│ ├─ ToolExecutor: Bounded execution                 │
│ └─ AuditLog: Trace collection                      │
└────────────────────┬───────────────────────────────┘
                     │
                 ┌───▼────┐
                 │ Exit?  │◄─ Confidence > Threshold
                 └───┬────┘
                     │ No
┌────────────────────▼───────────────────────────────┐
│ STAGE 2: BAYESIAN (reasoning_method)                         │
│ ├─ EvidenceManager: Evidence storage               │
│ ├─ BeliefEngine: Beta-Bernoulli inference          │
│ └─ Temporal Decay: Evidence reliability            │
└────────────────────┬───────────────────────────────┘
                     │
                 ┌───▼────┐
                 │ Exit?  │◄─ Confidence > Threshold
                 └───┬────┘
                     │ No
┌────────────────────▼───────────────────────────────┐
│ STAGE 3: AI FALLBACK                               │
│ ├─ ModelRouter: Expected utility provider routing  │
│ ├─ ProviderAdapter: OpenAI, Anthropic, Local       │
│ └─ Passenger/Node: Edge model execution            │
└────────────────────┬───────────────────────────────┘
                     │
┌────────────────────▼───────────────────────────────┐
│ STAGE 4: VALIDATION & LEARNING (verification_status assignment)          │
│ ├─ VerifierAndLearner: Result validation           │
│ ├─ HumanApproval: Approval workflows               │
│ └─ ContextRecovery: State preservation             │
└────────────────────┬───────────────────────────────┘
                     │
┌────────────────────▼───────────────────────────────┐
│ OUTPUT & OPTIONAL MODULES                          │
│ ├─ RecommendationEngine: Confidence scores         │
│ ├─ Research & Discovery: Knowledge expansion       │
│ ├─ Rewards & Advertising: Optional domains         │
│ └─ AuditLog: Full trace                            │
└────────────────────┬───────────────────────────────┘
                     │
         ┌───────────▼────────────┐
         │ Results with Evidence  │
         │ & Verification Status  │
         └───────────────────────┘

PARALLEL SUBSYSTEMS:
├─ Environment Doctor: Development diagnostics
├─ ContextRecovery: State management
└─ AuditLog: Lifecycle event tracking
\\\

### Technology Stack

**Backend:**
- Python 3.11+ (core reasoning, Bayesian inference, API)
- FastAPI (REST API framework with async support)
- SQLAlchemy (ORM for database access)
- pydantic (data validation and serialization)
- structlog (structured logging)
- NumPy (numerical computation for Bayesian math)

**Frontend:**
- HTMX (HTML-driven dynamic updates)
- Alpine.js (lightweight JavaScript interactivity)
- Tailwind CSS (styling)

**Data & Infrastructure:**
- SQLite with JSON1 extension (embedded multi-tenant database)
- JSON (configuration files)

**AI Provider Integration:**
- OpenAI API (Chat Completions GPT-4 Turbo)
- Anthropic API (Messages Claude 3)
- LiteLLM optional layer (provider abstraction)

**Testing & Quality:**
- pytest (unit testing framework)
- hypothesis (property-based testing)
- pytest-asyncio (async test support)
- pytest-mock (mocking and patching)

**Development Tools:**
- uv (Python package manager and runner)
- ruff (fast Python linting)
- black (code formatting)
- pre-commit (git hooks)

### Implementation Phases by Dependency

**Phase 1: Foundation** (No external dependencies)
- TenantLedger & isolation framework
- AuditLog system (structured logging)
- Persistence layer (SQLite schema, models)
- Web UI skeleton (FastAPI + HTMX/Alpine)
- Environment Doctor module

**Phase 2: Deterministic Engine** (Depends on Phase 1)
- RequestProfiler (request classification, strategy selection)
- ToolRegistry (tool discovery and metadata)
- ToolPolicyGate (security policies, human approval enforcement, rate limiting)
- ToolExecutor (bounded execution, timeouts, budget enforcement)
- EvidenceManager (storage, deduplication, tenant isolation)
- Execution Control (bounded retries, deadlines, circuit breakers)

**Phase 3: Bayesian Core** (Depends on Phase 2)
- BeliefEngine (Beta-Bernoulli inference with temporal decay)
- Credible interval computation (95% credible intervals)
- Temporal evidence decay and weight calculation
- Evidence validation and feedback loops
- CascadeOrchestrator (stage transitions, early-exit logic, approval gates)

**Phase 4: AI Orchestration** (Can proceed in parallel with Phase 5)
- ModelRouter (expected utility routing with latency factor, budget enforcement)
- ProviderAdapter contract with configurable models/pricing
- OpenAI adapter implementation with cost tracking
- Anthropic adapter implementation with cost tracking
- Passenger/Node subsystem (Python-Node bridge, edge models)
- Provider configuration (externalized JSON, not hardcoded)

**Phase 5: Validation & Output** (Depends on Phases 2-4)
- VerifierAndLearner (evidence validation, feedback, learning loops)
- HumanApproval system (approval workflows, audit trail)
- RecommendationEngine (confidence scoring, explainability)
- ContextRecovery (state persistence, failure recovery)
- Web UI integration (trace visualization, evidence display)
- Separation of reasoning method from verification status

**Phase 6: Optional Modules & Polish** (Depends on all phases)
- Research & Discovery module (autonomous investigation)
- Rewards module (business optimization, optional)
- Advertising module (content selection, optional)
- External API adapter interface (Google Search Console, Analytics, etc.)
- SEO domain module (example application)
- GEO domain module (example application)
- End-to-end testing
- Performance measurement and optimization

## Components and Interfaces

### 1. TenantLedger & Isolation

**Purpose:** Multi-tenant management, quota enforcement, data isolation

**Interface:**
\\\python
class TenantLedger:
    async def validate_tenant(tenant_id: str) -> TenantInfo
    async def check_quota(tenant_id: str, operation_type: str) -> QuotaStatus
    async def record_usage(tenant_id: str, record: OperationRecord) -> None
    async def get_data_scope(tenant_id: str) -> DataScope
    async def enforce_isolation(tenant_id: str, resource: Any) -> bool
\\\

### 2. RequestProfiler

**Purpose:** Request analysis, complexity assessment, strategy selection

**Interface:**
\\\python
class RequestProfiler:
    async def profile(request: AnalysisRequest) -> RequestProfile
    async def classify_type(request: AnalysisRequest) -> RequestType
    async def estimate_complexity(request: AnalysisRequest) -> ComplexityScore
    async def select_strategy(profile: RequestProfile) -> ExecutionStrategy
    async def allocate_budget(strategy: ExecutionStrategy) -> ResourceBudget
\\\

### 3. CascadeOrchestrator

**Purpose:** Coordinate execution flow across deterministic → probabilistic → AI stages

**Interface:**
\\\python
class CascadeOrchestrator:
    async def execute_cascade(
        request: AnalysisRequest,
        context: ExecutionContext
    ) -> CascadeResult
    
    async def evaluate_early_exit(
        stage_result: StageResult,
        threshold: float
    ) -> bool
    
    async def handle_stage_transition(
        current_stage: Stage,
        next_stage: Stage,
        context: ExecutionContext
    ) -> None
\\\


### 3a. HumanApproval Interface (Early Integration)

**Purpose:** Approval gate enforcement BEFORE all sensitive execution paths

**HumanApproval Interface (Core Dependency):**
```python
class HumanApprovalSystem(ABC):
    @abstractmethod
    async def requires_approval(
        operation: Operation,
        context: ExecutionContext
    ) -> bool
    
    @abstractmethod
    async def request_approval(
        operation_id: str,
        details: ApprovalRequest
    ) -> ApprovalResponse  # Blocks until human decision
    
    @abstractmethod
    async def check_approval_status(
        operation_id: str
    ) -> ApprovalStatus
    
    @abstractmethod
    async def log_approval_decision(
        operation_id: str,
        decision: str,
        reviewer_id: str,
        reason: str
    ) -> None
```

**Acyclic Dependency Graph:**
- HumanApprovalSystem is a pure interface (no dependencies on cascade components)
- ToolPolicyGate depends on HumanApprovalSystem
- CascadeOrchestrator depends on ToolPolicyGate but NOT on approval implementation
- All approval decisions are SYNCHRONOUS BLOCKS (no circular waits)
- Approval system is initialized BEFORE any cascade execution begins

**Sensitive Operation Definition:**
An operation requires approval if ANY of these conditions are true:
- Destructive (delete, modify, write to persistent state)
- Cost exceeds 80% of authorized budget
- External API call or data export
- System configuration or software installation
- LLM call exceeding configurable cost threshold
- Evidence modification beyond validator threshold
- Cross-tenant data access (always denied, never approved)


### 4. BeliefEngine (Bayesian Core)

**Purpose:** Beta-Bernoulli Bayesian inference with credible intervals

**Key Methods:**
\\\python
class BeliefEngine:
    def compute_posterior(
        evidence_records: List[EvidenceRecord],
        prior_alpha: float = 1.0,
        prior_beta: float = 1.0,
        current_time: datetime = None
    ) -> PosteriorDistribution
    
    def credible_interval(
        posterior: PosteriorDistribution,
        credible_level: float = 0.95
    ) -> CredibleInterval
    
    def expected_loss(
        posterior: PosteriorDistribution,
        actions: List[Action],
        loss_function: Callable
    ) -> Dict[Action, float]
    
    def temporal_decay_weight(
        evidence: EvidenceRecord,
        current_time: datetime,
        half_life: timedelta = timedelta(days=90)
    ) -> float
\\\

**Algorithm: Beta-Bernoulli Posterior Update**
\\\
def compute_posterior(evidence_records, prior_alpha=1.0, prior_beta=1.0):
    alpha = prior_alpha
    beta = prior_beta
    
    for evidence in sorted(evidence_records, key=lambda e: e.timestamp):
        # Temporal decay weight (90-day half-life)
        decay_weight = exp(-0.693 * hours_since(evidence.timestamp) / (90*24))
        adjusted_reliability = evidence.reliability * decay_weight
        
        # Bayesian update
        if evidence.outcome:
            alpha += adjusted_reliability
        else:
            beta += adjusted_reliability
    
    return PosteriorDistribution(
        alpha=alpha,
        beta=beta,
        mean=alpha / (alpha + beta),
        variance=(alpha*beta) / ((alpha+beta)**2 * (alpha+beta+1))
    )
\\\

### 5. ModelRouter (Multi-Provider Orchestration)

**Purpose:** Intelligent provider selection via expected utility

**Interface:**
\\\python
class ModelRouter:
    async def select_provider(
        task: Task,
        constraints: ExecutionConstraints
    ) -> ProviderSelection
    
    async def rank_providers(
        task: Task,
        providers: List[Provider]
    ) -> List[ProviderRanking]
    
    async def handle_failure(
        failure: ExecutionFailure,
        context: ExecutionContext
    ) -> FallbackStrategy
\\\

**Expected Utility Algorithm:**
\\\
ExpectedUtility(provider, task) = 
    P_success(provider, task_type) * Value(task)
    - Cost(provider, task)
    - Latency_penalty(provider)
    - Risk(provider) * Penalty(failure_type)

Where:
- P_success: Historical success rate for task type
- Value: Task-specific business value
- Cost: Provider API cost in cents
- Latency_penalty: max(0, (latency_ms - budget_ms) * 0.001)
- Risk: 1 - P_success
- Penalty: Cost to retry with another provider
\\\

### 6. ProviderAdapter Contract

**Purpose:** Standardized interface for AI providers

**Base Interface:**
\\\python
class ProviderAdapter(ABC):
    @abstractmethod
    async def execute(
        self,
        task: Task,
        context: ExecutionContext
    ) -> ProviderResponse
    
    @abstractmethod
    def get_capabilities(self) -> ProviderCapabilities
    
    @abstractmethod
    def estimate_cost(self, task: Task) -> CostEstimate
    
    @abstractmethod
    def validate_response(
        self,
        response: ProviderResponse,
        task: Task
    ) -> ValidationResult
    
    @abstractmethod
    async def health_check(self) -> HealthStatus
\\\

**Provider Implementations:**

All provider configurations are externalized to JSON config, NOT hardcoded:

- **OpenAI Adapter**: 
  - Configurable model ID (default: gpt-4-turbo-preview)
  - Configurable pricing per 1K tokens (default: 0.03 USD)
  - Configurable max tokens, temperature, timeout
  - Cost tracking and estimation

- **Anthropic Adapter**:
  - Configurable model ID (default: claude-3-opus-20240229)
  - Configurable input/output pricing (default: 0.015/0.075 USD per 1K tokens)
  - Configurable max tokens, temperature, timeout
  - Cost tracking and estimation

- **Local Model Adapter**:
  - Configurable local model path and parameters
  - Configurable cost (typically free or minimal)
  - Configurable timeout and resource limits
  - Useful for development and cost-sensitive operations

**Provider Configuration (JSON):**

All provider model IDs and pricing are REQUIRED to be explicitly configured. No mandatory defaults.

```json
{
  "providers": {
    "primary_provider": {
      "type": "openai|anthropic|local",
      "model_id": "REQUIRED - must specify exact model",
      "api_key_env": "REQUIRED if remote provider",
      "cost_per_1k_input_tokens": "REQUIRED - validated number",
      "cost_per_1k_output_tokens": "REQUIRED for remote providers",
      "max_tokens": "REQUIRED - must be positive",
      "temperature": "optional - 0.0-2.0",
      "timeout_seconds": "REQUIRED - must be positive",
      "enabled": "true|false - allow disabling without deletion"
    },
    "fallback_provider": {
      "type": "anthropic|local|openai",
      "model_id": "REQUIRED - must specify exact model",
      "api_key_env": "REQUIRED if remote provider",
      "cost_per_1k_input_tokens": "REQUIRED - validated number",
      "cost_per_1k_output_tokens": "REQUIRED for remote providers",
      "max_tokens": "REQUIRED - must be positive",
      "timeout_seconds": "REQUIRED - must be positive",
      "enabled": true
    }
  }
}
```

**Provider Configuration Validation Rules:**
- Each provider MUST explicitly declare type, model_id, and pricing
- No provider can inherit from another
- Model IDs must be exact strings matching provider API specifications
- Pricing must be non-negative numbers, validated at startup
- Timeout must be positive, enforced before each request
- Configuration must be validated before system initialization
- Invalid configuration causes startup failure (not silent fallback)

### 6a. External API Adapter Interface

**Purpose:** Standardized contract for external service integration (Google Search Console, Analytics, etc.)

**External API Adapter Contract:**
```python
class ExternalAPIAdapter(ABC):
    @abstractmethod
    async def authenticate(config: Dict[str, Any]) -> bool
    
    @abstractmethod
    async def fetch_data(
        endpoint: str,
        parameters: Dict[str, Any]
    ) -> ExternalDataResult
    
    @abstractmethod
    def normalize_to_evidence(
        raw_data: Any,
        mapping: Dict[str, str]
    ) -> List[EvidenceRecord]
    
    @abstractmethod
    async def health_check() -> HealthStatus
```

**Supported External Integrations:**
- Google Search Console API (indexing, queries, coverage)
- Google Analytics 4 API (traffic, behavior, conversions)
- SEO tools APIs (domain authority, backlinks, keywords)
- GEO-specific APIs (search engine visibility, generative results)

### 6b. Rewards Module Interface

**Purpose:** Optional business optimization module

**Rewards Interface:**
```python
class RewardsModule:
    async def compute_rewards(
        recommendations: List[Recommendation],
        context: ExecutionContext
    ) -> Dict[str, float]
    
    async def optimize_recommendation_order(
        recommendations: List[Recommendation],
        rewards: Dict[str, float]
    ) -> List[Recommendation]
    
    async def track_reward_outcomes(
        recommendation_id: str,
        outcome: RewardOutcome
    ) -> None
```

**Rewards Responsibilities:**
- Compute value/reward scores for recommendations
- Optimize recommendation ranking by business goals
- Track outcomes and feedback for learning
- Optional: integrate with marketing platforms

### 6c. Advertising Module Interface

**Purpose:** Optional monetization and content recommendation module

**Advertising Interface:**
```python
class AdvertisingModule:
    async def select_advertisements(
        recommendations: List[Recommendation],
        inventory: List[Advertisement],
        context: ExecutionContext
    ) -> List[Advertisement]
    
    async def track_ad_impressions(
        ad_id: str,
        context: ExecutionContext
    ) -> None
    
    async def compute_ad_relevance(
        ad: Advertisement,
        recommendation: Recommendation
    ) -> float
```

**Advertising Responsibilities:**
- Select relevant ads based on recommendation context
- Track impressions and performance metrics
- Compute relevance scores for placement optimization
- Optional: integration with ad networks
### 7. ToolRegistry, ToolPolicyGate, ToolExecutor

**Purpose:** Deterministic tool management and bounded execution

**ToolExecutor Algorithm:**
\\\
async def execute_tool(tool_id, input_data, constraints):
    # Validate input against tool schema
    validation = await validate_tool_input(tool_id, input_data)
    if not validation.is_valid:
        raise InvalidToolInputError(validation.errors)
    
    # Retrieve tool
    tool = tool_registry.get(tool_id)
    
    # Set execution deadline
    deadline = now + timedelta(ms=constraints.timeout_ms)
    
    try:
        result = await asyncio.wait_for(
            tool.execute(input_data),
            timeout=constraints.timeout_ms / 1000
        )
        
        return ToolResult(
            tool_id=tool_id,
            status='success',
            output=result,
            execution_time_ms=elapsed(),
            resource_usage=monitor()
        )
    except asyncio.TimeoutError:
        return ToolResult(tool_id=tool_id, status='timeout')
    except Exception as e:
        return ToolResult(tool_id=tool_id, status='error', error=str(e))
\\\

### 8. EvidenceManager

**Purpose:** Evidence storage with deduplication, tenant isolation, temporal decay

**Key Responsibilities:**
- Raw evidence storage with provenance (source, timestamp, reliability)
- Automatic deduplication within tenant boundaries
- Posterior snapshot management (reproducible calculations)
- Temporal decay application based on evidence age

### 9. VerifierAndLearner

**Purpose:** Result validation and continuous belief model updates

**Key Responsibilities:**
- Evidence validation (deterministic checks, cross-reference validation)
- Quality vs operational failure classification
- Feedback collection from users and systems
- Belief model updates based on verified outcomes

### 10. HumanApproval System

**Purpose:** Mandatory approval enforcement before all sensitive operations across all cascade stages

**Approval Gate Integration:**
- Activated at ToolPolicyGate before deterministic tool execution
- Activated before each AI provider call (high cost/risk operations)
- Activated before validation stage modifications to persistent state
- Activated before output stage external publications

**Approval Required Before:**
- **Deterministic Stage**: Destructive tools, external API calls, system modifications
- **Bayesian Stage**: Evidence modification, belief model updates beyond thresholds
- **AI Stage**: LLM calls exceeding cost threshold, sensitive domain queries
- **Validation Stage**: State mutations, permanent evidence acceptance, belief finalization
- **Output Stage**: External data export, publication, credential operations

**Approval Workflow:**
- Operation flagged as sensitive by policy gate
- Request submitted with full context and reasoning
- Human review required before proceeding (synchronous block)
- Approval decision logged with timestamp and reviewer ID
- Rejection reasons captured for audit trail
- Failed approval returns to user with detailed explanation

### 11. ToolRegistry

**Purpose:** Tool discovery, metadata, capability management

**Tool Responsibilities:**
- Register deterministic functions and external tools
- Store tool metadata (inputs, outputs, costs, timeouts)
- Validate tool compatibility with requests
- Track tool health and performance

### 12. ToolPolicyGate

**Purpose:** Security policies and permission enforcement across all stages

**Gate Responsibilities:**
- Input validation and sanitization
- Permission checks before tool execution (Deterministic Stage)
- Sensitive operation detection across all cascade stages
- Rate limiting and cost controls
- Budget enforcement with cumulative deadline tracking
- Human approval enforcement before:
  - Destructive operations (deletion, modification, write)
  - Operations exceeding authorized budget thresholds
  - External API calls and data export
  - System configuration changes or software installation
- Audit logging of all gate decisions with reasoning
- Circuit breaker activation on repeated failures
- No-progress detection with recovery triggers

### 13. Context Recovery

**Purpose:** State persistence and recovery across execution failures

**Context Recovery Responsibilities:**
- Save execution context at key stages
- Restore context after failures
- Cleanup expired contexts
- Enable resumable execution

### 14. Research & Discovery

**Purpose:** Autonomous knowledge gathering and evidence discovery

**Research Responsibilities:**
- Discover new evidence for hypotheses
- Cross-reference claims across domains
- Autonomous investigation to reach confidence thresholds
- Integration with external knowledge sources

### 15. Recommendation Engine

**Purpose:** Generate actionable recommendations with confidence

**Recommendation Responsibilities:**
- Confidence score computation
- Explanation generation from execution trace
- Action prioritization and ranking
- Integration with optional domain modules

### 16. Environment Doctor

**Purpose:** Development environment diagnostics (optional subsystem)

**Doctor Responsibilities:**
- Detect installed tools (Python, Node.js, Git)
- Inspect environment variables and PATH
- Validate IDE integration (Kiro, VS Code)
- Check Git repository status
- Generate diagnostic reports

### 17. Passenger/Node Subsystem

**Purpose:** Python-Node.js bridge and edge model execution

**Responsibilities:**
- Cross-language communication
- Local model execution (Llama, etc.)
- Canary testing for new providers
- Provider health monitoring

### 18. AuditLog

**Purpose:** Lifecycle event tracking throughout execution

**Audit Responsibilities:**
- Record execution stages and transitions
- Track tool executions with inputs/outputs
- Log provider selections and fallback attempts
- Maintain evidence of all decisions
- Full trace for explainability

## Data Models

### Core Data Structures

**ExecutionContext** - Preserved throughout cascade:
\\\python
@dataclass
class ExecutionContext:
    tenant_id: str
    request_id: str
    start_time: datetime
    deadline: datetime
    budget: ResourceBudget
    execution_trace: List[ExecutionStage]
    provider_history: List[ProviderAttempt]
    sensitive_operation: bool
    requires_approval: bool
    approval_status: Optional[str]
\\\

**PosteriorDistribution** - Bayesian inference result:
\\\python
@dataclass
class PosteriorDistribution:
    alpha: float
    beta: float
    mean: float
    variance: float
    credible_interval_lower: float
    credible_interval_upper: float
    credible_level: float  # 0.95 for 95% credible interval
    evidence_count: int
\\\

**ExecutionResult** - Provider execution with failure classification:
\\\python
@dataclass
class ExecutionResult:
    provider: str
    status: str  # 'success', 'quality_failure', 'operational_failure'
    result: Any
    reasoning_method: str  # DETERMINISTIC, BAYESIAN, LLM, HYBRID
    verification_status: str  # UNVERIFIED, TESTED, VERIFIED, FAILED
    tokens_used: Optional[int] = None
    latency_ms: Optional[int] = None
    failure_reason: Optional[str] = None
    failure_type: Optional[str] = None  # 'timeout', 'error', 'quality'
\\\

**Recommendation** - Final actionable output:
\\\python
@dataclass
class Recommendation:
    action: str
    confidence: float
    reasoning_method: str  # DETERMINISTIC, BAYESIAN, LLM, HYBRID
    verification_status: str  # UNVERIFIED, TESTED, VERIFIED, FAILED
    evidence: List[EvidenceReference]
    explanation: str
    expected_impact: str
    execution_trace: ExecutionTrace
\\\

### SQLite Schemas

**Tenants Table:**
\\\sql
CREATE TABLE tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    enabled BOOLEAN DEFAULT TRUE,
    max_requests_per_day INTEGER DEFAULT 1000,
    max_ai_tokens_per_day INTEGER DEFAULT 1000000,
    metadata JSON
);
\\\

**Evidence Table:**
\\\sql
CREATE TABLE evidence (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    hypothesis_id TEXT NOT NULL,
    observation_type TEXT NOT NULL,
    outcome BOOLEAN NOT NULL,
    reliability FLOAT NOT NULL CHECK (reliability >= 0 AND reliability <= 1),
    timestamp DATETIME NOT NULL,
    provenance TEXT NOT NULL,
    metadata JSON,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(tenant_id, hypothesis_id, observation_type, timestamp, provenance)
);

CREATE INDEX idx_evidence_hypothesis ON evidence(tenant_id, hypothesis_id);
CREATE INDEX idx_evidence_timestamp ON evidence(timestamp);
\\\

**Posterior Snapshots Table:**
\\\sql
CREATE TABLE posterior_snapshots (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    hypothesis_id TEXT NOT NULL,
    model_version TEXT NOT NULL,
    alpha FLOAT NOT NULL,
    beta FLOAT NOT NULL,
    prior_alpha FLOAT,
    prior_beta FLOAT,
    evidence_ids JSON,
    credible_interval_lower FLOAT,
    credible_interval_upper FLOAT,
    credible_level FLOAT DEFAULT 0.95,
    computed_at DATETIME NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_posterior_hypothesis ON posterior_snapshots(tenant_id, hypothesis_id);
\\\

## Correctness Properties

### Property 1: Tenant Isolation
Data from one tenant cannot be accessed by or leaked to another tenant. All database queries include mandatory tenant_id filtering in the WHERE clause. Cross-tenant queries are impossible by design.

### Property 2: Evidence Authenticity
Only evidence that passes validation updates belief models. Unverified LLM-generated statements are stored separately and cannot directly influence Bayesian posteriors without explicit verification and manual approval.

### Property 3: Posterior Reproducibility with Temporal Decay
Given identical evidence records with timestamps, identical priors, and identical current time reference, Bayesian posterior computation produces identical results. Temporal decay weights are deterministic: decay_weight(t) = exp(-ln(2) * hours_elapsed(t) / (90 * 24)). No randomness in core calculation.

### Property 4: Bayesian Consistency
Posterior calculations strictly follow Beta-Bernoulli conjugate prior rules. For each evidence item with outcome and reliability w: if outcome=true then alpha += w, else beta += w. Parameters increase monotonically with cumulative evidence (before decay).

### Property 5: Temporal Monotonicity
Older evidence receives lower or equal weight than newer evidence through exponential decay. For any evidence e1 with timestamp t1 and evidence e2 with timestamp t2 where t1 < t2: decay_weight(e1) <= decay_weight(e2). Evidence weight never increases with temporal age.

### Property 6: Reasoning Method Separation
reasoning_method and verification_status are independent dimensions. reasoning_method (DETERMINISTIC, BAYESIAN, LLM, HYBRID) describes how result was produced. verification_status (UNVERIFIED, TESTED, VERIFIED, FAILED) describes validation state. A result can have any (reasoning_method, verification_status) combination. Verification status is never assigned solely based on reasoning method.

### Property 7: Bounded Execution
Every operation has a global deadline set at request entry. No operation can extend the global deadline. All stages respect cumulative deadline tracking. If deadline approached, return best current result rather than attempting additional stages.

### Property 8: Budget Enforcement
Total cost across all stages cannot exceed authorized budget. Each stage operation is checked against remaining budget before execution. Operations exceeding threshold require human approval before proceeding. No operation can execute if predicted cost exceeds remaining authorized budget.

### Property 9: Human Approval Precedes Sensitive Operations
No sensitive operation (destructive, expensive, external publication, system modification) can execute without prior human approval. Approval is verified before each stage that may trigger sensitive operations. Approval decisions are logged with timestamp, reviewer ID, and operation details.

### Property 10: Audit Trail Completeness
Every execution stage, tool execution, provider attempt, approval decision, and result verification is recorded in audit log. No operation proceeds without audit entry. Audit trail is immutable and includes timestamp, tenant_id, operation_id, actor, result, and error details if applicable.

## Error Handling

**Quality Failures** (wrong answer):
- Classification: Provider returned invalid/inaccurate response
- Recovery: Try next provider in fallback sequence
- Learning: Reduce provider success rate estimate

**Operational Failures** (infrastructure):
- Classification: Timeout, network error, provider unavailable
- Recovery: Immediate retry with same provider or fallback
- Learning: Increase latency estimate, potentially mark provider unhealthy

**Approval Failures** (policy):
- Classification: Operation blocked by human oversight
- Recovery: Return rejection to user with reasoning
- Learning: Log policy violation for audit

## Testing Strategy

**Unit Tests:** Each component independently
- BeliefEngine: Beta-Bernoulli calculations, credible intervals, decay
- ModelRouter: Expected utility calculation, provider ranking
- EvidenceManager: Deduplication, tenant isolation, queries
- ToolExecutor: Timeout enforcement, error handling

**Property-Based Tests:** Formal invariants
- Posterior commutativity: Evidence order doesn't matter
- Temporal decay monotonicity: Older evidence weighted less
- Utility consistency: Same task always ranked same providers

**Integration Tests:** Component interactions
- Full cascade: deterministic → Bayesian → AI
- Early exit: Confidence thresholds trigger correctly
- Fallback: Provider sequence executes on failure
- Tenant isolation: Cross-tenant contamination prevented

**End-to-End Tests:** Complete workflows
- SEO analysis: Full request to recommendation
- GEO analysis: Generative engine visibility assessment
- Multi-tenant: Concurrent isolated tenant operations

**Controlled Live Tests:** Real providers
- OpenAI connectivity and cost tracking
- Anthropic fallback behavior
- Error classification accuracy















