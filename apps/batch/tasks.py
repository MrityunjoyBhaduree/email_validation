import csv
import io
import logging

from celery import chord, shared_task
from django.conf import settings
from django.core.files.base import ContentFile
from django.db.models import Count, F
from django.utils import timezone

from apps.validation.models import EmailValidation
from apps.validation.services import validate_email_address

from .models import BatchJob

logger = logging.getLogger(__name__)

CSV_EXPORT_FIELDS = [
    "email",
    "domain",
    "syntax_valid",
    "mx_found",
    "smtp_valid",
    "smtp_response_code",
    "disposable",
    "free_provider",
    "role_account",
    "catch_all",
    "spam_trap",
    "score",
    "status",
]


@shared_task(bind=True)
def process_batch_job(self, job_id):
    try:
        job = BatchJob.objects.get(id=job_id)
    except BatchJob.DoesNotExist:
        logger.error("process_batch_job: BatchJob %s not found", job_id)
        return

    try:
        emails = _read_emails(job.input_file)
    except Exception as exc:
        logger.exception("process_batch_job: failed to read input file for job %s", job_id)
        job.status = BatchJob.Status.FAILED
        job.error_message = f"Failed to read input file: {exc}"
        job.save(update_fields=["status", "error_message"])
        return

    if not emails:
        job.status = BatchJob.Status.FAILED
        job.error_message = "No email addresses found in the uploaded file."
        job.save(update_fields=["status", "error_message"])
        return

    if len(emails) > settings.BATCH_MAX_EMAILS_PER_JOB:
        job.status = BatchJob.Status.FAILED
        job.error_message = (
            f"File has {len(emails)} rows, which exceeds the "
            f"{settings.BATCH_MAX_EMAILS_PER_JOB} limit per batch."
        )
        job.save(update_fields=["status", "error_message"])
        return

    job.status = BatchJob.Status.PROCESSING
    job.total_emails = len(emails)
    job.save(update_fields=["status", "total_emails"])

    header = [
        validate_batch_email.s(email, str(job.id), job.user_id, row_number)
        for row_number, email in enumerate(emails)
    ]
    chord(header)(finalize_batch_job.s(str(job.id)))


@shared_task(bind=True, max_retries=2, default_retry_delay=15)
def validate_batch_email(self, email, job_id, user_id, row_number):
    try:
        result = validate_email_address(email)
        EmailValidation.objects.create(
            user_id=user_id,
            batch_job_id=job_id,
            batch_row_number=row_number,
            email=result.email,
            domain=result.domain,
            syntax_valid=result.syntax_valid,
            mx_found=result.mx_found,
            smtp_valid=result.smtp_valid,
            smtp_response_code=result.smtp_response_code,
            disposable=result.disposable,
            free_provider=result.free_provider,
            role_account=result.role_account,
            catch_all=result.catch_all,
            spam_trap=result.spam_trap,
            score=result.score,
            status=result.status,
            source=EmailValidation.Source.BATCH,
        )
    except Exception as exc:
        logger.warning("validate_batch_email error for %s (job=%s): %s", email, job_id, exc)
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            logger.error(
                "validate_batch_email giving up on %s (job=%s) after retries", email, job_id
            )
            EmailValidation.objects.create(
                user_id=user_id,
                batch_job_id=job_id,
                batch_row_number=row_number,
                email=email,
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
                status=EmailValidation.Status.UNKNOWN,
                source=EmailValidation.Source.BATCH,
            )

    # Only reached on success or final give-up, never on a retry-in-progress
    # (self.retry raises, which unwinds past this line).
    BatchJob.objects.filter(id=job_id).update(processed_emails=F("processed_emails") + 1)


@shared_task
def finalize_batch_job(_results, job_id):
    try:
        job = BatchJob.objects.get(id=job_id)
    except BatchJob.DoesNotExist:
        logger.error("finalize_batch_job: BatchJob %s not found", job_id)
        return

    counts_qs = (
        EmailValidation.objects.filter(batch_job_id=job_id).values("status").annotate(count=Count("id"))
    )
    counts = {row["status"]: row["count"] for row in counts_qs}

    # RISKY and UNKNOWN both mean "not confirmed deliverable" for the
    # 3-bucket job summary; UNDELIVERABLE is the only hard-failure bucket.
    job.valid_count = counts.get(EmailValidation.Status.DELIVERABLE, 0)
    job.invalid_count = counts.get(EmailValidation.Status.UNDELIVERABLE, 0)
    job.risky_count = counts.get(EmailValidation.Status.RISKY, 0) + counts.get(
        EmailValidation.Status.UNKNOWN, 0
    )

    csv_bytes = _generate_csv_export(job_id)
    job.output_file.save(f"{job_id}.csv", ContentFile(csv_bytes), save=False)

    job.status = BatchJob.Status.COMPLETED
    job.completed_at = timezone.now()
    job.save(
        update_fields=[
            "valid_count",
            "invalid_count",
            "risky_count",
            "output_file",
            "status",
            "completed_at",
        ]
    )


def _read_emails(input_file) -> list[str]:
    """Accepts either a header row containing an 'email' column, or a plain
    single-column list with no header at all."""
    with input_file.open("rb") as f:
        raw = f.read()
    text = raw.decode("utf-8-sig", errors="ignore")

    rows = [row for row in csv.reader(io.StringIO(text)) if row and row[0].strip()]
    if not rows:
        return []

    header = [cell.strip().lower() for cell in rows[0]]
    if "email" in header:
        email_col = header.index("email")
        data_rows = rows[1:]
    else:
        email_col = 0
        data_rows = rows

    return [
        row[email_col].strip()
        for row in data_rows
        if len(row) > email_col and row[email_col].strip()
    ]


def _generate_csv_export(job_id) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_EXPORT_FIELDS)
    writer.writeheader()

    rows = (
        EmailValidation.objects.filter(batch_job_id=job_id)
        .order_by("batch_row_number", "created_at")
        .values(*CSV_EXPORT_FIELDS)
    )
    for row in rows:
        writer.writerow(row)

    return buffer.getvalue().encode("utf-8")
