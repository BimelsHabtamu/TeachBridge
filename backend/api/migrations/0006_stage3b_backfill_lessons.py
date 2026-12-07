"""
Stage 3B data migration: backfill new LessonPack fields for existing rows.

* grades: derive [grade] when grades is empty (no invented content).
* status: mirror the latest review's status (newest reviewed_at, then id);
  default to "Under review" when the lesson has no review.
* All other new fields keep their model defaults.
* No existing field, record, review note, or timestamp is modified.

The reverse operation is a documented no-op. Records may have been created or
edited after the backfill, and there is no marker to distinguish original
backfilled values from later legitimate data. Resetting grades/status on
reverse would destroy real data, so the backfill is deliberately not undone.
"""

from django.db import migrations

UNDER_REVIEW = "Under review"
VERIFIED_CORRECT = "Verified correct"
NEEDS_CORRECTION = "Needs correction"

REVIEW_STATUS_TO_LESSON_STATUS = {
    VERIFIED_CORRECT: VERIFIED_CORRECT,
    NEEDS_CORRECTION: NEEDS_CORRECTION,
}


def backfill_lessons(apps, schema_editor):
    LessonPack = apps.get_model("api", "LessonPack")
    Review = apps.get_model("api", "Review")

    for lesson in LessonPack.objects.all().iterator():
        updates = {}

        if not lesson.grades:
            updates["grades"] = [lesson.grade] if lesson.grade else []

        latest_review = (
            Review.objects.filter(lesson_id=lesson.pk)
            .order_by("-reviewed_at", "-id")
            .first()
        )
        if latest_review is not None:
            updates["status"] = REVIEW_STATUS_TO_LESSON_STATUS.get(
                latest_review.status, UNDER_REVIEW
            )
        else:
            updates["status"] = UNDER_REVIEW

        LessonPack.objects.filter(pk=lesson.pk).update(**updates)


def preserve_backfill(apps, schema_editor):
    """
    Intentionally irreversible: keep backfilled and later-edited grades/status
    intact. See the module docstring for the rationale.
    """
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0005_stage3b_migrate_review_statuses"),
    ]

    operations = [
        migrations.RunPython(backfill_lessons, reverse_code=preserve_backfill),
    ]
