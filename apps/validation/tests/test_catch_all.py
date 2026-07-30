from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from apps.validation.models import DomainCatchAllCache
from apps.validation.services.catch_all import check_catch_all
from apps.validation.services.smtp_check import SMTPProbeResult


@pytest.mark.django_db
def test_accepted_random_address_means_catch_all():
    accepted = SMTPProbeResult(accepted=True, response_code=250, greylisted=False, error=None)
    with patch(
        "apps.validation.services.catch_all.probe_mailbox", return_value=accepted
    ) as mock_probe:
        result = check_catch_all("example.com", "mx.example.com")

    assert result is True
    assert mock_probe.call_args.kwargs["use_cache"] is False
    assert DomainCatchAllCache.objects.get(domain="example.com").is_catch_all is True


@pytest.mark.django_db
def test_rejected_random_address_means_not_catch_all():
    rejected = SMTPProbeResult(accepted=False, response_code=550, greylisted=False, error="no")
    with patch("apps.validation.services.catch_all.probe_mailbox", return_value=rejected):
        result = check_catch_all("example.com", "mx.example.com")

    assert result is False
    assert DomainCatchAllCache.objects.get(domain="example.com").is_catch_all is False


@pytest.mark.django_db
def test_indeterminate_probe_is_not_persisted():
    indeterminate = SMTPProbeResult(accepted=None, response_code=None, greylisted=False, error="timeout")
    with patch("apps.validation.services.catch_all.probe_mailbox", return_value=indeterminate):
        result = check_catch_all("example.com", "mx.example.com")

    assert result is None
    assert not DomainCatchAllCache.objects.filter(domain="example.com").exists()


@pytest.mark.django_db
def test_cached_result_short_circuits_the_probe():
    DomainCatchAllCache.objects.create(
        domain="cached.example.com", is_catch_all=True, expires_at=timezone.now() + timedelta(hours=1)
    )
    with patch("apps.validation.services.catch_all.probe_mailbox") as mock_probe:
        result = check_catch_all("cached.example.com", "mx.example.com")

    assert result is True
    mock_probe.assert_not_called()
