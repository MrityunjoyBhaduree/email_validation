from apps.validation.services.spam_trap import check_spam_trap


def test_stub_returns_unknown():
    assert check_spam_trap("someone@example.com") is None
