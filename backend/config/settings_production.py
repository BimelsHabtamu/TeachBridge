"""
Production settings for YIA AI Pedagogical Assistant.

Inherits all defaults from settings.py and overrides production-specific values.

Usage:
    Set the environment variable before starting the server:
        DJANGO_SETTINGS_MODULE=config.settings_production

    All secrets must be supplied via environment variables — never hardcoded here.

Required environment variables for production:
    DJANGO_SECRET_KEY     — a long random string (never the dev key)
    GEMINI_API_KEY        — your Google AI Studio API key
    ALLOWED_HOSTS         — comma-separated hostnames, e.g. yourdomain.com,www.yourdomain.com
    DEBUG                 — must be False (or omit — defaults to False here)
    CORS_ALLOWED_ORIGINS  — comma-separated frontend origin(s), e.g. https://yourdomain.com
"""

from .settings import *   # noqa: F401, F403  — import all dev defaults first

# ---------------------------------------------------------------------------
# Security overrides — required in production
# ---------------------------------------------------------------------------

# Never run with DEBUG=True in production — overrides the .env value.
DEBUG = False

# HTTPS enforcement
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000       # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Secure cookies
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True

# Prevent clickjacking
X_FRAME_OPTIONS = "DENY"

# Referrer policy
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# ---------------------------------------------------------------------------
# CORS & CSRF — override to accept only the real frontend/backend origins.
# Read from environment first; if unset, fall back to the known deployed
# frontends so production never accidentally inherits the dev allowlist
# (which contains localhost origins).
#
# Frontend hosts on Vercel: the regex below allows any
# <project>.vercel.app / <project>-<preview>.vercel.app origin, because
# Vercel generates a new hostname for every preview deployment. Restrict
# this to your exact production domain once you have a custom domain:
#   CORS_ALLOWED_ORIGIN_REGEXES = []
#   CORS_ALLOWED_ORIGINS = https://your-domain.com
# ---------------------------------------------------------------------------
import os  # noqa: E402

# Vercel production + preview origins (e.g. teachbridge.vercel.app,
# teachbridge-git-main-bimelshabtamu.vercel.app)
CORS_ALLOWED_ORIGIN_REGEXES = [r"^https://[a-zA-Z0-9-]+\.vercel\.app$"]

_cors_origins = os.environ.get("CORS_ALLOWED_ORIGINS", "")
if _cors_origins:
    CORS_ALLOWED_ORIGINS = [o.strip() for o in _cors_origins.split(",") if o.strip()]
    CORS_ALLOWED_ORIGIN_REGEXES = []
else:
    CORS_ALLOWED_ORIGINS = [
        "https://teachbridge-app.netlify.app",
    ]

_csrf_origins = os.environ.get("CSRF_TRUSTED_ORIGINS", "")
if _csrf_origins:
    CSRF_TRUSTED_ORIGINS = [o.strip() for o in _csrf_origins.split(",") if o.strip()]
else:
    CSRF_TRUSTED_ORIGINS = [
        f"https://{h}"
        for h in ALLOWED_HOSTS
        if h not in ("localhost", "127.0.0.1", "*") and not h.startswith(".")
    ]

# ---------------------------------------------------------------------------
# Logging — write errors to a file in production, not only to stdout.
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name} pid={process} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "WARNING",
    },
    "loggers": {
        "api": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
        "django.security": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}
