"""
TeachBridge endpoint tests — new endpoints only.
Covers:
  - Teacher registration
  - GET /api/meta/
  - GET /api/lessons/ (list, filter, pagination, role isolation)
  - GET /api/lessons/{id}/ (teacher ownership, inspector access)
  - GET /api/lessons/{id}/reviews/ (review history)
  - POST /api/verify/ (3-status review + lesson status sync)
  - GET/POST /api/student-records/
  - DELETE /api/student-records/{id}/
"""

from decimal import Decimal

from django.contrib.auth.models import Group, User
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import LessonPack, LessonStatus, Review, StudentRecord

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

REGISTER_URL = "/api/auth/register/"
META_URL = "/api/meta/"
GENERATE_URL = "/api/generate/"
LESSONS_URL = "/api/lessons/"
VERIFY_URL = "/api/verify/"
RECORDS_URL = "/api/student-records/"


def get_group(name):
    group, _ = Group.objects.get_or_create(name=name)
    return group


def make_teacher(username="teacher1", password="pass1234!"):
    user = User.objects.create_user(username=username, password=password)
    user.groups.add(get_group("Teacher"))
    return user


def make_inspector(username="inspector1", password="pass1234!"):
    user = User.objects.create_user(username=username, password=password)
    user.groups.add(get_group("Inspector"))
    return user


def auth_header(user):
    token = RefreshToken.for_user(user)
    return {"HTTP_AUTHORIZATION": f"Bearer {token.access_token}"}


def make_lesson(owner=None, **kwargs):
    defaults = {
        "country": "Kenya",
        "subject": "Mathematics",
        "grade": "Grade 5",
        "grades": ["Grade 5"],
        "topic": "Fractions",
        "language": "English",
        "lesson_plan": "Lesson plan text.",
        "simple_explanation": "Simple explanation.",
        "exercises": [{"question": "Q?", "answer": "A"}],
        "status": LessonStatus.UNDER_REVIEW,
        "owner": owner,
    }
    defaults.update(kwargs)
    return LessonPack.objects.create(**defaults)


# ===========================================================================
# TEACHER REGISTRATION
# ===========================================================================

