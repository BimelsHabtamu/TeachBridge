from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from .models import LessonPack, Review


class ReviewInline(TabularInline):
    """Show reviews directly inside the LessonPack admin detail page."""
    model = Review
    extra = 0
    readonly_fields = ("reviewed_at",)
    fields = ("inspector", "status", "note", "reviewed_at")


@admin.register(LessonPack)
class LessonPackAdmin(ModelAdmin):
    list_display = ("id", "subject", "grade", "topic", "country", "language", "created_at")
    list_filter = ("country", "subject", "language")
    search_fields = ("topic", "subject", "country")
    readonly_fields = ("created_at", "updated_at")
    inlines = [ReviewInline]


@admin.register(Review)
class ReviewAdmin(ModelAdmin):
    list_display = ("id", "lesson", "inspector", "status", "reviewed_at")
    list_filter = ("status",)
    search_fields = ("lesson__topic", "inspector__username", "note")
    readonly_fields = ("reviewed_at",)
