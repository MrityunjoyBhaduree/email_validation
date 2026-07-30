from dataclasses import dataclass

from apps.validation.models import EmailValidation

from .catch_all import check_catch_all
from .disposable import is_disposable
from .dns_check import DNSResult, check_dns
from .free_provider import is_free_provider
from .role_account import is_role_account
from .scoring import score_and_classify
from .smtp_check import probe_mailbox
from .spam_trap import check_spam_trap
from .syntax import check_syntax


@dataclass(frozen=True)
class ValidationResult:
    email: str
    domain: str
    syntax_valid: bool
    mx_found: bool
    smtp_valid: bool | None
    smtp_response_code: int | None
    disposable: bool
    free_provider: bool
    role_account: bool
    catch_all: bool | None
    spam_trap: bool | None
    score: int
    status: str
    error: str | None = None


def validate_email_address(raw_email: str) -> ValidationResult:
    """Runs the full check pipeline for a single address. Synchronous by
    design (see architecture notes) — this is what both the sync /validate
    API view and the batch Celery task call into."""
    syntax = check_syntax(raw_email)
    if not syntax.valid:
        return ValidationResult(
            email=raw_email,
            domain="",
            syntax_valid=False,
            mx_found=False,
            smtp_valid=None,
            smtp_response_code=None,
            disposable=False,
            free_provider=False,
            role_account=False,
            catch_all=None,
            spam_trap=None,
            score=0,
            status=EmailValidation.Status.UNDELIVERABLE,
            error=syntax.error,
        )

    email = syntax.normalized_email
    domain = syntax.domain

    disposable = is_disposable(domain)
    free_provider = is_free_provider(domain)
    role_account = is_role_account(syntax.local_part)

    dns_result = check_dns(domain)
    mx_found = dns_result.mx_found or bool(dns_result.a_record)

    smtp_valid = None
    smtp_response_code = None
    catch_all = None

    if mx_found:
        mx_host = _pick_mx_host(dns_result)
        smtp_result = probe_mailbox(mx_host, email)
        smtp_valid = smtp_result.accepted
        smtp_response_code = smtp_result.response_code

        # Skip the catch-all probe if the primary probe already timed out —
        # a second round trip to a server that isn't responding won't help.
        if smtp_result.error is None or smtp_result.greylisted:
            catch_all = check_catch_all(domain, mx_host)

    spam_trap = check_spam_trap(email)

    result = score_and_classify(
        syntax_valid=True,
        mx_found=mx_found,
        smtp_valid=smtp_valid,
        disposable=disposable,
        free_provider=free_provider,
        role_account=role_account,
        catch_all=catch_all,
        spam_trap=spam_trap,
    )

    return ValidationResult(
        email=email,
        domain=domain,
        syntax_valid=True,
        mx_found=mx_found,
        smtp_valid=smtp_valid,
        smtp_response_code=smtp_response_code,
        disposable=disposable,
        free_provider=free_provider,
        role_account=role_account,
        catch_all=catch_all,
        spam_trap=spam_trap,
        score=result.score,
        status=result.status,
        error=None,
    )


def _pick_mx_host(dns_result: DNSResult) -> str:
    if dns_result.mx_records:
        return dns_result.mx_records[0]["host"]
    return dns_result.domain
