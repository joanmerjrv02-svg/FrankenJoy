"""
FrankenJudge - Active deterministic verification layer for SEO title recommendations.

Evaluates both original and proposed titles using the existing deterministic
engine without making additional LLM calls.

Maintains two independent verification dimensions:
  - Structural verification (TESTED/FAILED/UNVERIFIED)
  - Outcome verification (UNVERIFIED by default)

Structural compliance is NOT proof of improved rankings, traffic, CTR, or
commercial performance.
"""

import time
from typing import Optional

# Import the existing deterministic evaluator
from deterministic import evaluate_title_seo


def verify_recommendation(
    original_title: str,
    proposed_title: str,
    target_keyword: str
) -> dict:
    """
    Verify a title recommendation by comparing original and proposed titles.
    
    Uses the existing deterministic evaluator to score both titles and
    determine structural compliance.
    
    Args:
        original_title: The original title to compare against
        proposed_title: The proposed/recommended title to verify
        target_keyword: The target keyword for SEO evaluation
        
    Returns:
        Dictionary with:
          - original_title: str
          - proposed_title: str
          - target_keyword: str
          - original_score: dict with confidence and rules
          - proposed_score: dict with confidence and rules
          - score_delta: float (proposed - original confidence)
          - structural_verification: TESTED, FAILED, or UNVERIFIED
          - outcome_verification: UNVERIFIED (always)
          - recommendation_status: IMPROVED, UNCHANGED, REGRESSED, or INVALID
          - evidence: dict with detailed comparison
          - latency_ms: int
          - error: str or None
    """
    
    start = time.perf_counter()
    error = None
    
    try:
        # Evaluate original title
        original_eval = evaluate_title_seo(original_title, target_keyword)
        
        # Evaluate proposed title
        proposed_eval = evaluate_title_seo(proposed_title, target_keyword)
        
        # Extract confidence scores
        original_confidence = original_eval.get("confidence", 0.0)
        proposed_confidence = proposed_eval.get("confidence", 0.0)
        score_delta = round(proposed_confidence - original_confidence, 4)
        
        # Determine structural verification
        structural_verification = _determine_structural_verification(proposed_eval)
        
        # Determine recommendation status
        recommendation_status = _determine_recommendation_status(
            original_confidence,
            proposed_confidence,
            original_eval,
            proposed_eval
        )
        
        # Build evidence
        evidence = _build_evidence(
            original_eval,
            proposed_eval,
            score_delta
        )
        
        latency_ms = int((time.perf_counter() - start) * 1000)
        
        return {
            "original_title": original_title,
            "proposed_title": proposed_title,
            "target_keyword": target_keyword,
            "original_score": {
                "confidence": original_confidence,
                "rules": original_eval.get("rules", {}),
                "evidence": original_eval.get("evidence", {})
            },
            "proposed_score": {
                "confidence": proposed_confidence,
                "rules": proposed_eval.get("rules", {}),
                "evidence": proposed_eval.get("evidence", {})
            },
            "score_delta": score_delta,
            "structural_verification": structural_verification,
            "outcome_verification": "UNVERIFIED",
            "recommendation_status": recommendation_status,
            "evidence": evidence,
            "latency_ms": latency_ms,
            "error": error
        }
        
    except Exception as e:
        latency_ms = int((time.perf_counter() - start) * 1000)
        error = str(e)
        
        return {
            "original_title": original_title,
            "proposed_title": proposed_title,
            "target_keyword": target_keyword,
            "original_score": None,
            "proposed_score": None,
            "score_delta": None,
            "structural_verification": "UNVERIFIED",
            "outcome_verification": "UNVERIFIED",
            "recommendation_status": "INVALID",
            "evidence": {"error": error},
            "latency_ms": latency_ms,
            "error": error
        }


def _determine_structural_verification(proposed_eval: dict) -> str:
    """
    Determine structural verification status based on proposed title evaluation.
    
    Returns:
        TESTED: proposed title satisfies applicable deterministic rules
        FAILED: proposed title violates applicable rules
        UNVERIFIED: insufficient evidence to complete validation
    """
    
    # Check if evaluation succeeded
    confidence = proposed_eval.get("confidence")
    if confidence is None:
        return "UNVERIFIED"
    
    rules = proposed_eval.get("rules", {})
    
    # If proposed title has empty input or invalid structure
    if confidence == 0.0 and not any(rules.values()):
        return "FAILED"
    
    # TESTED: at least keyword_present AND keyword_prominent pass
    # (most important structural requirements)
    keyword_present = rules.get("keyword_present", False)
    keyword_prominent = rules.get("keyword_prominent", False)
    
    if keyword_present and keyword_prominent:
        return "TESTED"
    
    # FAILED: keyword not present (critical structural violation)
    if not keyword_present:
        return "FAILED"
    
    # Otherwise: keyword present but not prominent - partial compliance
    return "UNVERIFIED"


