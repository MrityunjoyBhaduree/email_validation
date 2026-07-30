import secrets
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.validation.models import DomainCatchAllCache

from .smtp_check import probe_mailbox

CACHE_KEY_PREFIX = "catchall"


def check_catch_all(domain: str, mx_host: str) -> bool | None:
    domain = domain.lower()
    cache_key = f"{CACHE_KEY_PREFIX}:{domain}"

    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    db_row = DomainCatchAllCache.objects.filter(domain=domain, expires_at__gt=timezone.now()).first()
    if db_row is not None:
        cache.set(cache_key, db_row.is_catch_all, timeout=settings.VALIDATION["CATCH_ALL_CACHE_TTL_SECONDS"])
        return db_row.is_catch_all

    probe_address = f"{_random_local_part()}@{domain}"
    # use_cache=False: this address is unique per call, so caching it would
    # only bloat Redis with one-hit keys, never produce a hit.
    result = probe_mailbox(mx_host, probe_address, use_cache=False)

    if result.accepted is None:
        # Couldn't get a definitive answer — don't persist an "unknown" as if
        # it were an authoritative catch-all determination.
        return None

    is_catch_all = result.accepted
    ttl = settings.VALIDATION["CATCH_ALL_CACHE_TTL_SECONDS"]
    DomainCatchAllCache.objects.update_or_create(
        domain=domain,
        defaults={"is_catch_all": is_catch_all, "expires_at": timezone.now() + timedelta(seconds=ttl)},
    )
    cache.set(cache_key, is_catch_all, timeout=ttl)
    return is_catch_all


def _random_local_part() -> str:
    return f"verify-{secrets.token_hex(12)}"
