"""
Stage 3B data migration: map legacy Review.status values to canonical strings.

    correct -> Verified correct   (legacy_status = "correct")
    wrong   -> Needs correction   (legacy_status = "wrong")

Safety rules:
* Only rows that still carry the exact legacy values AND an empty
  legacy_status are touched, so already-migrated rows are skipped.
* Notes are never read, rewritten, appended to, or fabricated.
* All other fields (inspector, lesson, reviewed_at) are untouched.
"""

from django.db import migrations

LEGACY_TO_CANONICAL = {
    "correct": "Verified correct",
    "wrong": "Needs correction",
}


def migrate_statuses(apps, schema_editor):
    Review = apps.get_model("api", "Review")
    for legacy, canonical in LEGACY_TO_CANONICAL.items():
        Review.objects.filter(
            status=legacy,
            legacy_status="",
        ).update(
            status=canonical,
            legacy_status=legacy,
        )


def restore_statuses(apps, schema_editor):
    Review = apps.get_model("api", "Review")
    for legacy, canonical in LEGACY_TO_CANONICAL.items():
        # Only revert rows this migration originally converted. Reviews created
        # after the migration have legacy_status="" and are left untouched.
        Review.objects.filter(
            legacy_status=legacy,
        ).update(
            status=legacy,
            legacy_status="",
        )


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0004_stage3b_groups"),
    ]

    operations = [
        migrations.RunPython(migrate_statuses, reverse_code=restore_statuses),
    ]
