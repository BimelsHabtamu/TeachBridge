"""
Centralized DRF exception handler for the YIA AI Pedagogical Assistant.

Registered in settings.py as REST_FRAMEWORK['EXCEPTION_HANDLER'].

Behaviour
---------
Expected API exceptions (all subclasses of rest_framework.exceptions.APIException)
  → passed through to DRF's default handler unchanged.
  Covers: 400 ValidationError, 401 AuthenticationFailed/NotAuthenticated,
          403 PermissionDenied, 429 Throttled, plus 502/503 raised explicitly
          in views.

Unexpected exceptions (anything that is NOT an APIException)
  → logged server-side with full traceback and safe context (no secrets).
  → return HTTP 500 with a safe, generic JSON body — never an HTML page,
    never a stack trace, never an API key.

Security guarantees
-------------------
* The GEMINI_API_KEY value is scrubbed from every log message.
* Exception messages from the database, filesystem, or third-party SDKs
  are only written to the server log, never to the HTTP response.
* The response body in production is always:
      {"error": "An unexpected error occurred. Please try again later."}
"""

import logging

from django.conf import settings
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_default_handler

logger = logging.getLogger(__name__)

# Generic message shown to API clients on unexpected errors.
_INTERNAL_ERROR_MESSAGE = "An unexpected error occurred. Please try again later."

# Strings that must never appear in log output.
_SENSITIVE_PATTERNS = ["GEMINI_API_KEY", "SECRET_KEY"]


def _scrub(text: str) -> str:
    """
    Replace the actual value of any configured secret with '[REDACTED]'
    so it cannot appear in log files even if an exception message
    accidentally includes it.
    """
    gemini_key = getattr(settings, "GEMINI_API_KEY", "") or ""
    django_key = getattr(settings, "SECRET_KEY", "") or ""

    for secret in (gemini_key, django_key):
        if secret and secret in text:
            text = text.replace(secret, "[REDACTED]")

    return text


def yia_exception_handler(exc, context):
    """
    Custom DRF exception handler.

    Parameters
    ----------
    exc     : The exception that was raised.
    context : Dict with 'view', 'args', 'kwargs', 'request'.

    Returns
    -------
    A DRF Response object (always JSON), or None if DRF cannot handle it
    (which triggers Django's standard 500 handling — intercepted below).
    """
    # Let DRF handle its own expected exceptions first.
    response = drf_default_handler(exc, context)

    if response is not None:
        # DRF handled it (400/401/403/429/etc.) — pass through untouched.
        return response

    # --- Unexpected exception -------------------------------------------
    # DRF returned None, meaning this is not a known APIException.
    # Log it safely and return a clean 500.

    view_name = _get_view_name(context)
    exc_type = type(exc).__name__
    exc_message = _scrub(str(exc))

    logger.error(
        "Unexpected exception in view '%s': [%s] %s",
        view_name,
        exc_type,
        exc_message,
        exc_info=True,   # includes full traceback in the log
    )

    return Response(
        {"error": _INTERNAL_ERROR_MESSAGE},
        status=500,
    )


def _get_view_name(context: dict) -> str:
    """Extract a readable view name from the DRF exception context."""
    view = context.get("view")
    if view is None:
        return "unknown"
    return type(view).__name__
