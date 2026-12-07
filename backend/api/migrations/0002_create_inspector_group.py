"""
Data migration: create the Inspector group.

This runs automatically on every `manage.py migrate`, including fresh
database setups. It is idempotent — running it on a database that already
has the group is safe.

The Inspector group is required by IsInspector (api/permissions.py).
Without it, no account can ever submit a review.
"""

from django.db import migrations


def create_inspector_group(apps, schema_editor):
    """Create the Inspector group if it does not already exist."""
    Group = apps.get_model("auth", "Group")
    Group.objects.get_or_create(name="Inspector")


def remove_inspector_group(apps, schema_editor):
    """
    Reverse operation: remove the group.
    Only runs on `migrate --run-syncdb` rollback; safe to leave as-is.
    """
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name="Inspector").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0001_initial"),
        # auth.Group is provided by the auth app — depend on its latest migration
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(
            create_inspector_group,
            reverse_code=remove_inspector_group,
        ),
    ]
