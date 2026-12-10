"""Dashboard data and navigation callbacks for the Unfold admin index."""

from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import escape, format_html
from django.utils.http import urlencode
from django.utils.safestring import mark_safe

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


def _reviews_last_seven_days():
    """Return daily review counts matching the 7-day lesson window."""
    today = timezone.localdate()
    start_date = today - timedelta(days=6)
    counts = {
        row["day"]: row["total"]
        for row in (
            Review.objects.filter(reviewed_at__date__gte=start_date)
            .annotate(day=TruncDate("reviewed_at"))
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
    return days, sum(day["count"] for day in days)


def _render_trend_chart_svg(lessons_by_day):
    """Render an SVG line/area chart of lessons generated over the last 7 days."""
    w, h = 340, 170
    pad_l, pad_r, pad_t, pad_b = 30, 14, 20, 26
    cw = w - pad_l - pad_r
    ch = h - pad_t - pad_b
    max_val = max([d["count"] for d in lessons_by_day] + [1])

    pts = []
    n = len(lessons_by_day)
    for idx, day in enumerate(lessons_by_day):
        x = pad_l + (idx / (n - 1) * cw if n > 1 else cw / 2)
        y = pad_t + ch - (day["count"] / max_val) * ch
        pts.append((x, y, day["count"], day["label"]))

    line_d = " ".join(
        f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y, _, _) in enumerate(pts)
    )
    area_d = (
        f"{line_d} L{pts[-1][0]:.1f},{pad_t + ch:.1f} L{pts[0][0]:.1f},{pad_t + ch:.1f} Z"
    )

    grid_parts = []
    for ratio in (0, 0.5, 1):
        y = pad_t + ch - ratio * ch
        tick = round(ratio * max_val)
        grid_parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" '
            f'stroke="currentColor" stroke-opacity="0.16" stroke-dasharray="3 3"/>'
            f'<text x="{pad_l - 6}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-size="10" fill="currentColor">{tick}</text>'
        )

    dot_parts = []
    for x, y, count, label in pts:
        dot_parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#0ea5e9" stroke="#ffffff" stroke-width="1.5"/>'
            f'<text class="fill-base-900 dark:fill-base-100" x="{x:.1f}" y="{max(11.0, y - 8):.1f}" '
            f'text-anchor="middle" font-size="10" font-weight="700">{count}</text>'
            f'<text x="{x:.1f}" y="{h - 6}" text-anchor="middle" font-size="10" fill="currentColor">'
            f'{escape(label)}</text>'
        )

    svg = (
        f'<svg class="w-full h-auto block text-base-500 dark:text-base-400" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="Lessons trend chart">'
        f'<defs><linearGradient id="tbAdminArea" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="#38bdf8" stop-opacity="0.38"/>'
        f'<stop offset="100%" stop-color="#38bdf8" stop-opacity="0.02"/>'
        f'</linearGradient></defs>'
        f'{"".join(grid_parts)}'
        f'<path d="{area_d}" fill="url(#tbAdminArea)"/>'
        f'<path d="{line_d}" fill="none" stroke="#0ea5e9" stroke-width="2.5" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f'{"".join(dot_parts)}</svg>'
    )
    return mark_safe(svg)


def _render_bar_chart_svg(subject_bars):
    """Render an SVG vertical bar chart of lessons by subject."""
    w, h = 340, 170
    pad_l, pad_r, pad_t, pad_b = 30, 10, 20, 26
    cw = w - pad_l - pad_r
    ch = h - pad_t - pad_b
    max_val = max([item["count"] for item in subject_bars] + [1])
    step = cw / len(subject_bars)
    bar_w = min(28.0, step * 0.56)
    palette = ("#2563eb", "#10b981", "#8b5cf6", "#f59e0b", "#06b6d4", "#ef4444")

    grid_parts = []
    for ratio in (0, 0.5, 1):
        y = pad_t + ch - ratio * ch
        tick = round(ratio * max_val)
        grid_parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" '
            f'stroke="currentColor" stroke-opacity="0.16" stroke-dasharray="3 3"/>'
            f'<text x="{pad_l - 6}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-size="10" fill="currentColor">{tick}</text>'
        )

    bar_parts = []
    for idx, item in enumerate(subject_bars):
        bh = (item["count"] / max_val) * ch
        x = pad_l + idx * step + (step - bar_w) / 2
        y = pad_t + ch - bh
        cx = x + bar_w / 2
        color = palette[idx % len(palette)]
        short_label = item["subject"][:7]
        bar_parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{max(3.0, bh):.1f}" '
            f'rx="5" fill="{color}"/>'
            f'<text class="fill-base-900 dark:fill-base-100" x="{cx:.1f}" y="{max(11.0, y - 5):.1f}" '
            f'text-anchor="middle" font-size="10" font-weight="700">{item["count"]}</text>'
            f'<text x="{cx:.1f}" y="{h - 6}" text-anchor="middle" font-size="10" fill="currentColor">'
            f'{escape(short_label)}</text>'
        )

    svg = (
        f'<svg class="w-full h-auto block text-base-500 dark:text-base-400" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="Lessons by subject bar chart">'
        f'{"".join(grid_parts)}{"".join(bar_parts)}</svg>'
    )
    return mark_safe(svg)


