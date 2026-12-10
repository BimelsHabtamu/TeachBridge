from django.contrib.auth.models import Group, User
from rest_framework import serializers

from .countries import COUNTRY_NAMES, FIXED_GRADES, SUPPORTED_LANGUAGES
from .models import LessonPack, LessonStatus, Review, StudentRecord


# ---------------------------------------------------------------------------
# Auth — Teacher registration
# ---------------------------------------------------------------------------

class TeacherRegisterSerializer(serializers.Serializer):
    """Validates and creates a new Teacher account."""

    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    password = serializers.CharField(min_length=8, write_only=True)
    full_name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")

    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Username must not be blank.")
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value

    def validate_email(self, value):
        value = value.strip()
        if value and User.objects.filter(email=value).exists():
            raise serializers.ValidationError("A user with that email already exists.")
        return value

    def create(self, validated_data):
        full_name = validated_data.pop("full_name", "")
        email = validated_data.pop("email", "")
        password = validated_data.pop("password")
        username = validated_data["username"]

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
        )
        if full_name:
            parts = full_name.split(" ", 1)
            user.first_name = parts[0]
            user.last_name = parts[1] if len(parts) > 1 else ""
            user.save(update_fields=["first_name", "last_name"])

        teacher_group, _ = Group.objects.get_or_create(name="Teacher")
        user.groups.add(teacher_group)
        return user


# ---------------------------------------------------------------------------
# Lesson Generation — input / output
# ---------------------------------------------------------------------------

class LessonGenerateInputSerializer(serializers.Serializer):
    """Validates the teacher's input before calling Gemini."""

    country = serializers.ChoiceField(choices=COUNTRY_NAMES)
    subject = serializers.CharField(max_length=100)
    grade = serializers.CharField(max_length=50)
    topic = serializers.CharField(max_length=255)
    language = serializers.ChoiceField(choices=SUPPORTED_LANGUAGES)

    # Optional enrichment fields
    duration = serializers.IntegerField(min_value=1, max_value=300, required=False, allow_null=True)
    level = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    question_types = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    multigrade = serializers.BooleanField(required=False, default=False)
    extra_grades = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )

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

    def validate(self, data):
        country = data.get("country", "")
        grade = data.get("grade", "")
        language = data.get("language", "")

        # Validate grade is in the fixed Grade 1–12 list
        if grade not in FIXED_GRADES:
            raise serializers.ValidationError(
                {"grade": f"'{grade}' is not a valid grade. Use Grade 1 through Grade 12."}
            )

        return data


class LessonGenerateOutputSerializer(serializers.ModelSerializer):
    """
    Shapes the HTTP 201 response after a lesson pack is saved.

    Stage 2A.3: returns the full structured contract so the frontend's
    Lesson Results interface can render objectives, methodologies,
    timed activities, assessment, and the classical three parts.
    """

    class Meta:
        model = LessonPack
        fields = [
            "id",
            "title",
            "country",
            "subject",
            "grade",
            "grades",
            "topic",
            "language",
            "duration",
            "level",
            "question_types",
            "objectives",
            "methodologies",
            "activities",
            "assessment",
            "lesson_plan",
            "simple_explanation",
            "exercises",
            "status",
            "created_at",
        ]


class LessonRetrieveSerializer(serializers.ModelSerializer):
    """
    Full lesson detail — returned on GET /api/lessons/{id}/.
    Safe for both inspector review and teacher re-read.
    """

    owner_username = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()
    latest_review_status = serializers.SerializerMethodField()

    class Meta:
        model = LessonPack
        fields = [
            "id",
            "country",
            "subject",
            "topic",
            "grade",
            "grades",
            "language",
            "title",
            "duration",
            "level",
            "question_types",
            "objectives",
            "methodologies",
            "activities",
            "assessment",
            "grade_tasks",
            "lesson_plan",
            "simple_explanation",
            "exercises",
            "status",
            "audio_url",
            "audio_language",
            "owner_username",
            "review_count",
            "latest_review_status",
            "created_at",
            "updated_at",
        ]

    def get_owner_username(self, obj):
        return obj.owner.username if obj.owner else None

    def get_review_count(self, obj):
        return obj.reviews.count()

    def get_latest_review_status(self, obj):
        latest = obj.reviews.order_by("-reviewed_at").first()
        return latest.status if latest else None


