# FrankenJoy — The Reasoning Arcade

**Reason when possible. Learn from evidence. Escalate when necessary. Abstain when uncertain.**

A hybrid intelligence engine for SEO, GEO (Generative Engine Optimization), and digital marketing, built for Kiroween 2026.

FrankenJoy asks a simple question: **What if artificial intelligence knew when not to use artificial intelligence?**

Instead of sending every task to a language model, FrankenJoy combines deterministic rules, Bayesian reasoning, and multi-model LLM fallback with evidence collection, verification, persistent memory, and auditable decisions.

## Live demo and judge evaluation

- **Hosted demo:** https://frankenjoy.aimandjoy.org/
- **Source code:** https://github.com/joanmerjrv02-svg/FrankenJoy

No personal API key is needed to try the hosted demo. Please use synthetic examples only; do not enter confidential client information or credentials. Hosted Gemini availability is subject to provider quotas and service availability.

### Test the reasoning cascade

1. Open **00 Arcade**. Keep the default title and keyword (`SEO Tips`), set the threshold to `0.80`, and select **Start Reasoning**. The deterministic heuristic should score 0.96 and exit without an LLM call.
2. Set the threshold to `0.98` and run again. With the default title, the deterministic score is below the threshold, so the Bayesian engine is evaluated. A context without historical observations has a Beta(1,1) prior and uncertainty-penalized confidence of zero; the cascade then proceeds to Gemini. Use a fresh context key to avoid existing history.
3. Open **Black Box · Ledger**, select **Load Audit Report**, and expand **Audit report / raw evidence**. Inspect `execution_trace` for the Bayesian posterior, individual model attempts, token counts, and verification status.
4. Explore the remaining six rooms using their synthetic examples. In Operating Room, inspect a dry-run plan, explicitly authorize a synthetic repair, and test rollback. Do not record invented business outcomes as real observations.

For a standalone Bayesian early-exit example, run `python orchestrator.py` locally and inspect its historical-count demonstration. This does not require inventing outcomes in the public demo.

### Recorded hosted execution — December 4, 2026

At threshold 0.98, a fresh-history evaluation executed all three reasoning stages. Two Gemini models returned HTTP 503; the third, `gemini-3.5-flash-lite`, returned a recommendation. The successful response reported 72 input and 66 output tokens, with 8,645 ms total decision latency. The recommendation remained UNVERIFIED and its observed outcome PENDING. This is a recorded example, not a guaranteed latency or availability benchmark.

Known reporting limitation: the aggregate Ledger counters currently report one LLM event and zero provider errors for this run, whereas the detailed attempt array records three model attempts and two provider errors. Use the detailed trace for per-model accounting. The Bayesian interval is a normal approximation, not an exact credible interval.

## Quick start

Development environment: Windows, Python 3.14.6, and a modern web browser. Other environments have not been comprehensively validated.

```bash
git clone https://github.com/joanmerjrv02-svg/FrankenJoy.git
cd FrankenJoy
python -m pip install -r requirements.txt
python frankenface.py --server
```

Open **http://127.0.0.1:8080** in your browser.

Start with the built-in synthetic examples. No API credentials are required for the offline demonstrations. Live integrations require separate configuration and appropriate credentials. Never commit credentials or private client data.

The requirements file pins the direct dependencies observed in the development environment; a clean installation in an isolated Windows Python environment and a fresh GitHub clone were successfully tested. A full transitive dependency lock remains pending.

## Architecture

```mermaid
flowchart TD
    A[Request] --> D[Deterministic engine]
    D -->|Sufficient confidence| J[Verification]
    D -->|Escalate| B[Bayesian engine]
    B -->|Sufficient confidence| J
    B -->|Escalate| L[Multi-model LLM fallback]
    L --> J
    J --> M[Persistent decision memory]
    J --> E[Hash-chained execution ledger]
    M -->|Explicit observed outcomes| B
    R[Roots: GSC, GA4, Web] --> S[Analytics and temporal analysis]
    R --> I[Index diagnostics]
    I --> F[Authorized local repair]
    S --> P[Privacy export boundary]
    I --> P
    F --> P
```

The reasoning cascade uses early exits when configured confidence thresholds are met. An LLM response is not automatically a verified result. Historical successes and failures are recorded explicitly rather than inferred from model confidence.

