"""Dashboard data and navigation callbacks for the Unfold admin index."""

from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.http import urlencode

from .models import LessonPack, Review

RECENT_ACTIVITY_LIMIT = 5


# ---------------------------------------------------------------------------
# Sidebar navigation link callables
# Unfold calls each with (request,) and uses the return value as the href.
# ---------------------------------------------------------------------------

def sidebar_dashboard_link(request):
    return reverse("admin:index")


def sidebar_lessons_link(request):
    return reverse("admin:api_lessonpack_changelist")


def sidebar_reviews_link(request):
    return reverse("admin:api_review_changelist")


def sidebar_users_link(request):
    return reverse("admin:auth_user_changelist")


def sidebar_groups_link(request):
    return reverse("admin:auth_group_changelist")


# ---------------------------------------------------------------------------
# Environment indicator callback
# ---------------------------------------------------------------------------

def environment_callback(request):
    """Return environment label and badge variant for the Unfold header."""
    from django.conf import settings as django_settings
    if django_settings.DEBUG:
        return ["Development", "warning"]
    return ["Production", "danger"]


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _format_datetime(value):
    if not value:
        return "-"
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return date_format(value, "M j, Y H:i")


def _lesson_link(lesson):
    return format_html(
        '<a class="font-medium text-primary-600 hover:text-primary-700 '
        'dark:text-primary-500" href="{}">{}</a>',
        reverse("admin:api_lessonpack_change", args=[lesson.pk]),
        lesson.topic,
    )


def _review_status(value):
    label = dict(Review.Status.choices).get(value, value)
    badge_class = (
        "bg-green-600" if value == Review.Status.CORRECT else "bg-red-600"
    )
    return format_html(
        '<span class="{} inline-flex items-center rounded px-2 py-1 '
        'text-xs font-medium text-white">{}</span>',
        badge_class,
        label,
    )


def _recent_lessons_table(lessons):
    return {
        "headers": ["ID", "Topic", "Subject", "Grade", "Country", "Created"],
        "rows": [
            [
                lesson.pk,
                {"content": _lesson_link(lesson)},
                lesson.subject,
                lesson.grade,
                lesson.country,
                _format_datetime(lesson.created_at),
            ]
            for lesson in lessons
        ],
    }


def _recent_reviews_table(reviews):
    return {
        "headers": ["ID", "Lesson", "Inspector", "Status", "Reviewed"],
        "rows": [
            [
                review.pk,
                {"content": _lesson_link(review.lesson)},
                review.inspector.username if review.inspector else "Anonymous",
                {"content": _review_status(review.status)},
                _format_datetime(review.reviewed_at),
            ]
            for review in reviews
        ],
    }


def _lessons_last_seven_days():
    today = timezone.localdate()
    start_date = today - timedelta(days=6)
    counts = {
        row["day"]: row["total"]
        for row in (
            LessonPack.objects.filter(created_at__date__gte=start_date)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(total=Count("id"))
        )
    }

    days = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        days.append(
            {
                "label": date_format(day, "D"),
                "date_label": date_format(day, "M j"),
                "count": counts.get(day, 0),
            }
        )

    max_count = max((day["count"] for day in days), default=0)
    for day in days:
        day["percent"] = round(day["count"] / max_count * 100) if max_count else 0

    return days, sum(day["count"] for day in days)


def _review_distribution(total_reviews, correct_reviews, wrong_reviews):
    """
    Return distribution data for the review quality panel.
    Returns an empty list when there are no reviews so the template
    can show the empty state safely without division-by-zero risk.
    """
    if not total_reviews:
        return []

    correct_percent = round(correct_reviews / total_reviews * 100)
    wrong_percent = 100 - correct_percent

    return [
        {
            "title": "Correct",
            "count": correct_reviews,
            "percent": correct_percent,
            "color": "green",
        },
        {
            "title": "Wrong",
            "count": wrong_reviews,
            "percent": wrong_percent,
            "color": "red",
        },
    ]


