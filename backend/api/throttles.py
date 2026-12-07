"""
Custom throttle classes for the YIA AI Pedagogical Assistant.

Only the lesson generation endpoint is throttled because it makes
an external Gemini API call on every request (cost + latency).

Rates are configured via Django settings so they can be overridden
in tests without touching this file.

Default rate: 10 requests per hour per IP address.
"""

from rest_framework.throttling import AnonRateThrottle


class GenerateLessonThrottle(AnonRateThrottle):
    """
    Throttle applied exclusively to POST /api/generate/.

    Identified by the scope name 'generate_lesson', which maps to
    THROTTLE_RATES['generate_lesson'] in settings.
    """

    scope = "generate_lesson"
