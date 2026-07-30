import socket
from unittest.mock import MagicMock, patch

from apps.validation.services.smtp_check import _domain_rate_limit_exceeded, probe_mailbox

PUBLIC_ADDRINFO = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 25))]
PRIVATE_ADDRINFO = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 25))]


def _mock_smtp(mail_reply=(250, b"OK"), rcpt_reply=(250, b"OK")):
    instance = MagicMock()
    instance.mail.return_value = mail_reply
    instance.rcpt.return_value = rcpt_reply
    return instance


@patch("apps.validation.services.smtp_check.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO)
@patch("apps.validation.services.smtp_check.smtplib.SMTP")
def test_accepted_mailbox(mock_smtp_cls, _mock_getaddrinfo):
    mock_smtp_cls.return_value = _mock_smtp()
    result = probe_mailbox("mx.example.com", "user@example.com", use_cache=False)
    assert result.accepted is True
    assert result.response_code == 250


@patch("apps.validation.services.smtp_check.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO)
@patch("apps.validation.services.smtp_check.smtplib.SMTP")
def test_rejected_mailbox(mock_smtp_cls, _mock_getaddrinfo):
    mock_smtp_cls.return_value = _mock_smtp(rcpt_reply=(550, b"No such user"))
    result = probe_mailbox("mx.example.com", "nobody@example.com", use_cache=False)
    assert result.accepted is False
    assert result.response_code == 550


@patch("apps.validation.services.smtp_check.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO)
@patch("apps.validation.services.smtp_check.smtplib.SMTP")
def test_greylisted_mailbox_is_indeterminate(mock_smtp_cls, _mock_getaddrinfo):
    mock_smtp_cls.return_value = _mock_smtp(rcpt_reply=(450, b"try again later"))
    result = probe_mailbox("mx.example.com", "maybe@example.com", use_cache=False)
    assert result.accepted is None
    assert result.greylisted is True
    assert result.response_code == 450


@patch("apps.validation.services.smtp_check.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO)
@patch("apps.validation.services.smtp_check.smtplib.SMTP")
def test_mail_from_rejected_short_circuits_before_rcpt(mock_smtp_cls, _mock_getaddrinfo):
    instance = _mock_smtp(mail_reply=(550, b"sender blocked"))
    mock_smtp_cls.return_value = instance
    result = probe_mailbox("mx.example.com", "user@example.com", use_cache=False)
    assert result.accepted is False
    instance.rcpt.assert_not_called()


@patch("apps.validation.services.smtp_check.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO)
@patch("apps.validation.services.smtp_check.smtplib.SMTP")
def test_connect_timeout_is_indeterminate(mock_smtp_cls, _mock_getaddrinfo):
    instance = MagicMock()
    instance.connect.side_effect = TimeoutError
    mock_smtp_cls.return_value = instance
    result = probe_mailbox("mx.example.com", "user@example.com", use_cache=False)
    assert result.accepted is None
    assert result.error == "timeout"


def test_private_ip_target_is_blocked_by_ssrf_guard():
    with patch(
        "apps.validation.services.smtp_check.socket.getaddrinfo", return_value=PRIVATE_ADDRINFO
    ):
        result = probe_mailbox("internal.example.com", "user@example.com", use_cache=False)
    assert result.accepted is None
    assert result.error == "blocked_unsafe_target"


def test_unresolvable_target_is_blocked():
    with patch(
        "apps.validation.services.smtp_check.socket.getaddrinfo",
        side_effect=socket.gaierror,
    ):
        result = probe_mailbox("does-not-resolve.invalid", "user@example.com", use_cache=False)
    assert result.accepted is None
    assert result.error == "blocked_unsafe_target"


def test_domain_rate_limit_allows_up_to_the_configured_max(settings):
    settings.VALIDATION = {
        **settings.VALIDATION,
        "SMTP_MAX_CONNECTIONS_PER_DOMAIN_PER_WINDOW": 2,
        "SMTP_RATE_LIMIT_WINDOW_SECONDS": 60,
    }
    assert _domain_rate_limit_exceeded("mx-budget.example.com") is False
    assert _domain_rate_limit_exceeded("mx-budget.example.com") is False
    assert _domain_rate_limit_exceeded("mx-budget.example.com") is True


def test_domain_rate_limit_is_tracked_independently_per_domain(settings):
    settings.VALIDATION = {
        **settings.VALIDATION,
        "SMTP_MAX_CONNECTIONS_PER_DOMAIN_PER_WINDOW": 1,
        "SMTP_RATE_LIMIT_WINDOW_SECONDS": 60,
    }
    assert _domain_rate_limit_exceeded("mx-a.example.com") is False
    assert _domain_rate_limit_exceeded("mx-b.example.com") is False  # separate budget, not shared
    assert _domain_rate_limit_exceeded("mx-a.example.com") is True


@patch("apps.validation.services.smtp_check.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO)
@patch("apps.validation.services.smtp_check.smtplib.SMTP")
def test_rate_limited_probe_never_opens_a_connection(mock_smtp_cls, _mock_getaddrinfo, settings):
    settings.VALIDATION = {
        **settings.VALIDATION,
        "SMTP_MAX_CONNECTIONS_PER_DOMAIN_PER_WINDOW": 1,
        "SMTP_RATE_LIMIT_WINDOW_SECONDS": 60,
    }
    mock_smtp_cls.return_value = _mock_smtp()

    first = probe_mailbox("ratelimited.example.com", "a@example.com", use_cache=False)
    second = probe_mailbox("ratelimited.example.com", "b@example.com", use_cache=False)

    assert first.accepted is True
    assert second.accepted is None
    assert second.error == "rate_limited"
    assert mock_smtp_cls.call_count == 1  # the second call never even tried to connect
