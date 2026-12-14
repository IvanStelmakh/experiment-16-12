"""
Django settings for Education Format Experiment.

All environment-specific configuration comes from environment variables
(see .env.example). A local .env file is read if present; in containers
variables are set by the server.
"""

import os
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    SECURE_SSL_REDIRECT=(bool, False),
    TRUST_PROXY_HEADERS=(bool, True),
    SECURE_HSTS_SECONDS=(int, 0),
    LOG_LEVEL=(str, "INFO"),
)
environ.Env.read_env(BASE_DIR / ".env")


def env_secret(name, default=None):
    """
    A secret read verbatim. django-environ treats a value starting with "$" as a
    reference to another variable, and generated keys and passwords may start with "$".
    """
    value = os.environ.get(name, default)
    if value is None:
        raise ImproperlyConfigured(f"Set the {name} environment variable")
    return value


def env_list(name):
    """A comma-separated list; spaces around the items are ignored."""
    return [item.strip() for item in env.str(name, default="").split(",") if item.strip()]


# --- Core ---------------------------------------------------------------------

SECRET_KEY = env_secret("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "django_htmx",
    "apps.core",
    "apps.accounts",
    "apps.styleguide",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Database -----------------------------------------------------------------

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Auth ---------------------------------------------------------------------

# Accounts are generated login + password pairs (create_students); the admin is staff.
AUTH_USER_MODEL = "accounts.User"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Language and formats -----------------------------------------------------

# Russian only (no translation files): the ru locale gives dates as 14.12.2026
# and numbers with a decimal comma.
LANGUAGE_CODE = "ru"
TIME_ZONE = env("TIME_ZONE", default="Europe/Moscow")
USE_I18N = True
USE_TZ = True

# --- Static and media files ---------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# Content (SPEC.md → "Content"). Only its img/ folders are served, under
# static/content/…: the markdown files hold the answers and solutions.
CONTENT_DIR = BASE_DIR / "content"
STATICFILES_DIRS += [
    (f"content/{path.relative_to(CONTENT_DIR).as_posix()}", path)
    for path in sorted(CONTENT_DIR.glob("**/img"))
    if path.is_dir()
]

# Hashed, compressed file names (and a manifest from collectstatic) outside DEBUG.
# Tests pin the plain backend (tests/conftest.py) and check static references separately.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# --- AI (SPEC.md → "AI assistants") --------------------------------------------

ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
ASSISTANT_MODEL = env("ASSISTANT_MODEL", default="claude-sonnet-5-5")
GRADER_MODEL = env("GRADER_MODEL", default="claude-sonnet-5-5")
# Assistant messages a student may send per day.
ASSISTANT_DAILY_MESSAGES = env.int("ASSISTANT_DAILY_MESSAGES", default=100)
# Free-form answers the AI may grade per student per day (each is a paid call).
GRADING_DAILY_LIMIT = env.int("GRADING_DAILY_LIMIT", default=60)
# Spending cap for all AI calls per calendar month, in US dollars.
AI_MONTHLY_BUDGET_USD = env.float("AI_MONTHLY_BUDGET_USD", default=50.0)

# --- Demo ---------------------------------------------------------------------

# Password of the accounts seed_demo creates. With DEBUG on it defaults to "demo";
# without DEBUG seed_demo refuses to run unless it is set.
SEED_PASSWORD = env_secret("SEED_PASSWORD", default="")

# --- Security (production) ----------------------------------------------------

# Most reverse proxies terminate TLS and set X-Forwarded-Proto and X-Forwarded-For.
# Trust them only behind a proxy: a client of a directly exposed container could
# spoof them. X-Forwarded-For gives the client's address for the login lockout
# (apps.accounts.forms.client_address).
TRUST_PROXY_HEADERS = env("TRUST_PROXY_HEADERS")
if TRUST_PROXY_HEADERS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT")
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]
SECURE_HSTS_SECONDS = env("SECURE_HSTS_SECONDS")
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SESSION_COOKIE_SECURE = env.bool("SECURE_COOKIES", default=not DEBUG)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE

# --- Logging ------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL")},
}
