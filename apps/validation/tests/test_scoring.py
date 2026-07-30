from apps.validation.models import EmailValidation
from apps.validation.services.scoring import score_and_classify


def _base_kwargs(**overrides):
    kwargs = dict(
        syntax_valid=True,
        mx_found=True,
        smtp_valid=True,
        disposable=False,
        free_provider=False,
        role_account=False,
        catch_all=False,
    )
    kwargs.update(overrides)
    return kwargs


def test_clean_email_scores_100_deliverable():
    result = score_and_classify(**_base_kwargs())
    assert result.score == 100
    assert result.status == EmailValidation.Status.DELIVERABLE


def test_invalid_syntax_is_zero_undeliverable():
    result = score_and_classify(**_base_kwargs(syntax_valid=False))
    assert result.score == 0
    assert result.status == EmailValidation.Status.UNDELIVERABLE


def test_no_mx_is_zero_undeliverable():
    result = score_and_classify(**_base_kwargs(mx_found=False))
    assert result.score == 0
    assert result.status == EmailValidation.Status.UNDELIVERABLE


def test_smtp_rejected_is_zero_undeliverable():
    result = score_and_classify(**_base_kwargs(smtp_valid=False))
    assert result.score == 0
    assert result.status == EmailValidation.Status.UNDELIVERABLE


def test_spam_trap_overrides_everything():
    result = score_and_classify(**_base_kwargs(spam_trap=True))
    assert result.score == 0
    assert result.status == EmailValidation.Status.UNDELIVERABLE


def test_disposable_is_penalized_into_risky():
    result = score_and_classify(**_base_kwargs(disposable=True))
    assert result.score == 60
    assert result.status == EmailValidation.Status.RISKY


def test_catch_all_true_is_penalized_into_risky():
    result = score_and_classify(**_base_kwargs(catch_all=True))
    assert result.score == 75
    assert result.status == EmailValidation.Status.RISKY


def test_catch_all_unknown_is_penalized_but_stays_deliverable():
    result = score_and_classify(**_base_kwargs(catch_all=None))
    assert result.score == 90
    assert result.status == EmailValidation.Status.DELIVERABLE


def test_smtp_unknown_forces_status_unknown_regardless_of_score():
    result = score_and_classify(**_base_kwargs(smtp_valid=None))
    assert result.score == 80
    assert result.status == EmailValidation.Status.UNKNOWN


def test_score_floors_at_zero_not_negative():
    result = score_and_classify(
        **_base_kwargs(
            disposable=True,
            role_account=True,
            free_provider=True,
            catch_all=True,
            smtp_valid=None,
        )
    )
    assert result.score == 0
    assert result.status == EmailValidation.Status.UNKNOWN
