import os
from datetime import timedelta
from pathlib import Path
from django.urls import reverse
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Base directory
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env file (if present)
load_dotenv(BASE_DIR / '.env')

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-change-me-before-production'
)

DEBUG = os.environ.get('DEBUG', 'True') == 'True'

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if h.strip()
]

# ---------------------------------------------------------------------------
# Application definition
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'unfold',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    # Local
    'api',
]

UNFOLD = {
    'SITE_TITLE': 'TeachBridge Admin',
    'SITE_HEADER': 'TeachBridge',
    'SITE_URL': os.environ.get('FRONTEND_URL', 'http://127.0.0.1:5500/frontend/index.html#lp-home'),
    'SITE_SYMBOL': 'school',
    'DASHBOARD_CALLBACK': 'api.dashboard.dashboard_callback',

    # -----------------------------------------------------------------------
    # Brand colors: deep navy/indigo primary, clean neutral base.
    # OKLCH values chosen for P3 wide-gamut and automatic dark-mode inversion.
    # -----------------------------------------------------------------------
    'COLORS': {
        'base': {
            '50':  'oklch(98.5% .002 247.839)',
            '100': 'oklch(96.7% .003 264.542)',
            '200': 'oklch(92.8% .006 264.531)',
            '300': 'oklch(87.2% .010 258.338)',
            '400': 'oklch(70.7% .022 261.325)',
            '500': 'oklch(55.1% .027 264.364)',
            '600': 'oklch(44.6% .030 256.802)',
            '700': 'oklch(37.3% .034 259.733)',
            '800': 'oklch(27.8% .033 256.848)',
            '900': 'oklch(21.0% .034 264.665)',
            '950': 'oklch(13.0% .028 261.692)',
        },
        # Deep navy-purple primary — YIA brand identity
        'primary': {
            '50':  'oklch(96.5% .012 272)',
            '100': 'oklch(92.0% .028 272)',
            '200': 'oklch(85.0% .058 272)',
            '300': 'oklch(74.0% .105 272)',
            '400': 'oklch(62.0% .155 272)',
            '500': 'oklch(52.0% .190 272)',
            '600': 'oklch(43.5% .200 272)',
            '700': 'oklch(36.0% .185 272)',
            '800': 'oklch(28.5% .155 272)',
            '900': 'oklch(20.5% .115 272)',
            '950': 'oklch(13.0% .080 272)',
        },
        'font': {
            'subtle-light':    'var(--color-base-500)',
            'subtle-dark':     'var(--color-base-400)',
            'default-light':   'var(--color-base-600)',
            'default-dark':    'var(--color-base-300)',
            'important-light': 'var(--color-base-900)',
            'important-dark':  'var(--color-base-100)',
        },
    },

    # -----------------------------------------------------------------------
    # Sidebar navigation — two logical groups with icons.
    # reverse_lazy() objects are callable; Unfold's _get_value() calls them
    # and uses the returned URL string as the href. Plain strings would be
    # rendered as literal paths (broken links), so callables are required.
    # -----------------------------------------------------------------------
    'SIDEBAR': {
        'show_search': False,
        'show_all_applications': False,
        'navigation': [
            {
                'title': 'Content',
                'separator': False,
                'collapsible': False,
                'items': [
                    {
                        'title': 'Dashboard',
                        'icon': 'dashboard',
                        'link': lambda request: reverse('admin:index'),
                    },
                    {
                        'title': 'Lesson Packs',
                        'icon': 'menu_book',
                        'link': lambda request: reverse('admin:api_lessonpack_changelist'),
                    },
                    {
                        'title': 'Reviews',
                        'icon': 'fact_check',
                        'link': lambda request: reverse('admin:api_review_changelist'),
                    },
                ],
            },
            {
                'title': 'Administration',
                'separator': True,
                'collapsible': False,
                'items': [
                    {
                        'title': 'Users',
                        'icon': 'group',
                        'link': lambda request: reverse('admin:auth_user_changelist'),
                    },
                    {
                        'title': 'Groups',
                        'icon': 'admin_panel_settings',
                        'link': lambda request: reverse('admin:auth_group_changelist'),
                    },
                ],
            },
        ],
    },
}

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',          # must be first
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# ---------------------------------------------------------------------------
# Database — SQLite for prototype
# ---------------------------------------------------------------------------
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files (CSS, JavaScript, Images)
# ---------------------------------------------------------------------------
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
    ],
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    # Global default: unauthenticated requests are allowed.
    # Individual views override this where authentication is required.
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.AllowAny',
    ],
    # Throttle rates:
    # - 'generate_lesson'      → anonymous requests to POST /api/generate/
    #   (10/hour per IP — isolated-area visitors without accounts).
    # - 'generate_lesson_user'  → authenticated requests to POST /api/generate/
    #   (20/hour per user — Teachers, Inspectors, and any logged-in account;
    #   closes the gap where logged-in users skipped throttling entirely).
    # Override in tests via @override_settings(REST_FRAMEWORK={...}).
    'DEFAULT_THROTTLE_RATES': {
        'generate_lesson': '10/hour',
        'generate_lesson_user': '20/hour',
    },
    # Centralized exception handler — returns safe JSON 500 for unexpected errors.
    'EXCEPTION_HANDLER': 'api.exception_handler.yia_exception_handler',
}

# ---------------------------------------------------------------------------
# Simple JWT
# ---------------------------------------------------------------------------
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=8),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    'ROTATE_REFRESH_TOKENS': False,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# ---------------------------------------------------------------------------
# CORS — explicit allowlist only. Never use wildcard origins.
#
# Production frontend: https://teachbridge-app.netlify.app
# Local development:   Live Server (5500) and common JS dev servers.
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = [
    # Deployed frontend
    'https://teachbridge-app.netlify.app',
    # Local development (vanilla frontend via VS Code Live Server)
    'http://localhost:5500',
    'http://127.0.0.1:5500',
    # Common JS dev servers (kept from previous configuration)
    'http://localhost:3000',   # React / Next.js dev server
    'http://localhost:5173',   # Vite dev server
]

CORS_ALLOW_CREDENTIALS = False

# ---------------------------------------------------------------------------
# Gemini API key — loaded from .env, never hardcoded
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')

# ---------------------------------------------------------------------------
# Logging — server-side only; nothing sensitive reaches the HTTP response
# ---------------------------------------------------------------------------
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
    'loggers': {
        # Our API — log at ERROR and above (unexpected exceptions, Gemini failures)
        'api': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
        # Django request errors (500s) — log at ERROR
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}
