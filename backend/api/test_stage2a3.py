"""
Stage 2A.3 regression tests — structured AI lesson generation.

Covers:
  * Gemini service parsing/validation of the structured JSON contract
  * View persistence of every structured field
  * API response containing every structured field
  * Backward compatibility with the legacy 3-key payload
  * Safe 502/503 responses (no secrets, no internal details)
  * No database writes when generation fails

No real Gemini calls are made: the SDK client is faked at the lowest
possible layer, and the view-level tests mock api.views.generate_lesson_content.
"""

import json
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .gemini_service import (
    GeminiResponseError,
    GeminiServiceError,
    generate_lesson_content,
)
from .models import LessonPack

GENERATE_URL = "/api/generate/"

VALID_GENERATE_PAYLOAD = {
    "country": "Kenya",
    "subject": "Mathematics",
    "grade": "Grade 5",
    "topic": "Fractions",
    "language": "English",
}

ENRICHED_GENERATE_PAYLOAD = {
    **VALID_GENERATE_PAYLOAD,
    "duration": 45,
    "level": "standard",
    "question_types": ["mcq", "short"],
}

STRUCTURED_AI_CONTENT = {
    "title": "Understanding Fractions",
    "objectives": [
        "Explain what a fraction represents.",
        "Compare two simple fractions.",
    ],
    "methodologies": [
        "Direct instruction with the blackboard",
        "Pair practice with paper cut-outs",
    ],
    "activities": [
        {"name": "Hook", "minutes": 5, "description": "Cut an apple in halves."},
        {"name": "Direct teaching", "minutes": 20, "description": "Define numerator and denominator."},
        {"name": "Practice", "minutes": 15, "description": "Pairs fold paper strips."},
        {"name": "Exit ticket", "minutes": 5, "description": "One-line answer on a card."},
    ],
    "assessment": [
        "What does the denominator show?",
        "Which is bigger: 1/2 or 1/4?",
    ],
    "lesson_plan": "Structured plan for teaching fractions with cut-outs.",
    "simple_explanation": "A fraction is part of a whole.",
    "exercises": [
        {"question": "What is 1/2 of 10?", "answer": "5"},
        {"question": "Shade 1/4 of a circle.", "answer": "Any correct quarter."},
    ],
}

LEGACY_AI_CONTENT = {
    "lesson_plan": "Legacy plan text.",
    "simple_explanation": "Legacy explanation.",
    "exercises": [{"question": "Q1", "answer": "A1"}],
}


def clear_throttle_cache():
    cache.clear()


# ===========================================================================
# Gemini service — structured response parsing & validation
# ===========================================================================

class _FakeResponse:
    def __init__(self, text):
        self.text = text


class _FakeModels:
    def __init__(self, payload_or_text):
        self.payload = payload_or_text

    def generate_content(self, model, contents):
        text = self.payload if isinstance(self.payload, str) else json.dumps(self.payload)
        return _FakeResponse(text)


class _FakeClient:
    def __init__(self, api_key, payload=None):
        self.api_key = api_key
        self.models = _FakeModels(payload)


def _gemini_patch(payload):
    """Patch the SDK client so generate_lesson_content sees *payload*."""
    def _factory(api_key):
        return _FakeClient(api_key, payload)

    return patch("google.genai.Client", _factory)


