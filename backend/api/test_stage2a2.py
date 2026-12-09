"""
Stage 2A.2 regression tests:

1. GET /api/me/       — identity + role discovery (Teacher / Inspector)
2. CORS configuration — allowlist for the deployed frontend and dev origins
3. Throttling         — authenticated users are now rate-limited on
                        POST /api/generate/ (previously skipped)

Gemini is mocked throughout — no real API calls are made.
"""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import LessonPack

# ---------------------------------------------------------------------------
# Shared constants & helpers
# ---------------------------------------------------------------------------

ME_URL = "/api/me/"
META_URL = "/api/meta/"
GENERATE_URL = "/api/generate/"

FRONTEND_PRODUCTION_ORIGIN = "https://teachbridge-app.netlify.app"
DEV_ORIGINS = ["http://localhost:5500", "http://127.0.0.1:5500"]
EVIL_ORIGIN = "https://evil.example.com"

MOCK_AI_CONTENT = {
    "lesson_plan": "Introduce fractions using physical objects.",
    "simple_explanation": "A fraction is part of a whole.",
    "exercises": [
        {"question": "What is 1/2 of 10?", "answer": "5"},
    ],
}

VALID_GENERATE_PAYLOAD = {
    "country": "Kenya",
    "subject": "Mathematics",
    "grade": "Grade 5",
    "topic": "Fractions",
    "language": "English",
}


def clear_throttle_cache():
    """DRF stores throttle history in the cache — clear between tests."""
    cache.clear()


def _group(name):
    group, _ = Group.objects.get_or_create(name=name)
    return group


def make_user_in_group(group_name, username, password="testpass123", **user_kwargs):
    user = User.objects.create_user(username=username, password=password, **user_kwargs)
    if group_name:
        user.groups.add(_group(group_name))
    return user


def make_teacher(username="teacher1", **kwargs):
    return make_user_in_group("Teacher", username, **kwargs)


def make_inspector(username="inspector1", **kwargs):
    return make_user_in_group("Inspector", username, **kwargs)


def make_pending_inspector(username="pending1", **kwargs):
    return make_user_in_group("InspectorPending", username, **kwargs)


def make_plain_user(username="plain1", **kwargs):
    return User.objects.create_user(username=username, password="testpass123", **kwargs)


def auth_header(user):
    token = RefreshToken.for_user(user)
    return {"HTTP_AUTHORIZATION": f"Bearer {token.access_token}"}


# ===========================================================================
# 1. GET /api/me/
# ===========================================================================

