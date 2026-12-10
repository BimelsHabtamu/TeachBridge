from django.urls import path

from .views import (
    ChangePasswordView,
    GenerateLessonView,
    LessonListView,
    MetaView,
    MeView,
    RetrieveLessonView,
    ReviewHistoryView,
    StudentRecordDetailView,
    StudentRecordListCreateView,
    TeacherRegisterView,
    VerifyLessonView,
)

urlpatterns = [
    # --- Auth ---
    path("auth/register/", TeacherRegisterView.as_view(), name="teacher-register"),
    path("auth/change-password/", ChangePasswordView.as_view(), name="change-password"),

    # --- Identity ---
    path("me/", MeView.as_view(), name="me"),

    # --- Reference data ---
    path("meta/", MetaView.as_view(), name="meta"),

    # --- Lessons ---
    path("generate/", GenerateLessonView.as_view(), name="generate-lesson"),
    path("lessons/", LessonListView.as_view(), name="lesson-list"),
    path("lessons/<int:lesson_id>/", RetrieveLessonView.as_view(), name="retrieve-lesson"),
    path("lessons/<int:lesson_id>/reviews/", ReviewHistoryView.as_view(), name="review-history"),

    # --- Inspector verification ---
    path("verify/", VerifyLessonView.as_view(), name="verify-lesson"),

    # --- Student records ---
    path("student-records/", StudentRecordListCreateView.as_view(), name="student-records"),
    path("student-records/<int:pk>/", StudentRecordDetailView.as_view(), name="student-record-detail"),
]
