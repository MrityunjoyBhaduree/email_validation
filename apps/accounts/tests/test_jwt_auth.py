from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.validation.models import EmailValidation
from apps.validation.services.pipeline import ValidationResult

TOKEN_URL = reverse("token_obtain_pair")
REFRESH_URL = reverse("token_refresh")
VALIDATE_URL = reverse("validation:validate-email")

CLEAN_RESULT = ValidationResult(
    email="user@example.com",
    domain="example.com",
    syntax_valid=True,
    mx_found=True,
    smtp_valid=True,
    smtp_response_code=250,
    disposable=False,
    free_provider=False,
    role_account=False,
    catch_all=False,
    spam_trap=None,
    score=100,
    status=EmailValidation.Status.DELIVERABLE,
    error=None,
)


@pytest.fixture
def user(db):
    return User.objects.create_user(email="dev@example.com", password="testpass123")


@pytest.mark.django_db
def test_login_with_email_and_password_issues_tokens(user):
    client = APIClient()
    response = client.post(
        TOKEN_URL, {"email": "dev@example.com", "password": "testpass123"}, format="json"
    )
    assert response.status_code == 200
    body = response.json()
    assert "access" in body
    assert "refresh" in body


@pytest.mark.django_db
def test_wrong_password_is_rejected(user):
    client = APIClient()
    response = client.post(
        TOKEN_URL, {"email": "dev@example.com", "password": "wrong"}, format="json"
    )
    assert response.status_code == 401


@pytest.mark.django_db
def test_inactive_user_cannot_log_in(user):
    user.is_active = False
    user.save(update_fields=["is_active"])
    client = APIClient()
    response = client.post(
        TOKEN_URL, {"email": "dev@example.com", "password": "testpass123"}, format="json"
    )
    assert response.status_code == 401


@pytest.mark.django_db
def test_issued_access_token_authorizes_a_real_api_call(user):
    client = APIClient()
    login = client.post(
        TOKEN_URL, {"email": "dev@example.com", "password": "testpass123"}, format="json"
    )
    access_token = login.json()["access"]

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
    with patch("apps.validation.views.validate_email_address", return_value=CLEAN_RESULT):
        response = client.post(VALIDATE_URL, {"email": "user@example.com"}, format="json")

    assert response.status_code == 200
    assert EmailValidation.objects.get().user == user


@pytest.mark.django_db
def test_refresh_token_issues_a_new_access_token(user):
    client = APIClient()
    login = client.post(
        TOKEN_URL, {"email": "dev@example.com", "password": "testpass123"}, format="json"
    )
    refresh_token = login.json()["refresh"]

    response = client.post(REFRESH_URL, {"refresh": refresh_token}, format="json")
    assert response.status_code == 200
    assert "access" in response.json()
