import uuid

from django.conf import settings
from django.db import models


def batch_upload_path(instance, filename):
    return f"batch/uploads/{instance.id}/{filename}"


def batch_export_path(instance, filename):
    return f"batch/exports/{instance.id}/{filename}"


class BatchJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="batch_jobs"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    input_file = models.FileField(upload_to=batch_upload_path)
    output_file = models.FileField(upload_to=batch_export_path, null=True, blank=True)

    total_emails = models.PositiveIntegerField(default=0)
    processed_emails = models.PositiveIntegerField(default=0)
    valid_count = models.PositiveIntegerField(default=0)
    invalid_count = models.PositiveIntegerField(default=0)
    risky_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, help_text="Populated when status=failed.")

    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "batch_batchjob"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"BatchJob {self.id} ({self.status})"
