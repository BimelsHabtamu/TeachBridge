"""
Tests for the Unfold admin dashboard.
Covers Stage 4D.2 changes: KPI color metadata, environment callback,
sidebar link callables, View all links, removed Quick Navigation,
and all pre-existing statistics and activity checks.
"""

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import LessonPack, Review


# ---------------------------------------------------------------------------
# Shared base
# ---------------------------------------------------------------------------

class DashboardTestBase(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="dashboardadmin",
            email="dashboard@example.com",
            password="DashboardPass123!",
        )
        self.client.force_login(self.user)
        self.index_url = reverse("admin:index")

    def create_lesson(self, topic="Fractions", **overrides):
        data = {
            "country": "Kenya",
            "subject": "Mathematics",
            "grade": "Grade 5",
            "topic": topic,
            "language": "English",
            "lesson_plan": "Lesson plan",
            "simple_explanation": "Explanation",
            "exercises": [{"question": "1+1?", "answer": "2"}],
        }
        data.update(overrides)
        return LessonPack.objects.create(**data)

    def create_review(self, lesson, status=Review.Status.CORRECT, note="", **overrides):
        data = {
            "lesson": lesson,
            "inspector": self.user,
            "status": status,
            "note": note,
        }
        data.update(overrides)
        return Review.objects.create(**data)

    def get_dashboard(self):
        response = self.client.get(self.index_url)
        self.assertEqual(response.status_code, 200)
        return response, response.context


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

class DashboardStatisticsTests(DashboardTestBase):
    def test_overview_statistics_reflect_database_counts(self):
        lessons = [self.create_lesson(topic=f"Lesson {i}") for i in range(3)]
        self.create_review(lessons[0], status=Review.Status.CORRECT)
        self.create_review(lessons[1], status=Review.Status.CORRECT)
        self.create_review(lessons[2], status=Review.Status.WRONG)

        response, context = self.get_dashboard()

        self.assertEqual(context["total_lesson_packs"], 3)
        self.assertEqual(context["total_reviews"], 3)
        self.assertEqual(context["correct_reviews"], 2)
        self.assertEqual(context["wrong_reviews"], 1)

        cards = {card["title"]: card["value"] for card in context["dashboard_stats"]}
        self.assertEqual(
            cards,
            {
                "Total Lessons": 3,
                "Total Reviews": 3,
                "Correct Reviews": 2,
                "Wrong Reviews": 1,
            },
        )
        self.assertContains(response, "Total Lessons")
        self.assertContains(response, "Correct Reviews")

    def test_statistics_change_when_database_changes(self):
        self.create_lesson()

        _, context = self.get_dashboard()
        self.assertEqual(context["total_lesson_packs"], 1)

        self.create_lesson(topic="Decimals")

        _, context = self.get_dashboard()
        self.assertEqual(context["total_lesson_packs"], 2)


# ---------------------------------------------------------------------------
# KPI card color metadata (Stage 4D.2)
# ---------------------------------------------------------------------------

class DashboardKPIColorTests(DashboardTestBase):
    """
    Verify each KPI card carries the correct accent color classes
    so the template can render differentiated icon badges.
    """

    def _cards_by_title(self, context):
        return {card["title"]: card for card in context["dashboard_stats"]}

    def test_total_lessons_has_primary_accent(self):
        _, context = self.get_dashboard()
        card = self._cards_by_title(context)["Total Lessons"]
        self.assertIn("primary", card["icon_bg"])
        self.assertIn("primary", card["icon_border"])

    def test_total_reviews_has_blue_accent(self):
        _, context = self.get_dashboard()
        card = self._cards_by_title(context)["Total Reviews"]
        self.assertIn("blue", card["icon_bg"])
        self.assertIn("blue", card["icon_border"])

    def test_correct_reviews_has_green_accent(self):
        _, context = self.get_dashboard()
        card = self._cards_by_title(context)["Correct Reviews"]
        self.assertIn("green", card["icon_bg"])
        self.assertIn("green", card["icon_border"])

    def test_wrong_reviews_has_red_accent(self):
        _, context = self.get_dashboard()
        card = self._cards_by_title(context)["Wrong Reviews"]
        self.assertIn("red", card["icon_bg"])
        self.assertIn("red", card["icon_border"])

    def test_all_cards_have_icon_bg_and_icon_border(self):
        _, context = self.get_dashboard()
        for card in context["dashboard_stats"]:
            self.assertIn("icon_bg", card, f"Missing icon_bg on card: {card['title']}")
            self.assertIn("icon_border", card, f"Missing icon_border on card: {card['title']}")

    def test_card_href_links_to_correct_changelist(self):
        _, context = self.get_dashboard()
        cards = self._cards_by_title(context)
        review_changelist = reverse("admin:api_review_changelist")
        self.assertIn(
            reverse("admin:api_lessonpack_changelist"),
            cards["Total Lessons"]["href"],
        )
        self.assertIn(review_changelist, cards["Correct Reviews"]["href"])
        self.assertEqual(
            cards["Correct Reviews"]["href"],
            f"{review_changelist}?status__exact=Verified+correct",
        )
        self.assertEqual(
            cards["Wrong Reviews"]["href"],
            f"{review_changelist}?status__exact=Needs+correction",
        )


