from django.urls import path

from .views import BatchJobDetailView, BatchJobExportView, BatchJobListCreateView

app_name = "batch"

urlpatterns = [
    path("batch/", BatchJobListCreateView.as_view(), name="batch-list-create"),
    path("batch/<uuid:pk>/", BatchJobDetailView.as_view(), name="batch-detail"),
    path("batch/<uuid:pk>/export/", BatchJobExportView.as_view(), name="batch-export"),
]
