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
# Response contract
# ---------------------------------------------------------------------------
# Keys that MUST be present (the original three-part contract).
REQUIRED_KEYS = {"lesson_plan", "simple_explanation", "exercises"}

# Structured keys (Stage 2A.3). Optional in the AI response for backward
# compatibility, but validated strictly whenever present and normalized
# into safe defaults when absent.
STRUCTURED_LIST_KEYS = ("objectives", "methodologies", "assessment")

MAX_ACTIVITIES = 20
MIN_ACTIVITY_MINUTES = 1
MAX_ACTIVITY_MINUTES = 300


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def _validate_string_list(key: str, value) -> list:
    """A structured list key must be a JSON array of non-empty strings."""
    if not isinstance(value, list):
        raise GeminiResponseError(f"'{key}' must be a JSON array of strings.")
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise GeminiResponseError(
                f"{key}[{index}] must be a non-empty string."
            )
    return [item.strip() for item in value]


def _validate_activities(value) -> list:
    """
    activities must be a JSON array of objects with:
      name (str), minutes (int 1-300, or numeric string), description (str).
    """
    if not isinstance(value, list):
        raise GeminiResponseError("'activities' must be a JSON array of objects.")
    if len(value) > MAX_ACTIVITIES:
        raise GeminiResponseError(f"'activities' must not exceed {MAX_ACTIVITIES} items.")

    normalized = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise GeminiResponseError(f"activities[{index}] is not a JSON object.")

        name = item.get("name")
        description = item.get("description")
        if not isinstance(name, str) or not name.strip():
            raise GeminiResponseError(f"activities[{index}]['name'] must be a non-empty string.")
        if not isinstance(description, str) or not description.strip():
            raise GeminiResponseError(
                f"activities[{index}]['description'] must be a non-empty string."
            )

        raw_minutes = item.get("minutes")
        if isinstance(raw_minutes, str) and raw_minutes.strip().isdigit():
            raw_minutes = int(raw_minutes.strip())
        if not isinstance(raw_minutes, int) or isinstance(raw_minutes, bool):
            raise GeminiResponseError(
                f"activities[{index}]['minutes'] must be a whole number."
            )
        if not (MIN_ACTIVITY_MINUTES <= raw_minutes <= MAX_ACTIVITY_MINUTES):
            raise GeminiResponseError(
                f"activities[{index}]['minutes'] must be between "
                f"{MIN_ACTIVITY_MINUTES} and {MAX_ACTIVITY_MINUTES}."
            )

        normalized.append(
            {
                "name": name.strip(),
                "minutes": raw_minutes,
                "description": description.strip(),
            }
        )
    return normalized


def _validate_title(value) -> str:
    if not isinstance(value, str):
        raise GeminiResponseError("'title' must be a string.")
    return value.strip()[:255]


def generate_lesson_content(prompt: str) -> dict:
    """
    Send *prompt* to Gemini and return a validated, normalized dict:

      {
        "title":             str,          # "" when the model omits it
        "objectives":        list[str],     # [] when omitted
        "methodologies":     list[str],     # [] when omitted
        "activities":        list[dict],    # [] when omitted;
                                            # {name, minutes, description}
        "assessment":        list[str],     # [] when omitted
        "lesson_plan":       str,           # required
        "simple_explanation": str,          # required
        "exercises":         list[dict],    # required; {question, answer}
      }

    Structured keys are optional in the AI response (backward compatibility
    with the original three-key contract), but any key that IS present is
    strictly type-checked — malformed values raise GeminiResponseError so
    nothing invalid is ever persisted.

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

    # --- Validate structured keys when present -----------------------
    if "title" in data and data["title"] is not None:
        title = _validate_title(data["title"])
    else:
        title = ""

    structured = {}
    for key in STRUCTURED_LIST_KEYS:
        if key in data and data[key] is not None:
            structured[key] = _validate_string_list(key, data[key])
        else:
            structured[key] = []

    if "activities" in data and data["activities"] is not None:
        activities = _validate_activities(data["activities"])
    else:
        activities = []

    return {
        "title": title,
        "objectives": structured["objectives"],
        "methodologies": structured["methodologies"],
        "assessment": structured["assessment"],
        "activities": activities,
        "lesson_plan": data["lesson_plan"].strip(),
        "simple_explanation": data["simple_explanation"].strip(),
        "exercises": data["exercises"],
    }