class MeViewAccessTests(APITestCase):
    """Authentication and role gating for /api/me/."""

    def test_anonymous_returns_401(self):
        response = self.client.get(ME_URL)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_invalid_token_returns_401(self):
        response = self.client.get(
            ME_URL, HTTP_AUTHORIZATION="Bearer not-a-real-token"
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_missing_bearer_prefix_returns_401(self):
        teacher = make_teacher()
        token = RefreshToken.for_user(teacher)
        response = self.client.get(ME_URL, HTTP_AUTHORIZATION=str(token.access_token))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_plain_user_returns_403(self):
        """A user with no approved application role is rejected."""
        user = make_plain_user()
        response = self.client.get(ME_URL, **auth_header(user))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_pending_inspector_returns_403(self):
        """InspectorPending is an unapproved role — must be rejected."""
        user = make_pending_inspector()
        response = self.client.get(ME_URL, **auth_header(user))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class MeViewContractTests(APITestCase):
    """Response body contract for /api/me/."""

    def test_teacher_response_shape(self):
        teacher = make_teacher(
            username="amelia",
            email="amelia@example.com",
            first_name="Amelia",
            last_name="Okafor",
        )
        response = self.client.get(ME_URL, **auth_header(teacher))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(
            set(response.data.keys()),
            {"id", "username", "email", "full_name", "role"},
        )
        self.assertEqual(response.data["id"], teacher.pk)
        self.assertEqual(response.data["username"], "amelia")
        self.assertEqual(response.data["email"], "amelia@example.com")
        self.assertEqual(response.data["full_name"], "Amelia Okafor")
        self.assertEqual(response.data["role"], "teacher")

    def test_inspector_gets_inspector_role(self):
        inspector = make_inspector(username="inspector_x")
        response = self.client.get(ME_URL, **auth_header(inspector))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role"], "inspector")

    def test_inspector_role_wins_over_dual_membership(self):
        """A user in both groups is reported as inspector (elevated role)."""
        user = make_teacher(username="dual")
        user.groups.add(_group("Inspector"))
        response = self.client.get(ME_URL, **auth_header(user))
        self.assertEqual(response.data["role"], "inspector")

    def test_no_sensitive_fields_in_response(self):
        teacher = make_teacher(username="safe", is_staff=False)
        response = self.client.get(ME_URL, **auth_header(teacher))
        body = str(response.data).lower()
        for forbidden in ("password", "hash", "token", "is_superuser", "last_login"):
            self.assertNotIn(forbidden, body)

    def test_role_derived_from_group_not_client_input(self):
        """Role must come from group membership — query params are ignored."""
        teacher = make_teacher(username="no_spoofing")
        response = self.client.get(
            ME_URL, data={"role": "inspector"}, **auth_header(teacher)
        )
        self.assertEqual(response.data["role"], "teacher")

    def test_jwt_token_from_password_login_flow(self):
        """
        End-to-end: obtain a token via /api/auth/token/ (username+password),
        then use it on /api/me/ — proves JWT authentication works.
        """
        make_teacher(username="flow_teacher", password="S3curePass!x")
        token_response = self.client.post(
            "/api/auth/token/",
            {"username": "flow_teacher", "password": "S3curePass!x"},
            format="json",
        )
        self.assertEqual(token_response.status_code, status.HTTP_200_OK)
        access = token_response.data["access"]

        response = self.client.get(ME_URL, HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "flow_teacher")
        self.assertEqual(response.data["role"], "teacher")


# ===========================================================================
# 2. CORS configuration
# ===========================================================================

class CorsBehaviorTests(APITestCase):
    """
    Middleware-level behaviour: an allowed Origin gets the
    Access-Control-Allow-Origin header; a disallowed one does not.
    """

    def _get_with_origin(self, origin):
        return self.client.get(META_URL, HTTP_ORIGIN=origin)

    def test_production_frontend_origin_allowed(self):
        response = self._get_with_origin(FRONTEND_PRODUCTION_ORIGIN)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            FRONTEND_PRODUCTION_ORIGIN,
        )

    def test_dev_origin_localhost_5500_allowed(self):
        response = self._get_with_origin("http://localhost:5500")
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5500",
        )

    def test_dev_origin_127_0_0_1_5500_allowed(self):
        response = self._get_with_origin("http://127.0.0.1:5500")
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://127.0.0.1:5500",
        )

    def test_unknown_origin_gets_no_cors_header(self):
        response = self._get_with_origin(EVIL_ORIGIN)
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_credentials_header_not_sent(self):
        """CORS_ALLOW_CREDENTIALS is False — header must be absent."""
        response = self._get_with_origin(FRONTEND_PRODUCTION_ORIGIN)
        self.assertNotIn("Access-Control-Allow-Credentials", response.headers)


class CorsConfigurationTests(TestCase):
    """Static configuration assertions (dev + production settings)."""

    def test_dev_allowlist_contains_required_origins(self):
        from django.conf import settings

        for origin in [FRONTEND_PRODUCTION_ORIGIN] + DEV_ORIGINS:
            self.assertIn(origin, settings.CORS_ALLOWED_ORIGINS)

    def test_dev_allowlist_has_no_wildcards(self):
        from django.conf import settings

        for origin in settings.CORS_ALLOWED_ORIGINS:
            self.assertNotIn("*", origin)

    def test_production_default_is_deployed_frontend_only(self):
        """
        With no CORS_ALLOWED_ORIGINS env override, production settings must
        default to the deployed frontend origin — and must never inherit the
        development localhost origins from settings.py.
        """
        from django.conf import settings as dev_settings

        # Simulate production import with the env var unset.
        with override_settings():
            import os

            saved = os.environ.pop("CORS_ALLOWED_ORIGINS", None)
            try:
                # Import fresh module code (executes the env/else branch).
                import importlib

                import config.settings_production as prod

                prod = importlib.reload(prod)

                self.assertIn(
                    FRONTEND_PRODUCTION_ORIGIN, prod.CORS_ALLOWED_ORIGINS
                )
                for origin in prod.CORS_ALLOWED_ORIGINS:
                    self.assertNotIn("localhost", origin)
                    self.assertNotIn("127.0.0.1", origin)
            finally:
                if saved is not None:
                    os.environ["CORS_ALLOWED_ORIGINS"] = saved

        # Silence unused-import linters for dev_settings reference.
        self.assertIsNotNone(dev_settings)

    def test_production_env_override_replaces_list(self):
        """Env CORS_ALLOWED_ORIGINS entries fully replace the default list."""
        import importlib
        import os

        saved = os.environ.pop("CORS_ALLOWED_ORIGINS", None)
        os.environ["CORS_ALLOWED_ORIGINS"] = "https://custom.example.com"
        try:
            import config.settings_production as prod

            prod = importlib.reload(prod)
            self.assertEqual(
                prod.CORS_ALLOWED_ORIGINS, ["https://custom.example.com"]
            )
        finally:
            if saved is not None:
                os.environ["CORS_ALLOWED_ORIGINS"] = saved


