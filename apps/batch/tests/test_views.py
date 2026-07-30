from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.batch.models import BatchJob
from apps.validation.models import EmailValidation
from apps.validation.services.pipeline import ValidationResult

LIST_CREATE_URL = reverse("batch:batch-list-create")


def _result(email, **overrides):
    defaults = dict(
        email=email,
        domain=email.split("@")[-1],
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
    defaults.update(overrides)
    return ValidationResult(**defaults)


def _csv_upload(content: bytes, name="emails.csv"):
    return SimpleUploadedFile(name, content, content_type="text/csv")


@pytest.fixture
def user(db):
    return User.objects.create_user(email="dev@example.com", password="testpass123")


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="other@example.com", password="testpass123")


@pytest.fixture
def api_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_upload_runs_synchronously_in_eager_mode_and_completes(api_client, user):
    csv_content = b"email\nuser1@example.com\nuser2@mailinator.com\n"
    with patch(
        "apps.batch.tasks.validate_email_address",
        side_effect=lambda email: _result(
            email, disposable="mailinator" in email, score=60 if "mailinator" in email else 100,
            status=EmailValidation.Status.RISKY if "mailinator" in email else EmailValidation.Status.DELIVERABLE,
        ),
    ):
        response = api_client.post(
            LIST_CREATE_URL, {"input_file": _csv_upload(csv_content)}, format="multipart"
        )

    assert response.status_code == 201
    job_id = response.json()["id"]

    job = BatchJob.objects.get(id=job_id)
    assert job.status == BatchJob.Status.COMPLETED
    assert job.total_emails == 2
    assert job.processed_emails == 2
    assert job.valid_count == 1
    assert job.risky_count == 1
    assert job.invalid_count == 0
    assert job.output_file.name

    validations = EmailValidation.objects.filter(batch_job=job).order_by("batch_row_number")
    assert list(validations.values_list("email", "batch_row_number")) == [
        ("user1@example.com", 0),
        ("user2@mailinator.com", 1),
    ]
    assert all(v.user_id == user.id for v in validations)
    assert all(v.source == EmailValidation.Source.BATCH for v in validations)


@pytest.mark.django_db
def test_upload_rejects_non_csv_extension(api_client):
    response = api_client.post(
        LIST_CREATE_URL,
        {"input_file": SimpleUploadedFile("emails.txt", b"a@example.com", content_type="text/plain")},
        format="multipart",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_upload_rejects_oversized_file(api_client, settings):
    settings.BATCH_MAX_UPLOAD_SIZE_BYTES = 10
    response = api_client.post(
        LIST_CREATE_URL,
        {"input_file": _csv_upload(b"email\nuser1@example.com\n")},
        format="multipart",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_job_with_no_valid_rows_fails_cleanly(api_client):
    response = api_client.post(
        LIST_CREATE_URL, {"input_file": _csv_upload(b"email\n")}, format="multipart"
    )
    assert response.status_code == 201
    job = BatchJob.objects.get(id=response.json()["id"])
    assert job.status == BatchJob.Status.FAILED
    assert "No email addresses" in job.error_message


@pytest.mark.django_db
def test_too_many_rows_fails_cleanly(api_client, settings):
    settings.BATCH_MAX_EMAILS_PER_JOB = 1
    content = b"email\na@example.com\nb@example.com\n"
    response = api_client.post(
        LIST_CREATE_URL, {"input_file": _csv_upload(content)}, format="multipart"
    )
    job = BatchJob.objects.get(id=response.json()["id"])
    assert job.status == BatchJob.Status.FAILED
    assert "exceeds" in job.error_message


@pytest.mark.django_db
def test_list_only_shows_the_callers_own_jobs(api_client, user, other_user):
    BatchJob.objects.create(
        user=user, input_file=_csv_upload(b"email\n"), status=BatchJob.Status.PENDING
    )
    BatchJob.objects.create(
        user=other_user, input_file=_csv_upload(b"email\n"), status=BatchJob.Status.PENDING
    )

    response = api_client.get(LIST_CREATE_URL)
    assert response.status_code == 200
    assert len(response.json()["results"]) == 1


@pytest.mark.django_db
def test_detail_view_hides_other_users_jobs(api_client, other_user):
    job = BatchJob.objects.create(
        user=other_user, input_file=_csv_upload(b"email\n"), status=BatchJob.Status.PENDING
    )
    response = api_client.get(reverse("batch:batch-detail", kwargs={"pk": job.id}))
    assert response.status_code == 404


@pytest.mark.django_db
def test_export_before_completion_is_404(api_client, user):
    job = BatchJob.objects.create(
        user=user, input_file=_csv_upload(b"email\n"), status=BatchJob.Status.PROCESSING
    )
    response = api_client.get(reverse("batch:batch-export", kwargs={"pk": job.id}))
    assert response.status_code == 404


@pytest.mark.django_db
def test_export_is_scoped_to_the_owning_user(api_client, other_user):
    job = BatchJob.objects.create(
        user=other_user, input_file=_csv_upload(b"email\n"), status=BatchJob.Status.COMPLETED
    )
    response = api_client.get(reverse("batch:batch-export", kwargs={"pk": job.id}))
    assert response.status_code == 404


@pytest.mark.django_db
def test_export_downloads_the_generated_csv(api_client):
    with patch(
        "apps.batch.tasks.validate_email_address", return_value=_result("user1@example.com")
    ):
        upload = api_client.post(
            LIST_CREATE_URL,
            {"input_file": _csv_upload(b"email\nuser1@example.com\n")},
            format="multipart",
        )
    job_id = upload.json()["id"]

    response = api_client.get(reverse("batch:batch-export", kwargs={"pk": job_id}))
    assert response.status_code == 200
    assert response["Content-Disposition"] == f'attachment; filename="batch_{job_id}.csv"'
    body = response.getvalue().decode()
    assert "user1@example.com" in body
    assert body.splitlines()[0].startswith("email,")


def test_unauthenticated_upload_is_401():
    client = APIClient()
    response = client.post(
        LIST_CREATE_URL,
        {"input_file": _csv_upload(b"email\nuser1@example.com\n")},
        format="multipart",
    )
    assert response.status_code == 401
