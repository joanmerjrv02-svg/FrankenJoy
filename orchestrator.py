"""
FrankenJoy Cascade Orchestrator

Coordinates three independent evaluation stages with early exits:
  1. Deterministic (heuristic SEO rules)
  2. Bayesian (Beta-Bernoulli inference)
  3. AI Fallback (multi-model LLM cascade)

Performs lightweight final verification on the selected result.
"""

import time
from typing import Optional

# Import the three existing modules
from deterministic import evaluate_title_seo
from bayesian import evaluate_bayesian_belief
from ai_fallback import evaluate_ai_fallback


def run_frankenjoy_cascade(
    title: str,
    target_keyword: str,
    historical_successes: int = 0,
    historical_failures: int = 0,
    early_exit_threshold: float = 0.80
) -> dict:
    """
    Execute FrankenJoy cascade with early exits.
    
    Args:
        title: Title string to evaluate
        target_keyword: Target keyword for SEO evaluation
        historical_successes: Historical success count (for Bayesian stage)
        historical_failures: Historical failure count (for Bayesian stage)
        early_exit_threshold: Confidence threshold for early exit (default 0.80)
        
    Returns:
        Dictionary with:
          - final_reasoning_method: DETERMINISTIC, BAYESIAN, or LLM
          - verification_status: TESTED, UNVERIFIED, or FAILED
          - final_confidence: float or None
          - early_exit_stage: DETERMINISTIC, BAYESIAN, or None
          - total_latency_ms: total execution time in milliseconds
          - recommendation_or_result: selected stage output, or None on failure
          - execution_trace: ordered list of stage execution records
    """
    
    cascade_start = time.perf_counter()
    execution_trace = []
    selected_result = None
    final_reasoning_method = None
    final_confidence = None
    early_exit_stage = None
    
    # Stage 1: Deterministic
    stage_start = time.perf_counter()
    try:
        deterministic_result = evaluate_title_seo(title, target_keyword)
        stage_latency = int((time.perf_counter() - stage_start) * 1000)
        
        execution_trace.append({
            "stage": "DETERMINISTIC",
            "latency_ms": stage_latency,
            "reasoning_method": deterministic_result.get("reasoning_method"),
            "confidence": deterministic_result.get("confidence"),
            "success": True,
            "result": deterministic_result
        })
        
        # Check for early exit
        confidence = deterministic_result.get("confidence")
        if confidence is not None and confidence >= early_exit_threshold:
            selected_result = deterministic_result
            final_reasoning_method = "DETERMINISTIC"
            final_confidence = confidence
            early_exit_stage = "DETERMINISTIC"
        
    except Exception as e:
        stage_latency = int((time.perf_counter() - stage_start) * 1000)
        execution_trace.append({
            "stage": "DETERMINISTIC",
            "latency_ms": stage_latency,
            "success": False,
            "error": str(e)
        })
    
    # Stage 2: Bayesian (only if no early exit)
    if selected_result is None:
        stage_start = time.perf_counter()
        try:
            bayesian_result = evaluate_bayesian_belief(
                successes=historical_successes,
                failures=historical_failures
            )
            stage_latency = int((time.perf_counter() - stage_start) * 1000)
            
            execution_trace.append({
                "stage": "BAYESIAN",
                "latency_ms": stage_latency,
                "reasoning_method": bayesian_result.get("reasoning_method"),
                "confidence": bayesian_result.get("confidence"),
                "success": True,
                "result": bayesian_result
            })
            
            # Check for early exit
            confidence = bayesian_result.get("confidence")
            if confidence is not None and confidence >= early_exit_threshold:
                selected_result = bayesian_result
                final_reasoning_method = "BAYESIAN"
                final_confidence = confidence
                early_exit_stage = "BAYESIAN"
            
        except Exception as e:
            stage_latency = int((time.perf_counter() - stage_start) * 1000)
            execution_trace.append({
                "stage": "BAYESIAN",
                "latency_ms": stage_latency,
                "success": False,
                "error": str(e)
            })
    
    # Stage 3: AI Fallback (only if no early exit)
    if selected_result is None:
        stage_start = time.perf_counter()
        try:
            # Build prompt for LLM
            prompt = (
                f"Analyze this SEO title and provide a concise recommendation: "
                f"Title: \"{title}\". Target keyword: \"{target_keyword}\". "
                f"Recommend improvements for better SEO/GEO optimization in one clear sentence."
            )
            
            llm_result = evaluate_ai_fallback(prompt)
            stage_latency = int((time.perf_counter() - stage_start) * 1000)
            
            execution_trace.append({
                "stage": "AI_FALLBACK",
                "latency_ms": stage_latency,
                "reasoning_method": llm_result.get("reasoning_method"),
                "confidence": llm_result.get("confidence"),
                "success": llm_result.get("success", False),
                "provider": llm_result.get("evidence", {}).get("provider"),
                "model": llm_result.get("evidence", {}).get("model"),
                "attempts": llm_result.get("evidence", {}).get("attempts"),
                "result": llm_result
            })
            
            # Select LLM result (no early exit threshold for final stage)
            if llm_result.get("success"):
                selected_result = llm_result
                final_reasoning_method = "LLM"
                final_confidence = llm_result.get("confidence")  # Will be None for LLM
                early_exit_stage = None
            
        except Exception as e:
            stage_latency = int((time.perf_counter() - stage_start) * 1000)
            execution_trace.append({
                "stage": "AI_FALLBACK",
                "latency_ms": stage_latency,
                "success": False,
                "error": str(e)
            })
    
    # Stage 4: Lightweight Verifier (always execute)
    verifier_start = time.perf_counter()
    verification_status = _verify_result(
        selected_result,
        final_reasoning_method,
        final_confidence,
        execution_trace
    )
    verifier_latency = int((time.perf_counter() - verifier_start) * 1000)
    
    execution_trace.append({
        "stage": "VERIFIER",
        "latency_ms": verifier_latency,
        "verification_status": verification_status
    })
    
    # Calculate total latency
    total_latency_ms = int((time.perf_counter() - cascade_start) * 1000)
    
    return {
        "final_reasoning_method": final_reasoning_method,
        "verification_status": verification_status,
        "final_confidence": final_confidence,
        "early_exit_stage": early_exit_stage,
        "total_latency_ms": total_latency_ms,
        "recommendation_or_result": selected_result,
        "execution_trace": execution_trace
    }


