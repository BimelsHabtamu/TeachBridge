"""
Stage 3B data migration: create the Teacher and InspectorPending groups.

Guarded and intentionally irreversible:
* Uses get_or_create so it is safe to run repeatedly.
* NEVER renames, deletes, or modifies the existing "Inspector" group or its
  members.
* The reverse operation is a documented no-op. Groups created here may have
  been populated after the migration, and there is no reliable way to tell
  those memberships apart from ones added later. Deleting them on reverse
  would lose real data, so the groups are deliberately left intact.

To remove these groups manually, do so only after confirming they are unused.
"""

from django.db import migrations

NEW_GROUPS = ("Teacher", "InspectorPending")


def create_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    for name in NEW_GROUPS:
        Group.objects.get_or_create(name=name)


def preserve_groups(apps, schema_editor):
    """
    Intentionally irreversible: keep groups and memberships created by hand
    after this migration. See the module docstring for the rationale.
    """
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0003_stage3b_schema"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(create_groups, reverse_code=preserve_groups),
    ]
