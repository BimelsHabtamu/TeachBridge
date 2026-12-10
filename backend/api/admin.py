import json

from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin, GroupAdmin as DjangoGroupAdmin
from django.contrib.auth.models import User, Group
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline
from unfold.widgets import UnfoldAdminSelectWidget, UnfoldAdminTextInputWidget

from .countries import (
    COUNTRIES,
    COUNTRY_NAMES,
    SUPPORTED_LANGUAGES,
    get_country_flag,
    get_grades_for_country,
)
from .models import LessonPack, Review

OTHER_OPTION = "__other__"


def _flag_emoji_to_iso(flag: str) -> str:
    """Convert a regional-indicator flag emoji to its lowercase ISO alpha-2 code."""
    if not flag:
        return ""
    chars = [c for c in flag.strip() if 0x1F1E6 <= ord(c) <= 0x1F1FF]
    if len(chars) == 2:
        return "".join(chr(65 + ord(c) - 0x1F1E6) for c in chars).lower()
    return ""


class CountrySelect2Widget(forms.Select):
    """Select2-enabled country dropdown supporting SVG flags and 'Other'."""

    def __init__(self, attrs=None, choices=()):
        attrs = attrs or {}
        attrs["data-theme"] = "admin-autocomplete"
        existing_cls = attrs.get("class", "")
        attrs["class"] = f"yia-country-select {existing_cls}".strip()
        super().__init__(attrs, choices)


