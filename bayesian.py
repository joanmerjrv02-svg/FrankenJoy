"""
Bayesian inference module using Beta-Bernoulli conjugate prior model.

Mathematical interpretation:
- The posterior mean is the expected Bernoulli success probability under the 
  specified prior and observed evidence.
- The credible interval is a clamped normal approximation, not an exact Beta 
  credible interval. Its accuracy may be limited for small samples or 
  asymmetric distributions.
- The confidence field is a custom uncertainty-penalized decision score, 
  not a calibrated posterior probability.
- The reasoning method and verification status are independent.
- This module calculates results only. Early-exit decisions belong to the 
  future orchestrator.
"""

import math


def evaluate_bayesian_belief(successes: int, failures: int, 
                            prior_alpha: float = 1.0, 
                            prior_beta: float = 1.0) -> dict:
    """
    Evaluate Bernoulli success probability using Beta-Bernoulli conjugate prior.
    
    Args:
        successes: Number of observed successes (non-negative integer)
        failures: Number of observed failures (non-negative integer)
        prior_alpha: Prior alpha parameter (strictly positive, default 1.0)
        prior_beta: Prior beta parameter (strictly positive, default 1.0)
        
    Returns:
        Dictionary with posterior distribution parameters, credible interval, 
        and uncertainty-penalized confidence score.
        
    Raises:
        ValueError: If any input is invalid (negative, NaN, infinity, wrong type, etc.)
    """
    
    # Validate successes
    _validate_non_negative_integer(successes, "successes")
    
    # Validate failures
    _validate_non_negative_integer(failures, "failures")
    
    # Validate prior_alpha
    _validate_positive_number(prior_alpha, "prior_alpha")
    
    # Validate prior_beta
    _validate_positive_number(prior_beta, "prior_beta")
    
    # Calculate posterior parameters
    alpha_post = prior_alpha + successes
    beta_post = prior_beta + failures
    total_trials = successes + failures
    
    # Calculate posterior mean (unrounded for intermediate calculations)
    mean_unrounded = alpha_post / (alpha_post + beta_post)
    mean = round(mean_unrounded, 4)
    
    # Calculate posterior variance
    denominator = ((alpha_post + beta_post) ** 2) * (alpha_post + beta_post + 1)
    variance = (alpha_post * beta_post) / denominator
    
    # Calculate standard deviation
    std_dev = math.sqrt(variance)
    
    # Calculate 95% credible interval using normal approximation, clamped to [0.0, 1.0]
    ci_low = round(max(0.0, mean_unrounded - 1.96 * std_dev), 4)
    ci_high = round(min(1.0, mean_unrounded + 1.96 * std_dev), 4)
    
    # Calculate interval width and uncertainty-penalized decision score
    interval_width = ci_high - ci_low
    confidence = round(max(0.0, mean_unrounded * (1.0 - interval_width)), 4)
    
    # Build summary string
    summary = build_bayesian_summary(
        successes, failures, prior_alpha, prior_beta,
        alpha_post, beta_post, mean, ci_low, ci_high, confidence
    )
    
    return {
        "reasoning_method": "BAYESIAN",
        "verification_status": "UNVERIFIED",
        "confidence": confidence,
        "posterior": {
            "alpha": alpha_post,
            "beta": beta_post,
            "mean": mean,
            "credible_interval_95": [ci_low, ci_high],
            "total_trials": total_trials
        },
        "evidence": {
            "successes": successes,
            "failures": failures,
            "prior_alpha": prior_alpha,
            "prior_beta": prior_beta,
            "interval_method": "NORMAL_APPROXIMATION",
            "summary": summary
        }
    }


def _validate_non_negative_integer(value, param_name: str) -> None:
    """
    Validate that a value is a non-negative integer (not a boolean).
    
    Raises:
        ValueError: If validation fails
    """
    # Reject boolean explicitly (before isinstance int check since bool is subclass of int)
    if isinstance(value, bool):
        raise ValueError(
            f"Parameter '{param_name}' cannot be a boolean. "
            f"Expected non-negative integer, got {type(value).__name__}"
        )
    
    # Check type
    if not isinstance(value, int):
        raise ValueError(
            f"Parameter '{param_name}' must be an integer. "
            f"Got {type(value).__name__}"
        )
    
    # Check non-negative
    if value < 0:
        raise ValueError(
            f"Parameter '{param_name}' must be non-negative. "
            f"Got {value}"
        )


