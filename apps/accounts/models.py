import hashlib
import secrets
import uuid

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models

from .managers import UserManager


class Plan(models.Model):
    """Subscription tier — drives rate-limit throttle scopes and quota checks."""

    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=50, unique=True)
    requests_per_minute = models.PositiveIntegerField(default=60)
    requests_per_month = models.PositiveIntegerField(default=10_000)
    price_cents = models.PositiveIntegerField(default=0)
    is_default = models.BooleanField(
        default=False,
        help_text="Assigned to new users who haven't chosen a plan.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_plan"
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="unique_default_plan",
            )
        ]

    def __str__(self):
        return self.name


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user model, keyed by email rather than a separate username."""

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    plan = models.ForeignKey(
        Plan, on_delete=models.SET_NULL, null=True, blank=True, related_name="users"
    )
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        db_table = "accounts_user"

    def __str__(self):
        return self.email


def _generate_key_prefix():
    return f"ev_{secrets.token_hex(4)}"


def _generate_key_secret():
    return secrets.token_urlsafe(32)


class APIKey(models.Model):
    """Server-to-server credential, separate from JWT (user-session) auth.

    Only a hash of the secret is stored — the raw key is returned once, at
    creation time, by the service/view layer and never persisted or logged.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="api_keys")
    name = models.CharField(max_length=100)
    prefix = models.CharField(max_length=16, unique=True, default=_generate_key_prefix)
    key_hash = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_apikey"
        indexes = [models.Index(fields=["prefix"])]

    def __str__(self):
        return f"{self.name} ({self.prefix})"

    @staticmethod
    def hash_secret(raw_secret: str) -> str:
        return hashlib.sha256(raw_secret.encode()).hexdigest()

    @classmethod
    def generate(cls, *, user, name):
        """Create a new key, returning (instance, raw_secret). raw_secret is shown once."""
        raw_secret = _generate_key_secret()
        instance = cls.objects.create(
            user=user, name=name, key_hash=cls.hash_secret(raw_secret)
        )
        return instance, f"{instance.prefix}.{raw_secret}"