# ---------------------------------------------------------------------------
# KPI status filter links (Stage 3D)
# ---------------------------------------------------------------------------

class DashboardStatusFilterTests(DashboardTestBase):
    """
    The Correct/Wrong KPI cards must filter on the canonical stored values,
    not the display labels or pre-migration lowercase values.
    """

    def _cards_by_title(self, context):
        return {card["title"]: card for card in context["dashboard_stats"]}

    def _filtered_review_ids(self, href):
        response = self.client.get(href)
        self.assertEqual(response.status_code, 200)
        change_list = response.context["cl"]
        return {review.pk for review in change_list.result_list}

    def test_correct_filter_link_uses_canonical_status(self):
        _, context = self.get_dashboard()
        href = self._cards_by_title(context)["Correct Reviews"]["href"]

        query = parse_qs(urlsplit(href).query)

        self.assertEqual(
            query["status__exact"],
            [Review.Status.CORRECT],
        )
        self.assertEqual(
            query["status__exact"],
            ["Verified correct"],
        )

    def test_wrong_filter_link_uses_canonical_status(self):
        _, context = self.get_dashboard()
        href = self._cards_by_title(context)["Wrong Reviews"]["href"]

        query = parse_qs(urlsplit(href).query)

        self.assertEqual(
            query["status__exact"],
            [Review.Status.WRONG],
        )
        self.assertEqual(
            query["status__exact"],
            ["Needs correction"],
        )

    def test_correct_filter_returns_only_correct_reviews(self):
        correct_lesson = self.create_lesson(topic="Correct lesson")
        wrong_lesson = self.create_lesson(topic="Wrong lesson")
        correct_review = self.create_review(
            correct_lesson, status=Review.Status.CORRECT
        )
        self.create_review(wrong_lesson, status=Review.Status.WRONG)

        _, context = self.get_dashboard()
        href = self._cards_by_title(context)["Correct Reviews"]["href"]

        self.assertEqual(self._filtered_review_ids(href), {correct_review.pk})

    def test_wrong_filter_returns_only_wrong_reviews(self):
        correct_lesson = self.create_lesson(topic="Correct lesson")
        wrong_lesson = self.create_lesson(topic="Wrong lesson")
        self.create_review(correct_lesson, status=Review.Status.CORRECT)
        wrong_review = self.create_review(
            wrong_lesson, status=Review.Status.WRONG
        )

        _, context = self.get_dashboard()
        href = self._cards_by_title(context)["Wrong Reviews"]["href"]

        self.assertEqual(self._filtered_review_ids(href), {wrong_review.pk})

    def test_filter_links_match_kpi_counts(self):
        lessons = [self.create_lesson(topic=f"Lesson {i}") for i in range(4)]
        for lesson in lessons[:3]:
            self.create_review(lesson, status=Review.Status.CORRECT)
        self.create_review(lessons[3], status=Review.Status.WRONG)

        _, context = self.get_dashboard()
        cards = self._cards_by_title(context)

        self.assertEqual(
            len(self._filtered_review_ids(cards["Correct Reviews"]["href"])),
            context["correct_reviews"],
        )
        self.assertEqual(
            len(self._filtered_review_ids(cards["Wrong Reviews"]["href"])),
            context["wrong_reviews"],
        )