def _determine_recommendation_status(
    original_confidence: float,
    proposed_confidence: float,
    original_eval: dict,
    proposed_eval: dict
) -> str:
    """
    Determine recommendation status by comparing confidence scores and rules.
    
    Returns:
        IMPROVED: proposed is structurally better
        UNCHANGED: no meaningful difference
        REGRESSED: proposed is worse
        INVALID: proposed title is empty or invalid input
    """
    
    # Check for truly invalid proposed title (empty/null input)
    proposed_summary = proposed_eval.get("evidence", {}).get("summary", "")
    if "Empty or invalid input" in proposed_summary:
        return "INVALID"
    
    # Compare confidence scores
    delta = proposed_confidence - original_confidence
    
    # Meaningful improvement threshold: 0.05 (roughly one rule passing)
    if delta >= 0.05:
        return "IMPROVED"
    elif delta <= -0.05:
        return "REGRESSED"
    else:
        return "UNCHANGED"


def _build_evidence(
    original_eval: dict,
    proposed_eval: dict,
    score_delta: float
) -> dict:
    """
    Build detailed evidence comparing original and proposed evaluations.
    """
    
    original_rules = original_eval.get("rules", {})
    proposed_rules = proposed_eval.get("rules", {})
    
    # Rule-by-rule comparison
    rules_comparison = {}
    for rule_name in ["length_valid", "keyword_present", "keyword_prominent"]:
        orig = original_rules.get(rule_name, False)
        prop = proposed_rules.get(rule_name, False)
        
        if prop and not orig:
            status = "IMPROVED"
        elif not prop and orig:
            status = "REGRESSED"
        elif prop and orig:
            status = "MAINTAINED"
        else:
            status = "BOTH_FAILED"
        
        rules_comparison[rule_name] = {
            "original": orig,
            "proposed": prop,
            "status": status
        }
    
    # Length comparison
    original_length = original_eval.get("evidence", {}).get("title_length", 0)
    proposed_length = proposed_eval.get("evidence", {}).get("title_length", 0)
    
    # Keyword position comparison
    original_position = original_eval.get("evidence", {}).get("keyword_position", -1)
    proposed_position = proposed_eval.get("evidence", {}).get("keyword_position", -1)
    
    # Build summary
    summary_parts = []
    if score_delta > 0:
        summary_parts.append(f"Confidence improved by {score_delta:.4f}")
    elif score_delta < 0:
        summary_parts.append(f"Confidence regressed by {abs(score_delta):.4f}")
    else:
        summary_parts.append("Confidence unchanged")
    
    summary_parts.append(f"Original: {original_length} chars, Proposed: {proposed_length} chars")
    
    if proposed_position >= 0:
        if original_position >= 0:
            if proposed_position < original_position:
                summary_parts.append(f"Keyword moved earlier (pos {original_position} → {proposed_position})")
            elif proposed_position > original_position:
                summary_parts.append(f"Keyword moved later (pos {original_position} → {proposed_position})")
            else:
                summary_parts.append(f"Keyword position unchanged (pos {proposed_position})")
        else:
            summary_parts.append(f"Keyword now present at pos {proposed_position}")
    else:
        if original_position >= 0:
            summary_parts.append("Keyword removed")
        else:
            summary_parts.append("Keyword absent in both")
    
    return {
        "rules_comparison": rules_comparison,
        "length_comparison": {
            "original": original_length,
            "proposed": proposed_length,
            "delta": proposed_length - original_length
        },
        "keyword_position_comparison": {
            "original": original_position,
            "proposed": proposed_position
        },
        "original_summary": original_eval.get("evidence", {}).get("summary"),
        "proposed_summary": proposed_eval.get("evidence", {}).get("summary"),
        "comparison_summary": "; ".join(summary_parts)
    }


