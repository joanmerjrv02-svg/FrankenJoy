    # cambios realizados por Joanmer Ramos editando el resultado de Kiro
"""
Deterministic title SEO evaluator.

IMPORTANT - what this module is (and is not):
    Title length, keyword presence and keyword prominence are EXPERIMENTAL SEO
    HEURISTICS. They are NOT official Google requirements. Search engines
    truncate titles by rendered pixel width, not by character count, so the
    recommended length range is a configurable rule of thumb.

    The `confidence` field is the weighted sum of the heuristic rules that
    passed (weighted heuristic compliance). It is NOT a calibrated probability
    of SEO success or ranking.
"""
import re

EVALUATION_TYPE = "HEURISTIC"
DEFAULT_MIN_LENGTH = 30
DEFAULT_MAX_LENGTH = 60


def _validate_length_range(min_length, max_length) -> None:
    """Raise ValueError if the configured length range is not usable."""
    for name, value in (("min_length", min_length), ("max_length", max_length)):
        # bool is a subclass of int in Python, so reject it explicitly
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an int, got {type(value).__name__}")
    if min_length < 1:
        raise ValueError(f"min_length must be >= 1, got {min_length}")
    if min_length > max_length:
        raise ValueError(
            f"min_length ({min_length}) must be <= max_length ({max_length})"
        )


def _invalid_result(title_length: int, summary: str,
                    min_length: int, max_length: int) -> dict:
    return {
        "reasoning_method": "DETERMINISTIC",
        "verification_status": "UNVERIFIED",
        "confidence": 0.0,
        "rules": {
            "length_valid": False,
            "keyword_present": False,
            "keyword_prominent": False
        },
        "evidence": {
            "evaluation_type": EVALUATION_TYPE,
            "recommended_length_range": {"min": min_length, "max": max_length},
            "title_length": title_length,
            "keyword_position": -1,
            "summary": summary
        }
    }


def evaluate_title_seo(title: str, target_keyword: str,
                       min_length: int = DEFAULT_MIN_LENGTH,
                       max_length: int = DEFAULT_MAX_LENGTH) -> dict:
    """
    Evaluate a title against experimental SEO heuristics.

    Args:
        title: The title string to evaluate.
        target_keyword: The keyword to search for in the title.
        min_length: Lower bound (inclusive) of the recommended title length.
        max_length: Upper bound (inclusive) of the recommended title length.

    Returns:
        Dictionary with `confidence` (weighted heuristic compliance, NOT a
        calibrated probability of SEO success), per-rule results and evidence.
        `evidence` always includes `evaluation_type` and
        `recommended_length_range`.

    Raises:
        ValueError: if min_length / max_length are not a valid range
            (both int, not bool, min_length >= 1, min_length <= max_length).
    """
    _validate_length_range(min_length, max_length)

    # Validate inputs (None, empty, or non-string)
    if not isinstance(title, str) or not isinstance(target_keyword, str) \
            or not title or not target_keyword:
        return _invalid_result(0, "Empty or invalid input provided",
                               min_length, max_length)

    title_stripped = title.strip()
    keyword_stripped = target_keyword.strip()

    if not title_stripped or not keyword_stripped:
        return _invalid_result(
            len(title_stripped),
            "Empty or whitespace-only input after stripping",
            min_length, max_length
        )

    title_length = len(title_stripped)

    # Rule 1: length_valid (weight 0.32) - within the recommended range (inclusive)
    length_valid = min_length <= title_length <= max_length

    # Rule 2: keyword_present (weight 0.34)
    # Whole word/phrase, case-insensitive. Uses lookarounds instead of \b so
    # keywords starting/ending with symbols (C++, #seo, $100) still match.
    keyword_pattern = r'(?<!\w)' + re.escape(keyword_stripped) + r'(?!\w)'
    keyword_match = re.search(keyword_pattern, title_stripped, re.IGNORECASE)
    keyword_present = keyword_match is not None

    # Rule 3: keyword_prominent (weight 0.30)
    # Keyword starts within first 50% of title's characters
    keyword_prominent = False
    keyword_position = -1

    if keyword_match:
        keyword_position = keyword_match.start()
        threshold_position = title_length / 2
        keyword_prominent = keyword_position < threshold_position

    weights = {
        "length_valid": 0.32,
        "keyword_present": 0.34,
        "keyword_prominent": 0.30
    }

    passed_weights = 0.0
    if length_valid:
        passed_weights += weights["length_valid"]
    if keyword_present:
        passed_weights += weights["keyword_present"]
    if keyword_prominent:
        passed_weights += weights["keyword_prominent"]

    confidence = round(passed_weights, 4)

    evidence = {
        "evaluation_type": EVALUATION_TYPE,
        "recommended_length_range": {"min": min_length, "max": max_length},
        "title_length": title_length,
        "keyword_position": keyword_position,
        "summary": build_summary(
            title_stripped,
            length_valid,
            keyword_present,
            keyword_prominent,
            keyword_position,
            title_length,
            min_length,
            max_length
        )
    }

    return {
        "reasoning_method": "DETERMINISTIC",
        "verification_status": "UNVERIFIED",
        "confidence": confidence,
        "rules": {
            "length_valid": length_valid,
            "keyword_present": keyword_present,
            "keyword_prominent": keyword_prominent
        },
        "evidence": evidence
    }


