from django.conf import settings
from rest_framework import serializers

from .models import BatchJob


def validate_csv_file(uploaded_file):
    if uploaded_file.size > settings.BATCH_MAX_UPLOAD_SIZE_BYTES:
        max_mb = settings.BATCH_MAX_UPLOAD_SIZE_BYTES / (1024 * 1024)
        raise serializers.ValidationError(f"File too large (max {max_mb:.0f} MB).")
    if not uploaded_file.name.lower().endswith(".csv"):
        raise serializers.ValidationError("Only .csv files are accepted.")


class BatchJobUploadSerializer(serializers.ModelSerializer):
    # write_only: FileField would otherwise serialize to its .url in the
    # response, exposing a /media/ path — every other file access in this
    # app goes through the authenticated export endpoint, not a raw URL.
    input_file = serializers.FileField(validators=[validate_csv_file], write_only=True)

    class Meta:
        model = BatchJob
        fields = ["id", "input_file", "status", "created_at"]
        read_only_fields = ["id", "status", "created_at"]


class BatchJobSerializer(serializers.ModelSerializer):
    export_ready = serializers.SerializerMethodField()

    class Meta:
        model = BatchJob
        fields = [
            "id",
            "status",
            "total_emails",
            "processed_emails",
            "valid_count",
            "invalid_count",
            "risky_count",
            "error_message",
            "export_ready",
            "created_at",
            "completed_at",
        ]
        read_only_fields = fields

    def get_export_ready(self, obj):
        return bool(obj.status == BatchJob.Status.COMPLETED and obj.output_file)