if __name__ == "__main__":
    import json
    
    print("=" * 80)
    print("FrankenJudge - Demonstration")
    print("=" * 80)
    
    # Demo 1: Weak original title and structurally improved recommendation
    print("\n[DEMO 1] Weak original → Improved recommendation")
    print("-" * 80)
    
    result1 = verify_recommendation(
        original_title="Marketing Guide",  # Too short, no keyword
        proposed_title="Best SEO Tips for Digital Marketing Success in 2026",  # Strong
        target_keyword="SEO Tips"
    )
    
    print(f"Original confidence: {result1['original_score']['confidence']}")
    print(f"Proposed confidence: {result1['proposed_score']['confidence']}")
    print(f"Score delta: {result1['score_delta']}")
    print(f"Structural verification: {result1['structural_verification']}")
    print(f"Outcome verification: {result1['outcome_verification']}")
    print(f"Recommendation status: {result1['recommendation_status']}")
    print(f"Summary: {result1['evidence']['comparison_summary']}")
    
    # Verify expectations
    assert result1['recommendation_status'] == 'IMPROVED', "Expected IMPROVED status"
    assert result1['structural_verification'] == 'TESTED', "Expected TESTED verification"
    assert result1['score_delta'] > 0, "Expected positive score delta"
    print("✓ Demo 1 passed")
    
    # Demo 2: Strong original title and worse recommendation
    print("\n[DEMO 2] Strong original → Worse recommendation")
    print("-" * 80)
    
    result2 = verify_recommendation(
        original_title="Best SEO Tips for Digital Marketing Success in 2026",
        proposed_title="Marketing",  # Too short, no keyword
        target_keyword="SEO Tips"
    )
    
    print(f"Original confidence: {result2['original_score']['confidence']}")
    print(f"Proposed confidence: {result2['proposed_score']['confidence']}")
    print(f"Score delta: {result2['score_delta']}")
    print(f"Structural verification: {result2['structural_verification']}")
    print(f"Recommendation status: {result2['recommendation_status']}")
    print(f"Summary: {result2['evidence']['comparison_summary']}")
    
    # Verify expectations
    assert result2['recommendation_status'] == 'REGRESSED', "Expected REGRESSED status"
    assert result2['structural_verification'] == 'FAILED', "Expected FAILED verification"
    assert result2['score_delta'] < 0, "Expected negative score delta"
    print("✓ Demo 2 passed")
    
    # Demo 3: Identical original and proposed titles
    print("\n[DEMO 3] Identical titles")
    print("-" * 80)
    
    result3 = verify_recommendation(
        original_title="Best SEO Tips for Digital Marketing Success",
        proposed_title="Best SEO Tips for Digital Marketing Success",
        target_keyword="SEO Tips"
    )
    
    print(f"Original confidence: {result3['original_score']['confidence']}")
    print(f"Proposed confidence: {result3['proposed_score']['confidence']}")
    print(f"Score delta: {result3['score_delta']}")
    print(f"Recommendation status: {result3['recommendation_status']}")
    print(f"Summary: {result3['evidence']['comparison_summary']}")
    
    # Verify expectations
    assert result3['recommendation_status'] == 'UNCHANGED', "Expected UNCHANGED status"
    assert result3['score_delta'] == 0.0, "Expected zero score delta"
    print("✓ Demo 3 passed")
    
    # Demo 4: Empty/invalid proposed title
    print("\n[DEMO 4] Empty/invalid proposed title")
    print("-" * 80)
    
    result4 = verify_recommendation(
        original_title="Best SEO Tips for Marketing",
        proposed_title="",  # Empty
        target_keyword="SEO"
    )
    
    print(f"Original confidence: {result4['original_score']['confidence']}")
    print(f"Proposed confidence: {result4['proposed_score']['confidence']}")
    print(f"Score delta: {result4['score_delta']}")
    print(f"Structural verification: {result4['structural_verification']}")
    print(f"Recommendation status: {result4['recommendation_status']}")
    
    # Verify expectations
    assert result4['recommendation_status'] == 'INVALID', "Expected INVALID status"
    assert result4['structural_verification'] == 'FAILED', "Expected FAILED verification"
    assert result4['proposed_score']['confidence'] == 0.0, "Expected zero confidence"
    print("✓ Demo 4 passed")
    
    # Additional verification checks
    print("\n[VERIFICATION] Contract compliance checks")
    print("-" * 80)
    
    # Check all required fields are present
    required_fields = [
        "original_title", "proposed_title", "target_keyword",
        "original_score", "proposed_score", "score_delta",
        "structural_verification", "outcome_verification",
        "recommendation_status", "evidence", "latency_ms", "error"
    ]
    
    for result in [result1, result2, result3, result4]:
        for field in required_fields:
            assert field in result, f"Missing required field: {field}"
    
    # Verify outcome_verification is always UNVERIFIED
    for result in [result1, result2, result3, result4]:
        assert result['outcome_verification'] == 'UNVERIFIED', \
            "outcome_verification must always be UNVERIFIED"
    
    # Verify structural_verification is one of the allowed values
    for result in [result1, result2, result3, result4]:
        assert result['structural_verification'] in ['TESTED', 'FAILED', 'UNVERIFIED'], \
            f"Invalid structural_verification: {result['structural_verification']}"
    
    # Verify recommendation_status is one of the allowed values
    for result in [result1, result2, result3, result4]:
        assert result['recommendation_status'] in ['IMPROVED', 'UNCHANGED', 'REGRESSED', 'INVALID'], \
            f"Invalid recommendation_status: {result['recommendation_status']}"
    
    print("✓ All contract compliance checks passed")
    
    print("\n" + "=" * 80)
    print("All demonstrations completed successfully")
    print("=" * 80)
