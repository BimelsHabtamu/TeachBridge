import logging

from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .countries import COUNTRIES, COUNTRY_NAMES, FIXED_GRADES, SUPPORTED_LANGUAGES
from .gemini_service import GeminiResponseError, GeminiServiceError, generate_lesson_content
from .models import LessonPack, LessonStatus, Review, StudentRecord
from .permissions import IsInspector, IsLessonOwner, IsTeacher, IsTeacherOrInspector
from .prompts import build_lesson_prompt
from .serializers import (
    LessonGenerateInputSerializer,
    LessonGenerateOutputSerializer,
    LessonListSerializer,
    LessonRetrieveSerializer,
    MeSerializer,
    MeUpdateSerializer,
    ChangePasswordSerializer,
    ReviewSerializer,
    StudentRecordSerializer,
    TeacherRegisterSerializer,
    VerifyInputSerializer,
)
from .throttles import GenerateLessonThrottle, GenerateLessonUserThrottle

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PAGE_SIZE = 20


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class TeacherRegisterView(APIView):
    """
    POST /api/auth/register/

    Public endpoint — creates a Teacher account and returns JWT tokens.
    No email verification for the prototype.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = TeacherRegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()
        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "username": user.username,
                "email": user.email,
                "full_name": user.get_full_name(),
            },
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

class MeView(APIView):
    """
    GET   /api/me/  — return current user identity and role.
    PATCH /api/me/  — update full_name and/or email (role is never client-settable).
    """

    permission_classes = [IsTeacherOrInspector]

    def get(self, request):
        return Response(MeSerializer(request.user).data, status=status.HTTP_200_OK)

    def patch(self, request):
        serializer = MeUpdateSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        d = serializer.validated_data
        u = request.user
        if "full_name" in d:
            parts = d["full_name"].strip().split(" ", 1)
            u.first_name = parts[0]
            u.last_name = parts[1] if len(parts) > 1 else ""
        if "email" in d:
            u.email = d["email"].strip()
        u.save(update_fields=["first_name", "last_name", "email"])
        return Response(MeSerializer(u).data, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    """
    POST /api/auth/change-password/

    Verifies the current password then sets the new one.
    Requires Teacher or Inspector role.
    """

    permission_classes = [IsTeacherOrInspector]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        d = serializer.validated_data
        if not request.user.check_password(d["current_password"]):
            return Response(
                {"current_password": ["Current password is incorrect."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.user.set_password(d["new_password"])
        request.user.save(update_fields=["password"])
        return Response({"detail": "Password changed successfully."}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Meta / Reference data
# ---------------------------------------------------------------------------

class MetaView(APIView):
    """
    GET /api/meta/

    Returns the full country → grades and language lookup table so the
    frontend can populate its form dropdowns without hardcoding anything.
    Public — no authentication required.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "countries": [
                    {
                        "name": name,
                        "flag": data.get("flag", ""),
                        "grades": FIXED_GRADES,
                        "languages": data["languages"],
                    }
                    for name, data in sorted(COUNTRIES.items())
                ],
                "languages": SUPPORTED_LANGUAGES,
            },
            status=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# Lesson Generation
# ---------------------------------------------------------------------------

