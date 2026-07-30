import logging
from dataclasses import dataclass
from datetime import timedelta

import dns.exception
import dns.resolver
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.validation.models import DomainDNSCache

logger = logging.getLogger(__name__)

CACHE_KEY_PREFIX = "dns:mx"
_DNS_LOOKUP_ERRORS = (
    dns.resolver.NoAnswer,
    dns.resolver.NXDOMAIN,
    dns.resolver.NoNameservers,
    dns.exception.Timeout,
)


@dataclass(frozen=True)
class DNSResult:
    domain: str
    mx_found: bool
    mx_records: list  # [{"host": str, "priority": int}, ...] sorted by priority
    a_record: str | None
    from_cache: bool


def check_dns(domain: str) -> DNSResult:
    domain = domain.lower()
    cache_key = f"{CACHE_KEY_PREFIX}:{domain}"

    cached = cache.get(cache_key)
    if cached is not None:
        return DNSResult(domain=domain, from_cache=True, **cached)

    db_row = DomainDNSCache.objects.filter(domain=domain, expires_at__gt=timezone.now()).first()
    if db_row is not None:
        payload = {
            "mx_found": bool(db_row.mx_records),
            "mx_records": db_row.mx_records,
            "a_record": db_row.a_record,
        }
        cache.set(cache_key, payload, timeout=settings.VALIDATION["DNS_CACHE_TTL_SECONDS"])
        return DNSResult(domain=domain, from_cache=True, **payload)

    mx_records, a_record = _resolve_live(domain)
    payload = {"mx_found": bool(mx_records), "mx_records": mx_records, "a_record": a_record}

    ttl = settings.VALIDATION["DNS_CACHE_TTL_SECONDS"]
    DomainDNSCache.objects.update_or_create(
        domain=domain,
        defaults={
            "mx_records": mx_records,
            "a_record": a_record,
            "expires_at": timezone.now() + timedelta(seconds=ttl),
        },
    )
    cache.set(cache_key, payload, timeout=ttl)

    return DNSResult(domain=domain, from_cache=False, **payload)


def _resolve_live(domain: str) -> tuple[list, str | None]:
    resolver = dns.resolver.Resolver()
    timeout = settings.VALIDATION["DNS_TIMEOUT_SECONDS"]
    resolver.timeout = timeout
    resolver.lifetime = timeout

    mx_records = []
    try:
        answers = resolver.resolve(domain, "MX")
        mx_records = sorted(
            (
                {"host": str(r.exchange).rstrip("."), "priority": r.preference}
                for r in answers
            ),
            key=lambda r: r["priority"],
        )
    except _DNS_LOOKUP_ERRORS as exc:
        logger.debug("MX lookup failed for %s: %s", domain, exc)

    a_record = None
    if not mx_records:
        try:
            answers = resolver.resolve(domain, "A")
            a_record = str(answers[0])
        except _DNS_LOOKUP_ERRORS as exc:
            logger.debug("A-record fallback failed for %s: %s", domain, exc)

    return mx_records, a_record
