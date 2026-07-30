import pytest

from apps.validation.models import DisposableDomain
from apps.validation.services.disposable import is_disposable, warm_cache


@pytest.mark.django_db
def test_known_disposable_domain_is_detected():
    DisposableDomain.objects.create(domain="mailinator.com", source="test")
    assert is_disposable("mailinator.com") is True
    assert is_disposable("MAILINATOR.com") is True


@pytest.mark.django_db
def test_unknown_domain_is_not_disposable():
    assert is_disposable("example.com") is False


@pytest.mark.django_db
def test_warm_cache_refreshes_newly_added_rows():
    assert is_disposable("newtemp.example") is False  # lazily warms an (empty) cache
    DisposableDomain.objects.create(domain="newtemp.example", source="test")
    assert is_disposable("newtemp.example") is False  # cache already warm, doesn't re-check DB
    warm_cache()
    assert is_disposable("newtemp.example") is True
