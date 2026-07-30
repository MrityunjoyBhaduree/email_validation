from dataclasses import dataclass

from email_validator import EmailNotValidError, validate_email


@dataclass(frozen=True)
class SyntaxResult:
    valid: bool
    normalized_email: str | None
    local_part: str | None
    domain: str | None
    error: str | None


def check_syntax(email: str) -> SyntaxResult:
    """RFC-compliant syntax check only — no DNS/deliverability lookups here,
    those are handled separately (with caching) by dns_check.py."""
    try:
        result = validate_email(
            email,
            check_deliverability=False,
            # SMTPUTF8 local-parts aren't supported by every remote server we'd
            # probe against; rejecting them here avoids false negatives later.
            allow_smtputf8=False,
        )
    except EmailNotValidError as exc:
        return SyntaxResult(
            valid=False, normalized_email=None, local_part=None, domain=None, error=str(exc)
        )

    return SyntaxResult(
        valid=True,
        normalized_email=result.normalized,
        local_part=result.local_part,
        domain=result.domain.lower(),
        error=None,
    )
