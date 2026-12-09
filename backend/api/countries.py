"""
Static reference data for TeachBridge:
  - Supported African countries
  - Per-country grade systems
  - Supported instruction languages

Used by the form-data endpoint GET /api/meta/ and by input validation.
"""

# ---------------------------------------------------------------------------
# Supported languages (instruction languages)
# ---------------------------------------------------------------------------
SUPPORTED_LANGUAGES = ["English", "Amharic", "French"]

# ---------------------------------------------------------------------------
# Countries and their grade systems
# ---------------------------------------------------------------------------
COUNTRIES: dict[str, dict] = {
    "Kenya": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9",
        ],
        "languages": ["English"],
    },
    "Ethiopia": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["English", "Amharic"],
    },
    "Nigeria": {
        "grades": [
            "Primary 1", "Primary 2", "Primary 3", "Primary 4", "Primary 5", "Primary 6",
            "JSS 1", "JSS 2", "JSS 3",
            "SS 1", "SS 2", "SS 3",
        ],
        "languages": ["English"],
    },
    "Ghana": {
        "grades": [
            "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6",
            "JHS 1", "JHS 2", "JHS 3",
        ],
        "languages": ["English"],
    },
    "Tanzania": {
        "grades": [
            "Standard 1", "Standard 2", "Standard 3", "Standard 4",
            "Standard 5", "Standard 6", "Standard 7",
            "Form 1", "Form 2", "Form 3", "Form 4",
        ],
        "languages": ["English"],
    },
    "Uganda": {
        "grades": [
            "Primary 1", "Primary 2", "Primary 3", "Primary 4",
            "Primary 5", "Primary 6", "Primary 7",
            "Senior 1", "Senior 2", "Senior 3", "Senior 4",
        ],
        "languages": ["English"],
    },
    "Cameroon": {
        "grades": [
            "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6",
            "Form 1", "Form 2", "Form 3", "Form 4", "Form 5",
        ],
        "languages": ["English", "French"],
    },
    "Senegal": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
    },
    "Rwanda": {
        "grades": [
            "P1", "P2", "P3", "P4", "P5", "P6",
            "S1", "S2", "S3", "S4", "S5", "S6",
        ],
        "languages": ["English", "French"],
    },
    "South Africa": {
        "grades": [
            "Grade R",
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["English"],
    },
}

COUNTRY_NAMES: list[str] = sorted(COUNTRIES.keys())

# ISO 3166-1 alpha-2 codes and Unicode flag emojis for each supported country.
COUNTRY_FLAGS: dict[str, dict[str, str]] = {
    "Cameroon": {"code": "CM", "emoji": "🇨🇲"},
    "Ethiopia": {"code": "ET", "emoji": "🇪🇹"},
    "Ghana": {"code": "GH", "emoji": "🇬🇭"},
    "Kenya": {"code": "KE", "emoji": "🇰🇪"},
    "Nigeria": {"code": "NG", "emoji": "🇳🇬"},
    "Rwanda": {"code": "RW", "emoji": "🇷🇼"},
    "Senegal": {"code": "SN", "emoji": "🇸🇳"},
    "South Africa": {"code": "ZA", "emoji": "🇿🇦"},
    "Tanzania": {"code": "TZ", "emoji": "🇹🇿"},
    "Uganda": {"code": "UG", "emoji": "🇺🇬"},
}


def get_country_code(country: str) -> str:
    """Return the ISO alpha-2 code for a supported country, or empty string."""
    return COUNTRY_FLAGS.get(country, {}).get("code", "")


def get_country_flag_emoji(country: str) -> str:
    """Return the flag emoji for a supported country, or empty string."""
    return COUNTRY_FLAGS.get(country, {}).get("emoji", "")


def get_all_grades() -> list[str]:
    """Return deduplicated list of all grades across supported countries."""
    seen: set[str] = set()
    grades: list[str] = []
    for name in COUNTRY_NAMES:
        for grade in COUNTRIES[name]["grades"]:
            if grade not in seen:
                seen.add(grade)
                grades.append(grade)
    return grades


def get_grades_for_country(country: str) -> list[str]:
    """Return the grade list for a country, or an empty list if unknown."""
    return COUNTRIES.get(country, {}).get("grades", [])


def get_languages_for_country(country: str) -> list[str]:
    """Return supported languages for a country, defaulting to English."""
    return COUNTRIES.get(country, {}).get("languages", ["English"])


def validate_country(country: str) -> bool:
    return country in COUNTRIES


def validate_language(language: str) -> bool:
    return language in SUPPORTED_LANGUAGES