# ===========================================================================
# 3. Authenticated generation throttling
# ===========================================================================

USER_THROTTLE_RATES = {"generate_lesson_user": "2/minute"}


class AuthenticatedGenerateThrottleTests(APITestCase):
    """
    POST /api/generate/ must rate-limit AUTHENTICATED users.

    Patch strategy (same as the existing anonymous throttle tests):
    the rate is patched directly on the throttle class so get_rate()
    reads the test limit ('2/minute') instead of the production limit
    (20/hour), and time.time is frozen so all requests land in the same
    window.
    """

    def setUp(self):
        clear_throttle_cache()

    def tearDown(self):
        clear_throttle_cache()

    def _post(self, user=None):
        headers = auth_header(user) if user else {}
        return self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json", **headers)

    def _throttled(self):
        return (
            patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT),
            patch("time.time", return_value=1000.0),
            patch(
                "api.throttles.GenerateLessonUserThrottle.THROTTLE_RATES",
                USER_THROTTLE_RATES,
            ),
        )

    def test_authenticated_teacher_third_request_throttled(self):
        gen, frozen, rates = self._throttled()
        with gen, frozen, rates:
            teacher = make_teacher(username="throttled_teacher")
            self.assertEqual(self._post(teacher).status_code, status.HTTP_201_CREATED)
            self.assertEqual(self._post(teacher).status_code, status.HTTP_201_CREATED)
            response = self._post(teacher)   # 3rd — over the 2/minute limit
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_authenticated_teacher_within_limit_succeeds(self):
        gen, frozen, rates = self._throttled()
        with gen, frozen, rates:
            teacher = make_teacher(username="ok_teacher")
            first = self._post(teacher)
            second = self._post(teacher)
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)

    def test_inspector_cannot_bypass_throttle(self):
        gen, frozen, rates = self._throttled()
        with gen, frozen, rates:
            inspector = make_inspector(username="throttled_inspector")
            self._post(inspector)
            self._post(inspector)
            response = self._post(inspector)
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_unapproved_user_cannot_bypass_throttle(self):
        """InspectorPending (unapproved) authenticated users are throttled too."""
        gen, frozen, rates = self._throttled()
        with gen, frozen, rates:
            pending = make_pending_inspector(username="throttled_pending")
            self._post(pending)
            self._post(pending)
            response = self._post(pending)
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_plain_authenticated_user_cannot_bypass_throttle(self):
        gen, frozen, rates = self._throttled()
        with gen, frozen, rates:
            plain = make_plain_user(username="throttled_plain")
            self._post(plain)
            self._post(plain)
            response = self._post(plain)
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_throttle_keyed_per_user(self):
        """
        The limit is per user: exhausting one teacher's quota must not
        throttle a different user (or an anonymous request).
        """
        gen, frozen, rates = self._throttled()
        with gen, frozen, rates:
            a = make_teacher(username="teacher_a")
            b = make_teacher(username="teacher_b")
            self._post(a)
            self._post(a)
            throttled = self._post(a)
            self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # A different user still has a fresh quota.
            self.assertEqual(self._post(b).status_code, status.HTTP_201_CREATED)

    def test_throttled_request_saves_nothing_and_skips_gemini(self):
        teacher = make_teacher(username="no_side_effects")
        with patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT) as mock_gen, \
             patch("time.time", return_value=1000.0), \
             patch("api.throttles.GenerateLessonUserThrottle.THROTTLE_RATES", USER_THROTTLE_RATES):
            self._post(teacher)
            self._post(teacher)
            count_before = LessonPack.objects.count()
            response = self._post(teacher)   # throttled
            self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertEqual(LessonPack.objects.count(), count_before)
            # Gemini was called exactly twice (the two allowed requests).
            self.assertEqual(mock_gen.call_count, 2)

    def test_429_response_is_generic_json(self):
        gen, frozen, rates = self._throttled()
        with gen, frozen, rates:
            teacher = make_teacher(username="safe_429")
            self._post(teacher)
            self._post(teacher)
            response = self._post(teacher)
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("detail", response.data)
        # No secrets or internals in the throttled response body.
        body = str(response.data).lower()
        for forbidden in ("gemini", "api_key", "secret", "token"):
            self.assertNotIn(forbidden, body)

    def test_anonymous_limit_unchanged_10_per_hour(self):
        """The anonymous policy must remain 10/hour (documented rate)."""
        from rest_framework.settings import api_settings

        self.assertEqual(
            api_settings.DEFAULT_THROTTLE_RATES["generate_lesson"], "10/hour"
        )

    def test_authenticated_limit_is_20_per_hour(self):
        from rest_framework.settings import api_settings

        self.assertEqual(
            api_settings.DEFAULT_THROTTLE_RATES["generate_lesson_user"], "20/hour"
        )