# ---------------------------------------------------------------------------
# Recent activity
# ---------------------------------------------------------------------------

class DashboardRecentActivityTests(DashboardTestBase):
    def test_recent_lessons_are_latest_first_and_limited(self):
        base = timezone.now()
        for i in range(7):
            lesson = self.create_lesson(topic=f"Lesson {i}")
            LessonPack.objects.filter(pk=lesson.pk).update(
                created_at=base - timedelta(minutes=i)
            )

        _, context = self.get_dashboard()

        self.assertEqual(len(context["recent_lessons"]), 5)
        self.assertEqual(
            [lesson.topic for lesson in context["recent_lessons"]],
            ["Lesson 0", "Lesson 1", "Lesson 2", "Lesson 3", "Lesson 4"],
        )
        self.assertEqual(len(context["recent_lessons_table"]["rows"]), 5)
        self.assertIn("Lesson 0", str(context["recent_lessons_table"]["rows"][0][1]["content"]))

    def test_recent_reviews_are_latest_first_and_limited(self):
        lesson = self.create_lesson()
        base = timezone.now()
        for i in range(7):
            review = self.create_review(lesson, note=f"Review {i}")
            Review.objects.filter(pk=review.pk).update(
                reviewed_at=base - timedelta(minutes=i)
            )

        _, context = self.get_dashboard()

        self.assertEqual(len(context["recent_reviews"]), 5)
        self.assertEqual(
            [review.note for review in context["recent_reviews"]],
            ["Review 0", "Review 1", "Review 2", "Review 3", "Review 4"],
        )
        self.assertEqual(len(context["recent_reviews_table"]["rows"]), 5)

    def test_recent_reviews_handle_missing_inspector(self):
        lesson = self.create_lesson()
        self.create_review(lesson, inspector=None)

        response, context = self.get_dashboard()

        self.assertEqual(context["recent_reviews_table"]["rows"][0][2], "Anonymous")
        self.assertContains(response, "Anonymous")


# ---------------------------------------------------------------------------
# View all links (Stage 4D.2)
# ---------------------------------------------------------------------------

class DashboardViewAllLinksTests(DashboardTestBase):
    """
    Verify lesson_changelist and review_changelist are injected into context
    so the template can render "View all" links.
    """

    def test_lesson_changelist_in_context(self):
        _, context = self.get_dashboard()
        self.assertIn("lesson_changelist", context)
        self.assertEqual(
            context["lesson_changelist"],
            reverse("admin:api_lessonpack_changelist"),
        )

    def test_review_changelist_in_context(self):
        _, context = self.get_dashboard()
        self.assertIn("review_changelist", context)
        self.assertEqual(
            context["review_changelist"],
            reverse("admin:api_review_changelist"),
        )

    def test_view_all_lessons_link_rendered(self):
        lesson = self.create_lesson()
        response, _ = self.get_dashboard()
        self.assertContains(response, "View all lessons")
        self.assertContains(response, reverse("admin:api_lessonpack_changelist"))

    def test_view_all_reviews_link_rendered(self):
        lesson = self.create_lesson()
        self.create_review(lesson)
        response, _ = self.get_dashboard()
        self.assertContains(response, "View all reviews")
        self.assertContains(response, reverse("admin:api_review_changelist"))


# ---------------------------------------------------------------------------
# Empty state
# ---------------------------------------------------------------------------

class DashboardEmptyStateTests(DashboardTestBase):
    def test_empty_database_shows_zero_statistics_and_empty_messages(self):
        response, context = self.get_dashboard()

        self.assertEqual(context["total_lesson_packs"], 0)
        self.assertEqual(context["total_reviews"], 0)
        self.assertEqual(context["correct_reviews"], 0)
        self.assertEqual(context["wrong_reviews"], 0)
        self.assertEqual(context["recent_lessons"], [])
        self.assertEqual(context["recent_reviews"], [])
        self.assertEqual(context["lessons_last_seven_days"], 0)
        self.assertEqual(context["review_distribution"], [])
        self.assertContains(response, "No lessons generated yet.")
        self.assertContains(response, "No reviews submitted yet.")
        self.assertContains(response, "No lessons generated in the last 7 days.")
        self.assertContains(response, "No reviews to analyse yet.")


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

