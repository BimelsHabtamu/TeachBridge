import logging

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .gemini_service import GeminiResponseError, GeminiServiceError, generate_lesson_content
from .models import LessonPack, Review
from .permissions import IsInspector
from .prompts import build_lesson_prompt
from .serializers import LessonGenerateInputSerializer, LessonGenerateOutputSerializer, LessonRetrieveSerializer, VerifyInputSerializer
from .throttles import GenerateLessonThrottle

logger = logging.getLogger(__name__)


class GenerateLessonView(APIView):
    """
    POST /api/generate/

    Open to all users (teachers in isolated areas may not have accounts).
    Accepts teacher input, calls Gemini, saves the result, returns HTTP 201.
    """

    permission_classes = [AllowAny]
    throttle_classes = [GenerateLessonThrottle]

    def post(self, request):
        # 1. Validate input
        input_serializer = LessonGenerateInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(input_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        validated = input_serializer.validated_data

        # 2. Build prompt
        prompt = build_lesson_prompt(
            country=validated["country"],
            subject=validated["subject"],
            grade=validated["grade"],
            topic=validated["topic"],
            language=validated["language"],
        )

        # 3. Call Gemini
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

        # 4. Save to database
        lesson = LessonPack.objects.create(
            country=validated["country"],
            subject=validated["subject"],
            grade=validated["grade"],
            topic=validated["topic"],
            language=validated["language"],
            lesson_plan=ai_content["lesson_plan"],
            simple_explanation=ai_content["simple_explanation"],
            exercises=ai_content["exercises"],
        )

        # 5. Return 201
        output_serializer = LessonGenerateOutputSerializer(lesson)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


class VerifyLessonView(APIView):
    """
    POST /api/verify/

    Restricted to authenticated users in the 'Inspector' group.
    Creates a Review record and returns the verification result.
    """

    permission_classes = [IsInspector]

    def post(self, request):
        # 1. Validate input
        input_serializer = VerifyInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(input_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        validated = input_serializer.validated_data
        lesson = LessonPack.objects.get(pk=validated["id"])

        # 2. Create a new review record (never overwrite existing ones)
        review = Review.objects.create(
            lesson=lesson,
            inspector=request.user,     # authenticated inspector from JWT token
            status=validated["status"],
            note=validated.get("note", ""),
        )

        # 3. verified is true only when an authenticated inspector marks Correct
        verified = review.status == Review.Status.CORRECT

        return Response(
            {
                "id": review.pk,
                "status": review.get_status_display(),   # "Correct" or "Wrong"
                "verified": verified,
            },
            status=status.HTTP_201_CREATED,
        )


class RetrieveLessonView(APIView):
    """
    GET /api/lessons/{id}/

    Returns the saved lesson pack for inspector review.
    Restricted to authenticated users in the 'Inspector' group.
    Does not call Gemini — reads directly from the database.
    Returns HTTP 404 with a safe JSON body when the lesson does not exist.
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

        serializer = LessonRetrieveSerializer(lesson)
        return Response(serializer.data, status=status.HTTP_200_OK)
