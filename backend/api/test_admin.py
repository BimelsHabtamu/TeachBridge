"""Tests for LessonPack Django Admin dropdowns (flags, grades, languages, and Other)."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .admin import OTHER_OPTION, LessonPackAdmin, LessonPackAdminForm
from .models import LessonPack


class LessonPackAdminFormTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username="admin_tester",
            email="admin_tester@example.com",
            password="AdminPass123!",
        )
        self.client.force_login(self.admin_user)

    def _base_form_data(self, **overrides):
        data = {
            "country": "Kenya",
            "custom_country": "",
            "subject": "Mathematics",
            "grade": "Grade 5",
            "custom_grade": "",
            "topic": "Fractions",
            "language": "English",
            "custom_language": "",
            "grades": '["Grade 5"]',
            "question_types": '["mcq"]',
            "objectives": '["Understand fractions"]',
            "methodologies": '["Group work"]',
            "activities": '["Practice sheet"]',
            "assessment": '["Exit ticket"]',
            "grade_tasks": '["Task 1"]',
            "status": "Under review",
            "lesson_plan": "Plan text",
            "simple_explanation": "Simple explanation",
            "exercises": '[{"question": "1+1?", "answer": "2"}]',
        }
        data.update(overrides)
        return data

    def test_add_view_renders_dropdowns_flags_and_other_fields(self):
        url = reverse("admin:api_lessonpack_add")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        self.assertContains(response, '<select name="country"')
        self.assertContains(response, '<select name="grade"')
        self.assertContains(response, '<select name="language"')
        self.assertContains(response, "🇰🇪 Kenya")
        self.assertContains(response, f'value="{OTHER_OPTION}"')
        self.assertContains(response, 'name="custom_country"')
        self.assertContains(response, 'name="custom_grade"')
        self.assertContains(response, 'name="custom_language"')
        self.assertContains(response, "api/js/lessonpack_admin.js")
        self.assertContains(response, "api/css/lessonpack_admin.css")
        self.assertContains(response, "&quot;Algeria&quot;: &quot;dz&quot;")
        self.assertContains(response, "&quot;Kenya&quot;: &quot;ke&quot;")

    def test_field_order_places_custom_fields_after_dropdowns(self):
        from django.contrib.admin.sites import AdminSite

        model_admin = LessonPackAdmin(LessonPack, AdminSite())
        request = self.client.get(reverse("admin:api_lessonpack_add")).wsgi_request
        fields = model_admin.get_fields(request)

        self.assertEqual(fields.index("custom_country"), fields.index("country") + 1)
        self.assertEqual(fields.index("custom_grade"), fields.index("grade") + 1)
        self.assertEqual(fields.index("custom_language"), fields.index("language") + 1)

    def test_form_saves_standard_dropdown_choices(self):
        form = LessonPackAdminForm(data=self._base_form_data())
        self.assertTrue(form.is_valid(), form.errors)
        lesson = form.save()
        self.assertEqual(lesson.country, "Kenya")
        self.assertEqual(lesson.grade, "Grade 5")
        self.assertEqual(lesson.language, "English")

    def test_form_saves_custom_other_values(self):
        form = LessonPackAdminForm(
            data=self._base_form_data(
                country=OTHER_OPTION,
                custom_country="  Pakistan  ",
                grade=OTHER_OPTION,
                custom_grade="  Matric 9  ",
                language=OTHER_OPTION,
                custom_language="  Urdu  ",
            )
        )
        self.assertTrue(form.is_valid(), form.errors)
        lesson = form.save()
        self.assertEqual(lesson.country, "Pakistan")
        self.assertEqual(lesson.grade, "Matric 9")
        self.assertEqual(lesson.language, "Urdu")

    def test_form_requires_custom_text_when_other_selected(self):
        form = LessonPackAdminForm(
            data=self._base_form_data(
                country=OTHER_OPTION,
                custom_country="   ",
                grade=OTHER_OPTION,
                custom_grade="",
                language=OTHER_OPTION,
                custom_language="",
            )
        )
        self.assertFalse(form.is_valid())
        self.assertIn("custom_country", form.errors)
        self.assertIn("custom_grade", form.errors)
        self.assertIn("custom_language", form.errors)

    def test_edit_form_preselects_known_values(self):
        lesson = LessonPack.objects.create(
            country="Ethiopia",
            subject="Science",
            grade="Grade 10",
            topic="Cells",
            language="Amharic",
            lesson_plan="Plan",
            simple_explanation="Explanation",
            exercises=[{"question": "Q?", "answer": "A"}],
        )
        form = LessonPackAdminForm(instance=lesson)
        self.assertEqual(form.initial["country"], "Ethiopia")
        self.assertEqual(form.initial["grade"], "Grade 10")
        self.assertEqual(form.initial["language"], "Amharic")
        self.assertNotIn("custom_country", form.initial)

    def test_edit_form_preselects_other_and_fills_custom_inputs(self):
        lesson = LessonPack.objects.create(
            country="Pakistan",
            subject="Science",
            grade="Matric 9",
            topic="Atoms",
            language="Urdu",
            lesson_plan="Plan",
            simple_explanation="Explanation",
            exercises=[{"question": "Q?", "answer": "A"}],
        )
        form = LessonPackAdminForm(instance=lesson)
        self.assertEqual(form.initial["country"], OTHER_OPTION)
        self.assertEqual(form.initial["custom_country"], "Pakistan")
        self.assertEqual(form.initial["grade"], OTHER_OPTION)
        self.assertEqual(form.initial["custom_grade"], "Matric 9")
        self.assertEqual(form.initial["language"], OTHER_OPTION)
        self.assertEqual(form.initial["custom_language"], "Urdu")

    def test_changelist_and_change_view_render_cleanly(self):
        lesson = LessonPack.objects.create(
            country="Kenya",
            subject="Mathematics",
            grade="Grade 5",
            topic="Decimals",
            language="English",
            lesson_plan="Plan",
            simple_explanation="Explanation",
            exercises=[{"question": "Q?", "answer": "A"}],
        )
        changelist_resp = self.client.get(reverse("admin:api_lessonpack_changelist"))
        self.assertEqual(changelist_resp.status_code, 200)
        self.assertContains(changelist_resp, "https://flagcdn.com/w40/ke.png")
        self.assertContains(changelist_resp, "Kenya")

        change_resp = self.client.get(reverse("admin:api_lessonpack_change", args=[lesson.pk]))
        self.assertEqual(change_resp.status_code, 200)
        self.assertContains(change_resp, 'value="Kenya"')
