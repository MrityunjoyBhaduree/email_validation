from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="django-insecure-change-me-in-.env")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "apps.dashboard.admin_config.EmailValidationAdminConfig",  # replaces django.contrib.admin
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third-party
    "rest_framework",
    "rest_framework_simplejwt",
    "drf_spectacular",
    "django_celery_beat",
    "django_filters",
    "corsheaders",
    # local
    "apps.common",
    "apps.accounts",
    "apps.validation",
    "apps.batch",
    "apps.dashboard",
    "apps.portal",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.common.middleware.RequestIDMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres://email_validation:email_validation@localhost:5432/email_validation",
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---- Customer portal (session-authenticated Django views, not the JSON API) ---
LOGIN_URL = "portal:login"
LOGIN_REDIRECT_URL = "portal:home"
LOGOUT_REDIRECT_URL = "portal:login"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---- Redis / cache ---------------------------------------------------------
# Separate logical DBs for cache vs. Celery broker/backend so batch task
# traffic can't evict hot validation-cache entries (and vice versa).
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
REDIS_BASE_URL = REDIS_URL.rsplit("/", 1)[0]

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("REDIS_CACHE_URL", default=f"{REDIS_BASE_URL}/1"),
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    }
}

# ---- Celery -----------------------------------------------------------------
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=f"{REDIS_BASE_URL}/2")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default=f"{REDIS_BASE_URL}/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

# ---- DRF ----------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        # Lets the session-authenticated customer portal (apps.portal) call
        # this same API via fetch() instead of duplicating its logic.
        # SessionAuthentication.enforce_csrf() still requires the CSRF
        # token on these requests — this doesn't weaken anything for JWT
        # clients, which are unaffected.
        "rest_framework.authentication.SessionAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "validate": "60/min",
        "batch-upload": "10/min",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Email Validation API",
    "DESCRIPTION": "Syntax, DNS, SMTP, disposable/free/role/catch-all validation with risk scoring.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "apps.common.logging.RequestIDLogFilter"},
    },
    "formatters": {
        "json": {"()": "apps.common.logging.JSONFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["request_id"],
        },
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

# ---- Validation engine tuning ----------------------------------------------
VALIDATION = {
    "DNS_TIMEOUT_SECONDS": env.float("DNS_TIMEOUT_SECONDS", default=3.0),
    "SMTP_TIMEOUT_SECONDS": env.float("SMTP_TIMEOUT_SECONDS", default=5.0),
    "DNS_CACHE_TTL_SECONDS": env.int("DNS_CACHE_TTL_SECONDS", default=3600),
    "CATCH_ALL_CACHE_TTL_SECONDS": env.int("CATCH_ALL_CACHE_TTL_SECONDS", default=86400),
    "SMTP_RESULT_CACHE_TTL_SECONDS": env.int("SMTP_RESULT_CACHE_TTL_SECONDS", default=86400),
    # A batch job can fan out dozens of concurrent Celery tasks that all
    # happen to target the same provider (e.g. many @gmail.com rows) — this
    # caps live SMTP connections per destination host regardless of how many
    # workers are running, independent of any single worker's concurrency.
    "SMTP_RATE_LIMIT_WINDOW_SECONDS": env.int("SMTP_RATE_LIMIT_WINDOW_SECONDS", default=1),
    "SMTP_MAX_CONNECTIONS_PER_DOMAIN_PER_WINDOW": env.int(
        "SMTP_MAX_CONNECTIONS_PER_DOMAIN_PER_WINDOW", default=2
    ),
}

# HELO identity and MAIL FROM address used when probing remote mailboxes.
# Never used to actually send mail (no DATA stage) — see apps/validation/services/smtp_check.py.
SMTP_PROBE_HELO_DOMAIN = env("SMTP_PROBE_HELO_DOMAIN", default="probe.local")
SMTP_PROBE_FROM_ADDRESS = env("SMTP_PROBE_FROM_ADDRESS", default="verify@probe.local")

# ---- Batch validation --------------------------------------------------
BATCH_MAX_UPLOAD_SIZE_BYTES = env.int("BATCH_MAX_UPLOAD_SIZE_BYTES", default=5 * 1024 * 1024)
BATCH_MAX_EMAILS_PER_JOB = env.int("BATCH_MAX_EMAILS_PER_JOB", default=50_000)