def _verify_result(
    result: Optional[dict],
    reasoning_method: Optional[str],
    confidence: Optional[float],
    trace: list
) -> str:
    """
    Lightweight verification of the selected result.
    
    Returns:
        TESTED: successful result with deterministic validation support
        UNVERIFIED: successful result without sufficient verification
        FAILED: unsuccessful execution or invalid contract
    """
    
    # Check for execution failure
    if result is None:
        return "FAILED"
    
    # Validate reasoning method
    if reasoning_method not in ("DETERMINISTIC", "BAYESIAN", "LLM"):
        return "FAILED"
    
    # Check for meaningful result
    if reasoning_method == "DETERMINISTIC":
        # Must have rules and evidence
        if not result.get("rules") or not result.get("evidence"):
            return "FAILED"
        # TESTED if deterministic validation passed
        if result.get("confidence", 0) > 0:
            return "TESTED"
        return "UNVERIFIED"
    
    elif reasoning_method == "BAYESIAN":
        # Must have posterior and evidence
        if not result.get("posterior") or not result.get("evidence"):
            return "FAILED"
        # Bayesian confidence alone is not proof of correctness
        return "UNVERIFIED"
    
    elif reasoning_method == "LLM":
        # Must have success=True and a response
        if not result.get("success") or not result.get("response"):
            return "FAILED"
        # Validate confidence is None (LLM never fabricates confidence)
        if confidence is not None:
            return "FAILED"
        # Schema validation alone does not upgrade to TESTED
        return "UNVERIFIED"
    
    return "FAILED"


