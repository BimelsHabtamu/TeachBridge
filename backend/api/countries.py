"""
Static reference data for TeachBridge:
  - Supported African countries (54 AU member states + major territories)
  - Per-country grade systems
  - Supported instruction languages

Used by GET /api/meta/ and by input validation.
"""

# ---------------------------------------------------------------------------
# Fixed grade list — always Grade 1 through Grade 12.
# Country-specific grade systems exist on each country entry but the
# frontend and generation endpoint always use this fixed list.
# ---------------------------------------------------------------------------
FIXED_GRADES = [f"Grade {i}" for i in range(1, 13)]

# ---------------------------------------------------------------------------
# Supported instruction languages
# ---------------------------------------------------------------------------
SUPPORTED_LANGUAGES = [
    "English", "Amharic", "French", "Arabic", "Portuguese",
    "Swahili", "Hausa", "Yoruba", "Igbo", "Somali",
    "Tigrinya", "Oromo", "Malagasy", "Shona", "Zulu",
    "Afrikaans", "Xhosa", "Twi", "Wolof",
]

# ---------------------------------------------------------------------------
# Countries and their grade systems
# ---------------------------------------------------------------------------
COUNTRIES: dict[str, dict] = {
    # --- East Africa ---
    "Ethiopia": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["English", "Amharic", "Oromo", "Tigrinya"],
        "flag": "🇪🇹",
    },
    "Kenya": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9",
        ],
        "languages": ["English", "Swahili"],
        "flag": "🇰🇪",
    },
    "Tanzania": {
        "grades": [
            "Standard 1", "Standard 2", "Standard 3", "Standard 4",
            "Standard 5", "Standard 6", "Standard 7",
            "Form 1", "Form 2", "Form 3", "Form 4",
        ],
        "languages": ["English", "Swahili"],
        "flag": "🇹🇿",
    },
    "Uganda": {
        "grades": [
            "Primary 1", "Primary 2", "Primary 3", "Primary 4",
            "Primary 5", "Primary 6", "Primary 7",
            "Senior 1", "Senior 2", "Senior 3", "Senior 4",
        ],
        "languages": ["English", "Swahili"],
        "flag": "🇺🇬",
    },
    "Rwanda": {
        "grades": [
            "P1", "P2", "P3", "P4", "P5", "P6",
            "S1", "S2", "S3", "S4", "S5", "S6",
        ],
        "languages": ["English", "French", "Swahili"],
        "flag": "🇷🇼",
    },
    "Burundi": {
        "grades": [
            "1ère", "2ème", "3ème", "4ème", "5ème", "6ème",
            "7ème", "8ème", "9ème", "10ème", "11ème",
        ],
        "languages": ["French"],
        "flag": "🇧🇮",
    },
    "Somalia": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["Somali", "Arabic"],
        "flag": "🇸🇴",
    },
    "Eritrea": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5",
            "Grade 6", "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11",
        ],
        "languages": ["English", "Tigrinya", "Arabic"],
        "flag": "🇪🇷",
    },
    "Djibouti": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French", "Arabic"],
        "flag": "🇩🇯",
    },

    # --- West Africa ---
    "Nigeria": {
        "grades": [
            "Primary 1", "Primary 2", "Primary 3", "Primary 4", "Primary 5", "Primary 6",
            "JSS 1", "JSS 2", "JSS 3",
            "SS 1", "SS 2", "SS 3",
        ],
        "languages": ["English", "Hausa", "Yoruba", "Igbo"],
        "flag": "🇳🇬",
    },
    "Ghana": {
        "grades": [
            "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6",
            "JHS 1", "JHS 2", "JHS 3",
        ],
        "languages": ["English", "Twi"],
        "flag": "🇬🇭",
    },
    "Senegal": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French", "Wolof"],
        "flag": "🇸🇳",
    },
    "Côte d'Ivoire": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇨🇮",
    },
    "Mali": {
        "grades": [
            "1ère AF", "2ème AF", "3ème AF", "4ème AF", "5ème AF", "6ème AF",
            "7ème AF", "8ème AF", "9ème AF",
        ],
        "languages": ["French"],
        "flag": "🇲🇱",
    },
    "Burkina Faso": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇧🇫",
    },
    "Guinea": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["French"],
        "flag": "🇬🇳",
    },
    "Guinea-Bissau": {
        "grades": [
            "1ª", "2ª", "3ª", "4ª", "5ª", "6ª",
            "7ª", "8ª", "9ª",
        ],
        "languages": ["Portuguese"],
        "flag": "🇬🇼",
    },
    "Sierra Leone": {
        "grades": [
            "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6",
            "JSS 1", "JSS 2", "JSS 3",
            "SSS 1", "SSS 2", "SSS 3",
        ],
        "languages": ["English"],
        "flag": "🇸🇱",
    },
    "Liberia": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["English"],
        "flag": "🇱🇷",
    },
    "Gambia": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9",
        ],
        "languages": ["English"],
        "flag": "🇬🇲",
    },
    "Cape Verde": {
        "grades": [
            "1º", "2º", "3º", "4º", "5º", "6º",
            "7º", "8º", "9º",
        ],
        "languages": ["Portuguese"],
        "flag": "🇨🇻",
    },
    "Togo": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇹🇬",
    },
    "Benin": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇧🇯",
    },
    "Niger": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇳🇪",
    },
    "Mauritania": {
        "grades": [
            "1ère", "2ème", "3ème", "4ème", "5ème", "6ème",
            "7ème", "8ème", "9ème", "10ème",
        ],
        "languages": ["Arabic", "French"],
        "flag": "🇲🇷",
    },

    # --- Central Africa ---
    "Cameroon": {
        "grades": [
            "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6",
            "Form 1", "Form 2", "Form 3", "Form 4", "Form 5",
        ],
        "languages": ["English", "French"],
        "flag": "🇨🇲",
    },
    "DR Congo": {
        "grades": [
            "1ère", "2ème", "3ème", "4ème", "5ème", "6ème",
            "7ème", "8ème", "9ème", "10ème", "11ème", "12ème",
        ],
        "languages": ["French"],
        "flag": "🇨🇩",
    },
    "Republic of Congo": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇨🇬",
    },
    "Central African Republic": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇨🇫",
    },
    "Chad": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French", "Arabic"],
        "flag": "🇹🇩",
    },
    "Gabon": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French"],
        "flag": "🇬🇦",
    },
    "Equatorial Guinea": {
        "grades": [
            "1º", "2º", "3º", "4º", "5º", "6º",
            "1º ESO", "2º ESO", "3º ESO", "4º ESO",
        ],
        "languages": ["French", "Portuguese"],
        "flag": "🇬🇶",
    },
    "São Tomé and Príncipe": {
        "grades": [
            "1ª", "2ª", "3ª", "4ª", "5ª", "6ª",
            "7ª", "8ª", "9ª",
        ],
        "languages": ["Portuguese"],
        "flag": "🇸🇹",
    },

    # --- Southern Africa ---
    "South Africa": {
        "grades": [
            "Grade R",
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["English", "Zulu", "Xhosa", "Afrikaans"],
        "flag": "🇿🇦",
    },
    "Zimbabwe": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Form 1", "Form 2", "Form 3", "Form 4", "Form 5", "Form 6",
        ],
        "languages": ["English", "Shona"],
        "flag": "🇿🇼",
    },
    "Zambia": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["English"],
        "flag": "🇿🇲",
    },
    "Mozambique": {
        "grades": [
            "1ª", "2ª", "3ª", "4ª", "5ª", "6ª", "7ª",
            "8ª", "9ª", "10ª", "11ª", "12ª",
        ],
        "languages": ["Portuguese"],
        "flag": "🇲🇿",
    },
    "Angola": {
        "grades": [
            "1ª", "2ª", "3ª", "4ª", "5ª", "6ª",
            "7ª", "8ª", "9ª",
        ],
        "languages": ["Portuguese"],
        "flag": "🇦🇴",
    },
    "Malawi": {
        "grades": [
            "Standard 1", "Standard 2", "Standard 3", "Standard 4",
            "Standard 5", "Standard 6", "Standard 7", "Standard 8",
            "Form 1", "Form 2", "Form 3", "Form 4",
        ],
        "languages": ["English"],
        "flag": "🇲🇼",
    },
    "Botswana": {
        "grades": [
            "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6", "Class 7",
            "Form 1", "Form 2", "Form 3", "Form 4", "Form 5",
        ],
        "languages": ["English"],
        "flag": "🇧🇼",
    },
    "Namibia": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["English", "Afrikaans"],
        "flag": "🇳🇦",
    },
    "Lesotho": {
        "grades": [
            "Class A", "Class B", "Class C", "Class D", "Class E",
            "Form A", "Form B", "Form C", "Form D", "Form E",
        ],
        "languages": ["English"],
        "flag": "🇱🇸",
    },
    "Eswatini": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6", "Grade 7",
            "Form 1", "Form 2", "Form 3", "Form 4", "Form 5",
        ],
        "languages": ["English"],
        "flag": "🇸🇿",
    },
    "Madagascar": {
        "grades": [
            "CP1", "CP2", "CE", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["Malagasy", "French"],
        "flag": "🇲🇬",
    },

    # --- North Africa ---
    "Egypt": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["Arabic", "English"],
        "flag": "🇪🇬",
    },
    "Sudan": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11",
        ],
        "languages": ["Arabic", "English"],
        "flag": "🇸🇩",
    },
    "South Sudan": {
        "grades": [
            "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8",
            "S1", "S2", "S3", "S4",
        ],
        "languages": ["English"],
        "flag": "🇸🇸",
    },
    "Libya": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        ],
        "languages": ["Arabic"],
        "flag": "🇱🇾",
    },
    "Tunisia": {
        "grades": [
            "1ère", "2ème", "3ème", "4ème", "5ème", "6ème",
            "7ème", "8ème", "9ème",
        ],
        "languages": ["Arabic", "French"],
        "flag": "🇹🇳",
    },
    "Algeria": {
        "grades": [
            "1ère AP", "2ème AP", "3ème AP", "4ème AP", "5ème AP",
            "1ère AM", "2ème AM", "3ème AM", "4ème AM",
        ],
        "languages": ["Arabic", "French"],
        "flag": "🇩🇿",
    },
    "Morocco": {
        "grades": [
            "1ère", "2ème", "3ème", "4ème", "5ème", "6ème",
            "1ère collège", "2ème collège", "3ème collège",
        ],
        "languages": ["Arabic", "French"],
        "flag": "🇲🇦",
    },

    # --- Indian Ocean islands ---
    "Comoros": {
        "grades": [
            "CI", "CP", "CE1", "CE2", "CM1", "CM2",
            "6ème", "5ème", "4ème", "3ème",
        ],
        "languages": ["French", "Arabic"],
        "flag": "🇰🇲",
    },
    "Mauritius": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Form 1", "Form 2", "Form 3", "Form 4", "Form 5", "Form 6",
        ],
        "languages": ["English", "French"],
        "flag": "🇲🇺",
    },
    "Seychelles": {
        "grades": [
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
            "Grade 7", "Grade 8", "Grade 9", "Grade 10",
        ],
        "languages": ["English", "French"],
        "flag": "🇸🇨",
    },
}

COUNTRY_NAMES: list[str] = sorted(COUNTRIES.keys())

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_all_grades() -> list[str]:
    seen: set[str] = set()
    grades: list[str] = []
    for name in COUNTRY_NAMES:
        for grade in COUNTRIES[name]["grades"]:
            if grade not in seen:
                seen.add(grade)
                grades.append(grade)
    return grades


def get_grades_for_country(country: str) -> list[str]:
    return COUNTRIES.get(country, {}).get("grades", [])


def get_languages_for_country(country: str) -> list[str]:
    return COUNTRIES.get(country, {}).get("languages", ["English"])


def get_country_flag(country: str) -> str:
    return COUNTRIES.get(country, {}).get("flag", "")


def validate_country(country: str) -> bool:
    return country in COUNTRIES


def validate_language(language: str) -> bool:
    return language in SUPPORTED_LANGUAGES
