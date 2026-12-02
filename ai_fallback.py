"""
AI Fallback Module - Sequential multi-model cascade using Google Gemini API (google-genai).

Executes models in order. Returns on first success. Continues through recoverable errors
(rate limits, timeouts, empty responses, individual 5xx). Stops only on auth failure or
a streak of consecutive 500/502 errors (treated as a provider-wide failure).

Uses a 10s per-attempt timeout and a 60s global deadline budget.

Credentials: GEMINI_API_KEY or GOOGLE_API_KEY environment variables.

EDIT NOTE:
Original module generated with Kiro.
Reviewed, modified, and validated by Joy Bouquets,
with assistance from ChatGPT (OpenAI) and
Claude Sonnet 4.5 (Anthropic).
Architecture and engineering decisions by Joy Bouquets.

Technical changes:
  1. Timeout: the per-attempt timeout is now applied on each call, in
     milliseconds (google-genai expects ms). Before, the value 30 was passed
     as the client timeout (30 ms) and the computed per-attempt timeout was
     never used, so the global deadline was not enforced per call.
  2. Provider-wide failure: a single 500/502 no longer stops the cascade.
     It stops only after PROVIDER_ERROR_STREAK consecutive 500/502 errors.
  3. Error classification: uses the HTTP status code from the SDK exception
     (.code) first, and falls back to whole-number matching in the message
     (so "1500 tokens" no longer matches "500").
  4. MAX_OUTPUT_TOKENS raised to 4096: thinking tokens count toward the output
     limit on newer Gemini models, and 1024 can yield empty responses.
  5. Removed api_version="v1alpha" (default API version is used) and a few
     unused variables.
  6. Failure diagnostics: every failed attempt now records error_type,
     http_status, error_detail (message truncated, API keys redacted) and a
     plain-language explanation. Failures are also logged (logger
     "ai_fallback"). These fields are additive; the rest of the return
     structure is unchanged.
  7. Timeout optimization: reduced the per-attempt timeout from
     30s to 7s, then manually adjusted it to 10s by Joy Bouquets
     after live Gemini API testing revealed a minimum deadline
     requirement of 10s.
  8. Disabled automatic function calling (AFC) to avoid
     unnecessary SDK processing during text generation.
---------------------------------------------------------------------------
"""

import os
import re
import sys
import time
import json
import logging
from typing import Optional, Dict, Any, List