class GenerateLessonView(APIView):
    """
    POST /api/generate/

    Open to authenticated teachers and anonymous users (isolated areas
    may not have reliable connectivity to maintain sessions).
    Calls Gemini, saves the result, returns HTTP 201.
    """

    permission_classes = [AllowAny]
    # Two independent limits, applied together:
    #   - GenerateLessonThrottle      → anonymous requests, 10/hour per IP
    #   - GenerateLessonUserThrottle  → ALL authenticated requests, 20/hour
    #     per user (Teacher, Inspector, or any other logged-in account)
    throttle_classes = [GenerateLessonThrottle, GenerateLessonUserThrottle]

    def post(self, request):
        input_serializer = LessonGenerateInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(input_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        validated = input_serializer.validated_data

        # Build multigrade grade list
        grades = [validated["grade"]]
        if validated.get("multigrade") and validated.get("extra_grades"):
            for g in validated["extra_grades"]:
                if g not in grades:
                    grades.append(g)

        prompt = build_lesson_prompt(
            country=validated["country"],
            subject=validated["subject"],
            grade=validated["grade"],
            topic=validated["topic"],
            language=validated["language"],
            duration=validated.get("duration"),
            level=validated.get("level", ""),
            question_types=validated.get("question_types", []),
            grades=grades,
        )

        try:
            ai_content = generate_lesson_content(prompt)
        except GeminiServiceError as exc:
            logger.error("GeminiServiceError: %s", exc)
            return Response(
                {"error": "The AI service is currently unavailable. Please try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except GeminiResponseError as exc:
            logger.error("GeminiResponseError: %s", exc)
            return Response(
                {"error": "The AI returned an unusable response. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # Determine owner — authenticated teacher gets credit; anonymous = None
        owner = None
        if request.user and request.user.is_authenticated:
            if request.user.groups.filter(name="Teacher").exists():
                owner = request.user

        # Structured content (Stage 2A.3). The service normalizes every key,
        # but use .get with defaults so mocks/older payloads stay compatible.
        title = (ai_content.get("title") or "").strip() or (
            f"{validated['subject']}: {validated['topic']} ({validated['grade']})"
        )

        lesson = LessonPack.objects.create(
            country=validated["country"],
            subject=validated["subject"],
            grade=validated["grade"],
            grades=grades,
            topic=validated["topic"],
            language=validated["language"],
            duration=validated.get("duration"),
            level=validated.get("level", ""),
            question_types=validated.get("question_types", []),
            title=title,
            objectives=ai_content.get("objectives", []),
            methodologies=ai_content.get("methodologies", []),
            activities=ai_content.get("activities", []),
            assessment=ai_content.get("assessment", []),
            lesson_plan=ai_content["lesson_plan"],
            simple_explanation=ai_content["simple_explanation"],
            exercises=ai_content["exercises"],
            owner=owner,
            status=LessonStatus.UNDER_REVIEW,
        )

        output_serializer = LessonGenerateOutputSerializer(lesson)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Lesson List & Retrieve
# ---------------------------------------------------------------------------

class LessonListView(APIView):
    """
    GET /api/lessons/

    Returns a paginated, filterable list of lesson packs.

    Query parameters:
      - country       filter by country name (exact)
      - subject       filter by subject (case-insensitive contains)
      - grade         filter by grade (exact)
      - language      filter by language (exact)
      - status        filter by lesson status ("Under review" / "Verified correct" / "Needs correction")
      - search        full-text search across topic, subject, country
      - page          page number (default: 1)
      - page_size     results per page (default: 20, max: 100)

    Authentication:
      - Inspectors see ALL lessons.
      - Teachers see only their own lessons.
      - Anonymous users are blocked (401).
    """

    permission_classes = [IsTeacherOrInspector]

    def get(self, request):
        qs = LessonPack.objects.select_related("owner").prefetch_related("reviews")

        # Teachers see only their own lessons
        if not request.user.groups.filter(name="Inspector").exists():
            qs = qs.filter(owner=request.user)

        # --- Filters ---
        country = request.query_params.get("country", "").strip()
        subject = request.query_params.get("subject", "").strip()
        grade = request.query_params.get("grade", "").strip()
        language = request.query_params.get("language", "").strip()
        lesson_status = request.query_params.get("status", "").strip()
        search = request.query_params.get("search", "").strip()

        if country:
            qs = qs.filter(country=country)
        if subject:
            qs = qs.filter(subject__icontains=subject)
        if grade:
            qs = qs.filter(grade=grade)
        if language:
            qs = qs.filter(language=language)
        if lesson_status:
            qs = qs.filter(status=lesson_status)
        if search:
            qs = qs.filter(
                Q(topic__icontains=search)
                | Q(subject__icontains=search)
                | Q(country__icontains=search)
            )

        # --- Pagination ---
        try:
            page = max(1, int(request.query_params.get("page", 1)))
            page_size = min(100, max(1, int(request.query_params.get("page_size", PAGE_SIZE))))
        except (ValueError, TypeError):
            page = 1
            page_size = PAGE_SIZE

        total = qs.count()
        start = (page - 1) * page_size
        end = start + page_size
        lessons = qs[start:end]

        serializer = LessonListSerializer(lessons, many=True)
        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "total_pages": max(1, -(-total // page_size)),  # ceiling division
                "results": serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class RetrieveLessonView(APIView):
    """
    GET /api/lessons/{id}/

    Returns full lesson detail.
    - Inspectors can retrieve any lesson.
    - Teachers can only retrieve their own.
    """

    permission_classes = [IsTeacherOrInspector]

    def get(self, request, lesson_id):
        try:
            lesson = LessonPack.objects.select_related("owner").prefetch_related(
                "reviews"
            ).get(pk=lesson_id)
        except LessonPack.DoesNotExist:
            return Response(
                {"error": "Lesson not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Teachers can only see their own lessons
        is_inspector = request.user.groups.filter(name="Inspector").exists()
        if not is_inspector and lesson.owner != request.user:
            return Response(
                {"error": "Lesson not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = LessonRetrieveSerializer(lesson)
        return Response(serializer.data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Inspector Verification
# ---------------------------------------------------------------------------

class VerifyLessonView(APIView):
    """
    POST /api/verify/

    Restricted to authenticated users in the 'Inspector' group.
    Creates a Review record and returns the verification result.
    Also updates LessonPack.status to match the review outcome.
    """

    permission_classes = [IsInspector]

    def post(self, request):
        input_serializer = VerifyInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(input_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        validated = input_serializer.validated_data
        lesson = LessonPack.objects.get(pk=validated["id"])

        review = Review.objects.create(
            lesson=lesson,
            inspector=request.user,
            status=validated["status"],
            note=validated.get("note", ""),
            checks=validated.get("checks", {}),
        )

        # Sync lesson status with this review outcome
        if review.status == Review.Status.CORRECT:
            lesson.status = LessonStatus.VERIFIED_CORRECT
        else:
            lesson.status = LessonStatus.NEEDS_CORRECTION
        lesson.save(update_fields=["status", "updated_at"])

        verified = review.status == Review.Status.CORRECT

        return Response(
            {
                "id": review.pk,
                "status": review.get_status_display(),
                "verified": verified,
                "lesson_status": lesson.status,
            },
            status=status.HTTP_201_CREATED,
        )


class ReviewHistoryView(APIView):
    """
    GET /api/lessons/{id}/reviews/

    Returns all reviews for a given lesson, ordered newest-first.
    Restricted to Inspectors only.
    """

    permission_classes = [IsInspector]

    def get(self, request, lesson_id):
        try:
            lesson = LessonPack.objects.get(pk=lesson_id)
        except LessonPack.DoesNotExist:
            return Response(
                {"error": "Lesson not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        reviews = Review.objects.filter(lesson=lesson).select_related(
            "inspector"
        ).order_by("-reviewed_at")

        serializer = ReviewSerializer(reviews, many=True)
        return Response(
            {
                "lesson_id": lesson.pk,
                "lesson_status": lesson.status,
                "count": reviews.count(),
                "reviews": serializer.data,
            },
            status=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# Student Records
# ---------------------------------------------------------------------------

class StudentRecordListCreateView(APIView):
    """
    GET  /api/student-records/   — list teacher's own records (paginated, filterable)
    POST /api/student-records/   — create a new record

    Restricted to authenticated Teachers only.
    """

    permission_classes = [IsTeacher]

    def get(self, request):
        qs = StudentRecord.objects.filter(teacher=request.user)

        # Filters
        grade = request.query_params.get("grade", "").strip()
        subject = request.query_params.get("subject", "").strip()
        search = request.query_params.get("search", "").strip()

        if grade:
            qs = qs.filter(grade=grade)
        if subject:
            qs = qs.filter(subject__icontains=subject)
        if search:
            qs = qs.filter(
                Q(student__icontains=search)
                | Q(subject__icontains=search)
                | Q(grade__icontains=search)
            )

        # Pagination
        try:
            page = max(1, int(request.query_params.get("page", 1)))
            page_size = min(100, max(1, int(request.query_params.get("page_size", PAGE_SIZE))))
        except (ValueError, TypeError):
            page = 1
            page_size = PAGE_SIZE

        total = qs.count()
        start = (page - 1) * page_size
        records = qs[start : start + page_size]

        serializer = StudentRecordSerializer(records, many=True)
        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "total_pages": max(1, -(-total // page_size)),
                "results": serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = StudentRecordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        record = serializer.save(teacher=request.user)
        return Response(StudentRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class StudentRecordDetailView(APIView):
    """
    GET    /api/student-records/{id}/  — retrieve one record
    DELETE /api/student-records/{id}/  — delete one record

    Teachers can only access their own records.
    """

    permission_classes = [IsTeacher]

    def _get_record(self, request, pk):
        try:
            return StudentRecord.objects.get(pk=pk, teacher=request.user)
        except StudentRecord.DoesNotExist:
            return None

    def get(self, request, pk):
        record = self._get_record(request, pk)
        if not record:
            return Response({"error": "Record not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(StudentRecordSerializer(record).data)

    def delete(self, request, pk):
        record = self._get_record(request, pk)
        if not record:
            return Response({"error": "Record not found."}, status=status.HTTP_404_NOT_FOUND)
        record.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
