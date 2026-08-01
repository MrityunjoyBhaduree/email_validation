from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.accounts.models import User


class SignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email",)


class EmailAuthenticationForm(AuthenticationForm):
    """AuthenticationForm always calls its username field "username"
    internally (see clean()), regardless of USERNAME_FIELD — only the
    label/widget are overridden here for a sane login page."""

    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True}))


class ApiKeyCreateForm(forms.Form):
    name = forms.CharField(
        max_length=100,
        label="Key name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. production server"}),
    )