DEFAULT_MODELS = [
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

MAX_TIMEOUT_ATTEMPT = 10
MAX_TIMEOUT_GLOBAL = 60
MAX_OUTPUT_TOKENS = 4096
PROVIDER_ERROR_STREAK = 3  # consecutive 500/502 errors before stopping the cascade
MAX_ERROR_DETAIL_CHARS = 300

logger = logging.getLogger("ai_fallback")

OUTCOME_EXPLANATIONS = {
    "AUTH_FAILED": "The API key was rejected. Check GEMINI_API_KEY / GOOGLE_API_KEY.",
    "RATE_LIMIT": "Quota or rate limit reached for this model; trying the next one.",
    "MODEL_UNAVAILABLE": "Model ID not found or not accessible with this key; check the spelling and access.",
    "TIMEOUT": "The model did not answer within the per-attempt time limit.",
    "PROVIDER_ERROR": "Google returned a server-side error (500/502/503, often overload).",
    "EMPTY_RESPONSE": "The call succeeded but returned no text (for example, the output token limit was used up).",
    "SDK_ERROR": "The google-genai SDK is missing or could not be imported.",
    "UNKNOWN_ERROR": "Unclassified error; see error_detail for the original message.",
}

SYSTEM_INSTRUCTION = (
    "You are a helpful assistant. Provide relevant, factual responses. "
    "Do not invent evidence or claim sources you cannot verify."
)


def _get_models() -> List[str]:
    """Get model list from GEMINI_MODELS env or defaults. Remove duplicates."""
    env = os.getenv("GEMINI_MODELS", "").strip()
    if env:
        models = [m.strip() for m in env.split(",") if m.strip()]
    else:
        models = DEFAULT_MODELS.copy()

    if not models:
        raise ValueError("Model list is empty")

    seen = set()
    unique = []
    for m in models:
        if m not in seen:
            unique.append(m)
            seen.add(m)
    return unique


def _get_api_key() -> Optional[str]:
    """Get API key from environment."""
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def _token_count(resp: Any, token_type: str) -> Optional[int]:
    """Extract token count from response."""
    try:
        if hasattr(resp, "usage_metadata"):
            meta = resp.usage_metadata
            if token_type == "input" and hasattr(meta, "prompt_token_count"):
                return meta.prompt_token_count
            if token_type == "output" and hasattr(meta, "candidates_token_count"):
                return meta.candidates_token_count
    except Exception:
        pass
    return None


def _safe_detail(text: Any) -> Optional[str]:
    """Truncate an error message and redact anything that looks like an API key."""
    if text is None:
        return None
    t = str(text)
    t = re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[REDACTED_KEY]", t)
    t = re.sub(r"(?i)(key=)[^&\s\"']+", r"\1[REDACTED_KEY]", t)
    t = " ".join(t.split())
    return t[:MAX_ERROR_DETAIL_CHARS]


def _finish_reason(resp: Any) -> Optional[str]:
    """Best-effort finish reason from a response (e.g. MAX_TOKENS, SAFETY)."""
    try:
        cands = getattr(resp, "candidates", None)
        if cands:
            fr = getattr(cands[0], "finish_reason", None)
            return str(fr) if fr is not None else None
    except Exception:
        pass
    return None


def _http_status(e: Exception) -> Optional[int]:
    """HTTP status from the SDK exception, or from a standalone 3-digit code in the message."""
    code = getattr(e, "code", None)
    if isinstance(code, int):
        return code
    match = re.search(r"\b(401|403|404|429|500|502|503|504)\b", str(e))
    return int(match.group(1)) if match else None


def _classify_error(e: Exception) -> Dict[str, Optional[str]]:
    """Map an exception to an outcome and an optional fatal error_code."""
    status = _http_status(e)
    msg = str(e).lower()

    if status == 401 or "unauthenticated" in msg or "api key not valid" in msg:
        return {"outcome": "AUTH_FAILED", "error_code": "AUTH_FAILED"}
    if status == 429 or "rate limit" in msg or "quota" in msg or "resource_exhausted" in msg:
        return {"outcome": "RATE_LIMIT", "error_code": None}
    if status in (403, 404) or "not found" in msg:
        return {"outcome": "MODEL_UNAVAILABLE", "error_code": None}
    if status == 504 or "timeout" in msg or "timed out" in msg or "deadline exceeded" in msg:
        return {"outcome": "TIMEOUT", "error_code": None}
    if status in (500, 502):
        # Recoverable per attempt; the cascade loop decides if it is provider-wide.
        return {"outcome": "PROVIDER_ERROR", "error_code": "PROVIDER_ERROR_5XX"}
    if status == 503:
        return {"outcome": "PROVIDER_ERROR", "error_code": None}
    return {"outcome": "UNKNOWN_ERROR", "error_code": None}


def _attempt_model(client_instance, model: str, prompt: str,
                   timeout: float) -> Dict[str, Any]:
    """
    Attempt single model with existing client.

    Returns dict with:
      - success (bool)
      - response (str or None)
      - outcome (str: SUCCESS, EMPTY_RESPONSE, AUTH_FAILED, RATE_LIMIT,
                 MODEL_UNAVAILABLE, TIMEOUT, PROVIDER_ERROR, SDK_ERROR, UNKNOWN_ERROR)
      - input_tokens (int or None)
      - output_tokens (int or None)
      - error_code (str or None)
      - error_type / http_status / error_detail / explanation (diagnostics)
      - latency_ms (int)
    """
    try:
        from google.genai import types
    except ImportError:
        return {
            "success": False, "response": None, "outcome": "SDK_ERROR",
            "input_tokens": None, "output_tokens": None,
            "error_code": "SDK_MISSING", "latency_ms": 0,
            "error_type": "ImportError", "http_status": None,
            "error_detail": "google-genai could not be imported",
            "explanation": OUTCOME_EXPLANATIONS["SDK_ERROR"],
        }

    attempt_start = time.monotonic()

    try:
        config = types.GenerateContentConfig(
            max_output_tokens=MAX_OUTPUT_TOKENS,
            system_instruction=SYSTEM_INSTRUCTION,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
            # SDK timeout is in milliseconds
            http_options=types.HttpOptions(timeout=max(1, int(timeout * 1000))),
        )

        resp = client_instance.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )

        latency = int((time.monotonic() - attempt_start) * 1000)
        text = resp.text if hasattr(resp, "text") else None
        if not text or not text.strip():
            return {
                "success": False, "response": None, "outcome": "EMPTY_RESPONSE",
                "input_tokens": _token_count(resp, "input"),
                "output_tokens": _token_count(resp, "output"),
                "error_code": None,
                "error_type": None, "http_status": None,
                "error_detail": f"finish_reason={_finish_reason(resp)}",
                "explanation": OUTCOME_EXPLANATIONS["EMPTY_RESPONSE"],
                "latency_ms": latency,
            }

        return {
            "success": True, "response": text.strip(), "outcome": "SUCCESS",
            "input_tokens": _token_count(resp, "input"),
            "output_tokens": _token_count(resp, "output"),
            "error_code": None,
            "error_type": None, "http_status": None,
            "error_detail": None, "explanation": None,
            "latency_ms": latency,
        }

    except Exception as e:
        latency = int((time.monotonic() - attempt_start) * 1000)
        classified = _classify_error(e)
        return {
            "success": False, "response": None, "outcome": classified["outcome"],
            "input_tokens": None, "output_tokens": None,
            "error_code": classified["error_code"],
            "error_type": type(e).__name__,
            "http_status": _http_status(e),
            "error_detail": _safe_detail(e),
            "explanation": OUTCOME_EXPLANATIONS.get(classified["outcome"]),
            "latency_ms": latency,
        }