class LessonListSerializer(serializers.ModelSerializer):
    """
    Compact lesson representation for GET /api/lessons/ list.
    Avoids sending full lesson_plan text in list responses.
    """

    owner_username = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()

    class Meta:
        model = LessonPack
        fields = [
            "id",
            "country",
            "subject",
            "grade",
            "topic",
            "language",
            "status",
            "owner_username",
            "review_count",
            "created_at",
        ]

    def get_owner_username(self, obj):
        return obj.owner.username if obj.owner else None

    def get_review_count(self, obj):
        return obj.reviews.count()


# ---------------------------------------------------------------------------
# Inspector Verification
# ---------------------------------------------------------------------------

# Frontend sends "Correct" / "Wrong" (title-case).
# The model now stores "Verified correct" / "Needs correction".
FRONTEND_TO_MODEL_STATUS = {
    "Correct": Review.Status.CORRECT,          # → "Verified correct"
    "Wrong": Review.Status.WRONG,              # → "Needs correction"
    "Needs Revision": Review.Status.WRONG,     # alias accepted from frontend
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
    checks = serializers.DictField(
        child=serializers.CharField(),
        required=False,
        default=dict,
    )

    def validate_id(self, value):
        if not LessonPack.objects.filter(pk=value).exists():
            raise serializers.ValidationError(
                f"Lesson with id {value} does not exist."
            )
        return value

    def validate_status(self, value):
        return FRONTEND_TO_MODEL_STATUS[value]


class ReviewSerializer(serializers.ModelSerializer):
    """Full review representation for history list."""

    inspector_username = serializers.SerializerMethodField()
    status_display = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = [
            "id",
            "lesson",
            "inspector_username",
            "status",
            "status_display",
            "checks",
            "note",
            "reviewed_at",
        ]

    def get_inspector_username(self, obj):
        return obj.inspector.username if obj.inspector else "Anonymous"

    def get_status_display(self, obj):
        return obj.get_status_display()


# ---------------------------------------------------------------------------
# Student Records
# ---------------------------------------------------------------------------

class StudentRecordSerializer(serializers.ModelSerializer):
    """Create and list student records. teacher is set from request.user."""

    class Meta:
        model = StudentRecord
        fields = [
            "id",
            "student",
            "grade",
            "subject",
            "score",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_score(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Score must be between 0 and 100.")
        return value

    def validate_student(self, value):
        if not value.strip():
            raise serializers.ValidationError("Student name must not be blank.")
        return value.strip()


# ---------------------------------------------------------------------------
# Identity — GET /api/me/
# ---------------------------------------------------------------------------

class MeSerializer(serializers.ModelSerializer):
    """
    Read-only identity payload for the currently authenticated user.

    The role is derived exclusively from Django group membership:
      - 'inspector' when the user belongs to the Inspector group
        (Inspector takes precedence in the unlikely event of dual membership).
      - 'teacher'   when the user belongs to the Teacher group.
      - No group (or InspectorPending) → the view returns 403 before this
        serializer is ever used, so no role is ever guessed from client input.
    """

    full_name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "full_name", "role"]
        read_only_fields = fields

    def get_full_name(self, obj):
        return obj.get_full_name()

    def get_role(self, obj):
        if obj.groups.filter(name="Inspector").exists():
            return "inspector"
        if obj.groups.filter(name="Teacher").exists():
            return "teacher"
        return ""


# ---------------------------------------------------------------------------
# Profile update — PATCH /api/me/
# ---------------------------------------------------------------------------

class MeUpdateSerializer(serializers.Serializer):
    """Validates profile updates (name + email only). Role is never client-settable."""

    full_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)

    def validate_email(self, value):
        value = value.strip()
        request = self.context.get("request")
        if value and request and User.objects.filter(email=value).exclude(pk=request.user.pk).exists():
            raise serializers.ValidationError("That email address is already in use.")
        return value


# ---------------------------------------------------------------------------
# Password change — POST /api/auth/change-password/
# ---------------------------------------------------------------------------

class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(min_length=8, write_only=True)
