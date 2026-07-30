from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.generics import ListCreateAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import BatchJob
from .serializers import BatchJobSerializer, BatchJobUploadSerializer
from .tasks import process_batch_job


class BatchJobListCreateView(ListCreateAPIView):
    """GET lists the caller's own batch jobs; POST uploads a CSV and starts
    async validation via Celery. Single validations stay synchronous
    (see /api/validate/) — batch is the async path by design."""

    def get_queryset(self):
        return BatchJob.objects.filter(user=self.request.user)

    def get_serializer_class(self):
        return BatchJobUploadSerializer if self.request.method == "POST" else BatchJobSerializer

    def get_throttles(self):
        # Only the upload (POST) is rate-limited — polling the list shouldn't be.
        if self.request.method == "POST":
            self.throttle_scope = "batch-upload"
            return [ScopedRateThrottle()]
        return []

    @extend_schema(tags=["Batch"], summary="Upload a CSV for async batch validation")
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    @extend_schema(tags=["Batch"], summary="List your batch validation jobs")
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def perform_create(self, serializer):
        job = serializer.save(user=self.request.user, status=BatchJob.Status.PENDING)
        process_batch_job.delay(str(job.id))


class BatchJobDetailView(RetrieveAPIView):
    serializer_class = BatchJobSerializer

    def get_queryset(self):
        return BatchJob.objects.filter(user=self.request.user)

    @extend_schema(tags=["Batch"], summary="Get a batch job's status and progress")
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class BatchJobExportView(APIView):
    @extend_schema(
        tags=["Batch"],
        summary="Download a completed batch job's results as CSV",
        description=(
            "Streamed through this authenticated endpoint (not a public media URL) so "
            "batch results — customer contact lists plus validation outcomes — aren't "
            "reachable by anyone who happens to guess or intercept a file path."
        ),
    )
    def get(self, request, pk):
        job = get_object_or_404(BatchJob, pk=pk, user=request.user)
        if job.status != BatchJob.Status.COMPLETED or not job.output_file:
            raise NotFound("Export isn't available yet — this job hasn't completed.")

        job.output_file.open("rb")
        return FileResponse(
            job.output_file,
            as_attachment=True,
            filename=f"batch_{job.id}.csv",
            status=status.HTTP_200_OK,
        )