## The seven rooms

| Room | Capabilities |
| --- | --- |
| 00 — Arcade | Hybrid reasoning, execution traces, candidate verification, memory, and audit reports. |
| 01 — Roots | Read-only Search Console, GA4, and public website evidence collection, with offline examples. |
| 02 — Analytics Lab | CSV analysis, statistical CTR evidence, cross-source observations, and period comparisons. |
| 03 — Index Lab | Evidence-based accessibility, crawlability, indexability, and visibility diagnostics. |
| 04 — Operating Room | Local audits, dry-run repair plans, explicit authorization, structural verification, and rollback. |
| 05 — Privacy Vault | Pseudonymized reports and leak checks against implemented detection rules. |
| 06 — Publishing Studio | Open Graph images, social metadata, and citable summaries based on supplied facts. |

## Module map

| Component | Files |
| --- | --- |
| Reasoning cascade | `deterministic.py`, `bayesian.py`, `ai_fallback.py`, `orchestrator.py` |
| Verification and persistence | `frankenjudge.py`, `frankenmemory.py`, `frankenledger.py`, `frankenloop.py` |
| Evidence acquisition | `radish.py`, `ginger.py`, `mandrake.py` |
| Analytics | `frankensight.py`, `frankentemporal.py` |
| Diagnostics and repair | `frankenindex.py`, `frankenfix.py` |
| Privacy and publishing | `frankenshield.py`, `frankenaxe.py` |
| Local interface | `frankenface.py`, `index.html`, `style.css`, `app.js` |

## Evidence integrity principles

- **No fake metrics:** execution traces distinguish executed stages from skipped stages.
- **No automatic success:** a recommendation, confidence score, or structural test is not an observed business outcome.
- **Evidence before inference:** missing observations are not silently converted into zeroes. Statistical support is not certainty, and co-occurrence is not causation.
- **Abstention is a valid result:** insufficient or incompatible evidence should not produce a confident conclusion.
- **Human authorization:** repairs are limited to explicitly authorized local workspaces and support rollback.
- **Privacy by design:** sharing uses pseudonymization and implemented leak checks, not a promise of absolute anonymity.

## Demonstration and validation

The seven rooms have been exercised through the local browser interface using synthetic evidence. The deterministic Arcade demonstration reaches an early exit without calling an LLM. The Operating Room demonstration applies authorized local changes and restores the original file, with matching hashes.

Selected module acceptance suites can be run individually:

```bash
python frankensight.py
python frankentemporal.py
python frankenindex.py
python frankenfix.py
```

A fresh GitHub clone passed 9/9 integration checks over real local HTTP using synthetic data, covering the seven rooms, security gates, and no external network access during the offline suite.

Development included adversarial counterexamples, regression tests, and repairs rather than relying solely on passing initial demonstrations.

## Current scope and limitations

FrankenJoy v0.1 is a functional integrated prototype, not a production-certified service.

- Live Gemini fallback has been exercised during development; provider availability and latency vary.
- Live Search Console, GA4, URL Inspection, and PageSpeed integrations require further end-to-end validation.
- Structural verification does not establish ranking improvements, conversion gains, or other commercial outcomes.
- The standalone local server is intended for loopback use. A separate Passenger-hosted demo is available for judging; it is not a production-certified multi-tenant service. Production authentication, isolation, and operational hardening remain outside this release.
- Hash chaining helps detect ledger changes but does not replace an independently anchored audit system.
- Pseudonymization cannot eliminate re-identification risk, especially when exact metrics are retained.
- Audiovisual arcade effects are optional; their current playback has not been confirmed.

## Built with Kiro

FrankenJoy was developed using Kiro's specification-driven workflow, with human-directed architecture, acceptance criteria, implementation reviews, adversarial tests, and targeted repairs. Original design specifications are retained in [`.kiro/specs/frankenjoy/`](.kiro/specs/frankenjoy/). They describe the project's design evolution and should not be interpreted as a claim that every originally proposed feature is implemented.

Development began on November 30, 2026. The integrated seven-room prototype was demonstrated on December 3, 2026.

## Author and license

Created and architected by **Joy Bouquets**, with AI-assisted engineering and validation.

Released under the [MIT License](LICENSE).

**FrankenJoy — Intelligence is not just generating an answer. It is knowing how much reasoning an answer needs.**
