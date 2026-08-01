from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from .forms import EmailAuthenticationForm
from .views import (
    ApiKeyListView,
    ApiKeyRevokeView,
    BatchJobDetailView,
    BatchJobListView,
    DashboardHomeView,
    SignupView,
)

app_name = "portal"

urlpatterns = [
    path("", DashboardHomeView.as_view(), name="home"),
    path("signup/", SignupView.as_view(), name="signup"),
    path(
        "login/",
        LoginView.as_view(
            template_name="portal/login.html",
            authentication_form=EmailAuthenticationForm,
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("batch/", BatchJobListView.as_view(), name="batch-list"),
    path("batch/<uuid:pk>/", BatchJobDetailView.as_view(), name="batch-detail"),
    path("api-keys/", ApiKeyListView.as_view(), name="api-keys"),
    path("api-keys/<uuid:pk>/revoke/", ApiKeyRevokeView.as_view(), name="api-key-revoke"),
]
