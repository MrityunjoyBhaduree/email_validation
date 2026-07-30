from contextlib import ExitStack
from unittest.mock import patch

import pytest

from apps.validation.models import EmailValidation
from apps.validation.services.dns_check import DNSResult
from apps.validation.services.pipeline import validate_email_address
from apps.validation.services.smtp_check import SMTPProbeResult
from apps.validation.services.syntax import SyntaxResult

CLEAN_SYNTAX = SyntaxResult(
    valid=True, normalized_email="user@example.com", local_part="user", domain="example.com", error=None
)
MX_FOUND_DNS = DNSResult(
    domain="example.com",
    mx_found=True,
    mx_records=[{"host": "mx.example.com", "priority": 10}],
    a_record=None,
    from_cache=False,
)
NO_MX_DNS = DNSResult(domain="example.com", mx_found=False, mx_records=[], a_record=None, from_cache=False)
ACCEPTED_SMTP = SMTPProbeResult(accepted=True, response_code=250, greylisted=False, error=None)
TIMEOUT_SMTP = SMTPProbeResult(accepted=None, response_code=None, greylisted=False, error="timeout")


def _patched_pipeline(**overrides):
    """Patches every collaborator the pipeline calls, at the point pipeline.py
    imported them (not their definition module) — the only place patch.object
    reliably intercepts a `from x import y` style import."""
    targets = {
        "check_syntax": CLEAN_SYNTAX,
        "is_disposable": False,
        "is_free_provider": False,
        "is_role_account": False,
        "check_dns": MX_FOUND_DNS,
        "probe_mailbox": ACCEPTED_SMTP,
        "check_catch_all": False,
        "check_spam_trap": None,
    }
    targets.update(overrides)
    stack = ExitStack()
    mocks = {}
    for name, return_value in targets.items():
        mocks[name] = stack.enter_context(
            patch(f"apps.validation.services.pipeline.{name}", return_value=return_value)
        )
    return stack, mocks


@pytest.mark.django_db
def test_clean_email_is_deliverable_with_full_score():
    stack, _ = _patched_pipeline()
    with stack:
        result = validate_email_address("User@Example.com")

    assert result.email == "user@example.com"
    assert result.domain == "example.com"
    assert result.syntax_valid is True
    assert result.mx_found is True
    assert result.smtp_valid is True
    assert result.score == 100
    assert result.status == EmailValidation.Status.DELIVERABLE
    assert result.error is None


def test_invalid_syntax_short_circuits_everything_else():
    bad_syntax = SyntaxResult(valid=False, normalized_email=None, local_part=None, domain=None, error="bad")
    stack, mocks = _patched_pipeline(check_syntax=bad_syntax)
    with stack:
        result = validate_email_address("not-an-email")

    assert result.syntax_valid is False
    assert result.score == 0
    assert result.status == EmailValidation.Status.UNDELIVERABLE
    mocks["check_dns"].assert_not_called()
    mocks["probe_mailbox"].assert_not_called()


@pytest.mark.django_db
def test_no_mx_skips_smtp_and_catch_all_probes():
    stack, mocks = _patched_pipeline(check_dns=NO_MX_DNS)
    with stack:
        result = validate_email_address("user@example.com")

    assert result.mx_found is False
    assert result.score == 0
    assert result.status == EmailValidation.Status.UNDELIVERABLE
    mocks["probe_mailbox"].assert_not_called()
    mocks["check_catch_all"].assert_not_called()


@pytest.mark.django_db
def test_smtp_timeout_skips_catch_all_and_is_status_unknown():
    stack, mocks = _patched_pipeline(probe_mailbox=TIMEOUT_SMTP)
    with stack:
        result = validate_email_address("user@example.com")

    assert result.smtp_valid is None
    assert result.status == EmailValidation.Status.UNKNOWN
    mocks["check_catch_all"].assert_not_called()


@pytest.mark.django_db
def test_disposable_domain_is_penalized_but_still_scored():
    stack, _ = _patched_pipeline(is_disposable=True)
    with stack:
        result = validate_email_address("user@example.com")

    assert result.disposable is True
    assert result.score == 60
    assert result.status == EmailValidation.Status.RISKY
