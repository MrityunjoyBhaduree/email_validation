from apps.common.redis_sets import RedisDomainSet
from apps.validation.models import DisposableDomain

_disposable_domains = RedisDomainSet(
    redis_key="disposable:domains",
    queryset_loader=lambda: DisposableDomain.objects.values_list("domain", flat=True),
)


def is_disposable(domain: str) -> bool:
    return _disposable_domains.contains(domain.lower())


def warm_cache() -> int:
    """Force-refresh the Redis set from the DB. Called after seeding/updating
    DisposableDomain rows so new entries are visible immediately instead of
    waiting for the next lazy warm."""
    return _disposable_domains.warm()
