"""
Stage 3D migration tests.

These run against Django's disposable test database only. They never touch the
live ``db.sqlite3`` file.
"""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


API_0003 = "0003_stage3b_schema"
API_0004 = "0004_stage3b_groups"
API_0005 = "0005_stage3b_migrate_review_statuses"
API_0006 = "0006_stage3b_backfill_lessons"


class Stage3DMigrationTestBase(TransactionTestCase):
    """Start at 0003, seed legacy-shaped rows, and always restore latest."""

    def setUp(self):
        super().setUp()
        self._migrate_api_to(API_0003)
        self._seed_legacy_rows()

    def tearDown(self):
        self._migrate_to_latest()
        super().tearDown()

    def _migrate_api_to(self, migration_name):
        executor = MigrationExecutor(connection)
        targets = [
            (app_label, name)
            for app_label, name in executor.loader.graph.leaf_nodes()
            if app_label != "api"
        ]
        targets.append(("api", migration_name))
        executor.migrate(targets)

    def _migrate_to_latest(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def _apps_at(self, migration_name):
        executor = MigrationExecutor(connection)
        state = executor.loader.project_state([("api", migration_name)])
        return state.apps

    def _seed_legacy_rows(self):
        apps = self._apps_at(API_0003)
        User = apps.get_model("auth", "User")
        Group = apps.get_model("auth", "Group")
        LessonPack = apps.get_model("api", "LessonPack")
        Review = apps.get_model("api", "Review")

        inspector = User.objects.create(username="legacy_inspector")
        inspector_group, _ = Group.objects.get_or_create(name="Inspector")
        inspector.groups.add(inspector_group)

        self.inspector_pk = inspector.pk
        self.inspector_group_pk = inspector_group.pk

        def make_lesson(topic, grade):
            return LessonPack.objects.create(
                country="Kenya",
                subject="Mathematics",
                grade=grade,
                topic=topic,
                language="English",
                lesson_plan="Legacy lesson plan",
                simple_explanation="Legacy explanation",
                exercises=[],
            )

        correct_lesson = make_lesson("Correct lesson", "Grade 5")
        wrong_lesson = make_lesson("Wrong lesson", "Grade 6")
        multi_review_lesson = make_lesson("Multi review lesson", "Grade 7")
        unreviewed_lesson = make_lesson("Unreviewed lesson", "Grade 8")

        self.correct_lesson_pk = correct_lesson.pk
        self.wrong_lesson_pk = wrong_lesson.pk
        self.multi_review_lesson_pk = multi_review_lesson.pk
        self.unreviewed_lesson_pk = unreviewed_lesson.pk

        # Legacy rows use the pre-migration lowercase stored values.
        correct_review = Review.objects.create(
            lesson=correct_lesson,
            inspector=inspector,
            status="correct",
            note="Legacy correct review.",
        )
        wrong_review = Review.objects.create(
            lesson=wrong_lesson,
            inspector=inspector,
            status="wrong",
            note="Legacy wrong review.",
        )
        Review.objects.create(
            lesson=multi_review_lesson,
            inspector=inspector,
            status="correct",
            note="Older review.",
        )
        latest_review = Review.objects.create(
            lesson=multi_review_lesson,
            inspector=inspector,
            status="wrong",
            note="Newest review.",
        )

        self.correct_review_pk = correct_review.pk
        self.wrong_review_pk = wrong_review.pk
        self.latest_review_pk = latest_review.pk


class Stage3DMigrationForwardTests(Stage3DMigrationTestBase):
    def test_forward_migrations_create_groups_and_keep_inspector_membership(self):
        self._migrate_api_to(API_0006)
        apps = self._apps_at(API_0006)
        User = apps.get_model("auth", "User")
        Group = apps.get_model("auth", "Group")

        self.assertTrue(Group.objects.filter(name="Inspector").exists())
        self.assertTrue(Group.objects.filter(name="Teacher").exists())
        self.assertTrue(Group.objects.filter(name="InspectorPending").exists())
        self.assertTrue(
            User.objects.get(pk=self.inspector_pk)
            .groups.filter(pk=self.inspector_group_pk)
            .exists()
        )

    def test_forward_migrations_map_review_statuses(self):
        self._migrate_api_to(API_0006)
        apps = self._apps_at(API_0006)
        Review = apps.get_model("api", "Review")

        correct_review = Review.objects.get(pk=self.correct_review_pk)
        wrong_review = Review.objects.get(pk=self.wrong_review_pk)
        latest_review = Review.objects.get(pk=self.latest_review_pk)

        self.assertEqual(correct_review.status, "Verified correct")
        self.assertEqual(correct_review.legacy_status, "correct")
        self.assertEqual(correct_review.note, "Legacy correct review.")
        self.assertEqual(wrong_review.status, "Needs correction")
        self.assertEqual(wrong_review.legacy_status, "wrong")
        self.assertEqual(wrong_review.note, "Legacy wrong review.")
        self.assertEqual(latest_review.status, "Needs correction")
        self.assertEqual(latest_review.legacy_status, "wrong")

    def test_forward_migrations_backfill_grades_and_lesson_status(self):
        self._migrate_api_to(API_0006)
        apps = self._apps_at(API_0006)
        LessonPack = apps.get_model("api", "LessonPack")

        correct_lesson = LessonPack.objects.get(pk=self.correct_lesson_pk)
        wrong_lesson = LessonPack.objects.get(pk=self.wrong_lesson_pk)
        multi_lesson = LessonPack.objects.get(pk=self.multi_review_lesson_pk)
        unreviewed_lesson = LessonPack.objects.get(pk=self.unreviewed_lesson_pk)

        self.assertEqual(correct_lesson.grades, ["Grade 5"])
        self.assertEqual(correct_lesson.status, "Verified correct")
        self.assertEqual(wrong_lesson.grades, ["Grade 6"])
        self.assertEqual(wrong_lesson.status, "Needs correction")
        self.assertEqual(multi_lesson.grades, ["Grade 7"])
        self.assertEqual(multi_lesson.status, "Needs correction")
        self.assertEqual(unreviewed_lesson.grades, ["Grade 8"])
        self.assertEqual(unreviewed_lesson.status, "Under review")


class Stage3DMigrationReverseSafetyTests(Stage3DMigrationTestBase):
    def test_reverse_0006_does_not_reset_grades_or_status(self):
        self._migrate_api_to(API_0006)
        apps = self._apps_at(API_0006)
        LessonPack = apps.get_model("api", "LessonPack")

        # Simulate a lesson edited after the backfill.
        LessonPack.objects.filter(pk=self.unreviewed_lesson_pk).update(
            grades=["Grade 8", "Grade 9"],
            status="Needs correction",
        )
        # Simulate a lesson created after the backfill.
        later_lesson = LessonPack.objects.create(
            country="Kenya",
            subject="Science",
            grade="Grade 10",
            topic="Later lesson",
            language="English",
            lesson_plan="Later plan",
            simple_explanation="Later explanation",
            exercises=[],
            grades=["Grade 10"],
            status="Verified correct",
        )

        self._migrate_api_to(API_0005)
        apps = self._apps_at(API_0005)
        LessonPack = apps.get_model("api", "LessonPack")

        edited_lesson = LessonPack.objects.get(pk=self.unreviewed_lesson_pk)
        later_lesson = LessonPack.objects.get(pk=later_lesson.pk)

        self.assertEqual(edited_lesson.grades, ["Grade 8", "Grade 9"])
        self.assertEqual(edited_lesson.status, "Needs correction")
        self.assertEqual(later_lesson.grades, ["Grade 10"])
        self.assertEqual(later_lesson.status, "Verified correct")

    def test_reverse_0004_keeps_groups_and_memberships(self):
        self._migrate_api_to(API_0006)
        apps = self._apps_at(API_0006)
        User = apps.get_model("auth", "User")
        Group = apps.get_model("auth", "Group")

        teacher_group = Group.objects.get(name="Teacher")
        pending_group = Group.objects.get(name="InspectorPending")
        later_teacher = User.objects.create(username="later_teacher")
        later_teacher.groups.add(teacher_group)

        self._migrate_api_to(API_0003)
        apps = self._apps_at(API_0003)
        User = apps.get_model("auth", "User")
        Group = apps.get_model("auth", "Group")

        self.assertTrue(Group.objects.filter(pk=teacher_group.pk).exists())
        self.assertTrue(Group.objects.filter(pk=pending_group.pk).exists())
        self.assertTrue(Group.objects.filter(pk=self.inspector_group_pk).exists())
        self.assertTrue(
            User.objects.get(pk=later_teacher.pk)
            .groups.filter(pk=teacher_group.pk)
            .exists()
        )
        self.assertTrue(
            User.objects.get(pk=self.inspector_pk)
            .groups.filter(pk=self.inspector_group_pk)
            .exists()
        )
