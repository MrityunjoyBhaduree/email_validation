from django_redis import get_redis_connection

_CHUNK_SIZE = 1000
# Never a real domain — guarantees the SET key exists after warm() even when
# the source queryset is empty, so `contains()` can tell "warmed but empty"
# apart from "never warmed" (a plain delete+conditional-sadd would leave no
# key at all for an empty queryset, forcing a DB hit on every single call).
_SENTINEL = "__redis_domain_set_sentinel__"


class RedisDomainSet:
    """O(1) domain-membership check backed by a Redis SET, lazily warmed
    from a Django queryset (the actual system of record).

    Used for lookup tables that need to stay editable in the database (so
    they can be updated without a deploy) but checked on every validation
    without a DB round trip.
    """

    def __init__(self, redis_key, queryset_loader):
        self.redis_key = redis_key
        self.queryset_loader = queryset_loader

    def contains(self, domain):
        conn = get_redis_connection("default")
        if not conn.exists(self.redis_key):
            self.warm(conn)
        return bool(conn.sismember(self.redis_key, domain))

    def warm(self, conn=None):
        conn = conn or get_redis_connection("default")
        domains = list(self.queryset_loader())
        conn.delete(self.redis_key)
        conn.sadd(self.redis_key, _SENTINEL)
        for i in range(0, len(domains), _CHUNK_SIZE):
            chunk = domains[i : i + _CHUNK_SIZE]
            if chunk:
                conn.sadd(self.redis_key, *chunk)
        return len(domains)
