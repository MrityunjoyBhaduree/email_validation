from datetime import timedelta
from unittest.mock import patch

import dns.resolver
import pytest
from django.utils import timezone

from apps.validation.models import DomainDNSCache
from apps.validation.services.dns_check import check_dns


class _FakeAnswer:
    def __init__(self, exchange, preference):
        self.exchange = exchange
        self.preference = preference


@pytest.mark.django_db
def test_mx_lookup_success_persists_to_db_and_cache():
    fake_mx = [_FakeAnswer("mx2.example.com.", 20), _FakeAnswer("mx1.example.com.", 10)]
    with patch("dns.resolver.Resolver.resolve", return_value=fake_mx):
        result = check_dns("example.com")

    assert result.mx_found is True
    assert result.mx_records == [
        {"host": "mx1.example.com", "priority": 10},
        {"host": "mx2.example.com", "priority": 20},
    ]
    assert result.from_cache is False
    assert DomainDNSCache.objects.filter(domain="example.com").exists()

    with patch("dns.resolver.Resolver.resolve") as mock_resolve:
        cached_result = check_dns("example.com")
    mock_resolve.assert_not_called()
    assert cached_result.from_cache is True
    assert cached_result.mx_found is True


@pytest.mark.django_db
def test_a_record_fallback_when_no_mx():
    def resolve_side_effect(domain, rtype):
        if rtype == "MX":
            raise dns.resolver.NoAnswer
        return ["203.0.113.5"]

    with patch("dns.resolver.Resolver.resolve", side_effect=resolve_side_effect):
        result = check_dns("no-mx-example.com")

    assert result.mx_found is False
    assert result.mx_records == []
    assert result.a_record == "203.0.113.5"


@pytest.mark.django_db
def test_nxdomain_yields_no_mx_and_no_a_record():
    with patch("dns.resolver.Resolver.resolve", side_effect=dns.resolver.NXDOMAIN):
        result = check_dns("definitely-does-not-exist-xyz.invalid")

    assert result.mx_found is False
    assert result.mx_records == []
    assert result.a_record is None


@pytest.mark.django_db
def test_expired_db_cache_triggers_a_fresh_live_lookup():
    DomainDNSCache.objects.create(
        domain="stale.example.com",
        mx_records=[{"host": "old.example.com", "priority": 10}],
        expires_at=timezone.now() - timedelta(seconds=1),
    )
    fake_mx = [_FakeAnswer("new.example.com.", 5)]
    with patch("dns.resolver.Resolver.resolve", return_value=fake_mx):
        result = check_dns("stale.example.com")

    assert result.mx_records == [{"host": "new.example.com", "priority": 5}]
