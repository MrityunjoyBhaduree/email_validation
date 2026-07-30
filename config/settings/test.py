from .base import *  # noqa: F403
from .base import env

DEBUG = False
SECRET_KEY = "test-secret-key-not-for-any-real-use-0123456789abcdef"  # 32+ bytes, silences simplejwt's key-length warning

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "email_validation_test",
        "USER": "email_validation",
        "PASSWORD": "email_validation",
        "HOST": "localhost",
        "PORT": "5432",
    }
}

# Real Redis, not locmem: the disposable/free-provider lookups use raw
# SADD/SISMEMBER via django_redis's get_redis_connection(), which locmem
# can't back. DB 15 keeps test data isolated from dev (db 1) / prod.
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("REDIS_TEST_URL", default=f"{REDIS_BASE_URL}/15"),  # noqa: F405
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    }
}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