def build_summary(title: str, length_valid: bool, keyword_present: bool,
                  keyword_prominent: bool, keyword_position: int,
                  title_length: int,
                  min_length: int = DEFAULT_MIN_LENGTH,
                  max_length: int = DEFAULT_MAX_LENGTH) -> str:
    """Build a human-readable summary of the heuristic evaluation."""
    parts = []

    if length_valid:
        parts.append(
            f"Length {title_length} is within the recommended range "
            f"({min_length}-{max_length} chars)"
        )
    else:
        parts.append(
            f"Length {title_length} is outside the recommended range "
            f"({min_length}-{max_length} chars)"
        )

    if keyword_present:
        if keyword_prominent:
            parts.append(f"Keyword found at position {keyword_position} (prominent)")
        else:
            parts.append(f"Keyword found at position {keyword_position} (not prominent)")
    else:
        parts.append("Keyword not found in title")

    return "; ".join(parts)


if __name__ == "__main__":
    # (a) All rules passing
    r = evaluate_title_seo("Best SEO Tips for Digital Marketing Success", "SEO Tips")
    assert r["confidence"] == 0.96, r
    assert all(r["rules"].values()), r
    print("OK (a) all rules pass -> 0.96")

    # (b) Partial pass
    r = evaluate_title_seo("Marketing Strategy and SEO Best Practices Here", "SEO")
    assert 0.0 < r["confidence"] < 0.80, r
    assert r["rules"]["keyword_present"] is True
    assert r["rules"]["keyword_prominent"] is False
    print(f"OK (b) partial pass -> {r['confidence']}")

    # (c) Complete failure / empty
    r = evaluate_title_seo("", "")
    assert r["confidence"] == 0.0 and not any(r["rules"].values()), r
    r = evaluate_title_seo("This is a 40 character long title here!", "NONEXISTENT")
    assert r["confidence"] == 0.32, r
    assert r["rules"]["keyword_present"] is False
    print("OK (c) failure cases")

    # Case-insensitive
    r = evaluate_title_seo("Best seo tips for online marketing success", "SEO")
    assert r["rules"]["keyword_present"] and r["rules"]["keyword_prominent"], r
    print("OK case-insensitive")

    # Whitespace-only
    assert evaluate_title_seo("   ", "   ")["confidence"] == 0.0
    print("OK whitespace-only")

    # Keywords with symbols (regression for the \b bug)
    for t, k in [
        ("Learn C++ programming for beginners today", "C++"),
        ("Why #SEO matters for small business growth", "#SEO"),
        ("Get the best deal for only $100 this month", "$100"),
    ]:
        r = evaluate_title_seo(t, k)
        assert r["rules"]["keyword_present"] is True, (t, k, r)
    print("OK symbol keywords")

    # Substring must NOT match
    r = evaluate_title_seo("Everything about SEOs and marketing tools", "SEO")
    assert r["rules"]["keyword_present"] is False, r
    print("OK substring rejected")

    # Non-string / None inputs must not crash
    for bad in [(None, "SEO"), ("Some valid title here for testing", None),
                (123, "SEO"), ("title", 456)]:
        assert evaluate_title_seo(*bad)["confidence"] == 0.0, bad
    print("OK non-string inputs")

    # ---- New: default range is exposed and unchanged (30-60) ----
    r = evaluate_title_seo("Best SEO Tips for Digital Marketing Success", "SEO Tips")
    assert r["evidence"]["recommended_length_range"] == {"min": 30, "max": 60}, r
    assert r["evidence"]["evaluation_type"] == "HEURISTIC", r
    print("OK default range 30-60 + evaluation_type")

    # ---- New: evidence fields present in EVERY response, incl. invalid input ----
    for resp in (
        evaluate_title_seo("", ""),
        evaluate_title_seo("   ", "   "),
        evaluate_title_seo(None, "SEO"),
        evaluate_title_seo("This is a 40 character long title here!", "NONEXISTENT"),
        evaluate_title_seo("Best SEO Tips for Digital Marketing Success", "SEO Tips"),
    ):
        assert resp["evidence"]["evaluation_type"] == "HEURISTIC", resp
        assert resp["evidence"]["recommended_length_range"] == {"min": 30, "max": 60}, resp
    r = evaluate_title_seo("", "", min_length=10, max_length=20)
    assert r["evidence"]["recommended_length_range"] == {"min": 10, "max": 20}, r
    print("OK evidence fields in every response (incl. invalid input)")

    # ---- New: reasoning_method / verification_status stay independent ----
    r = evaluate_title_seo("Best SEO Tips for Digital Marketing Success", "SEO Tips")
    assert r["reasoning_method"] == "DETERMINISTIC", r
    assert r["verification_status"] == "UNVERIFIED", r
    print("OK reasoning_method / verification_status unchanged")

    # ---- New: summary wording ----
    r_in = evaluate_title_seo("Best SEO Tips for Digital Marketing Success", "SEO Tips")
    r_out = evaluate_title_seo("SEO tips", "SEO")
    assert "within the recommended range (30-60 chars)" in r_in["evidence"]["summary"], r_in
    assert "outside the recommended range (30-60 chars)" in r_out["evidence"]["summary"], r_out
    for resp in (r_in, r_out):
        s = resp["evidence"]["summary"]
        assert "valid" not in s and "invalid" not in s, s
    print("OK summary wording (within/outside the recommended range)")

    # ---- New: custom length ranges ----
    # 8-char title "SEO tips": invalid by default, valid with (5, 10)
    assert evaluate_title_seo("SEO tips", "SEO")["rules"]["length_valid"] is False
    r = evaluate_title_seo("SEO tips", "SEO", min_length=5, max_length=10)
    assert r["rules"]["length_valid"] is True and r["confidence"] == 0.96, r
    assert r["evidence"]["recommended_length_range"] == {"min": 5, "max": 10}, r
    # boundaries are inclusive
    t8 = "SEO tips"  # length 8
    assert evaluate_title_seo(t8, "SEO", min_length=8, max_length=8)["rules"]["length_valid"] is True
    assert evaluate_title_seo(t8, "SEO", min_length=9, max_length=20)["rules"]["length_valid"] is False
    assert evaluate_title_seo(t8, "SEO", min_length=1, max_length=7)["rules"]["length_valid"] is False
    # a normally-valid 43-char title becomes outside a stricter range
    r = evaluate_title_seo("Best SEO Tips for Digital Marketing Success", "SEO Tips",
                           min_length=10, max_length=40)
    assert r["rules"]["length_valid"] is False and r["confidence"] == 0.64, r
    assert "outside the recommended range (10-40 chars)" in r["evidence"]["summary"], r
    # positional args work too
    r = evaluate_title_seo("SEO tips", "SEO", 5, 10)
    assert r["rules"]["length_valid"] is True, r
    print("OK custom length ranges")

    # ---- New: invalid range configurations raise ValueError ----
    bad_ranges = [
        (60, 30),        # min > max
        (0, 60),         # min < 1
        (-5, 60),        # negative min
        (30, 0),         # max < min
        (30.5, 60),      # float min
        (30, 60.0),      # float max
        ("30", 60),      # str min
        (30, "60"),      # str max
        (None, 60),      # None min
        (30, None),      # None max
        (True, 60),      # bool min
        (30, True),      # bool max (True == 1, min > max too)
    ]
    for lo, hi in bad_ranges:
        try:
            evaluate_title_seo("Best SEO Tips for Digital Marketing Success", "SEO Tips",
                               min_length=lo, max_length=hi)
        except ValueError as e:
            assert str(e), "ValueError must carry a message"
        else:
            raise AssertionError(f"Expected ValueError for range ({lo!r}, {hi!r})")
    # invalid range raises even when title/keyword are invalid (config error wins)
    try:
        evaluate_title_seo("", "", min_length=60, max_length=30)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for invalid range with empty input")
    # min == max is a valid (degenerate) range
    evaluate_title_seo("SEO tips", "SEO", min_length=8, max_length=8)
    print("OK invalid range configurations raise ValueError")

    print("=" * 40)
    print("All self-tests passed!")
        # cambios realizados por Joanmer Ramos editando el resultado de Kiro