class TeacherRegisterTests(APITestCase):

    def test_valid_registration_returns_201(self):
        response = self.client.post(REGISTER_URL, {
            "username": "newteacher",
            "password": "securePass1!",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_registration_returns_tokens(self):
        response = self.client.post(REGISTER_URL, {
            "username": "newteacher2",
            "password": "securePass1!",
        }, format="json")
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_registration_returns_username(self):
        response = self.client.post(REGISTER_URL, {
            "username": "newteacher3",
            "password": "securePass1!",
        }, format="json")
        self.assertEqual(response.data["username"], "newteacher3")

    def test_duplicate_username_returns_400(self):
        make_teacher(username="existing_teacher")
        response = self.client.post(REGISTER_URL, {
            "username": "existing_teacher",
            "password": "securePass1!",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_short_password_returns_400(self):
        response = self.client.post(REGISTER_URL, {
            "username": "shortpass",
            "password": "abc",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_registered_user_added_to_teacher_group(self):
        self.client.post(REGISTER_URL, {
            "username": "grouptest",
            "password": "securePass1!",
        }, format="json")
        user = User.objects.get(username="grouptest")
        self.assertTrue(user.groups.filter(name="Teacher").exists())

    def test_missing_username_returns_400(self):
        response = self.client.post(REGISTER_URL, {
            "password": "securePass1!",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_full_name_stored_correctly(self):
        self.client.post(REGISTER_URL, {
            "username": "fullnametest",
            "password": "securePass1!",
            "full_name": "Abebe Kasaw",
        }, format="json")
        user = User.objects.get(username="fullnametest")
        self.assertEqual(user.first_name, "Abebe")
        self.assertEqual(user.last_name, "Kasaw")


# ===========================================================================
# META ENDPOINT
# ===========================================================================

class MetaEndpointTests(APITestCase):

    def test_meta_returns_200(self):
        response = self.client.get(META_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_meta_contains_countries(self):
        response = self.client.get(META_URL)
        self.assertIn("countries", response.data)
        self.assertGreater(len(response.data["countries"]), 0)

    def test_meta_contains_languages(self):
        response = self.client.get(META_URL)
        self.assertIn("languages", response.data)
        self.assertIn("English", response.data["languages"])
        self.assertIn("Amharic", response.data["languages"])
        self.assertIn("French", response.data["languages"])

    def test_meta_country_has_grades(self):
        response = self.client.get(META_URL)
        kenya = next(c for c in response.data["countries"] if c["name"] == "Kenya")
        self.assertIn("grades", kenya)
        self.assertGreater(len(kenya["grades"]), 0)

    def test_meta_accessible_without_auth(self):
        response = self.client.get(META_URL)
        self.assertNotEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ===========================================================================
# LESSON LIST
# ===========================================================================

class LessonListAuthTests(APITestCase):

    def test_anonymous_returns_401(self):
        response = self.client.get(LESSONS_URL)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_teacher_can_access_list(self):
        teacher = make_teacher()
        response = self.client.get(LESSONS_URL, **auth_header(teacher))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_inspector_can_access_list(self):
        inspector = make_inspector()
        response = self.client.get(LESSONS_URL, **auth_header(inspector))
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class LessonListOwnershipTests(APITestCase):
    """Teachers see only their own lessons; inspectors see all."""

    def setUp(self):
        self.teacher1 = make_teacher(username="t1")
        self.teacher2 = make_teacher(username="t2")
        self.inspector = make_inspector()
        self.lesson_t1 = make_lesson(owner=self.teacher1, topic="T1 Lesson")
        self.lesson_t2 = make_lesson(owner=self.teacher2, topic="T2 Lesson")

    def test_teacher_sees_only_own_lessons(self):
        response = self.client.get(LESSONS_URL, **auth_header(self.teacher1))
        topics = [r["topic"] for r in response.data["results"]]
        self.assertIn("T1 Lesson", topics)
        self.assertNotIn("T2 Lesson", topics)

    def test_inspector_sees_all_lessons(self):
        response = self.client.get(LESSONS_URL, **auth_header(self.inspector))
        topics = [r["topic"] for r in response.data["results"]]
        self.assertIn("T1 Lesson", topics)
        self.assertIn("T2 Lesson", topics)

    def test_response_has_pagination_fields(self):
        response = self.client.get(LESSONS_URL, **auth_header(self.inspector))
        for field in ("count", "page", "page_size", "total_pages", "results"):
            self.assertIn(field, response.data)


class LessonListFilterTests(APITestCase):

    def setUp(self):
        self.inspector = make_inspector()
        make_lesson(topic="Fractions", subject="Mathematics", country="Kenya", language="English")
        make_lesson(topic="Photosynthesis", subject="Biology", country="Ethiopia", language="Amharic")

    def test_filter_by_country(self):
        response = self.client.get(LESSONS_URL, {"country": "Kenya"}, **auth_header(self.inspector))
        for r in response.data["results"]:
            self.assertEqual(r["country"], "Kenya")

    def test_filter_by_subject(self):
        response = self.client.get(LESSONS_URL, {"subject": "Bio"}, **auth_header(self.inspector))
        for r in response.data["results"]:
            self.assertIn("Bio", r["subject"])

    def test_filter_by_language(self):
        response = self.client.get(LESSONS_URL, {"language": "Amharic"}, **auth_header(self.inspector))
        for r in response.data["results"]:
            self.assertEqual(r["language"], "Amharic")

    def test_search_by_topic(self):
        response = self.client.get(LESSONS_URL, {"search": "Fraction"}, **auth_header(self.inspector))
        topics = [r["topic"] for r in response.data["results"]]
        self.assertTrue(any("Fraction" in t for t in topics))

    def test_filter_by_status(self):
        make_lesson(topic="Reviewed", status=LessonStatus.VERIFIED_CORRECT)
        response = self.client.get(
            LESSONS_URL,
            {"status": LessonStatus.VERIFIED_CORRECT},
            **auth_header(self.inspector),
        )
        for r in response.data["results"]:
            self.assertEqual(r["status"], LessonStatus.VERIFIED_CORRECT)


# ===========================================================================
# LESSON RETRIEVE
# ===========================================================================

class RetrieveLessonTests(APITestCase):

    def setUp(self):
        self.teacher = make_teacher()
        self.other_teacher = make_teacher(username="other")
        self.inspector = make_inspector()
        self.lesson = make_lesson(owner=self.teacher)

    def test_inspector_can_retrieve_any_lesson(self):
        response = self.client.get(
            f"/api/lessons/{self.lesson.pk}/", **auth_header(self.inspector)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_owner_teacher_can_retrieve_own_lesson(self):
        response = self.client.get(
            f"/api/lessons/{self.lesson.pk}/", **auth_header(self.teacher)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_other_teacher_cannot_retrieve_lesson(self):
        response = self.client.get(
            f"/api/lessons/{self.lesson.pk}/", **auth_header(self.other_teacher)
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_cannot_retrieve_lesson(self):
        response = self.client.get(f"/api/lessons/{self.lesson.pk}/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_nonexistent_lesson_returns_404(self):
        response = self.client.get("/api/lessons/99999/", **auth_header(self.inspector))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertNotIn("LessonPack", str(response.data))

    def test_response_contains_expected_fields(self):
        response = self.client.get(
            f"/api/lessons/{self.lesson.pk}/", **auth_header(self.inspector)
        )
        for field in (
            "id", "country", "subject", "topic", "grade", "language",
            "lesson_plan", "simple_explanation", "exercises",
            "status", "created_at",
        ):
            self.assertIn(field, response.data)


# ===========================================================================
# REVIEW HISTORY
# ===========================================================================

class ReviewHistoryTests(APITestCase):

    def setUp(self):
        self.inspector = make_inspector()
        self.teacher = make_teacher()
        self.lesson = make_lesson()

    def _url(self):
        return f"/api/lessons/{self.lesson.pk}/reviews/"

    def test_inspector_can_view_history(self):
        response = self.client.get(self._url(), **auth_header(self.inspector))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_anonymous_blocked(self):
        response = self.client.get(self._url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_teacher_blocked(self):
        response = self.client.get(self._url(), **auth_header(self.teacher))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_history_contains_all_reviews(self):
        Review.objects.create(
            lesson=self.lesson, inspector=self.inspector,
            status=Review.Status.WRONG, note="Needs work."
        )
        Review.objects.create(
            lesson=self.lesson, inspector=self.inspector,
            status=Review.Status.CORRECT, note="Now OK."
        )
        response = self.client.get(self._url(), **auth_header(self.inspector))
        self.assertEqual(response.data["count"], 2)

    def test_nonexistent_lesson_returns_404(self):
        response = self.client.get("/api/lessons/99999/reviews/", **auth_header(self.inspector))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_response_includes_lesson_status(self):
        response = self.client.get(self._url(), **auth_header(self.inspector))
        self.assertIn("lesson_status", response.data)


# ===========================================================================
# VERIFY — 3-STATUS + LESSON STATUS SYNC
# ===========================================================================

class VerifyThreeStatusTests(APITestCase):

    def setUp(self):
        self.inspector = make_inspector()
        self.lesson = make_lesson()

    def _post(self, payload):
        return self.client.post(VERIFY_URL, payload, format="json", **auth_header(self.inspector))

    def test_correct_sets_verified_true(self):
        r = self._post({"id": self.lesson.pk, "status": "Correct"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertTrue(r.data["verified"])

    def test_wrong_sets_verified_false(self):
        r = self._post({"id": self.lesson.pk, "status": "Wrong"})
        self.assertFalse(r.data["verified"])

    def test_needs_revision_accepted_as_alias(self):
        r = self._post({"id": self.lesson.pk, "status": "Needs Revision"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertFalse(r.data["verified"])

    def test_correct_syncs_lesson_status(self):
        self._post({"id": self.lesson.pk, "status": "Correct"})
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, LessonStatus.VERIFIED_CORRECT)

    def test_wrong_syncs_lesson_status(self):
        self._post({"id": self.lesson.pk, "status": "Wrong"})
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, LessonStatus.NEEDS_CORRECTION)

    def test_response_includes_lesson_status(self):
        r = self._post({"id": self.lesson.pk, "status": "Correct"})
        self.assertIn("lesson_status", r.data)

    def test_checks_field_saved(self):
        self._post({
            "id": self.lesson.pk,
            "status": "Wrong",
            "checks": {"lesson_plan": "bad", "exercises": "ok"},
        })
        review = Review.objects.get(lesson=self.lesson)
        self.assertEqual(review.checks.get("lesson_plan"), "bad")
        self.assertEqual(review.checks.get("exercises"), "ok")

    def test_invalid_status_returns_400(self):
        r = self._post({"id": self.lesson.pk, "status": "Maybe"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)


# ===========================================================================
# STUDENT RECORDS
# ===========================================================================

class StudentRecordCreateTests(APITestCase):

    def setUp(self):
        self.teacher = make_teacher()
        self.inspector = make_inspector()

    def _post(self, payload, user=None):
        user = user or self.teacher
        return self.client.post(RECORDS_URL, payload, format="json", **auth_header(user))

    def test_teacher_can_create_record(self):
        r = self._post({"student": "Fatima Ali", "grade": "Grade 5",
                        "subject": "Math", "score": "85.00"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_record_saved_with_teacher_as_owner(self):
        self._post({"student": "Ahmed", "grade": "Grade 4",
                    "subject": "Science", "score": "72.00"})
        record = StudentRecord.objects.get(student="Ahmed")
        self.assertEqual(record.teacher, self.teacher)

    def test_inspector_cannot_create_record(self):
        r = self._post({"student": "X", "grade": "Grade 1",
                        "subject": "Y", "score": "50.00"}, user=self.inspector)
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_create_record(self):
        r = self.client.post(RECORDS_URL, {
            "student": "X", "grade": "Grade 1", "subject": "Y", "score": "50.00"
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_score_above_100_returns_400(self):
        r = self._post({"student": "X", "grade": "G1", "subject": "S", "score": "150.00"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_score_below_0_returns_400(self):
        r = self._post({"student": "X", "grade": "G1", "subject": "S", "score": "-5.00"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_missing_fields_return_400(self):
        r = self._post({"student": "X"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)


class StudentRecordListTests(APITestCase):

    def setUp(self):
        self.teacher1 = make_teacher(username="rt1")
        self.teacher2 = make_teacher(username="rt2")
        StudentRecord.objects.create(
            teacher=self.teacher1, student="Ali", grade="Grade 5",
            subject="Math", score=Decimal("80.00")
        )
        StudentRecord.objects.create(
            teacher=self.teacher2, student="Mia", grade="Grade 6",
            subject="Science", score=Decimal("70.00")
        )

    def test_teacher_sees_only_own_records(self):
        response = self.client.get(RECORDS_URL, **auth_header(self.teacher1))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [r["student"] for r in response.data["results"]]
        self.assertIn("Ali", names)
        self.assertNotIn("Mia", names)

    def test_response_has_pagination(self):
        response = self.client.get(RECORDS_URL, **auth_header(self.teacher1))
        for f in ("count", "page", "results"):
            self.assertIn(f, response.data)

    def test_filter_by_grade(self):
        response = self.client.get(
            RECORDS_URL, {"grade": "Grade 5"}, **auth_header(self.teacher1)
        )
        for r in response.data["results"]:
            self.assertEqual(r["grade"], "Grade 5")


class StudentRecordDeleteTests(APITestCase):

    def setUp(self):
        self.teacher = make_teacher(username="del_teacher")
        self.record = StudentRecord.objects.create(
            teacher=self.teacher, student="Zara", grade="Grade 3",
            subject="English", score=Decimal("90.00")
        )

    def test_teacher_can_delete_own_record(self):
        url = f"{RECORDS_URL}{self.record.pk}/"
        response = self.client.delete(url, **auth_header(self.teacher))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(StudentRecord.objects.filter(pk=self.record.pk).exists())

    def test_other_teacher_cannot_delete_record(self):
        other = make_teacher(username="other_del")
        url = f"{RECORDS_URL}{self.record.pk}/"
        response = self.client.delete(url, **auth_header(other))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_cannot_delete(self):
        url = f"{RECORDS_URL}{self.record.pk}/"
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
