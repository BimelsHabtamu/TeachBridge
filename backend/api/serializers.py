from rest_framework import serializers

from .models import LessonPack, Review


# ---------------------------------------------------------------------------
# Lesson Generation
# ---------------------------------------------------------------------------

class LessonGenerateInputSerializer(serializers.Serializer):
    """Validates the teacher's input before calling Gemini."""

    country = serializers.CharField(max_length=100)
    subject = serializers.CharField(max_length=100)
    grade = serializers.CharField(max_length=50)
    topic = serializers.CharField(max_length=255)
    language = serializers.CharField(max_length=100)

    def validate_country(self, value):
        if not value.strip():
            raise serializers.ValidationError("country must not be blank.")
        return value.strip()

    def validate_subject(self, value):
        if not value.strip():
            raise serializers.ValidationError("subject must not be blank.")
        return value.strip()

    def validate_grade(self, value):
        if not value.strip():
            raise serializers.ValidationError("grade must not be blank.")
        return value.strip()

    def validate_topic(self, value):
        if not value.strip():
            raise serializers.ValidationError("topic must not be blank.")
        return value.strip()

    def validate_language(self, value):
        if not value.strip():
            raise serializers.ValidationError("language must not be blank.")
        return value.strip()


class LessonGenerateOutputSerializer(serializers.ModelSerializer):
    """Shapes the HTTP 201 response after a lesson pack is saved."""

    class Meta:
        model = LessonPack
        fields = ["id", "lesson_plan", "simple_explanation", "exercises"]


class LessonRetrieveSerializer(serializers.ModelSerializer):
    """
    Shapes the HTTP 200 response for GET /api/lessons/{id}/.

    Returns the fields an inspector needs to review a lesson.
    Does not expose created_at, updated_at, country, or any
    internal database implementation details.
    """

    class Meta:
        model = LessonPack
        fields = [
            "id",
            "subject",
            "topic",
            "grade",
            "language",
            "lesson_plan",
            "simple_explanation",
            "exercises",
        ]


# ---------------------------------------------------------------------------
# Inspector Verification
# ---------------------------------------------------------------------------

# Frontend sends "Correct" / "Wrong" (title-case).
# The model stores "correct" / "wrong" (lowercase).
FRONTEND_TO_MODEL_STATUS = {
    "Correct": Review.Status.CORRECT,
    "Wrong": Review.Status.WRONG,
}


class VerifyInputSerializer(serializers.Serializer):
    """Validates the inspector's review submission."""

    id = serializers.IntegerField(min_value=1)
    status = serializers.ChoiceField(choices=list(FRONTEND_TO_MODEL_STATUS.keys()))
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        max_length=2000,
    )

    def validate_id(self, value):
        if not LessonPack.objects.filter(pk=value).exists():
            raise serializers.ValidationError(
                f"Lesson with id {value} does not exist."
            )
        return value

    def validate_status(self, value):
        # Map "Correct" → "correct", "Wrong" → "wrong"
        return FRONTEND_TO_MODEL_STATUS[value]
