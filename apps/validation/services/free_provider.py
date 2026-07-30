from apps.common.redis_sets import RedisDomainSet
from apps.validation.models import FreeProviderDomain

_free_provider_domains = RedisDomainSet(
    redis_key="free_provider:domains",
    queryset_loader=lambda: FreeProviderDomain.objects.values_list("domain", flat=True),
)


def is_free_provider(domain: str) -> bool:
    return _free_provider_domains.contains(domain.lower())


def warm_cache() -> int:
    return _free_provider_domains.warm()
