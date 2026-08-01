from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import DetailView, FormView, ListView, TemplateView

from apps.accounts.models import APIKey, Plan
from apps.batch.models import BatchJob
from apps.validation.models import EmailValidation

from .forms import ApiKeyCreateForm, SignupForm


class DashboardHomeView(LoginRequiredMixin, TemplateView):
    """Landing page: single-email test box. The test box itself POSTs to
    /api/validate/ via JS (see static/portal/portal.js) rather than
    duplicating the validation pipeline here."""

    template_name = "portal/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["recent_validations"] = EmailValidation.objects.filter(user=self.request.user)[:10]
        return context


class SignupView(FormView):
    template_name = "portal/signup.html"
    form_class = SignupForm
    success_url = reverse_lazy("portal:home")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("portal:home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        default_plan = Plan.objects.filter(is_default=True).first()
        if default_plan:
            user.plan = default_plan
            user.save(update_fields=["plan"])
        login(self.request, user)
        return super().form_valid(form)


class BatchJobListView(LoginRequiredMixin, ListView):
    """Upload form (JS POSTs to /api/batch/) plus the caller's own jobs."""

    template_name = "portal/batch_list.html"
    context_object_name = "jobs"
    paginate_by = 25

    def get_queryset(self):
        return BatchJob.objects.filter(user=self.request.user)


class BatchJobDetailView(LoginRequiredMixin, DetailView):
    """Status page; JS polls GET /api/batch/<id>/ for live progress."""

    model = BatchJob
    template_name = "portal/batch_detail.html"
    context_object_name = "job"

    def get_queryset(self):
        return BatchJob.objects.filter(user=self.request.user)


class ApiKeyListView(LoginRequiredMixin, View):
    template_name = "portal/api_keys.html"

    def get(self, request):
        return self._render(request, ApiKeyCreateForm())

    def post(self, request):
        form = ApiKeyCreateForm(request.POST)
        if not form.is_valid():
            return self._render(request, form)

        _, raw_secret = APIKey.generate(user=request.user, name=form.cleaned_data["name"])
        messages.success(
            request,
            f"New API key created — copy it now, it won't be shown again: {raw_secret}",
        )
        return redirect("portal:api-keys")

    def _render(self, request, form):
        keys = request.user.api_keys.order_by("-created_at")
        return render(request, self.template_name, {"form": form, "keys": keys})


class ApiKeyRevokeView(LoginRequiredMixin, View):
    def post(self, request, pk):
        key = get_object_or_404(APIKey, pk=pk, user=request.user)
        key.is_active = False
        key.save(update_fields=["is_active"])
        messages.success(request, f'API key "{key.name}" revoked.')
        return redirect("portal:api-keys")