@override_settings(GEMINI_API_KEY="AIzaSy_FAKE_KEY_FOR_TESTS")
class GeminiStructuredParsingTests(APITestCase):
    """The service must normalize valid structured output exactly."""

    def _call(self, payload):
        with _gemini_patch(payload):
            return generate_lesson_content("prompt")

    def test_full_structured_response_is_normalized(self):
        result = self._call(STRUCTURED_AI_CONTENT)
        self.assertEqual(result["title"], "Understanding Fractions")
        self.assertEqual(len(result["objectives"]), 2)
        self.assertEqual(len(result["methodologies"]), 2)
        self.assertEqual(len(result["assessment"]), 2)
        self.assertEqual(result["lesson_plan"], STRUCTURED_AI_CONTENT["lesson_plan"])
        self.assertEqual(result["exercises"], STRUCTURED_AI_CONTENT["exercises"])
        # Activities keep name/minutes/description ordering and types.
        for original, normalized in zip(
            STRUCTURED_AI_CONTENT["activities"], result["activities"]
        ):
            self.assertEqual(normalized["name"], original["name"])
            self.assertEqual(normalized["minutes"], original["minutes"])
            self.assertEqual(normalized["description"], original["description"])

    def test_minutes_returned_as_digit_string_is_coerced(self):
        payload = {**STRUCTURED_AI_CONTENT,
                   "activities": [{"name": "Hook", "minutes": "10",
                                   "description": "Warm-up."}]}
        result = self._call(payload)
        self.assertEqual(result["activities"][0]["minutes"], 10)
        self.assertIsInstance(result["activities"][0]["minutes"], int)

    def test_title_is_trimmed_and_capped(self):
        payload = {**STRUCTURED_AI_CONTENT, "title": "  " + "x" * 400}
        result = self._call(payload)
        self.assertEqual(len(result["title"]), 255)

    def test_missing_required_key_raises_response_error(self):
        payload = {k: v for k, v in STRUCTURED_AI_CONTENT.items() if k != "lesson_plan"}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_non_json_text_raises_response_error(self):
        with _gemini_patch("this is not json at all"):
            with self.assertRaises(GeminiResponseError):
                generate_lesson_content("prompt")

    def test_markdown_fenced_json_is_unwrapped(self):
        fenced = "```json\n" + json.dumps(STRUCTURED_AI_CONTENT) + "\n```"
        with _gemini_patch(fenced):
            result = generate_lesson_content("prompt")
        self.assertEqual(result["title"], "Understanding Fractions")

    def test_objectives_wrong_type_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT, "objectives": "one big objective"}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_objectives_with_non_string_item_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT, "objectives": ["ok", 42]}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_activities_not_a_list_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT, "activities": {"name": "nope"}}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_activity_missing_name_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT,
                   "activities": [{"minutes": 10, "description": "Missing name."}]}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_activity_zero_minutes_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT,
                   "activities": [{"name": "Hook", "minutes": 0,
                                   "description": "Too short."}]}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_activity_minutes_out_of_range_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT,
                   "activities": [{"name": "Hook", "minutes": 999,
                                   "description": "Too long."}]}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_activity_non_numeric_minutes_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT,
                   "activities": [{"name": "Hook", "minutes": "ten",
                                   "description": "Bad type."}]}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)

    def test_exercise_missing_answer_raises_response_error(self):
        payload = {**STRUCTURED_AI_CONTENT,
                   "exercises": [{"question": "Q", "note": "no answer"}]}
        with self.assertRaises(GeminiResponseError):
            self._call(payload)


@override_settings(GEMINI_API_KEY="")
class GeminiKeyMissingTests(APITestCase):
    def test_missing_api_key_raises_service_error(self):
        with self.assertRaises(GeminiServiceError):
            generate_lesson_content("prompt")


# ===========================================================================
# View — structured persistence and API response
# ===========================================================================

