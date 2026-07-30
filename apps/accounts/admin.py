from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import APIKey, Plan, User


class APIKeyInline(admin.TabularInline):
    model = APIKey
    extra = 0
    fields = ("prefix", "name", "is_active", "last_used_at", "created_at")
    readonly_fields = ("prefix", "created_at", "last_used_at")
    can_delete = True

    def has_add_permission(self, request, obj=None):
        # Keys are minted via APIKey.generate() so the raw secret can be
        # shown once — creating a bare row here would have no usable secret.
        return False


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ("email",)
    list_display = ("email", "plan", "is_staff", "is_active", "date_joined")
    list_filter = ("plan", "is_staff", "is_active")
    search_fields = ("email",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "plan")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),
    )
    readonly_fields = ("date_joined",)
    inlines = [APIKeyInline]


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "requests_per_minute", "requests_per_month", "price_cents", "is_default")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(APIKey)
class APIKeyAdmin(admin.ModelAdmin):
    list_display = ("prefix", "name", "user", "is_active", "last_used_at", "created_at")
    list_filter = ("is_active",)
    search_fields = ("prefix", "name", "user__email")
    readonly_fields = ("id", "prefix", "key_hash", "created_at", "last_used_at")
