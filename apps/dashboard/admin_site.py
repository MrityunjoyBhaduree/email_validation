from django.contrib import admin

from .stats import get_dashboard_context


class EmailValidationAdminSite(admin.AdminSite):
    site_header = "Email Validation Admin"
    site_title = "Email Validation Admin"
    index_title = "Dashboard"

    # A distinct filename (not "admin/index.html") so the override template
    # can safely `{% extends "admin/index.html" %}` — the real one, with no
    # self-reference/recursion risk.
    index_template = "admin/dashboard_index.html"

    def index(self, request, extra_context=None):
        context = {**(extra_context or {}), **get_dashboard_context()}
        return super().index(request, context)