class StructuredGenerationViewTests(APITestCase):

    def setUp(self):
        clear_throttle_cache()

    def tearDown(self):
        clear_throttle_cache()

    def test_structured_generation_returns_201_and_full_contract(self):
        with patch("api.views.generate_lesson_content",
                   return_value=STRUCTURED_AI_CONTENT):
            response = self.client.post(
                GENERATE_URL, ENRICHED_GENERATE_PAYLOAD, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        expected_fields = {
            "id", "title", "country", "subject", "grade", "grades", "topic",
            "language", "duration", "level", "question_types",
            "objectives", "methodologies", "activities", "assessment",
            "lesson_plan", "simple_explanation", "exercises", "status",
            "created_at",
        }
        self.assertEqual(set(response.data.keys()), expected_fields)
        self.assertEqual(response.data["title"], "Understanding Fractions")
        self.assertEqual(response.data["objectives"], STRUCTURED_AI_CONTENT["objectives"])
        self.assertEqual(response.data["methodologies"], STRUCTURED_AI_CONTENT["methodologies"])
        self.assertEqual(response.data["activities"], STRUCTURED_AI_CONTENT["activities"])
        self.assertEqual(response.data["assessment"], STRUCTURED_AI_CONTENT["assessment"])
        self.assertEqual(response.data["duration"], 45)
        self.assertEqual(response.data["level"], "standard")
        self.assertEqual(response.data["question_types"], ["mcq", "short"])
        self.assertEqual(response.data["grades"], ["Grade 5"])
        self.assertEqual(response.data["status"], "Under review")

    def test_all_structured_fields_persisted_to_database(self):
        with patch("api.views.generate_lesson_content",
                   return_value=STRUCTURED_AI_CONTENT):
            self.client.post(GENERATE_URL, ENRICHED_GENERATE_PAYLOAD, format="json")

        lesson = LessonPack.objects.latest("created_at")
        self.assertEqual(lesson.title, "Understanding Fractions")
        self.assertEqual(lesson.objectives, STRUCTURED_AI_CONTENT["objectives"])
        self.assertEqual(lesson.methodologies, STRUCTURED_AI_CONTENT["methodologies"])
        self.assertEqual(lesson.activities, STRUCTURED_AI_CONTENT["activities"])
        self.assertEqual(lesson.assessment, STRUCTURED_AI_CONTENT["assessment"])
        self.assertEqual(lesson.lesson_plan, STRUCTURED_AI_CONTENT["lesson_plan"])
        self.assertEqual(lesson.simple_explanation,
                         STRUCTURED_AI_CONTENT["simple_explanation"])
        self.assertEqual(lesson.exercises, STRUCTURED_AI_CONTENT["exercises"])
        self.assertEqual(lesson.duration, 45)
        self.assertEqual(lesson.status, "Under review")

    def test_multigrade_grades_persisted_and_passed_to_prompt(self):
        payload = {
            **VALID_GENERATE_PAYLOAD,
            "multigrade": True,
            "extra_grades": ["Grade 6", "Grade 4"],
        }
        with patch("api.views.generate_lesson_content",
                   return_value=STRUCTURED_AI_CONTENT), \
             patch("api.views.build_lesson_prompt",
                   wraps=None, return_value="p") as mock_prompt:
            response = self.client.post(GENERATE_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # The prompt received the multigrade context.
        self.assertEqual(
            mock_prompt.call_args.kwargs["grades"],
            ["Grade 5", "Grade 6", "Grade 4"],
        )
        # And the saved lesson carries the full grade list.
        lesson = LessonPack.objects.latest("created_at")
        self.assertEqual(lesson.grades, ["Grade 5", "Grade 6", "Grade 4"])

    def test_prompt_receives_duration_level_and_question_types(self):
        with patch("api.views.generate_lesson_content",
                   return_value=STRUCTURED_AI_CONTENT), \
             patch("api.views.build_lesson_prompt", return_value="p") as mock_prompt:
            self.client.post(GENERATE_URL, ENRICHED_GENERATE_PAYLOAD, format="json")
        kwargs = mock_prompt.call_args.kwargs
        self.assertEqual(kwargs["duration"], 45)
        self.assertEqual(kwargs["level"], "standard")
        self.assertEqual(kwargs["question_types"], ["mcq", "short"])

    def test_title_falls_back_to_subject_topic_when_model_omits_it(self):
        with patch("api.views.generate_lesson_content",
                   return_value=LEGACY_AI_CONTENT):
            self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        lesson = LessonPack.objects.latest("created_at")
        self.assertEqual(lesson.title, "Mathematics: Fractions (Grade 5)")


class StructuredGenerationBackwardCompatTests(APITestCase):
    """The legacy 3-key Gemini payload must keep working unchanged."""

    def setUp(self):
        clear_throttle_cache()

    def tearDown(self):
        clear_throttle_cache()

    def test_legacy_three_key_payload_returns_201(self):
        with patch("api.views.generate_lesson_content",
                   return_value=LEGACY_AI_CONTENT):
            response = self.client.post(
                GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        # Core fields are intact...
        self.assertEqual(response.data["lesson_plan"], "Legacy plan text.")
        self.assertEqual(
            response.data["exercises"], [{"question": "Q1", "answer": "A1"}]
        )
        # ...and structured fields are safe empty defaults.
        self.assertEqual(response.data["objectives"], [])
        self.assertEqual(response.data["methodologies"], [])
        self.assertEqual(response.data["activities"], [])
        self.assertEqual(response.data["assessment"], [])

    def test_legacy_payload_persists_with_defaults(self):
        with patch("api.views.generate_lesson_content",
                   return_value=LEGACY_AI_CONTENT):
            self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        lesson = LessonPack.objects.latest("created_at")
        self.assertEqual(lesson.objectives, [])
        self.assertEqual(lesson.activities, [])
        self.assertEqual(lesson.lesson_plan, "Legacy plan text.")


class StructuredGenerationFailureTests(APITestCase):

    def setUp(self):
        clear_throttle_cache()

    def tearDown(self):
        clear_throttle_cache()

    def test_invalid_structured_output_returns_502(self):
        bad_content = {**STRUCTURED_AI_CONTENT, "objectives": "not-a-list"}
        # Simulate the real service raising on malformed structured output.
        with patch("api.views.generate_lesson_content",
                   side_effect=GeminiResponseError("objectives must be a JSON array")):
            response = self.client.post(
                GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertIn("error", response.data)

    def test_service_unavailable_returns_503(self):
        with patch("api.views.generate_lesson_content",
                   side_effect=GeminiServiceError("SDK failure")):
            response = self.client.post(
                GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    def test_failed_generation_writes_nothing(self):
        count_before = LessonPack.objects.count()
        with patch("api.views.generate_lesson_content",
                   side_effect=GeminiResponseError("bad payload")):
            self.client.post(GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json")
        self.assertEqual(LessonPack.objects.count(), count_before)

    def test_error_responses_do_not_expose_secrets_or_internals(self):
        fake_key = "AIzaSy_FAKE_KEY_FOR_TESTS"
        for exc in (
            GeminiServiceError(f"key={fake_key} network down"),
            GeminiResponseError(f"key={fake_key} bad json"),
        ):
            with patch("api.views.generate_lesson_content", side_effect=exc):
                response = self.client.post(
                    GENERATE_URL, VALID_GENERATE_PAYLOAD, format="json"
                )
            body = str(response.data)
            self.assertNotIn(fake_key, body)
            self.assertNotIn("GEMINI_API_KEY", body)
            self.assertNotIn("Traceback", body)
