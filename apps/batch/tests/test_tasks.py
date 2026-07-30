import pytest
from django.core.files.base import ContentFile

from apps.batch.tasks import _generate_csv_export, _read_emails
from apps.validation.models import EmailValidation


def _csv(content: bytes) -> ContentFile:
    return ContentFile(content, name="test.csv")


def test_reads_emails_under_a_header_column():
    result = _read_emails(_csv(b"name,email\nAlice,alice@example.com\nBob,bob@example.com\n"))
    assert result == ["alice@example.com", "bob@example.com"]


def test_reads_headerless_single_column():
    result = _read_emails(_csv(b"user1@example.com\nuser2@example.com\n"))
    assert result == ["user1@example.com", "user2@example.com"]


def test_header_match_is_case_insensitive():
    result = _read_emails(_csv(b"Email\nuser1@example.com\n"))
    assert result == ["user1@example.com"]


def test_strips_utf8_bom():
    result = _read_emails(_csv(b"\xef\xbb\xbfemail\nuser1@example.com\n"))
    assert result == ["user1@example.com"]


def test_skips_blank_rows():
    result = _read_emails(_csv(b"email\nuser1@example.com\n\n\nuser2@example.com\n"))
    assert result == ["user1@example.com", "user2@example.com"]


def test_preserves_duplicates_and_order():
    result = _read_emails(_csv(b"email\nb@example.com\na@example.com\nb@example.com\n"))
    assert result == ["b@example.com", "a@example.com", "b@example.com"]


def test_empty_file_returns_no_emails():
    assert _read_emails(_csv(b"")) == []


def test_header_only_file_returns_no_emails():
    assert _read_emails(_csv(b"email\n")) == []


@pytest.mark.django_db
def test_csv_export_preserves_original_row_order(django_user_model):
    user = django_user_model.objects.create_user(email="dev@example.com", password="x")
    from apps.batch.models import BatchJob

    job = BatchJob.objects.create(user=user, input_file=_csv(b"email\n"))

    # created out of original order, but batch_row_number dictates export order
    EmailValidation.objects.create(
        user=user, batch_job=job, batch_row_number=2, email="third@example.com", domain="example.com",
        syntax_valid=True, mx_found=True, smtp_valid=True, disposable=False, free_provider=False,
        role_account=False, catch_all=False, score=100, status=EmailValidation.Status.DELIVERABLE,
        source=EmailValidation.Source.BATCH,
    )
    EmailValidation.objects.create(
        user=user, batch_job=job, batch_row_number=0, email="first@example.com", domain="example.com",
        syntax_valid=True, mx_found=True, smtp_valid=True, disposable=False, free_provider=False,
        role_account=False, catch_all=False, score=100, status=EmailValidation.Status.DELIVERABLE,
        source=EmailValidation.Source.BATCH,
    )
    EmailValidation.objects.create(
        user=user, batch_job=job, batch_row_number=1, email="second@example.com", domain="example.com",
        syntax_valid=True, mx_found=True, smtp_valid=True, disposable=False, free_provider=False,
        role_account=False, catch_all=False, score=100, status=EmailValidation.Status.DELIVERABLE,
        source=EmailValidation.Source.BATCH,
    )

    csv_bytes = _generate_csv_export(job.id)
    lines = csv_bytes.decode().strip().splitlines()
    assert lines[0].startswith("email,")
    emails_in_export_order = [line.split(",")[0] for line in lines[1:]]
    assert emails_in_export_order == ["first@example.com", "second@example.com", "third@example.com"]
