import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class EmailValidation(models.Model):
    """One validation result. Persisted only after the check pipeline
    completes — see the Celery-workflow design for why fields here are
    mostly non-nullable (rows aren't written mid-check)."""

    class Status(models.TextChoices):
        DELIVERABLE = "deliverable", "Deliverable"
        UNDELIVERABLE = "undeliverable", "Undeliverable"
        RISKY = "risky", "Risky"
        UNKNOWN = "unknown", "Unknown"

    class Source(models.TextChoices):
        API = "api", "API"
        BATCH = "batch", "Batch"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="validations"
    )
    batch_job = models.ForeignKey(
        "batch.BatchJob",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="validations",
    )
    # Position in the original uploaded CSV. Batch rows complete out of
    # order (independent parallel tasks) — this is what lets the export
    # reconstruct the customer's original row order, including duplicates.
    # Null for API-sourced (non-batch) validations.
    batch_row_number = models.PositiveIntegerField(null=True, blank=True)

    email = models.EmailField(db_index=True)
    domain = models.CharField(max_length=255, db_index=True)

    syntax_valid = models.BooleanField()
    mx_found = models.BooleanField()
    # SMTP/catch-all/spam-trap outcomes can be genuinely indeterminate
    # (timeout, greylisting) — null means "couldn't determine", not False.
    smtp_valid = models.BooleanField(null=True, blank=True)
    smtp_response_code = models.PositiveSmallIntegerField(null=True, blank=True)
    disposable = models.BooleanField(default=False)
    free_provider = models.BooleanField(default=False)
    role_account = models.BooleanField(default=False)
    catch_all = models.BooleanField(null=True, blank=True)
    spam_trap = models.BooleanField(null=True, blank=True, help_text="Reserved for future integration.")

    score = models.PositiveSmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    status = models.CharField(max_length=20, choices=Status.choices)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.API)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "validation_emailvalidation"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["status"]),
            models.Index(fields=["batch_job", "batch_row_number"]),
        ]

    def __str__(self):
        return f"{self.email} -> {self.status} ({self.score})"


class DisposableDomain(models.Model):
    """Backs disposable-email detection. DB-backed (not hardcoded) so it can
    be updated without a deploy; mirrored into a Redis set for O(1) lookups."""

    domain = models.CharField(max_length=255, unique=True, db_index=True)
    source = models.CharField(
        max_length=255, blank=True, help_text="Where this entry came from, e.g. a seed list URL."
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "validation_disposabledomain"
        ordering = ["domain"]

    def __str__(self):
        return self.domain


class FreeProviderDomain(models.Model):
    """Backs free-provider detection (Gmail, Yahoo, Outlook, etc.)."""

    domain = models.CharField(max_length=255, unique=True, db_index=True)
    provider_name = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "validation_freeproviderdomain"
        ordering = ["domain"]

    def __str__(self):
        return self.domain


class DomainDNSCache(models.Model):
    """Durable backing store for DNS/MX lookups (Redis sits in front as the
    hot cache; this survives Redis restarts/evictions)."""

    domain = models.CharField(max_length=255, unique=True, db_index=True)
    mx_records = models.JSONField(default=list, blank=True, help_text="[{'host': ..., 'priority': ...}, ...]")
    a_record = models.GenericIPAddressField(null=True, blank=True, help_text="Fallback when no MX record exists.")
    checked_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "validation_domaindnscache"

    def __str__(self):
        return self.domain


class DomainCatchAllCache(models.Model):
    """Durable backing store for catch-all detection results — probing a
    domain for catch-all behavior is expensive/risky to redo per-request."""

    domain = models.CharField(max_length=255, unique=True, db_index=True)
    is_catch_all = models.BooleanField()
    checked_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "validation_domaincatchallcache"

    def __str__(self):
        return self.domain