class DashboardAnalyticsTests(DashboardTestBase):
    def test_lessons_last_seven_days_use_database(self):
        recent_lesson = self.create_lesson(topic="Recent")
        LessonPack.objects.filter(pk=recent_lesson.pk).update(
            created_at=timezone.now()
        )
        old_lesson = self.create_lesson(topic="Old")
        LessonPack.objects.filter(pk=old_lesson.pk).update(
            created_at=timezone.now() - timedelta(days=10)
        )

        _, context = self.get_dashboard()

        self.assertEqual(len(context["lessons_by_day"]), 7)
        self.assertEqual(context["lessons_last_seven_days"], 1)
        self.assertEqual(context["lessons_by_day"][-1]["count"], 1)
        self.assertEqual(context["lessons_by_day"][-1]["percent"], 100)

    def test_review_distribution_uses_database_percentages(self):
        lessons = [self.create_lesson(topic=f"Lesson {i}") for i in range(4)]
        for lesson in lessons[:3]:
            self.create_review(lesson, status=Review.Status.CORRECT)
        self.create_review(lessons[3], status=Review.Status.WRONG)

        _, context = self.get_dashboard()

        distribution = {
            item["title"]: item for item in context["review_distribution"]
        }
        self.assertEqual(distribution["Correct"]["count"], 3)
        self.assertEqual(distribution["Correct"]["percent"], 75)
        self.assertEqual(distribution["Wrong"]["count"], 1)
        self.assertEqual(distribution["Wrong"]["percent"], 25)

    def test_review_distribution_zero_total_returns_empty_list(self):
        """No division-by-zero when there are no reviews."""
        _, context = self.get_dashboard()
        self.assertEqual(context["review_distribution"], [])

    def test_review_distribution_carries_color_field(self):
        """Each distribution item must carry a 'color' key for the template."""
        lesson = self.create_lesson()
        self.create_review(lesson, status=Review.Status.CORRECT)
        self.create_review(lesson, status=Review.Status.WRONG)

        _, context = self.get_dashboard()

        for item in context["review_distribution"]:
            self.assertIn("color", item)

        distribution = {item["title"]: item for item in context["review_distribution"]}
        self.assertEqual(distribution["Correct"]["color"], "green")
        self.assertEqual(distribution["Wrong"]["color"], "red")

    def test_review_distribution_percents_sum_to_100(self):
        lessons = [self.create_lesson(topic=f"L{i}") for i in range(5)]
        for lesson in lessons[:3]:
            self.create_review(lesson, status=Review.Status.CORRECT)
        for lesson in lessons[3:]:
            self.create_review(lesson, status=Review.Status.WRONG)

        _, context = self.get_dashboard()

        total_percent = sum(item["percent"] for item in context["review_distribution"])
        # Allow ±1 for integer rounding
        self.assertAlmostEqual(total_percent, 100, delta=1)


# ---------------------------------------------------------------------------
# Quick Navigation removed (Stage 4D.2)
# ---------------------------------------------------------------------------

class DashboardQuickNavRemovedTests(DashboardTestBase):
    """
    Verify the Quick Navigation section and context key are gone.
    The sidebar now provides equivalent navigation.
    """

    def test_quick_links_not_in_context(self):
        _, context = self.get_dashboard()
        self.assertNotIn(
            "dashboard_quick_links",
            context,
            "dashboard_quick_links should have been removed from context.",
        )

    def test_quick_navigation_heading_not_rendered(self):
        response, _ = self.get_dashboard()
        self.assertNotContains(response, "Quick Navigation")


# ---------------------------------------------------------------------------
# Sidebar link callables (Stage 4D.2)
# ---------------------------------------------------------------------------

