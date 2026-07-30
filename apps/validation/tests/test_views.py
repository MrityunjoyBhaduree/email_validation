from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User
from apps.validation.models import EmailValidation
from apps.validation.services.pipeline import ValidationResult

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

INVALID_SYNTAX_RESULT = ValidationResult(
    email="not-an-email",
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
    error="An email address must have an @-sign.",
)


@pytest.fixture
def user(db):
    return User.objects.create_user(email="dev@example.com", password="testpass123")


@pytest.fixture
def api_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_validate_email_returns_full_result_and_persists_it(api_client, user):
    with patch("apps.validation.views.validate_email_address", return_value=CLEAN_RESULT):
        response = api_client.post(VALIDATE_URL, {"email": "User@Example.com"}, format="json")

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "user@example.com"
    assert data["syntax_valid"] is True
    assert data["mx_found"] is True
    assert data["smtp_valid"] is True
    assert data["disposable"] is False
    assert data["role_account"] is False
    assert data["free_provider"] is False
    assert data["catch_all"] is False
    assert data["score"] == 100
    assert data["status"] == "deliverable"

    saved = EmailValidation.objects.get()
    assert saved.user == user
    assert saved.source == EmailValidation.Source.API
    assert saved.email == "user@example.com"
    assert str(saved.id) == data["id"]


@pytest.mark.django_db
def test_syntactically_invalid_email_is_a_200_result_not_a_400(api_client):
    with patch("apps.validation.views.validate_email_address", return_value=INVALID_SYNTAX_RESULT):
        response = api_client.post(VALIDATE_URL, {"email": "not-an-email"}, format="json")

    assert response.status_code == 200
    data = response.json()
    assert data["syntax_valid"] is False
    assert data["score"] == 0
    assert data["status"] == "undeliverable"
    assert EmailValidation.objects.filter(syntax_valid=False).exists()


@pytest.mark.django_db
def test_missing_email_field_is_400(api_client):
    response = api_client.post(VALIDATE_URL, {}, format="json")
    assert response.status_code == 400
    assert not EmailValidation.objects.exists()


@pytest.mark.django_db
def test_blank_email_is_400(api_client):
    response = api_client.post(VALIDATE_URL, {"email": ""}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_oversized_email_is_400(api_client):
    response = api_client.post(VALIDATE_URL, {"email": f"{'a' * 320}@example.com"}, format="json")
    assert response.status_code == 400


def test_unauthenticated_request_is_401():
    client = APIClient()
    response = client.post(VALIDATE_URL, {"email": "user@example.com"}, format="json")
    assert response.status_code == 401


@pytest.mark.django_db
def test_pipeline_is_invoked_with_the_submitted_email(api_client):
    with patch(
        "apps.validation.views.validate_email_address", return_value=CLEAN_RESULT
    ) as mock_validate:
        api_client.post(VALIDATE_URL, {"email": "User@Example.com"}, format="json")

    mock_validate.assert_called_once_with("User@Example.com")


@pytest.mark.django_db
def test_validate_endpoint_is_actually_rate_limited(api_client):
    # ScopedRateThrottle.THROTTLE_RATES is snapshotted from settings at
    # import time (a DRF quirk) — override_settings doesn't reach it, so
    # patch.dict on the live class attribute is the only reliable way to
    # test throttling without actually issuing 60 requests.
    with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"validate": "2/min"}):
        with patch("apps.validation.views.validate_email_address", return_value=CLEAN_RESULT):
            first = api_client.post(VALIDATE_URL, {"email": "a@example.com"}, format="json")
            second = api_client.post(VALIDATE_URL, {"email": "b@example.com"}, format="json")
            third = api_client.post(VALIDATE_URL, {"email": "c@example.com"}, format="json")

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