def _validate_positive_number(value, param_name: str) -> None:
    """
    Validate that a value is a strictly positive number (not a boolean).
    Rejects NaN, infinity, and non-positive values.
    
    Raises:
        ValueError: If validation fails
    """
    # Reject boolean explicitly
    if isinstance(value, bool):
        raise ValueError(
            f"Parameter '{param_name}' cannot be a boolean. "
            f"Expected strictly positive number, got {type(value).__name__}"
        )
    
    # Check type (int or float)
    if not isinstance(value, (int, float)):
        raise ValueError(
            f"Parameter '{param_name}' must be a number (int or float). "
            f"Got {type(value).__name__}"
        )
    
    # Check for NaN (must be checked before comparison operations)
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(
            f"Parameter '{param_name}' cannot be NaN. "
            f"Expected strictly positive number"
        )
    
    # Check for infinity (must be checked before comparison operations)
    if isinstance(value, float) and math.isinf(value):
        raise ValueError(
            f"Parameter '{param_name}' cannot be infinite. "
            f"Expected strictly positive finite number"
        )
    
    # Check strictly positive
    if value <= 0:
        raise ValueError(
            f"Parameter '{param_name}' must be strictly positive. "
            f"Got {value}"
        )


def build_bayesian_summary(successes: int, failures: int, 
                          prior_alpha: float, prior_beta: float,
                          alpha_post: float, beta_post: float,
                          mean: float, ci_low: float, ci_high: float,
                          confidence: float) -> str:
    """
    Build a human-readable summary of the Bayesian analysis.
    
    Args:
        successes: Observed successes
        failures: Observed failures
        prior_alpha: Prior alpha parameter
        prior_beta: Prior beta parameter
        alpha_post: Posterior alpha parameter
        beta_post: Posterior beta parameter
        mean: Posterior mean
        ci_low: Credible interval lower bound
        ci_high: Credible interval upper bound
        confidence: Uncertainty-penalized decision score
        
    Returns:
        Human-readable summary string
    """
    parts = []
    
    # Evidence summary
    total_trials = successes + failures
    if total_trials == 0:
        parts.append("No observations; using prior only")
    else:
        success_rate = successes / total_trials if total_trials > 0 else 0.0
        parts.append(
            f"Observed {successes} successes and {failures} failures "
            f"({success_rate:.2%} empirical rate)"
        )
    
    # Prior summary
    parts.append(f"Prior: Beta({prior_alpha}, {prior_beta})")
    
    # Posterior summary
    parts.append(
        f"Posterior: Beta({alpha_post}, {beta_post}), "
        f"mean={mean}, 95% CI=[{ci_low}, {ci_high}]"
    )
    
    # Confidence summary
    parts.append(f"Uncertainty-penalized confidence: {confidence}")
    
    return "; ".join(parts)


