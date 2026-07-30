from django.urls import path

from .views import ValidateEmailView

app_name = "validation"

urlpatterns = [
    path("validate/", ValidateEmailView.as_view(), name="validate-email"),
]
