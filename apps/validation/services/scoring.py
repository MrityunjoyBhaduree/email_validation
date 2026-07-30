from dataclasses import dataclass

from apps.validation.models import EmailValidation

# Point deductions from a 100 base score. Tunable — these are the only
# numbers that encode "how bad is this signal," everything else is plumbing.
DISPOSABLE_PENALTY = 40
ROLE_ACCOUNT_PENALTY = 15
FREE_PROVIDER_PENALTY = 5
CATCH_ALL_PENALTY = 25
CATCH_ALL_UNKNOWN_PENALTY = 10
SMTP_UNKNOWN_PENALTY = 20

DELIVERABLE_THRESHOLD = 80
RISKY_THRESHOLD = 50


@dataclass(frozen=True)
class ScoringResult:
    score: int
    status: str


def score_and_classify(
    *,
    syntax_valid: bool,
    mx_found: bool,
    smtp_valid: bool | None,
    disposable: bool,
    free_provider: bool,
    role_account: bool,
    catch_all: bool | None,
    spam_trap: bool | None = None,
) -> ScoringResult:
    # Hard failures: nothing else matters, this address cannot receive mail.
    if not syntax_valid or not mx_found or smtp_valid is False or spam_trap is True:
        return ScoringResult(score=0, status=EmailValidation.Status.UNDELIVERABLE)

    score = 100
    if disposable:
        score -= DISPOSABLE_PENALTY
    if role_account:
        score -= ROLE_ACCOUNT_PENALTY
    if free_provider:
        score -= FREE_PROVIDER_PENALTY
    if catch_all is True:
        score -= CATCH_ALL_PENALTY
    elif catch_all is None:
        score -= CATCH_ALL_UNKNOWN_PENALTY
    if smtp_valid is None:
        score -= SMTP_UNKNOWN_PENALTY
    score = max(0, min(100, score))

    if smtp_valid is None:
        status = EmailValidation.Status.UNKNOWN
    elif score >= DELIVERABLE_THRESHOLD:
        status = EmailValidation.Status.DELIVERABLE
    elif score >= RISKY_THRESHOLD:
        status = EmailValidation.Status.RISKY
    else:
        status = EmailValidation.Status.UNKNOWN

    return ScoringResult(score=score, status=status)
