from apps.validation.services.syntax import check_syntax


def test_valid_email_normalizes():
    result = check_syntax("User@Example.COM")
    assert result.valid
    assert result.domain == "example.com"
    assert result.local_part == "User"


def test_missing_at_sign_is_invalid():
    result = check_syntax("not-an-email")
    assert not result.valid
    assert result.error


def test_empty_string_is_invalid():
    result = check_syntax("")
    assert not result.valid


def test_double_at_sign_is_invalid():
    result = check_syntax("user@@example.com")
    assert not result.valid


def test_smtputf8_local_part_is_rejected():
    result = check_syntax("こんにちは@example.com")
    assert not result.valid
