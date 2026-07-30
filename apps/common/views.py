from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views import View
from redis import Redis
from redis.exceptions import RedisError


class HealthCheckView(View):
    """Liveness/readiness probe: confirms the app can reach Postgres and Redis."""

    def get(self, request):
        checks = {"database": self._check_database(), "redis": self._check_redis()}
        healthy = all(checks.values())
        return JsonResponse({"status": "ok" if healthy else "degraded", "checks": checks}, status=200 if healthy else 503)

    @staticmethod
    def _check_database():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            return True
        except Exception:
            return False

    @staticmethod
    def _check_redis():
        try:
            Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1).ping()
            return True
        except RedisError:
            return False