if __name__ == "__main__":
    import json
    
    print("=" * 80)
    print("FrankenJoy Cascade Orchestrator - Demonstration")
    print("=" * 80)
    
    # Demo 1: Strong title - should trigger deterministic early exit
    print("\n[DEMO 1] Strong title (deterministic early exit expected)")
    print("-" * 80)
    
    result1 = run_frankenjoy_cascade(
        title="Best SEO Tips for Digital Marketing Success in 2026",
        target_keyword="SEO Tips",
        historical_successes=0,
        historical_failures=0,
        early_exit_threshold=0.80
    )
    
    print(f"Final reasoning method: {result1['final_reasoning_method']}")
    print(f"Verification status: {result1['verification_status']}")
    print(f"Final confidence: {result1['final_confidence']}")
    print(f"Early exit stage: {result1['early_exit_stage']}")
    print(f"Total latency: {result1['total_latency_ms']}ms")
    print(f"Stages executed: {len([t for t in result1['execution_trace'] if t['stage'] != 'VERIFIER'])}")
    
    if result1['recommendation_or_result']:
        evidence = result1['recommendation_or_result'].get('evidence', {})
        if 'summary' in evidence:
            print(f"Summary: {evidence['summary']}")
    
    # Demo 2: Weak title with strong historical evidence - Bayesian early exit expected
    print("\n[DEMO 2] Weak title with strong historical evidence (Bayesian early exit expected)")
    print("-" * 80)
    
    result2 = run_frankenjoy_cascade(
        title="Marketing Guide",  # Too short, no keyword
        target_keyword="SEO",
        historical_successes=45,
        historical_failures=2,
        early_exit_threshold=0.80
    )
    
    print(f"Final reasoning method: {result2['final_reasoning_method']}")
    print(f"Verification status: {result2['verification_status']}")
    print(f"Final confidence: {result2['final_confidence']}")
    print(f"Early exit stage: {result2['early_exit_stage']}")
    print(f"Total latency: {result2['total_latency_ms']}ms")
    print(f"Stages executed: {len([t for t in result2['execution_trace'] if t['stage'] != 'VERIFIER'])}")
    
    if result2['recommendation_or_result']:
        evidence = result2['recommendation_or_result'].get('evidence', {})
        if 'summary' in evidence:
            print(f"Summary: {evidence['summary']}")
    
    # Demo 3: Weak title with weak historical evidence - full cascade to LLM
    print("\n[DEMO 3] Weak title with weak historical evidence (full cascade to LLM)")
    print("-" * 80)
    
    result3 = run_frankenjoy_cascade(
        title="Guide",  # Very weak title
        target_keyword="SEO",
        historical_successes=2,
        historical_failures=1,
        early_exit_threshold=0.80
    )
    
    print(f"Final reasoning method: {result3['final_reasoning_method']}")
    print(f"Verification status: {result3['verification_status']}")
    print(f"Final confidence: {result3['final_confidence']}")
    print(f"Early exit stage: {result3['early_exit_stage']}")
    print(f"Total latency: {result3['total_latency_ms']}ms")
    print(f"Stages executed: {len([t for t in result3['execution_trace'] if t['stage'] != 'VERIFIER'])}")
    
    if result3['recommendation_or_result']:
        if result3['final_reasoning_method'] == 'LLM':
            response = result3['recommendation_or_result'].get('response')
            if response:
                print(f"LLM Response: {response[:200]}{'...' if len(response) > 200 else ''}")
            evidence = result3['recommendation_or_result'].get('evidence', {})
            if 'model' in evidence:
                print(f"Model used: {evidence['model']}")
            if 'attempts' in evidence:
                print(f"Attempts: {len(evidence['attempts'])}")
        else:
            evidence = result3['recommendation_or_result'].get('evidence', {})
            if 'summary' in evidence:
                print(f"Summary: {evidence['summary']}")
    
    # Check if LLM test was actually executed
    llm_trace = next((t for t in result3['execution_trace'] if t['stage'] == 'AI_FALLBACK'), None)
    if llm_trace and not llm_trace.get('success'):
        error = llm_trace.get('error', '')
        if 'GEMINI_API_KEY' in error or 'GOOGLE_API_KEY' in error:
            print("\nNote: LLM test pending - API key not configured")
        else:
            print(f"\nLLM execution error: {error}")
    
    print("\n" + "=" * 80)
    print("Demonstration complete")
    print("=" * 80)
