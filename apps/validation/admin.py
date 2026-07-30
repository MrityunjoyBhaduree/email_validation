from django.contrib import admin

from .models import (
    DisposableDomain,
    DomainCatchAllCache,
    DomainDNSCache,
    EmailValidation,
    FreeProviderDomain,
)
from .services import disposable as disposable_service
from .services import free_provider as free_provider_service


@admin.register(EmailValidation)
class EmailValidationAdmin(admin.ModelAdmin):
    list_display = ("email", "status", "score", "source", "user", "created_at")
    list_filter = ("status", "source", "disposable", "free_provider", "role_account", "catch_all")
    search_fields = ("email", "domain", "user__email")
    readonly_fields = [f.name for f in EmailValidation._meta.fields]
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False


@admin.action(description="Refresh Redis cache from the database (all rows, not just selected)")
def warm_disposable_cache(modeladmin, request, queryset):
    count = disposable_service.warm_cache()
    modeladmin.message_user(request, f"Disposable-domain Redis cache refreshed ({count} domains).")


@admin.action(description="Refresh Redis cache from the database (all rows, not just selected)")
def warm_free_provider_cache(modeladmin, request, queryset):
    count = free_provider_service.warm_cache()
    modeladmin.message_user(request, f"Free-provider Redis cache refreshed ({count} domains).")


@admin.register(DisposableDomain)
class DisposableDomainAdmin(admin.ModelAdmin):
    list_display = ("domain", "source", "added_at")
    search_fields = ("domain",)
    actions = [warm_disposable_cache]


@admin.register(FreeProviderDomain)
class FreeProviderDomainAdmin(admin.ModelAdmin):
    list_display = ("domain", "provider_name")
    search_fields = ("domain", "provider_name")
    actions = [warm_free_provider_cache]


@admin.register(DomainDNSCache)
class DomainDNSCacheAdmin(admin.ModelAdmin):
    list_display = ("domain", "a_record", "checked_at", "expires_at")
    search_fields = ("domain",)
    readonly_fields = ("checked_at",)


@admin.register(DomainCatchAllCache)
class DomainCatchAllCacheAdmin(admin.ModelAdmin):
    list_display = ("domain", "is_catch_all", "checked_at", "expires_at")
    search_fields = ("domain",)
    readonly_fields = ("checked_at",)
