from django.contrib.admin.apps import AdminConfig


class EmailValidationAdminConfig(AdminConfig):
    """Referenced by its full dotted path in INSTALLED_APPS (not just
    "apps.dashboard") specifically so Django resolves it unambiguously —
    kept out of apps/dashboard/apps.py to avoid having two AppConfig
    candidates in one module, which trips Django's auto-detection when an
    INSTALLED_APPS entry is a bare package path.

    Swapped in for django.contrib.admin so the whole project's admin.site
    (every existing @admin.register call, unchanged) ends up on our custom
    AdminSite subclass — the documented way to add a dashboard to the index
    page without touching how models get registered.
    """

    default_site = "apps.dashboard.admin_site.EmailValidationAdminSite"
