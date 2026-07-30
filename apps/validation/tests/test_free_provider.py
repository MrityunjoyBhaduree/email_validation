import pytest

from apps.validation.models import FreeProviderDomain
from apps.validation.services.free_provider import is_free_provider, warm_cache


@pytest.mark.django_db
def test_known_free_provider_is_detected():
    FreeProviderDomain.objects.create(domain="gmail.com", provider_name="Gmail")
    assert is_free_provider("gmail.com") is True
    assert is_free_provider("GMAIL.com") is True


@pytest.mark.django_db
def test_unknown_domain_is_not_free_provider():
    assert is_free_provider("example.com") is False


@pytest.mark.django_db
def test_warm_cache_refreshes_newly_added_rows():
    assert is_free_provider("neworg.example") is False
    FreeProviderDomain.objects.create(domain="neworg.example", provider_name="New Org")
    warm_cache()
    assert is_free_provider("neworg.example") is True