# ---------------------------------------------------------------------------
# KPI card definitions with per-card accent colors
# ---------------------------------------------------------------------------

def _status_filter_href(changelist, status):
    """Build an admin changelist URL filtered by a canonical review status."""
    return f"{changelist}?{urlencode({'status__exact': status})}"


def _build_stats(
    total_lesson_packs,
    total_reviews,
    correct_reviews,
    wrong_reviews,
    lesson_changelist,
    review_changelist,
):
    return [
        {
            "title": "Total Lessons",
            "value": total_lesson_packs,
            "icon": "menu_book",
            "description": "Generated lesson packs",
            "href": lesson_changelist,
            # icon badge: navy/primary accent
            "icon_bg": "bg-primary-600 dark:bg-primary-500",
            "icon_border": "border-primary-700 dark:border-primary-500",
        },
        {
            "title": "Total Reviews",
            "value": total_reviews,
            "icon": "rate_review",
            "description": "Inspector reviews submitted",
            "href": review_changelist,
            # icon badge: neutral blue
            "icon_bg": "bg-blue-600 dark:bg-blue-500",
            "icon_border": "border-blue-700 dark:border-blue-500",
        },
        {
            "title": "Correct Reviews",
            "value": correct_reviews,
            "icon": "check_circle",
            "description": "Reviews marked correct",
            "href": _status_filter_href(review_changelist, Review.Status.CORRECT),
            # icon badge: success green
            "icon_bg": "bg-green-600 dark:bg-green-500",
            "icon_border": "border-green-700 dark:border-green-500",
        },
        {
            "title": "Wrong Reviews",
            "value": wrong_reviews,
            "icon": "cancel",
            "description": "Reviews marked wrong",
            "href": _status_filter_href(review_changelist, Review.Status.WRONG),
            # icon badge: warning red
            "icon_bg": "bg-red-600 dark:bg-red-500",
            "icon_border": "border-red-700 dark:border-red-500",
        },
    ]


# ---------------------------------------------------------------------------
# Main dashboard callback
# ---------------------------------------------------------------------------

def dashboard_callback(request, context):
    lesson_changelist = reverse("admin:api_lessonpack_changelist")
    review_changelist = reverse("admin:api_review_changelist")

    total_lesson_packs = LessonPack.objects.count()
    total_reviews = Review.objects.count()
    correct_reviews = Review.objects.filter(status=Review.Status.CORRECT).count()
    wrong_reviews = Review.objects.filter(status=Review.Status.WRONG).count()

    recent_lessons = list(
        LessonPack.objects.order_by("-created_at")[:RECENT_ACTIVITY_LIMIT]
    )
    recent_reviews = list(
        Review.objects.select_related("lesson", "inspector").order_by(
            "-reviewed_at"
        )[:RECENT_ACTIVITY_LIMIT]
    )

    lessons_by_day, lessons_last_seven_days = _lessons_last_seven_days()
    review_distribution = _review_distribution(
        total_reviews, correct_reviews, wrong_reviews
    )

    context.update(
        {
            "total_lesson_packs": total_lesson_packs,
            "total_reviews": total_reviews,
            "correct_reviews": correct_reviews,
            "wrong_reviews": wrong_reviews,
            "lesson_changelist": lesson_changelist,
            "review_changelist": review_changelist,
            "dashboard_stats": _build_stats(
                total_lesson_packs,
                total_reviews,
                correct_reviews,
                wrong_reviews,
                lesson_changelist,
                review_changelist,
            ),
            "recent_lessons": recent_lessons,
            "recent_reviews": recent_reviews,
            "recent_lessons_table": _recent_lessons_table(recent_lessons),
            "recent_reviews_table": _recent_reviews_table(recent_reviews),
            "lessons_by_day": lessons_by_day,
            "lessons_last_seven_days": lessons_last_seven_days,
            "review_distribution": review_distribution,
            # Quick navigation removed — sidebar provides equivalent navigation.
        }
    )

    return context
