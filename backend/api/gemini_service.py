"""
Gemini API service layer.

This module is the only place in the codebase that imports google-genai.
Views never call the Gemini SDK directly — they call generate_lesson_content().

Errors are converted to domain-level exceptions so views stay clean
and no SDK internals or API keys leak into HTTP responses.
"""

import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Domain exceptions
# ---------------------------------------------------------------------------

class GeminiServiceError(Exception):
    """Raised when the Gemini call fails at the network or SDK level."""


class GeminiResponseError(Exception):
    """Raised when Gemini responds but the content is unusable."""


# ---------------------------------------------------------------------------
# Required keys the model must return
# ---------------------------------------------------------------------------
REQUIRED_KEYS = {"lesson_plan", "simple_explanation", "exercises"}


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def generate_lesson_content(prompt: str) -> dict:
    """
    Send *prompt* to Gemini and return a validated dict with keys:
      lesson_plan, simple_explanation, exercises

    Raises:
        GeminiServiceError  — SDK / network failure, or API key missing.
        GeminiResponseError — Response received but content is invalid.
    """
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        raise GeminiServiceError(
            "GEMINI_API_KEY is not configured. Add it to your .env file."
        )

    try:
        # Import here so the module can be imported without a valid key
        # (important for unit tests that mock this function).
        from google import genai  # noqa: PLC0415

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=prompt,
        )
    except Exception as exc:
        logger.error("Gemini API call failed: %s", exc)
        raise GeminiServiceError("The AI service is currently unavailable.") from exc

    # --- Extract text -------------------------------------------------
    raw_text = ""
    try:
        raw_text = response.text or ""
    except Exception:
        pass

    if not raw_text.strip():
        raise GeminiResponseError("The AI returned an empty response.")

    # --- Strip markdown fences if the model added them despite instructions ---
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        # Drop first line (``` or ```json) and last line (```)
        cleaned = "\n".join(lines[1:-1]).strip()

    # --- Parse JSON ---------------------------------------------------
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.error("Gemini returned non-JSON content: %s", raw_text[:500])
        raise GeminiResponseError("The AI returned content that could not be parsed.") from exc

    if not isinstance(data, dict):
        raise GeminiResponseError("The AI response was not a JSON object.")

    # --- Validate required keys ---------------------------------------
    missing = REQUIRED_KEYS - data.keys()
    if missing:
        raise GeminiResponseError(
            f"The AI response is missing required fields: {', '.join(sorted(missing))}."
        )

    # --- Validate exercises is a list ---------------------------------
    if not isinstance(data["exercises"], list):
        raise GeminiResponseError("The AI returned exercises that are not a JSON array.")

    # --- Validate each exercise item has question and answer ----------
    for idx, item in enumerate(data["exercises"]):
        if not isinstance(item, dict):
            raise GeminiResponseError(
                f"exercises[{idx}] is not a JSON object."
            )
        for key in ("question", "answer"):
            if key not in item:
                raise GeminiResponseError(
                    f"exercises[{idx}] is missing required key '{key}'."
                )
            if not isinstance(item[key], str) or not item[key].strip():
                raise GeminiResponseError(
                    f"exercises[{idx}]['{key}'] must be a non-empty string."
                )

    # --- Validate text fields are non-empty strings -------------------
    for key in ("lesson_plan", "simple_explanation"):
        if not isinstance(data[key], str) or not data[key].strip():
            raise GeminiResponseError(f"The AI returned an empty value for '{key}'.")

    return {
        "lesson_plan": data["lesson_plan"].strip(),
        "simple_explanation": data["simple_explanation"].strip(),
        "exercises": data["exercises"],
    }