def evaluate_ai_fallback(prompt: str, model_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Cascade through models. Return on first success or after all fail.

    Args:
        prompt: Non-empty string, max 2000 chars
        model_id: Optional specific model to test (overrides cascade)

    Returns:
        Dict with:
          - reasoning_method: "LLM"
          - verification_status: "UNVERIFIED"
          - confidence: None
          - success: bool
          - response: str or None
          - evidence: dict with provider, model, latency_ms, input_tokens,
                     output_tokens, attempts (list), summary
          - error: dict with code and message, or None on success

    Raises:
        ValueError: Invalid prompt or model config
    """

    # Validate prompt
    if not isinstance(prompt, str):
        raise ValueError(f"Prompt must be string, got {type(prompt).__name__}")

    prompt_stripped = prompt.strip()
    if not prompt_stripped:
        raise ValueError("Prompt cannot be empty")
    if len(prompt_stripped) > 2000:
        raise ValueError(f"Prompt exceeds 2000 chars: {len(prompt_stripped)}")

    # Get config
    try:
        all_models = _get_models()
    except ValueError as e:
        raise ValueError(f"Invalid model config: {e}")

    # If specific model requested, test only that one
    if model_id:
        if model_id not in all_models:
            raise ValueError(f"Model {model_id} not in configured list: {all_models}")
        models_to_try = [model_id]
    else:
        models_to_try = all_models

    api_key = _get_api_key()
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY or GOOGLE_API_KEY in environment")

    # Initialize client once and reuse across models
    try:
        from google import genai
    except ImportError:
        raise ValueError("google-genai SDK not installed")

    client = genai.Client(api_key=api_key)

    # Initialize tracking
    start = time.monotonic()
    deadline = start + MAX_TIMEOUT_GLOBAL
    attempts = []
    successful_model = None
    response_text = None
    input_tokens_total = 0
    output_tokens_total = 0
    auth_failed = False
    provider_failed = False
    deadline_exhausted = False
    provider_error_streak = 0

    # Try each model
    for model_name in models_to_try:
        current = time.monotonic()

        # Global deadline
        if current >= deadline:
            deadline_exhausted = True
            break

        remaining = deadline - current
        timeout = min(MAX_TIMEOUT_ATTEMPT, remaining)

        # Attempt this model
        result = _attempt_model(client, model_name, prompt_stripped, timeout)

        # Record attempt (only actual attempts)
        attempt_record = {
            "model": model_name,
            "outcome": result["outcome"],
            "latency_ms": result["latency_ms"],
            "input_tokens": result["input_tokens"],
            "output_tokens": result["output_tokens"],
        }
        if result["error_code"]:
            attempt_record["error_code"] = result["error_code"]
        if not result["success"]:
            attempt_record["error_type"] = result.get("error_type")
            attempt_record["http_status"] = result.get("http_status")
            attempt_record["error_detail"] = result.get("error_detail")
            attempt_record["explanation"] = result.get("explanation")
            logger.warning(
                "model=%s outcome=%s http=%s latency_ms=%s | %s | detail: %s",
                model_name, result["outcome"], result.get("http_status"),
                result["latency_ms"], result.get("explanation"),
                result.get("error_detail"),
            )
        else:
            logger.info("model=%s outcome=SUCCESS latency_ms=%s",
                        model_name, result["latency_ms"])
        attempts.append(attempt_record)

        # Accumulate tokens from all attempts
        if result["input_tokens"]:
            input_tokens_total += result["input_tokens"]
        if result["output_tokens"]:
            output_tokens_total += result["output_tokens"]

        # Check success
        if result["success"]:
            successful_model = model_name
            response_text = result["response"]
            break

        # Fatal: auth failure
        if result["error_code"] == "AUTH_FAILED":
            auth_failed = True
            break

        # Provider-wide: only after a streak of consecutive 500/502
        if result["error_code"] == "PROVIDER_ERROR_5XX":
            provider_error_streak += 1
            if provider_error_streak >= PROVIDER_ERROR_STREAK:
                provider_failed = True
                break
        else:
            provider_error_streak = 0

    # Build response
    end = time.monotonic()
    total_latency = int((end - start) * 1000)

    if successful_model:
        summary = f"Success with {successful_model} after {len(attempts)} attempt(s)"
    elif auth_failed:
        summary = "Authentication failed; cascade terminated"
    elif provider_failed:
        summary = (f"Provider-wide failure ({PROVIDER_ERROR_STREAK} consecutive 500/502); "
                   "cascade terminated")
    elif deadline_exhausted:
        summary = f"Global deadline exhausted ({MAX_TIMEOUT_GLOBAL}s) after {len(attempts)} attempt(s)"
    else:
        summary = f"All {len(attempts)} model(s) failed or exhausted"

    error = None
    if not successful_model:
        if auth_failed:
            error = {"code": "AUTH_FAILED", "message": "Authentication failed; cascade terminated"}
        elif provider_failed:
            error = {"code": "PROVIDER_FAILED",
                     "message": f"Provider-wide failure detected ({PROVIDER_ERROR_STREAK} consecutive 500/502)"}
        elif deadline_exhausted:
            error = {"code": "DEADLINE_EXHAUSTED", "message": f"Global deadline of {MAX_TIMEOUT_GLOBAL}s exceeded"}
        else:
            error = {
                "code": "ALL_MODELS_FAILED",
                "message": f"All {len(attempts)} model(s) failed or no response received"
            }

    return {
        "reasoning_method": "LLM",
        "verification_status": "UNVERIFIED",
        "confidence": None,
        "success": successful_model is not None,
        "response": response_text,
        "evidence": {
            "provider": "GOOGLE",
            "model": successful_model,
            "latency_ms": total_latency,
            "input_tokens": input_tokens_total if input_tokens_total > 0 else None,
            "output_tokens": output_tokens_total if output_tokens_total > 0 else None,
            "attempts": attempts,
            "summary": summary,
        },
        "error": error,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="[%(levelname)s] %(message)s")
    if "--live" in sys.argv:
        # Test full cascade
        prompt = "What is the purpose of an HTML title tag in SEO? Answer in one sentence."
        try:
            result = evaluate_ai_fallback(prompt)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        except Exception as e:
            print(json.dumps({"error": str(e)}, indent=2), file=sys.stderr)
            sys.exit(1)

    elif "--live-model" in sys.argv:
        # Test specific model
        if len(sys.argv) < 3:
            print("Usage: python ai_fallback.py --live-model MODEL_ID", file=sys.stderr)
            sys.exit(1)

        model_id = sys.argv[2]
        prompt = "What is the purpose of an HTML title tag in SEO? Answer in one sentence."
        try:
            result = evaluate_ai_fallback(prompt, model_id=model_id)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        except Exception as e:
            print(json.dumps({"error": str(e)}, indent=2), file=sys.stderr)
            sys.exit(1)

    else:
        print("Usage:")
        print("  python ai_fallback.py --live                  # Test full cascade")
        print("  python ai_fallback.py --live-model MODEL_ID   # Test specific model")
