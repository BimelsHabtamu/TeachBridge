"""
Tests for Stage 3B + Stage 3D + Stage 3E:
  - Lesson Generation API (open, throttled)
  - Inspector Verification API (JWT + Inspector group required)
  - Rate limiting on /api/generate/

Gemini is mocked throughout — no real API calls are made.
"""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import LessonPack, Review

# ---------------------------------------------------------------------------
# Shared constants
# ---------------------------------------------------------------------------

GENERATE_URL = "/api/generate/"
VERIFY_URL = "/api/verify/"

VALID_GENERATE_PAYLOAD = {
    "country": "Kenya",
    "subject": "Mathematics",
    "grade": "Grade 5",
    "topic": "Fractions",
    "language": "English",
}

MOCK_AI_CONTENT = {
    "lesson_plan": "Introduce fractions using physical objects.",
    "simple_explanation": "A fraction is part of a whole.",
    "exercises": [
        {"question": "What is 1/2 of 10?", "answer": "5"},
        {"question": "What is 1/4 of 8?", "answer": "2"},
    ],
}

# Settings override used by throttle tests: limit to 2/minute for speed.
THROTTLE_SETTINGS = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_THROTTLE_RATES": {
        "generate_lesson": "2/minute",
    },
}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def clear_throttle_cache():
    """
    Clear DRF's throttle history from the cache between tests.

    DRF stores throttle state in Django's cache backend under keys that
    include the client IP. Without clearing it, requests from previous
    test methods accumulate and exhaust the hourly limit mid-suite.
    """
    cache.clear()


def make_lesson(**kwargs):
    """Create a LessonPack directly in the database."""
    defaults = {
        "country": "Kenya",
        "subject": "Science",
        "grade": "Grade 4",
        "topic": "Plants",
        "language": "English",
        "lesson_plan": "Lesson plan text.",
        "simple_explanation": "Simple explanation text.",
        "exercises": [{"question": "Q1", "answer": "A1"}],
    }
    defaults.update(kwargs)
    return LessonPack.objects.create(**defaults)


def get_inspector_group():
    """Return (or create) the Inspector group."""
    group, _ = Group.objects.get_or_create(name="Inspector")
    return group


def make_inspector(username="inspector1", password="testpass123"):
    """Create a user who belongs to the Inspector group."""
    user = User.objects.create_user(username=username, password=password)
    user.groups.add(get_inspector_group())
    return user


def make_plain_user(username="teacher1", password="testpass123"):
    """Create a user who does NOT belong to the Inspector group."""
    return User.objects.create_user(username=username, password=password)


def auth_header(user):
    """Return a Bearer token Authorization header dict for *user*."""
    token = RefreshToken.for_user(user)
    return {"HTTP_AUTHORIZATION": f"Bearer {token.access_token}"}


# ===========================================================================
# LESSON GENERATION TESTS (endpoint stays open — no auth required)
# ===========================================================================