def _render_combining_chart_svg(lessons_by_day, reviews_by_day):
    """Render an SVG combining chart: lesson bars + review overlay line over 7 days."""
    w, h = 340, 170
    pad_l, pad_r, pad_t, pad_b = 28, 28, 20, 26
    cw = w - pad_l - pad_r
    ch = h - pad_t - pad_b
    n = len(lessons_by_day)
    step = cw / n
    bar_w = min(22.0, step * 0.5)

    max_lessons = max([d["count"] for d in lessons_by_day] + [1])
    max_reviews = max([d["count"] for d in reviews_by_day] + [1])

    grid_parts = []
    for ratio in (0, 0.5, 1):
        y = pad_t + ch - ratio * ch
        left_tick = round(ratio * max_lessons)
        right_tick = round(ratio * max_reviews)
        grid_parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" '
            f'stroke="currentColor" stroke-opacity="0.16" stroke-dasharray="3 3"/>'
            f'<text x="{pad_l - 5}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-size="10" fill="currentColor">{left_tick}</text>'
            f'<text x="{w - pad_r + 5}" y="{y + 3:.1f}" text-anchor="start" '
            f'font-size="10" fill="currentColor">{right_tick}</text>'
        )

    bar_parts = []
    line_pts = []
    for idx, day in enumerate(lessons_by_day):
        rev_count = reviews_by_day[idx]["count"] if idx < len(reviews_by_day) else 0
        bh = (day["count"] / max_lessons) * ch
        x = pad_l + idx * step + (step - bar_w) / 2
        y_bar = pad_t + ch - bh
        cx = pad_l + idx * step + step / 2
        y_line = pad_t + ch - (rev_count / max_reviews) * ch

        bar_parts.append(
            f'<rect x="{x:.1f}" y="{y_bar:.1f}" width="{bar_w:.1f}" height="{max(3.0, bh):.1f}" '
            f'rx="4" fill="#2563eb" fill-opacity="0.78"/>'
            f'<text x="{cx:.1f}" y="{h - 6}" text-anchor="middle" font-size="10" fill="currentColor">'
            f'{escape(day["label"])}</text>'
        )
        line_pts.append((cx, y_line, rev_count))

    line_d = " ".join(
        f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y, _) in enumerate(line_pts)
    )
    dot_parts = [
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#f59e0b" stroke="#ffffff" stroke-width="1.5"/>'
        f'<text class="fill-base-900 dark:fill-base-100" x="{x:.1f}" y="{max(11.0, y - 7):.1f}" '
        f'text-anchor="middle" font-size="10" font-weight="700">{cnt}</text>'
        for x, y, cnt in line_pts
    ]

    svg = (
        f'<svg class="w-full h-auto block text-base-500 dark:text-base-400" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="Lessons and reviews combining chart">'
        f'{"".join(grid_parts)}{"".join(bar_parts)}'
        f'<path d="{line_d}" fill="none" stroke="#f59e0b" stroke-width="2.5" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f'{"".join(dot_parts)}</svg>'
    )
    return mark_safe(svg)


def _build_charts_data(lessons_by_day, lessons_last_seven_days):
    """Build Chart, Bar Chart, and Combining Chart payloads from live DB rows."""
    subject_bars = [
        {"subject": row["subject"], "count": row["total"]}
        for row in (
            LessonPack.objects.values("subject")
            .annotate(total=Count("id"))
            .order_by("-total", "subject")[:6]
        )
    ]
    reviews_by_day, reviews_last_seven_days = _reviews_last_seven_days()

    has_trend_data = lessons_last_seven_days > 0
    has_bar_data = len(subject_bars) > 0
    has_combo_data = lessons_last_seven_days > 0 or reviews_last_seven_days > 0

    return {
        "has_trend_data": has_trend_data,
        "has_bar_data": has_bar_data,
        "has_combo_data": has_combo_data,
        "subject_bars": subject_bars,
        "reviews_by_day": reviews_by_day,
        "reviews_last_seven_days": reviews_last_seven_days,
        "trend_svg": _render_trend_chart_svg(lessons_by_day) if has_trend_data else "",
        "bar_svg": _render_bar_chart_svg(subject_bars) if has_bar_data else "",
        "combo_svg": (
            _render_combining_chart_svg(lessons_by_day, reviews_by_day)
            if has_combo_data
            else ""
        ),
    }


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
    dashboard_charts = _build_charts_data(lessons_by_day, lessons_last_seven_days)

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
            "dashboard_charts": dashboard_charts,
            # Quick navigation removed — sidebar provides equivalent navigation.
        }
    )

    return context
