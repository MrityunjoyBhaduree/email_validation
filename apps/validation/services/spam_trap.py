# Spam-trap detection requires a paid third-party feed (there's no reliable
# free/self-hostable data source). This module exists so the pipeline and
# scoring code already depend on the interface — wiring in a real backend
# later is a one-function change here, nothing else moves.


def check_spam_trap(email: str) -> bool | None:
    """Returns True/False when a real backend is wired in; None (unknown)
    until then. `EmailValidation.spam_trap` and scoring already treat None
    as "indeterminate", not "safe", so this is a no-op today, not a lie."""
    return None
