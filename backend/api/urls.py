from django.urls import path

from .views import GenerateLessonView, RetrieveLessonView, VerifyLessonView

urlpatterns = [
    path("generate/", GenerateLessonView.as_view(), name="generate-lesson"),
    path("verify/", VerifyLessonView.as_view(), name="verify-lesson"),
    path("lessons/<int:lesson_id>/", RetrieveLessonView.as_view(), name="retrieve-lesson"),
]