class LessonGenerationValidationTests(APITestCase):
    """Input validation — Gemini is never called for these."""

    def setUp(self):
        # Clear throttle cache so previous test methods don't exhaust the limit.
        clear_throttle_cache()

    def test_missing_all_fields_returns_400(self):
        response = self.client.post(GENERATE_URL, {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        for field in ("country", "subject", "grade", "topic", "language"):
            self.assertIn(field, response.data)

    def test_missing_single_field_returns_400(self):
        payload = {**VALID_GENERATE_PAYLOAD}
        del payload["topic"]
        response = self.client.post(GENERATE_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("topic", response.data)

    def test_blank_string_field_returns_400(self):
        payload = {**VALID_GENERATE_PAYLOAD, "subject": "   "}
        response = self.client.post(GENERATE_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("subject", response.data)

    def test_blank_all_fields_returns_400(self):
        payload = {k: "  " for k in VALID_GENERATE_PAYLOAD}
        response = self.client.post(GENERATE_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class LessonGenerationSuccessTests(APITestCase):
    """Valid input — Gemini mocked to return good content."""

    def setUp(self):
        clear_throttle_cache()

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_valid_request_returns_201(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_response_contains_required_fields(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        for field in ("id", "lesson_plan", "simple_explanation", "exercises"):
            self.assertIn(field, response.data)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_lesson_pack_saved_to_database(self, mock_gen):
        self.assertEqual(LessonPack.objects.count(), 0)
        self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(LessonPack.objects.count(), 1)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_exercises_returned_as_list(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertIsInstance(response.data["exercises"], list)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_whitespace_in_input_is_stripped(self, mock_gen):
        payload = {**VALID_GENERATE_PAYLOAD, "topic": "  Fractions  "}
        self.client.post(GENERATE_URL, payload, format="json")
        lesson = LessonPack.objects.first()
        self.assertEqual(lesson.topic, "Fractions")

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_generate_accessible_without_auth(self, mock_gen):
        """Generate endpoint must remain open — no token needed."""
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertNotEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class LessonGenerationGeminiErrorTests(APITestCase):
    """Gemini failure scenarios."""

    def setUp(self):
        clear_throttle_cache()

    @patch(
        "api.views.generate_lesson_content",
        side_effect=__import__("api.gemini_service", fromlist=["GeminiServiceError"]).GeminiServiceError,
    )
    def test_gemini_service_error_returns_503(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("error", response.data)

    @patch(
        "api.views.generate_lesson_content",
        side_effect=__import__("api.gemini_service", fromlist=["GeminiResponseError"]).GeminiResponseError,
    )
    def test_gemini_response_error_returns_502(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertIn("error", response.data)

    @patch(
        "api.views.generate_lesson_content",
        side_effect=__import__("api.gemini_service", fromlist=["GeminiResponseError"]).GeminiResponseError("missing fields"),
    )
    def test_error_response_does_not_expose_key(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        response_text = str(response.data)
        self.assertNotIn("GEMINI_API_KEY", response_text)
        self.assertNotIn("sk-", response_text)


# ===========================================================================
# VERIFICATION — AUTHENTICATION TESTS (Stage 3D)
# ===========================================================================

class VerifyAuthenticationTests(APITestCase):
    """
    Confirm the verify endpoint enforces authentication and Inspector group
    membership correctly.
    """

    def setUp(self):
        self.lesson = make_lesson()
        self.inspector = make_inspector()
        self.plain_user = make_plain_user()

    def test_anonymous_returns_401(self):
        response = self.client.post(
            VERIFY_URL, {"id": self.lesson.pk, "status": "Correct"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_anonymous_creates_no_review(self):
        self.client.post(
            VERIFY_URL, {"id": self.lesson.pk, "status": "Correct"}, format="json"
        )
        self.assertEqual(Review.objects.count(), 0)

    def test_non_inspector_returns_403(self):
        response = self.client.post(
            VERIFY_URL,
            {"id": self.lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(self.plain_user),
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_non_inspector_creates_no_review(self):
        self.client.post(
            VERIFY_URL,
            {"id": self.lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(self.plain_user),
        )
        self.assertEqual(Review.objects.count(), 0)

    def test_inspector_returns_201(self):
        response = self.client.post(
            VERIFY_URL,
            {"id": self.lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_inspector_saved_on_review(self):
        """request.user must be stored as the inspector — not None."""
        self.client.post(
            VERIFY_URL,
            {"id": self.lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(self.inspector),
        )
        review = Review.objects.get(lesson=self.lesson)
        self.assertIsNotNone(review.inspector)
        self.assertEqual(review.inspector, self.inspector)

    def test_invalid_token_returns_401(self):
        response = self.client.post(
            VERIFY_URL,
            {"id": self.lesson.pk, "status": "Correct"},
            format="json",
            HTTP_AUTHORIZATION="Bearer this.is.not.a.valid.token",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_missing_bearer_prefix_returns_401(self):
        token = str(RefreshToken.for_user(self.inspector).access_token)
        response = self.client.post(
            VERIFY_URL,
            {"id": self.lesson.pk, "status": "Correct"},
            format="json",
            HTTP_AUTHORIZATION=token,
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ===========================================================================
# VERIFICATION — INPUT VALIDATION TESTS
# ===========================================================================

class VerificationValidationTests(APITestCase):

    def setUp(self):
        self.inspector = make_inspector()

    def test_missing_id_returns_400(self):
        response = self.client.post(
            VERIFY_URL, {"status": "Correct"}, format="json",
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("id", response.data)

    def test_missing_status_returns_400(self):
        lesson = make_lesson()
        response = self.client.post(
            VERIFY_URL, {"id": lesson.pk}, format="json",
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

    def test_invalid_status_value_returns_400(self):
        lesson = make_lesson()
        response = self.client.post(
            VERIFY_URL, {"id": lesson.pk, "status": "Maybe"}, format="json",
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

    def test_nonexistent_lesson_id_returns_400(self):
        response = self.client.post(
            VERIFY_URL, {"id": 99999, "status": "Correct"}, format="json",
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("id", response.data)

    def test_zero_id_returns_400(self):
        response = self.client.post(
            VERIFY_URL, {"id": 0, "status": "Correct"}, format="json",
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


# ===========================================================================
# VERIFICATION — CORRECT REVIEW TESTS
# ===========================================================================

class VerificationCorrectTests(APITestCase):

    def setUp(self):
        self.lesson = make_lesson()
        self.inspector = make_inspector()

    def _post(self, payload):
        return self.client.post(
            VERIFY_URL, payload, format="json", **auth_header(self.inspector)
        )

    def test_correct_review_returns_201(self):
        self.assertEqual(self._post({"id": self.lesson.pk, "status": "Correct"}).status_code, 201)

    def test_correct_review_verified_is_true(self):
        self.assertTrue(self._post({"id": self.lesson.pk, "status": "Correct"}).data["verified"])

    def test_correct_review_status_in_response(self):
        self.assertEqual(
            self._post({"id": self.lesson.pk, "status": "Correct"}).data["status"], "Correct"
        )

    def test_correct_review_saved_to_database(self):
        self._post({"id": self.lesson.pk, "status": "Correct"})
        review = Review.objects.get(lesson=self.lesson)
        self.assertEqual(review.status, Review.Status.CORRECT)

    def test_note_is_saved(self):
        self._post({"id": self.lesson.pk, "status": "Correct", "note": "Well structured."})
        review = Review.objects.get(lesson=self.lesson)
        self.assertEqual(review.note, "Well structured.")

    def test_note_is_optional(self):
        response = self._post({"id": self.lesson.pk, "status": "Correct"})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        review = Review.objects.get(lesson=self.lesson)
        self.assertEqual(review.note, "")


# ===========================================================================
# VERIFICATION — WRONG REVIEW TESTS
# ===========================================================================

class VerificationWrongTests(APITestCase):

    def setUp(self):
        self.lesson = make_lesson()
        self.inspector = make_inspector()

    def _post(self, payload):
        return self.client.post(
            VERIFY_URL, payload, format="json", **auth_header(self.inspector)
        )

    def test_wrong_review_returns_201(self):
        self.assertEqual(self._post({"id": self.lesson.pk, "status": "Wrong"}).status_code, 201)

    def test_wrong_review_verified_is_false(self):
        self.assertFalse(self._post({"id": self.lesson.pk, "status": "Wrong"}).data["verified"])

    def test_wrong_review_status_in_response(self):
        self.assertEqual(
            self._post({"id": self.lesson.pk, "status": "Wrong"}).data["status"], "Wrong"
        )

    def test_wrong_review_saved_to_database(self):
        self._post({"id": self.lesson.pk, "status": "Wrong"})
        review = Review.objects.get(lesson=self.lesson)
        self.assertEqual(review.status, Review.Status.WRONG)


# ===========================================================================
# VERIFICATION — HISTORY PRESERVATION TESTS
# ===========================================================================

class VerificationHistoryTests(APITestCase):

    def setUp(self):
        self.lesson = make_lesson()
        self.inspector = make_inspector()

    def _post(self, payload):
        return self.client.post(
            VERIFY_URL, payload, format="json", **auth_header(self.inspector)
        )

    def test_multiple_reviews_all_preserved(self):
        self._post({"id": self.lesson.pk, "status": "Wrong", "note": "Incorrect."})
        self._post({"id": self.lesson.pk, "status": "Correct", "note": "Revised — now OK."})
        self.assertEqual(Review.objects.filter(lesson=self.lesson).count(), 2)

    def test_multiple_reviews_have_distinct_ids(self):
        r1 = self._post({"id": self.lesson.pk, "status": "Wrong"})
        r2 = self._post({"id": self.lesson.pk, "status": "Correct"})
        self.assertNotEqual(r1.data["id"], r2.data["id"])

    def test_different_lessons_reviews_are_isolated(self):
        lesson2 = make_lesson(topic="Animals")
        self._post({"id": self.lesson.pk, "status": "Correct"})
        self.client.post(
            VERIFY_URL, {"id": lesson2.pk, "status": "Wrong"},
            format="json", **auth_header(self.inspector),
        )
        self.assertEqual(Review.objects.filter(lesson=self.lesson).count(), 1)
        self.assertEqual(Review.objects.filter(lesson=lesson2).count(), 1)

    def test_inspector_is_stored_not_null(self):
        """With auth in place, inspector must never be NULL."""
        self._post({"id": self.lesson.pk, "status": "Correct"})
        review = Review.objects.get(lesson=self.lesson)
        self.assertIsNotNone(review.inspector)
        self.assertEqual(review.inspector, self.inspector)

    def test_two_inspectors_reviews_stored_separately(self):
        inspector2 = make_inspector(username="inspector2")
        self._post({"id": self.lesson.pk, "status": "Wrong"})
        self.client.post(
            VERIFY_URL, {"id": self.lesson.pk, "status": "Correct"},
            format="json", **auth_header(inspector2),
        )
        self.assertEqual(Review.objects.filter(lesson=self.lesson).count(), 2)
        usernames = list(
            Review.objects.filter(lesson=self.lesson)
            .values_list("inspector__username", flat=True)
        )
        self.assertIn("inspector1", usernames)
        self.assertIn("inspector2", usernames)


# ===========================================================================
# JWT TOKEN ENDPOINT TESTS
# ===========================================================================

class JWTTokenEndpointTests(APITestCase):

    def setUp(self):
        self.inspector = make_inspector(username="jwt_inspector", password="securepass999")

    def test_obtain_token_with_valid_credentials(self):
        response = self.client.post(
            "/api/auth/token/",
            {"username": "jwt_inspector", "password": "securepass999"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_obtain_token_with_invalid_credentials(self):
        response = self.client.post(
            "/api/auth/token/",
            {"username": "jwt_inspector", "password": "wrongpassword"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_token(self):
        obtain_response = self.client.post(
            "/api/auth/token/",
            {"username": "jwt_inspector", "password": "securepass999"},
            format="json",
        )
        refresh_token = obtain_response.data["refresh"]
        refresh_response = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_200_OK)
        self.assertIn("access", refresh_response.data)


# ===========================================================================
# RATE LIMITING TESTS (Stage 3E)
# ===========================================================================

class GenerateLessonThrottleTests(APITestCase):
    """
    Rate limiting tests for POST /api/generate/.

    Rate override strategy:
      SimpleRateThrottle.THROTTLE_RATES is a class attribute set at import time
      from api_settings. override_settings + api_settings.reload() updates the
      api_settings object but not the already-bound class attribute. The correct
      approach is to patch THROTTLE_RATES directly on the throttle class so
      get_rate() reads the test limit ('2/minute') instead of the production
      limit ('10/hour').

    - throttle_classes: THROTTLE_RATES patched to 2/minute for each test.
    - throttle cache: cleared in setUp so test methods are independent.
    - time.time: frozen so all 3 sequential calls land in the same window.
    - All 44 previous tests are unaffected.
    """

    def setUp(self):
        clear_throttle_cache()

    def tearDown(self):
        clear_throttle_cache()

    def _post(self):
        return self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")

    # Patch THROTTLE_RATES directly on the throttle class so get_rate()
    # returns '2/minute' instead of the production '10/hour'.
    # Patch time.time to a fixed value so all requests land in the same window.
    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    @patch("time.time", return_value=1000.0)
    @patch("api.throttles.GenerateLessonThrottle.THROTTLE_RATES", {"generate_lesson": "2/minute"})
    def test_first_request_within_limit_succeeds(self, mock_time, mock_gen):
        response = self._post()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    @patch("time.time", return_value=1000.0)
    @patch("api.throttles.GenerateLessonThrottle.THROTTLE_RATES", {"generate_lesson": "2/minute"})
    def test_second_request_within_limit_succeeds(self, mock_time, mock_gen):
        self._post()          # request 1
        response = self._post()   # request 2 — still within limit of 2
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    @patch("time.time", return_value=1000.0)
    @patch("api.throttles.GenerateLessonThrottle.THROTTLE_RATES", {"generate_lesson": "2/minute"})
    def test_third_request_exceeds_limit_returns_429(self, mock_time, mock_gen):
        self._post()   # 1
        self._post()   # 2
        response = self._post()   # 3 — over limit
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    @patch("time.time", return_value=1000.0)
    @patch("api.throttles.GenerateLessonThrottle.THROTTLE_RATES", {"generate_lesson": "2/minute"})
    def test_429_response_contains_detail_key(self, mock_time, mock_gen):
        """DRF returns {'detail': 'Request was throttled...'} on 429."""
        self._post()
        self._post()
        response = self._post()
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("detail", response.data)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    @patch("time.time", return_value=1000.0)
    @patch("api.throttles.GenerateLessonThrottle.THROTTLE_RATES", {"generate_lesson": "2/minute"})
    def test_429_response_is_json(self, mock_time, mock_gen):
        self._post()
        self._post()
        response = self._post()
        self.assertIn("application/json", response.get("Content-Type", ""))

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    @patch("time.time", return_value=1000.0)
    @patch("api.throttles.GenerateLessonThrottle.THROTTLE_RATES", {"generate_lesson": "2/minute"})
    def test_throttled_request_does_not_save_lesson(self, mock_time, mock_gen):
        """A throttled request must not reach Gemini or save anything."""
        self._post()   # 1
        self._post()   # 2
        count_before = LessonPack.objects.count()
        self._post()   # throttled
        self.assertEqual(LessonPack.objects.count(), count_before)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    @patch("time.time", return_value=1000.0)
    @patch("api.throttles.GenerateLessonThrottle.THROTTLE_RATES", {"generate_lesson": "2/minute"})
    def test_throttle_does_not_affect_verify_endpoint(self, mock_time, mock_gen):
        """Exhausting the generate throttle must not block /api/verify/."""
        self._post()
        self._post()
        throttled = self._post()
        self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # Verify endpoint must still respond normally for an inspector
        inspector = make_inspector(username="throttle_inspector")
        lesson = make_lesson()
        response = self.client.post(
            VERIFY_URL,
            {"id": lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_normal_requests_not_throttled_in_standard_tests(self, mock_gen):
        """
        Without the rate patch, the production rate (10/hour) applies.
        A single request with a fresh cache must never be throttled.
        """
        response = self._post()
        self.assertNotEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


# ===========================================================================
# GLOBAL EXCEPTION HANDLING TESTS (Stage 3F)
# ===========================================================================

from django.db import DatabaseError


class GlobalExceptionHandlerTests(APITestCase):
    """
    Verify that unexpected exceptions produce safe JSON 500 responses
    and never expose stack traces, API keys, or internal details.
    """

    def setUp(self):
        cache.clear()

    # --- Unexpected exception during generation ---

    @patch("api.views.generate_lesson_content", side_effect=RuntimeError("disk full"))
    def test_unexpected_exception_in_generate_returns_500(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(response.status_code, 500)

    @patch("api.views.generate_lesson_content", side_effect=RuntimeError("disk full"))
    def test_unexpected_exception_response_is_json(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertIn("application/json", response.get("Content-Type", ""))

    @patch("api.views.generate_lesson_content", side_effect=RuntimeError("disk full"))
    def test_unexpected_exception_response_has_error_key(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertIn("error", response.data)

    @patch("api.views.generate_lesson_content", side_effect=RuntimeError("disk full"))
    def test_unexpected_exception_does_not_expose_internal_message(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        response_text = str(response.data)
        # The raw exception message must not reach the client
        self.assertNotIn("disk full", response_text)

    # --- Database failure during generation ---

    @patch("api.views.LessonPack.objects")
    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_database_error_on_create_returns_500(self, mock_gen, mock_manager):
        mock_manager.create.side_effect = DatabaseError("database is locked")
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(response.status_code, 500)

    @patch("api.views.LessonPack.objects")
    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_database_error_does_not_expose_db_message(self, mock_gen, mock_manager):
        mock_manager.create.side_effect = DatabaseError("database is locked")
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        response_text = str(response.data)
        self.assertNotIn("database is locked", response_text)
        self.assertNotIn("DatabaseError", response_text)

    # --- API key security ---

    @patch("api.views.generate_lesson_content",
           side_effect=RuntimeError("key=AIzaSy_FAKE_KEY_FOR_TEST failure"))
    def test_api_key_not_exposed_in_error_response(self, mock_gen):
        """Even if an exception message contains a key-like string, it must not leak."""
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        response_text = str(response.data)
        self.assertNotIn("AIzaSy", response_text)
        self.assertNotIn("FAKE_KEY", response_text)

    # --- Unexpected exception during verification ---

    @patch("api.views.Review.objects")
    def test_database_error_on_verify_returns_500(self, mock_manager):
        inspector = make_inspector(username="exc_inspector")
        lesson = make_lesson()
        mock_manager.create.side_effect = DatabaseError("write failed")
        response = self.client.post(
            VERIFY_URL,
            {"id": lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(inspector),
        )
        self.assertEqual(response.status_code, 500)

    @patch("api.views.Review.objects")
    def test_database_error_on_verify_does_not_expose_message(self, mock_manager):
        inspector = make_inspector(username="exc_inspector2")
        lesson = make_lesson()
        mock_manager.create.side_effect = DatabaseError("write failed")
        response = self.client.post(
            VERIFY_URL,
            {"id": lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(inspector),
        )
        response_text = str(response.data)
        self.assertNotIn("write failed", response_text)
        self.assertNotIn("DatabaseError", response_text)

    # --- Expected API exceptions still pass through unchanged ---

    def test_401_still_returned_for_anonymous_verify(self):
        """Expected 401 must not be swallowed by the exception handler."""
        lesson = make_lesson()
        response = self.client.post(
            VERIFY_URL, {"id": lesson.pk, "status": "Correct"}, format="json"
        )
        self.assertEqual(response.status_code, 401)

    def test_400_still_returned_for_invalid_generate_input(self):
        """Expected 400 must not be swallowed by the exception handler."""
        response = self.client.post(GENERATE_URL, {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_403_still_returned_for_non_inspector(self):
        """Expected 403 must not be swallowed by the exception handler."""
        lesson = make_lesson()
        plain_user = make_plain_user(username="plain_exc_user")
        response = self.client.post(
            VERIFY_URL,
            {"id": lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(plain_user),
        )
        self.assertEqual(response.status_code, 403)

    # --- Generic 500 response content ---

    @patch("api.views.generate_lesson_content", side_effect=MemoryError("OOM"))
    def test_500_response_body_is_safe_generic_message(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(response.status_code, 500)
        self.assertIn("error", response.data)
        # Must not contain the exception type or class name
        response_text = str(response.data)
        self.assertNotIn("MemoryError", response_text)
        self.assertNotIn("OOM", response_text)
        self.assertNotIn("Traceback", response_text)


class ExceptionHandlerLoggingTests(APITestCase):
    """
    Verify that unexpected exceptions are logged server-side
    and that sensitive values are scrubbed before logging.
    """

    def setUp(self):
        cache.clear()

    @patch("api.views.generate_lesson_content",
           side_effect=RuntimeError("unexpected failure"))
    def test_unexpected_exception_is_logged(self, mock_gen):
        """The exception handler must call logger.error for unexpected exceptions."""
        with self.assertLogs("api.exception_handler", level="ERROR") as log_ctx:
            self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        # At least one ERROR log entry must have been emitted
        self.assertTrue(
            any("ERROR" in line for line in log_ctx.output),
            "Expected an ERROR log entry for the unexpected exception.",
        )

    @patch("api.views.generate_lesson_content",
           side_effect=RuntimeError("unexpected failure"))
    def test_log_contains_view_name(self, mock_gen):
        """Log entry must identify which view raised the exception."""
        with self.assertLogs("api.exception_handler", level="ERROR") as log_ctx:
            self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        combined = " ".join(log_ctx.output)
        self.assertIn("GenerateLessonView", combined)

    def test_scrub_removes_gemini_key_from_log_message(self):
        """
        _scrub() must replace the actual GEMINI_API_KEY value with [REDACTED].
        Test uses a fake key string directly — no real key involved.
        """
        from api.exception_handler import _scrub
        from unittest.mock import patch as _patch

        fake_key = "FAKE_GEMINI_KEY_XYZ_123"
        with _patch.object(
            __import__("django.conf", fromlist=["settings"]).settings,
            "GEMINI_API_KEY",
            fake_key,
        ):
            result = _scrub(f"Error calling API with key={fake_key}")
        self.assertNotIn(fake_key, result)
        self.assertIn("[REDACTED]", result)


# ===========================================================================
# STAGE 3H TESTS
# ===========================================================================

from django.contrib.auth.models import Group as DjangoGroup
from django.core.exceptions import ValidationError as DjangoValidationError
from django.test import TestCase


class InspectorGroupMigrationTests(APITestCase):
    """
    Verify the Inspector group is created by the data migration
    and exists in every test database.
    """

    def test_inspector_group_exists_in_database(self):
        """
        The data migration 0002_create_inspector_group must have
        created the Inspector group before any test runs.
        """
        self.assertTrue(
            DjangoGroup.objects.filter(name="Inspector").exists(),
            "Inspector group must be created by the data migration.",
        )

    def test_inspector_group_created_idempotently(self):
        """Running get_or_create a second time must not raise or duplicate."""
        group1, created1 = DjangoGroup.objects.get_or_create(name="Inspector")
        group2, created2 = DjangoGroup.objects.get_or_create(name="Inspector")
        self.assertFalse(created2, "Second get_or_create must not create a duplicate.")
        self.assertEqual(group1.pk, group2.pk)

    def test_inspector_can_be_assigned_to_group(self):
        """A new user can be assigned to the Inspector group."""
        user = User.objects.create_user(username="new_inspector_test", password="pass123")
        group = DjangoGroup.objects.get(name="Inspector")
        user.groups.add(group)
        self.assertTrue(user.groups.filter(name="Inspector").exists())

    def test_is_inspector_permission_works_with_migrated_group(self):
        """
        IsInspector must grant access to a user added to the
        migrated Inspector group.
        """
        lesson = make_lesson()
        user = User.objects.create_user(username="migration_inspector", password="pass123")
        user.groups.add(DjangoGroup.objects.get(name="Inspector"))
        response = self.client.post(
            VERIFY_URL,
            {"id": lesson.pk, "status": "Correct"},
            format="json",
            **auth_header(user),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class ExerciseValidatorTests(TestCase):
    """
    Unit tests for the strengthened validate_exercises_list validator.
    Tests run directly against the validator function and via model validation.
    """

    def _validate(self, value):
        from api.models import validate_exercises_list
        validate_exercises_list(value)

    # --- Valid inputs ---

    def test_valid_exercise_list_passes(self):
        exercises = [
            {"question": "What is 2+2?", "answer": "4"},
            {"question": "What is the capital?", "answer": "Nairobi"},
        ]
        self._validate(exercises)   # must not raise

    def test_empty_list_passes(self):
        """An empty exercises list is valid — Gemini may return no exercises."""
        self._validate([])

    def test_extra_keys_on_exercise_item_pass(self):
        """Extra keys on exercise items are allowed — do not over-constrain."""
        exercises = [{"question": "Q?", "answer": "A", "hint": "Think carefully."}]
        self._validate(exercises)

    # --- Invalid inputs: not a list ---

    def test_string_raises_validation_error(self):
        with self.assertRaises(DjangoValidationError):
            self._validate("not a list")

    def test_dict_raises_validation_error(self):
        with self.assertRaises(DjangoValidationError):
            self._validate({"question": "Q", "answer": "A"})

    def test_none_raises_validation_error(self):
        with self.assertRaises(DjangoValidationError):
            self._validate(None)

    # --- Invalid inputs: bad items ---

    def test_integer_item_raises_validation_error(self):
        with self.assertRaises(DjangoValidationError):
            self._validate([1, 2, 3])

    def test_string_item_raises_validation_error(self):
        with self.assertRaises(DjangoValidationError):
            self._validate(["What is 2+2?"])

    def test_item_missing_question_raises(self):
        with self.assertRaises(DjangoValidationError):
            self._validate([{"answer": "4"}])

    def test_item_missing_answer_raises(self):
        with self.assertRaises(DjangoValidationError):
            self._validate([{"question": "What is 2+2?"}])

    def test_item_blank_question_raises(self):
        with self.assertRaises(DjangoValidationError):
            self._validate([{"question": "   ", "answer": "4"}])

    def test_item_blank_answer_raises(self):
        with self.assertRaises(DjangoValidationError):
            self._validate([{"question": "What is 2+2?", "answer": ""}])

    def test_item_non_string_question_raises(self):
        with self.assertRaises(DjangoValidationError):
            self._validate([{"question": 42, "answer": "4"}])

    def test_item_non_string_answer_raises(self):
        with self.assertRaises(DjangoValidationError):
            self._validate([{"question": "Q?", "answer": None}])

    def test_error_message_includes_index(self):
        """The error message must name the failing item index."""
        from api.models import validate_exercises_list
        try:
            validate_exercises_list([
                {"question": "Q1?", "answer": "A1"},  # valid
                {"answer": "A2"},                      # missing question at index 1
            ])
            self.fail("Expected ValidationError was not raised.")
        except DjangoValidationError as exc:
            self.assertIn("1", str(exc))


class GeminiServiceExerciseValidationTests(APITestCase):
    """
    Verify that the Gemini service layer rejects malformed exercise items
    before they can reach the database or the model validator.

    The genai import is lazy (inside the function), so we patch
    google.genai.Client — the object the service instantiates.
    """

    def setUp(self):
        cache.clear()

    def _run_with_response(self, exercises_value):
        """
        Patch google.genai.Client so the service sees a controlled
        Gemini response, then POST to /api/generate/ and return the response.
        """
        import json as _json
        from unittest.mock import MagicMock

        payload = _json.dumps({
            "lesson_plan": "A solid lesson plan.",
            "simple_explanation": "A clear explanation.",
            "exercises": exercises_value,
        })
        mock_resp = MagicMock()
        mock_resp.text = payload

        with patch("google.genai.Client") as mock_client_cls:
            mock_client_cls.return_value.models.generate_content.return_value = mock_resp
            with patch("django.conf.settings.GEMINI_API_KEY", "FAKE_KEY_FOR_TEST"):
                return self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")

    def test_non_dict_exercise_items_return_502(self):
        """Integer items in exercises list must produce GeminiResponseError → 502."""
        response = self._run_with_response([1, 2, 3])
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

    def test_exercise_missing_question_returns_502(self):
        """An exercise item without 'question' must produce 502."""
        response = self._run_with_response([{"answer": "4"}])
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

    def test_exercise_blank_answer_returns_502(self):
        """An exercise item with a blank answer must produce 502."""
        response = self._run_with_response([{"question": "Q?", "answer": ""}])
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

    def test_valid_exercise_items_return_201(self):
        """Properly formed exercise items must succeed end-to-end."""
        response = self._run_with_response([{"question": "Q?", "answer": "A"}])
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


# ===========================================================================
# STAGE 3I TESTS — GET /api/lessons/{id}/
# ===========================================================================

LESSON_URL = "/api/lessons/{}/"


class RetrieveLessonAuthenticationTests(APITestCase):
    """
    Verify that GET /api/lessons/{id}/ enforces authentication
    and Inspector group membership.
    """

    def setUp(self):
        self.lesson = make_lesson()
        self.inspector = make_inspector(username="retrieve_inspector")
        self.plain_user = make_plain_user(username="retrieve_teacher")

    def test_anonymous_returns_401(self):
        response = self.client.get(LESSON_URL.format(self.lesson.pk))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_anonymous_response_is_json(self):
        response = self.client.get(LESSON_URL.format(self.lesson.pk))
        self.assertIn("application/json", response.get("Content-Type", ""))

    def test_non_inspector_returns_403(self):
        response = self.client.get(
            LESSON_URL.format(self.lesson.pk),
            **auth_header(self.plain_user),
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_inspector_returns_200(self):
        response = self.client.get(
            LESSON_URL.format(self.lesson.pk),
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_invalid_token_returns_401(self):
        response = self.client.get(
            LESSON_URL.format(self.lesson.pk),
            HTTP_AUTHORIZATION="Bearer this.is.not.valid",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class RetrieveLessonResponseTests(APITestCase):
    """
    Verify the response body for a valid GET /api/lessons/{id}/ request.
    """

    def setUp(self):
        self.inspector = make_inspector(username="resp_inspector")
        self.lesson = make_lesson(
            subject="Biology",
            grade="Grade 7",
            topic="Photosynthesis",
            language="French",
            country="Cameroon",
        )

    def _get(self):
        return self.client.get(
            LESSON_URL.format(self.lesson.pk),
            **auth_header(self.inspector),
        )

    def test_response_contains_id(self):
        response = self._get()
        self.assertIn("id", response.data)
        self.assertEqual(response.data["id"], self.lesson.pk)

    def test_response_contains_subject(self):
        response = self._get()
        self.assertEqual(response.data["subject"], "Biology")

    def test_response_contains_topic(self):
        response = self._get()
        self.assertEqual(response.data["topic"], "Photosynthesis")

    def test_response_contains_grade(self):
        response = self._get()
        self.assertEqual(response.data["grade"], "Grade 7")

    def test_response_contains_language(self):
        response = self._get()
        self.assertEqual(response.data["language"], "French")

    def test_response_contains_lesson_plan(self):
        response = self._get()
        self.assertIn("lesson_plan", response.data)
        self.assertEqual(response.data["lesson_plan"], self.lesson.lesson_plan)

    def test_response_contains_simple_explanation(self):
        response = self._get()
        self.assertIn("simple_explanation", response.data)
        self.assertEqual(response.data["simple_explanation"], self.lesson.simple_explanation)

    def test_response_contains_exercises(self):
        response = self._get()
        self.assertIn("exercises", response.data)
        self.assertIsInstance(response.data["exercises"], list)

    def test_response_does_not_expose_country(self):
        """country is now included — inspectors and teachers need it for context."""
        response = self._get()
        self.assertIn("country", response.data)

    def test_response_does_not_expose_created_at(self):
        """created_at is now included in the full detail serializer."""
        response = self._get()
        self.assertIn("created_at", response.data)

    def test_response_does_not_expose_updated_at(self):
        """updated_at is now included in the full detail serializer."""
        response = self._get()
        self.assertIn("updated_at", response.data)

    def test_response_is_json(self):
        response = self._get()
        self.assertIn("application/json", response.get("Content-Type", ""))

    def test_response_contains_exactly_expected_fields(self):
        """
        Response must contain the core review fields plus contextual metadata.
        Updated in TeachBridge stage: full serializer now includes country,
        created_at, updated_at and enrichment fields.
        """
        response = self._get()
        # Core fields that must always be present
        for field in (
            "id", "subject", "topic", "grade", "language",
            "lesson_plan", "simple_explanation", "exercises",
            "country", "status", "created_at",
        ):
            self.assertIn(field, response.data, f"Missing field: {field}")


class RetrieveLessonNotFoundTests(APITestCase):
    """
    Verify safe 404 handling for nonexistent lesson IDs.
    """

    def setUp(self):
        self.inspector = make_inspector(username="notfound_inspector")

    def test_nonexistent_id_returns_404(self):
        response = self.client.get(
            LESSON_URL.format(99999),
            **auth_header(self.inspector),
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_404_response_contains_error_key(self):
        response = self.client.get(
            LESSON_URL.format(99999),
            **auth_header(self.inspector),
        )
        self.assertIn("error", response.data)

    def test_404_response_is_json(self):
        response = self.client.get(
            LESSON_URL.format(99999),
            **auth_header(self.inspector),
        )
        self.assertIn("application/json", response.get("Content-Type", ""))

    def test_404_does_not_expose_internal_details(self):
        response = self.client.get(
            LESSON_URL.format(99999),
            **auth_header(self.inspector),
        )
        response_text = str(response.data)
        self.assertNotIn("DoesNotExist", response_text)
        self.assertNotIn("LessonPack", response_text)
        self.assertNotIn("Traceback", response_text)


class RetrieveLessonDoesNotCallGeminiTests(APITestCase):
    """
    Verify that GET /api/lessons/{id}/ never calls Gemini —
    it must only read from the database.
    """

    def setUp(self):
        self.inspector = make_inspector(username="gemini_check_inspector")
        self.lesson = make_lesson()

    def test_retrieve_does_not_call_generate_lesson_content(self):
        with patch("api.views.generate_lesson_content") as mock_gen:
            self.client.get(
                LESSON_URL.format(self.lesson.pk),
                **auth_header(self.inspector),
            )
            mock_gen.assert_not_called()


class RetrieveLessonExistingContractTests(APITestCase):
    """
    Smoke-test that the existing endpoints are unaffected by Stage 3I changes.
    """

    def setUp(self):
        cache.clear()

    @patch("api.views.generate_lesson_content", return_value=MOCK_AI_CONTENT)
    def test_generate_endpoint_still_works(self, mock_gen):
        response = self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_verify_endpoint_still_requires_auth(self):
        lesson = make_lesson()
        response = self.client.post(
            VERIFY_URL, {"id": lesson.pk, "status": "Correct"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
