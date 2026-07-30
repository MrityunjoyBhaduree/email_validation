import pytest

from apps.validation.services.role_account import is_role_account


@pytest.mark.parametrize("local_part", ["admin", "Info", "SUPPORT", "sales", "noreply", "no-reply"])
def test_known_role_accounts(local_part):
    assert is_role_account(local_part)


@pytest.mark.parametrize("local_part", ["john.doe", "jsmith", "mary1990"])
def test_personal_accounts_are_not_role_accounts(local_part):
    assert not is_role_account(local_part)
