from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.accounts.models import APIKey, Plan, User
from apps.batch.models import BatchJob
from apps.validation.models import EmailValidation
from apps.validation.services.pipeline import ValidationResult

SIGNUP_URL = reverse("portal:signup")
LOGIN_URL = reverse("portal:login")
LOGOUT_URL = reverse("portal:logout")
HOME_URL = reverse("portal:home")
BATCH_LIST_URL = reverse("portal:batch-list")
API_KEYS_URL = reverse("portal:api-keys")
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


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="other@example.com", password="testpass123")


def _csv_upload(content=b"email\n"):
    return SimpleUploadedFile("emails.csv", content, content_type="text/csv")


@pytest.mark.django_db
def test_signup_creates_user_logs_in_and_redirects_home(client):
    response = client.post(
        SIGNUP_URL,
        {
            "email": "new@example.com",
            "password1": "a-strong-password-1",
            "password2": "a-strong-password-1",
        },
    )
    assert response.status_code == 302
    assert response.url == HOME_URL
    assert User.objects.filter(email="new@example.com").exists()
    # login() was called inside form_valid — the session should already be authenticated
    assert client.get(HOME_URL).status_code == 200


@pytest.mark.django_db
def test_signup_assigns_the_default_plan(client):
    Plan.objects.create(name="Free", slug="free", is_default=True)
    client.post(
        SIGNUP_URL,
        {
            "email": "new@example.com",
            "password1": "a-strong-password-1",
            "password2": "a-strong-password-1",
        },
    )
    assert User.objects.get(email="new@example.com").plan.slug == "free"


@pytest.mark.django_db
def test_login_with_email_and_password_logs_in(client, user):
    response = client.post(LOGIN_URL, {"username": "dev@example.com", "password": "testpass123"})
    assert response.status_code == 302
    assert client.get(HOME_URL).status_code == 200


@pytest.mark.django_db
def test_wrong_password_does_not_log_in(client, user):
    response = client.post(LOGIN_URL, {"username": "dev@example.com", "password": "wrong"})
    assert response.status_code == 200  # re-renders the form with errors
    assert client.get(HOME_URL).status_code == 302


def test_logout_requires_post(client):
    assert client.get(LOGOUT_URL).status_code == 405


@pytest.mark.django_db
def test_logout_ends_the_session(client, user):
    client.login(username="dev@example.com", password="testpass123")
    client.post(LOGOUT_URL)
    assert client.get(HOME_URL).status_code == 302


@pytest.mark.parametrize("url", [HOME_URL, BATCH_LIST_URL, API_KEYS_URL])
def test_anonymous_access_redirects_to_login(client, url):
    response = client.get(url)
    assert response.status_code == 302
    assert response.url.startswith(LOGIN_URL)


@pytest.mark.django_db
def test_session_authenticated_user_can_call_the_validate_api(client, user):
    """Regression test for the SessionAuthentication settings change: the
    portal's JS calls /api/validate/ directly instead of duplicating the
    pipeline, so a logged-in browser session must be able to authenticate
    against the DRF view — not just JWT clients."""
    client.login(username="dev@example.com", password="testpass123")
    with patch("apps.validation.views.validate_email_address", return_value=CLEAN_RESULT):
        response = client.post(
            VALIDATE_URL, {"email": "user@example.com"}, content_type="application/json"
        )
    assert response.status_code == 200
    assert EmailValidation.objects.get().user == user


@pytest.mark.django_db
def test_batch_list_only_shows_the_users_own_jobs(client, user, other_user):
    BatchJob.objects.create(user=user, input_file=_csv_upload(), status=BatchJob.Status.PENDING)
    BatchJob.objects.create(
        user=other_user, input_file=_csv_upload(), status=BatchJob.Status.PENDING
    )

    client.login(username="dev@example.com", password="testpass123")
    response = client.get(BATCH_LIST_URL)
    assert response.status_code == 200
    assert len(response.context["jobs"]) == 1


@pytest.mark.django_db
def test_batch_detail_404s_for_another_users_job(client, user, other_user):
    job = BatchJob.objects.create(
        user=other_user, input_file=_csv_upload(), status=BatchJob.Status.PENDING
    )
    client.login(username="dev@example.com", password="testpass123")
    response = client.get(reverse("portal:batch-detail", kwargs={"pk": job.id}))
    assert response.status_code == 404


@pytest.mark.django_db
def test_batch_detail_shows_the_owners_job(client, user):
    job = BatchJob.objects.create(
        user=user, input_file=_csv_upload(), status=BatchJob.Status.COMPLETED
    )
    client.login(username="dev@example.com", password="testpass123")
    response = client.get(reverse("portal:batch-detail", kwargs={"pk": job.id}))
    assert response.status_code == 200
    assert response.context["job"] == job


@pytest.mark.django_db
def test_create_api_key_shows_the_secret_once_via_messages(client, user):
    client.login(username="dev@example.com", password="testpass123")
    response = client.post(API_KEYS_URL, {"name": "my key"}, follow=True)
    assert response.status_code == 200
    key = APIKey.objects.get(user=user, name="my key")
    assert key.is_active
    rendered_messages = [str(m) for m in response.context["messages"]]
    assert any("won't be shown again" in m for m in rendered_messages)


@pytest.mark.django_db
def test_api_keys_are_scoped_to_the_requesting_user(client, user, other_user):
    APIKey.objects.create(user=user, name="mine", key_hash="x")
    APIKey.objects.create(user=other_user, name="theirs", key_hash="y")

    client.login(username="dev@example.com", password="testpass123")
    response = client.get(API_KEYS_URL)
    assert list(response.context["keys"]) == list(user.api_keys.all())


@pytest.mark.django_db
def test_revoke_api_key_deactivates_it(client, user):
    key, _ = APIKey.generate(user=user, name="to revoke")
    client.login(username="dev@example.com", password="testpass123")
    response = client.post(reverse("portal:api-key-revoke", kwargs={"pk": key.pk}))
    assert response.status_code == 302
    key.refresh_from_db()
    assert key.is_active is False


@pytest.mark.django_db
def test_revoke_api_key_is_scoped_to_the_requesting_user(client, user, other_user):
    key, _ = APIKey.generate(user=other_user, name="not yours")
    client.login(username="dev@example.com", password="testpass123")
    response = client.post(reverse("portal:api-key-revoke", kwargs={"pk": key.pk}))
    assert response.status_code == 404
    key.refresh_from_db()
    assert key.is_active is True
