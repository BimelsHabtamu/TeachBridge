"""
Custom throttle classes for the YIA AI Pedagogical Assistant.

Only the lesson generation endpoint is throttled because it makes
an external Gemini API call on every request (cost + latency).

Two throttle classes are applied together to GenerateLessonView:

* GenerateLessonThrottle (AnonRateThrottle) — limits anonymous requests
  only. AnonRateThrottle.get_cache_key() returns None for authenticated
  users, so it never limits a logged-in teacher.

* GenerateLessonUserThrottle (UserRateThrottle) — limits every
  *authenticated* request, regardless of role (Teacher, Inspector, or
  any other authenticated account). UserRateThrottle.get_cache_key()
  returns None for anonymous requests, so it never limits a visitor.

Together they close the previous gap where a logged-in teacher could
call Gemini without any rate limit. The cache keys are disjoint
(IP-based vs user-pk-based), so the two limits never interfere.

Rates are configured via Django settings so they can be overridden
in tests without touching this file.
"""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class GenerateLessonThrottle(AnonRateThrottle):
    """
    Throttle applied exclusively to POST /api/generate/.

    Identified by the scope name 'generate_lesson', which maps to
    THROTTLE_RATES['generate_lesson'] in settings.
    """

    scope = "generate_lesson"


class GenerateLessonUserThrottle(UserRateThrottle):
    """
    User-scoped throttle for POST /api/generate/.

    Applies to ALL authenticated users — Teachers, Inspectors, and any
    other authenticated account — so no role can bypass the Gemini cost
    policy. Anonymous requests are skipped (handled by
    GenerateLessonThrottle instead).

    Scope 'generate_lesson_user' maps to
    THROTTLE_RATES['generate_lesson_user'] in settings (default 20/hour).
    """

    scope = "generate_lesson_user"
