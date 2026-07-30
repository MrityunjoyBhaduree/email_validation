import ipaddress
import logging
import smtplib
import socket
import time
from dataclasses import asdict, dataclass

from django.conf import settings
from django.core.cache import cache
from django_redis import get_redis_connection

logger = logging.getLogger(__name__)

CACHE_KEY_PREFIX = "smtp"
RATE_LIMIT_KEY_PREFIX = "smtp:ratelimit"
SMTP_PORT = 25
GREYLIST_CODES = {450, 451, 452}


@dataclass(frozen=True)
class SMTPProbeResult:
    # None = indeterminate (timeout, greylisted, connection/protocol error) —
    # never treat None as False, an indeterminate result isn't a rejection.
    accepted: bool | None
    response_code: int | None
    greylisted: bool
    error: str | None


def probe_mailbox(mx_host: str, email: str, *, timeout: float | None = None, use_cache: bool = True) -> SMTPProbeResult:
    """Connects to mx_host and issues MAIL FROM / RCPT TO to check whether
    the mailbox exists, without ever sending a DATA payload (no mail sent).
    """
    cache_key = f"{CACHE_KEY_PREFIX}:{email.lower()}"
    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            return SMTPProbeResult(**cached)

    result = _probe(mx_host, email, timeout=timeout)

    # Only cache definitive answers — caching a timeout/greylist would wrongly
    # suppress a retry that might succeed later.
    if use_cache and result.accepted is not None:
        cache.set(cache_key, asdict(result), timeout=settings.VALIDATION["SMTP_RESULT_CACHE_TTL_SECONDS"])

    return result


def _probe(mx_host: str, email: str, *, timeout: float | None) -> SMTPProbeResult:
    timeout = timeout or settings.VALIDATION["SMTP_TIMEOUT_SECONDS"]

    if not _is_safe_target(mx_host):
        logger.warning("Refusing to probe %s: resolves to a non-public address (SSRF guard)", mx_host)
        return SMTPProbeResult(accepted=None, response_code=None, greylisted=False, error="blocked_unsafe_target")

    if _domain_rate_limit_exceeded(mx_host):
        logger.info("SMTP rate limit hit for %s; skipping this probe", mx_host)
        return SMTPProbeResult(accepted=None, response_code=None, greylisted=False, error="rate_limited")

    smtp = smtplib.SMTP(timeout=timeout, local_hostname=settings.SMTP_PROBE_HELO_DOMAIN)
    try:
        smtp.connect(mx_host, SMTP_PORT)
        smtp.ehlo_or_helo_if_needed()

        mail_code, mail_message = smtp.mail(settings.SMTP_PROBE_FROM_ADDRESS)
        if mail_code >= 400:
            return _classify(mail_code, mail_message)

        rcpt_code, rcpt_message = smtp.rcpt(email)
        return _classify(rcpt_code, rcpt_message)
    except (TimeoutError, socket.timeout):
        return SMTPProbeResult(accepted=None, response_code=None, greylisted=False, error="timeout")
    except (smtplib.SMTPException, OSError) as exc:
        return SMTPProbeResult(accepted=None, response_code=None, greylisted=False, error=str(exc))
    finally:
        _safe_quit(smtp)


def _classify(code: int, message) -> SMTPProbeResult:
    text = message.decode(errors="ignore") if isinstance(message, bytes) else str(message)

    if code == 250:
        return SMTPProbeResult(accepted=True, response_code=code, greylisted=False, error=None)
    if code in GREYLIST_CODES:
        return SMTPProbeResult(accepted=None, response_code=code, greylisted=True, error=text)
    if 400 <= code < 500:
        return SMTPProbeResult(accepted=None, response_code=code, greylisted=False, error=text)
    if 500 <= code < 600:
        return SMTPProbeResult(accepted=False, response_code=code, greylisted=False, error=text)
    return SMTPProbeResult(accepted=None, response_code=code, greylisted=False, error=text)


def _safe_quit(smtp: smtplib.SMTP) -> None:
    try:
        smtp.quit()
    except Exception:
        try:
            smtp.close()
        except Exception:
            pass


def _domain_rate_limit_exceeded(mx_host: str) -> bool:
    """Fixed-window limiter, independent of Celery worker concurrency: a
    batch job can dispatch many parallel tasks that all resolve to the same
    destination (e.g. a CSV full of @gmail.com rows), and per-worker
    concurrency caps alone don't prevent that fan-in from hammering one
    provider. Over-budget probes are skipped (indeterminate), not queued or
    slept on — no live email should ever block on another's rate limit."""
    window_seconds = settings.VALIDATION["SMTP_RATE_LIMIT_WINDOW_SECONDS"]
    limit = settings.VALIDATION["SMTP_MAX_CONNECTIONS_PER_DOMAIN_PER_WINDOW"]
    window = int(time.time() // window_seconds)
    key = f"{RATE_LIMIT_KEY_PREFIX}:{mx_host}:{window}"

    conn = get_redis_connection("default")
    count = conn.incr(key)
    if count == 1:
        conn.expire(key, window_seconds * 2)
    return count > limit


def _is_safe_target(host: str) -> bool:
    """SSRF guard: refuse to open a socket to any private/reserved/loopback
    address. Without this, a crafted MX/A record could make the server probe
    its own internal infrastructure."""
    try:
        addr_infos = socket.getaddrinfo(host, SMTP_PORT)
    except socket.gaierror:
        return False

    for *_rest, sockaddr in addr_infos:
        ip = ipaddress.ip_address(sockaddr[0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True