class DashboardSidebarCallableTests(DashboardTestBase):
    """
    Verify the sidebar link callables return the correct admin URLs.
    These are called by Unfold with the request object.
    """

    def test_sidebar_dashboard_link(self):
        from api.dashboard import sidebar_dashboard_link
        result = sidebar_dashboard_link(None)
        self.assertEqual(result, reverse("admin:index"))

    def test_sidebar_lessons_link(self):
        from api.dashboard import sidebar_lessons_link
        result = sidebar_lessons_link(None)
        self.assertEqual(result, reverse("admin:api_lessonpack_changelist"))

    def test_sidebar_reviews_link(self):
        from api.dashboard import sidebar_reviews_link
        result = sidebar_reviews_link(None)
        self.assertEqual(result, reverse("admin:api_review_changelist"))

    def test_sidebar_users_link(self):
        from api.dashboard import sidebar_users_link
        result = sidebar_users_link(None)
        self.assertEqual(result, reverse("admin:auth_user_changelist"))

    def test_sidebar_groups_link(self):
        from api.dashboard import sidebar_groups_link
        result = sidebar_groups_link(None)
        self.assertEqual(result, reverse("admin:auth_group_changelist"))


# ---------------------------------------------------------------------------
# Environment callback (Stage 4D.2)
# ---------------------------------------------------------------------------

class DashboardEnvironmentCallbackTests(DashboardTestBase):
    def test_environment_callback_returns_list_of_two(self):
        from api.dashboard import environment_callback
        result = environment_callback(None)
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 2)

    def test_environment_callback_debug_returns_warning(self):
        from api.dashboard import environment_callback
        from django.test import override_settings

        with override_settings(DEBUG=True):
            label, variant = environment_callback(None)
        self.assertEqual(label, "Development")
        self.assertEqual(variant, "warning")

    def test_environment_callback_production_returns_danger(self):
        from api.dashboard import environment_callback
        from django.test import override_settings

        with override_settings(DEBUG=False):
            label, variant = environment_callback(None)
        self.assertEqual(label, "Production")
        self.assertEqual(variant, "danger")


# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------

class DashboardThemeTests(DashboardTestBase):
    def test_theme_selector_still_exposes_light_dark_and_system(self):
        response, _ = self.get_dashboard()

        self.assertContains(response, "switchTheme('light')")
        self.assertContains(response, "switchTheme('dark')")
        self.assertContains(response, "switchTheme('auto')")
        self.assertContains(response, "adminTheme")


# ---------------------------------------------------------------------------
# TeachBridge branding & Analytics Charts (Trend, Bar, Combining)
# ---------------------------------------------------------------------------

class DashboardBrandingAndChartsTests(DashboardTestBase):
    def test_dashboard_uses_teachbridge_branding(self):
        response, _ = self.get_dashboard()
        self.assertContains(response, "TeachBridge")
        self.assertNotContains(response, "AI Pedagogical Assistant")
        self.assertNotContains(response, "Development")

    def test_empty_database_renders_chart_empty_states(self):
        response, context = self.get_dashboard()
        charts = context["dashboard_charts"]
        self.assertFalse(charts["has_trend_data"])
        self.assertFalse(charts["has_bar_data"])
        self.assertFalse(charts["has_combo_data"])
        self.assertContains(response, "Progress Chart")
        self.assertContains(response, "Subject Bar Chart")
        self.assertContains(response, "Combining Chart")
        self.assertContains(response, "No trend data yet.")
        self.assertContains(response, "No subject data yet.")
        self.assertContains(response, "No combined activity yet.")

    def test_populated_database_renders_all_three_charts(self):
        math_lesson = self.create_lesson(topic="Fractions", subject="Mathematics")
        sci_lesson = self.create_lesson(topic="Water Cycle", subject="Science")
        self.create_review(math_lesson, status=Review.Status.CORRECT)
        self.create_review(sci_lesson, status=Review.Status.WRONG)

        response, context = self.get_dashboard()
        charts = context["dashboard_charts"]

        self.assertTrue(charts["has_trend_data"])
        self.assertTrue(charts["has_bar_data"])
        self.assertTrue(charts["has_combo_data"])
        self.assertEqual(charts["reviews_last_seven_days"], 2)
        self.assertEqual(
            {item["subject"]: item["count"] for item in charts["subject_bars"]},
            {"Mathematics": 1, "Science": 1},
        )
        self.assertContains(response, 'aria-label="Lessons trend chart"')
        self.assertContains(response, 'aria-label="Lessons by subject bar chart"')
        self.assertContains(response, 'aria-label="Lessons and reviews combining chart"')
