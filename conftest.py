import pytest
from django_redis import get_redis_connection


@pytest.fixture(autouse=True)
def _flush_test_redis():
    """Raw Redis SET operations (disposable/free-provider lookups) bypass
    Django's cache key-prefixing, so django's cache.clear() won't catch
    them — flush the whole (isolated, db=15) test DB instead."""
    conn = get_redis_connection("default")
    conn.flushdb()
    yield
    conn.flushdb()
