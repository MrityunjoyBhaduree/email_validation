from django.contrib import admin

from .models import BatchJob


@admin.register(BatchJob)
class BatchJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "status",
        "total_emails",
        "processed_emails",
        "valid_count",
        "invalid_count",
        "risky_count",
        "created_at",
        "completed_at",
    )
    list_filter = ("status",)
    search_fields = ("id", "user__email")
    readonly_fields = ("id", "created_at")