class LessonPackAdminForm(forms.ModelForm):
    """
    Admin form for LessonPack providing dropdowns for Country (with flags),
    Grade, and Language, plus an 'Other' option that reveals a blank text
    field for custom entries.
    """

    country = forms.ChoiceField(
        label="Country",
        choices=(),
        widget=CountrySelect2Widget(),
    )
    custom_country = forms.CharField(
        label="Other country",
        max_length=100,
        required=False,
        help_text="Write your own country if it is not listed above.",
        widget=UnfoldAdminTextInputWidget(
            attrs={"placeholder": "Write your own country..."}
        ),
    )
    grade = forms.ChoiceField(
        label="Grade",
        choices=(),
        widget=UnfoldAdminSelectWidget(attrs={"class": "yia-grade-select"}),
    )
    custom_grade = forms.CharField(
        label="Other grade",
        max_length=50,
        required=False,
        help_text="Write your own grade if it is not listed above.",
        widget=UnfoldAdminTextInputWidget(
            attrs={"placeholder": "Write your own grade..."}
        ),
    )
    language = forms.ChoiceField(
        label="Language",
        choices=(),
        widget=UnfoldAdminSelectWidget(attrs={"class": "yia-language-select"}),
    )
    custom_language = forms.CharField(
        label="Other language",
        max_length=100,
        required=False,
        help_text="Write your own language if it is not listed above.",
        widget=UnfoldAdminTextInputWidget(
            attrs={"placeholder": "Write your own language..."}
        ),
    )

    class Meta:
        model = LessonPack
        fields = "__all__"

    class Media:
        extra = "" if settings.DEBUG else ".min"
        js = (
            f"admin/js/vendor/jquery/jquery{extra}.js",
            "admin/js/vendor/select2/select2.full.js",
            "admin/js/jquery.init.js",
            "api/js/lessonpack_admin.js",
        )
        css = {
            "screen": (
                "admin/css/vendor/select2/select2.css",
                "admin/css/autocomplete.css",
                "api/css/lessonpack_admin.css",
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Fixed grade list: Grade 1 – Grade 12, then Other
        STANDARD_GRADES = [f"Grade {i}" for i in range(1, 13)]

        country_choices = [("", "--------- Select country ---------")]
        for name in COUNTRY_NAMES:
            emoji = get_country_flag(name)
            label = f"{emoji} {name}" if emoji else name
            country_choices.append((name, label))
        country_choices.append((OTHER_OPTION, "Other (Write your own)"))
        self.fields["country"].choices = country_choices

        grade_choices = [("", "--------- Select grade ---------")]
        grade_choices.extend((g, g) for g in STANDARD_GRADES)
        grade_choices.append((OTHER_OPTION, "Other (Write your own)"))
        self.fields["grade"].choices = grade_choices

        language_choices = [("", "--------- Select language ---------")]
        language_choices.extend((lang, lang) for lang in SUPPORTED_LANGUAGES)
        language_choices.append((OTHER_OPTION, "Other (Write your own)"))
        self.fields["language"].choices = language_choices

        # Pass lookup maps to client-side script
        country_widget = self.fields["country"].widget
        country_widget.attrs["data-other-value"] = OTHER_OPTION
        country_widget.attrs["data-country-grades"] = json.dumps(
            {name: data["grades"] for name, data in COUNTRIES.items()}
        )
        country_widget.attrs["data-all-grades"] = json.dumps(STANDARD_GRADES)
        country_widget.attrs["data-country-codes"] = json.dumps(
            {name: _flag_emoji_to_iso(data.get("flag", "")) for name, data in COUNTRIES.items()}
        )

        # Populate dropdown + custom text inputs when editing an existing LessonPack
        if self.instance and self.instance.pk and not self.is_bound:
            existing_country = (self.instance.country or "").strip()
            if existing_country in COUNTRIES:
                self.initial["country"] = existing_country
            elif existing_country:
                self.initial["country"] = OTHER_OPTION
                self.initial["custom_country"] = existing_country

            existing_grade = (self.instance.grade or "").strip()
            if existing_grade in STANDARD_GRADES:
                self.initial["grade"] = existing_grade
            elif existing_grade:
                self.initial["grade"] = OTHER_OPTION
                self.initial["custom_grade"] = existing_grade

            existing_language = (self.instance.language or "").strip()
            if existing_language in SUPPORTED_LANGUAGES:
                self.initial["language"] = existing_language
            elif existing_language:
                self.initial["language"] = OTHER_OPTION
                self.initial["custom_language"] = existing_language

    def _resolve_other_choice(self, cleaned_data, field_name, custom_field_name, label):
        selected = cleaned_data.get(field_name, "")
        if selected == OTHER_OPTION:
            custom_value = (cleaned_data.get(custom_field_name) or "").strip()
            if not custom_value:
                self.add_error(
                    custom_field_name,
                    f"Please write your own {label}.",
                )
            else:
                cleaned_data[field_name] = custom_value
        return cleaned_data

    def clean(self):
        cleaned_data = super().clean()
        self._resolve_other_choice(cleaned_data, "country", "custom_country", "country")
        self._resolve_other_choice(cleaned_data, "grade", "custom_grade", "grade")
        self._resolve_other_choice(cleaned_data, "language", "custom_language", "language")
        return cleaned_data


class ReviewInline(TabularInline):
    """Show reviews directly inside the LessonPack admin detail page."""
    model = Review
    extra = 0
    readonly_fields = ("reviewed_at",)
    fields = ("inspector", "status", "note", "reviewed_at")


@admin.register(LessonPack)
class LessonPackAdmin(ModelAdmin):
    form = LessonPackAdminForm
    list_display = ("id", "subject", "grade", "topic", "country_display", "language", "created_at")
    list_filter = ("country", "subject", "language")
    search_fields = ("topic", "subject", "country")
    readonly_fields = ("created_at", "updated_at")
    inlines = [ReviewInline]

    @admin.display(description="Country", ordering="country")
    def country_display(self, obj):
        country = (obj.country or "").strip()
        if not country:
            return "—"
        iso = _flag_emoji_to_iso(get_country_flag(country))
        if iso:
            return format_html(
                '<span class="yia-flag-option">'
                '<img class="yia-flag-svg" src="https://flagcdn.com/w40/{}.png" '
                'alt="{} flag" onerror="this.style.display=\'none\'">'
                '<span>{}</span></span>',
                iso,
                country,
                country,
            )
        return country

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        custom_after = {
            "country": "custom_country",
            "grade": "custom_grade",
            "language": "custom_language",
        }
        custom_names = set(custom_after.values())
        ordered = []
        for name in fields:
            if name in custom_names:
                continue
            ordered.append(name)
            custom_name = custom_after.get(name)
            if custom_name and custom_name in fields:
                ordered.append(custom_name)
        return ordered


@admin.register(Review)
class ReviewAdmin(ModelAdmin):
    list_display = ("id", "lesson", "inspector", "status", "reviewed_at")
    list_filter = ("status",)
    search_fields = ("lesson__topic", "inspector__username", "note")
    readonly_fields = ("reviewed_at",)


# ---------------------------------------------------------------------------
# Re-register User and Group with Unfold's ModelAdmin so the action bar
# renders a "Run" button (same as Lesson Packs).
# ---------------------------------------------------------------------------
admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UnfoldUserAdmin(ModelAdmin, DjangoUserAdmin):
    """User admin with Unfold styling — adds the Run button to the action bar."""
    pass


@admin.register(Group)
class UnfoldGroupAdmin(ModelAdmin, DjangoGroupAdmin):
    """Group admin with Unfold styling."""
    pass