if __name__ == "__main__":
    # Acceptance tests
    
    print("=" * 70)
    print("BAYESIAN INFERENCE MODULE - ACCEPTANCE TESTS")
    print("=" * 70)
    
    # Test (a): Strong positive evidence
    print("\n[TEST A] Strong positive evidence (45 successes, 2 failures)...")
    result_a = evaluate_bayesian_belief(45, 2)
    assert result_a["posterior"]["alpha"] == 46.0, \
        f"Expected alpha=46.0, got {result_a['posterior']['alpha']}"
    assert result_a["posterior"]["beta"] == 3.0, \
        f"Expected beta=3.0, got {result_a['posterior']['beta']}"
    assert result_a["posterior"]["mean"] == 0.9388, \
        f"Expected mean=0.9388, got {result_a['posterior']['mean']}"
    assert result_a["posterior"]["credible_interval_95"] == [0.8723, 1.0], \
        f"Expected CI=[0.8723, 1.0], got {result_a['posterior']['credible_interval_95']}"
    assert result_a["confidence"] == 0.8189, \
        f"Expected confidence=0.8189, got {result_a['confidence']}"
    print("  ✓ PASS: All assertions met")
    print(f"    Result: {result_a}")
    
    # Test (b): Weak evidence
    print("\n[TEST B] Weak evidence (2 successes, 1 failure)...")
    result_b = evaluate_bayesian_belief(2, 1)
    assert result_b["posterior"]["mean"] == 0.6, \
        f"Expected mean=0.6, got {result_b['posterior']['mean']}"
    assert result_b["confidence"] == 0.1296, \
        f"Expected confidence=0.1296, got {result_b['confidence']}"
    print("  ✓ PASS: All assertions met")
    print(f"    Result: {result_b}")
    
    # Test (c): Three successes, zero failures
    print("\n[TEST C] Three successes, zero failures...")
    result_c = evaluate_bayesian_belief(3, 0)
    assert result_c["posterior"]["mean"] == 0.8, \
        f"Expected mean=0.8, got {result_c['posterior']['mean']}"
    assert result_c["confidence"] == 0.3839, \
        f"Expected confidence=0.3839, got {result_c['confidence']}"
    print("  ✓ PASS: All assertions met")
    print(f"    Result: {result_c}")
    
    # Test (d): Zero observations, default prior
    print("\n[TEST D] Zero observations with default prior...")
    result_d = evaluate_bayesian_belief(0, 0)
    assert result_d["posterior"]["alpha"] == 1.0, \
        f"Expected alpha=1.0, got {result_d['posterior']['alpha']}"
    assert result_d["posterior"]["beta"] == 1.0, \
        f"Expected beta=1.0, got {result_d['posterior']['beta']}"
    assert result_d["posterior"]["mean"] == 0.5, \
        f"Expected mean=0.5, got {result_d['posterior']['mean']}"
    assert result_d["confidence"] == 0.0, \
        f"Expected confidence=0.0, got {result_d['confidence']}"
    print("  ✓ PASS: All assertions met")
    print(f"    Result: {result_d}")
    
    # Test (e): Custom prior
    print("\n[TEST E] Custom prior verification...")
    result_e1 = evaluate_bayesian_belief(5, 3, prior_alpha=2.0, prior_beta=3.0)
    assert result_e1["posterior"]["alpha"] == 7.0, \
        f"Expected alpha=7.0, got {result_e1['posterior']['alpha']}"
    assert result_e1["posterior"]["beta"] == 6.0, \
        f"Expected beta=6.0, got {result_e1['posterior']['beta']}"
    print("  ✓ PASS: Custom prior correctly updates posterior parameters")
    
    result_e2 = evaluate_bayesian_belief(10, 10, prior_alpha=5.0, prior_beta=5.0)
    assert result_e2["posterior"]["alpha"] == 15.0, \
        f"Expected alpha=15.0, got {result_e2['posterior']['alpha']}"
    assert result_e2["posterior"]["beta"] == 15.0, \
        f"Expected beta=15.0, got {result_e2['posterior']['beta']}"
    assert result_e2["posterior"]["mean"] == 0.5, \
        f"Expected mean=0.5, got {result_e2['posterior']['mean']}"
    print("  ✓ PASS: Symmetric custom prior produces expected posterior")
    print(f"    Result: {result_e2}")
    
    # Test (f): Invalid inputs
    print("\n[TEST F] Invalid input handling...")
    
    invalid_tests = [
        (lambda: evaluate_bayesian_belief(-1, 5), "negative successes"),
        (lambda: evaluate_bayesian_belief(5, -1), "negative failures"),
        (lambda: evaluate_bayesian_belief(5.5, 3), "fractional successes"),
        (lambda: evaluate_bayesian_belief(5, 3.5), "fractional failures"),
        (lambda: evaluate_bayesian_belief(True, 3), "boolean successes"),
        (lambda: evaluate_bayesian_belief(5, False), "boolean failures"),
        (lambda: evaluate_bayesian_belief(5, 3, prior_alpha=-1.0), "negative prior_alpha"),
        (lambda: evaluate_bayesian_belief(5, 3, prior_alpha=0.0), "zero prior_alpha"),
        (lambda: evaluate_bayesian_belief(5, 3, prior_beta=-2.0), "negative prior_beta"),
        (lambda: evaluate_bayesian_belief(5, 3, prior_beta=True), "boolean prior_beta"),
        (lambda: evaluate_bayesian_belief(5, 3, prior_alpha=float('nan')), "NaN prior_alpha"),
        (lambda: evaluate_bayesian_belief(5, 3, prior_beta=float('inf')), "infinity prior_beta"),
        (lambda: evaluate_bayesian_belief("5", 3), "string successes"),
        (lambda: evaluate_bayesian_belief(5, None), "None failures"),
    ]
    
    passed_invalid = 0
    for test_fn, description in invalid_tests:
        try:
            test_fn()
            print(f"  ✗ FAIL: {description} should have raised ValueError")
        except ValueError as e:
            print(f"  ✓ PASS: {description} correctly raised ValueError")
            passed_invalid += 1
        except Exception as e:
            print(f"  ✗ FAIL: {description} raised {type(e).__name__} instead of ValueError")
    
    assert passed_invalid == len(invalid_tests), \
        f"Expected all {len(invalid_tests)} invalid tests to pass, got {passed_invalid}"
    print(f"  ✓ PASS: All {len(invalid_tests)} invalid input tests passed")
    
    # Test (g): Reproducibility
    print("\n[TEST G] Reproducibility (identical inputs produce identical output)...")
    result_g1 = evaluate_bayesian_belief(10, 5, prior_alpha=2.0, prior_beta=3.0)
    result_g2 = evaluate_bayesian_belief(10, 5, prior_alpha=2.0, prior_beta=3.0)
    assert result_g1 == result_g2, \
        "Identical inputs should produce identical output"
    print("  ✓ PASS: Reproducibility verified")
    print(f"    Output identical across two calls")
    
    # Test (h): Return contract
    print("\n[TEST H] Return contract verification...")
    result_h = evaluate_bayesian_belief(7, 2)
    
    # Check required fields
    assert "reasoning_method" in result_h, "Missing reasoning_method"
    assert result_h["reasoning_method"] == "BAYESIAN", \
        f"Expected reasoning_method='BAYESIAN', got {result_h['reasoning_method']}"
    
    assert "verification_status" in result_h, "Missing verification_status"
    assert result_h["verification_status"] == "UNVERIFIED", \
        f"Expected verification_status='UNVERIFIED', got {result_h['verification_status']}"
    
    assert "confidence" in result_h, "Missing confidence"
    assert isinstance(result_h["confidence"], float), "confidence should be float"
    assert 0.0 <= result_h["confidence"] <= 1.0, \
        f"confidence should be in [0.0, 1.0], got {result_h['confidence']}"
    
    assert "posterior" in result_h, "Missing posterior"
    posterior = result_h["posterior"]
    assert "alpha" in posterior, "Missing posterior.alpha"
    assert "beta" in posterior, "Missing posterior.beta"
    assert "mean" in posterior, "Missing posterior.mean"
    assert "credible_interval_95" in posterior, "Missing posterior.credible_interval_95"
    assert "total_trials" in posterior, "Missing posterior.total_trials"
    assert isinstance(posterior["credible_interval_95"], list), \
        "credible_interval_95 should be a list"
    assert len(posterior["credible_interval_95"]) == 2, \
        "credible_interval_95 should have 2 elements"
    ci_low, ci_high = posterior["credible_interval_95"]
    assert ci_low <= ci_high, \
        f"CI bounds should be ordered: {ci_low} <= {ci_high}"
    assert 0.0 <= ci_low and ci_high <= 1.0, \
        f"CI bounds should be in [0.0, 1.0]: [{ci_low}, {ci_high}]"
    
    assert "evidence" in result_h, "Missing evidence"
    evidence = result_h["evidence"]
    assert "successes" in evidence, "Missing evidence.successes"
    assert "failures" in evidence, "Missing evidence.failures"
    assert "prior_alpha" in evidence, "Missing evidence.prior_alpha"
    assert "prior_beta" in evidence, "Missing evidence.prior_beta"
    assert "interval_method" in evidence, "Missing evidence.interval_method"
    assert evidence["interval_method"] == "NORMAL_APPROXIMATION", \
        f"Expected interval_method='NORMAL_APPROXIMATION', got {evidence['interval_method']}"
    assert "summary" in evidence, "Missing evidence.summary"
    
    # Verify independence of reasoning_method and verification_status
    assert result_h["reasoning_method"] != result_h["verification_status"], \
        "reasoning_method and verification_status should be independent"
    
    print("  ✓ PASS: All return contract requirements met")
    print(f"    Result: {result_h}")
    
    print("\n" + "=" * 70)
    print("ALL ACCEPTANCE TESTS PASSED")
    print("=" * 70)
