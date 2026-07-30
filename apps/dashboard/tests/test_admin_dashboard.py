import pytest
from django.core.cache import cache
from django.urls import reverse

from apps.accounts.models import User
from apps.dashboard.stats import get_dashboard_context
from apps.validation.models import EmailValidation


@pytest.fixture
def staff_user(db):
    return User.objects.create_superuser(email="admin@example.com", password="testpass123")


@pytest.mark.django_db
def test_dashboard_renders_for_staff_with_our_custom_content(client, staff_user):
    client.login(username="admin@example.com", password="testpass123")
    response = client.get(reverse("admin:index"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "Overview" in body
    assert "dashboard-stat-grid" in body
    # confirms {{ block.super }} still rendered Django's own app list/index below ours
    assert "Recent actions" in body


def test_dashboard_redirects_anonymous_to_login(client):
    response = client.get(reverse("admin:index"))
    assert response.status_code == 302


@pytest.mark.django_db
def test_dashboard_redirects_non_staff_user(client):
    User.objects.create_user(email="user@example.com", password="testpass123")
    client.login(username="user@example.com", password="testpass123")
    response = client.get(reverse("admin:index"))
    assert response.status_code == 302


@pytest.mark.django_db
def test_stats_reflect_real_data():
    cache.clear()
    user = User.objects.create_user(email="dev@example.com", password="x")
    EmailValidation.objects.create(
        user=user, email="a@example.com", domain="example.com", syntax_valid=True, mx_found=True,
        smtp_valid=True, disposable=False, free_provider=False, role_account=False, catch_all=False,
        score=100, status=EmailValidation.Status.DELIVERABLE, source=EmailValidation.Source.API,
    )
    EmailValidation.objects.create(
        user=user, email="b@example.com", domain="example.com", syntax_valid=False, mx_found=False,
        smtp_valid=None, disposable=False, free_provider=False, role_account=False, catch_all=None,
        score=0, status=EmailValidation.Status.UNDELIVERABLE, source=EmailValidation.Source.API,
    )

    stats = get_dashboard_context()["dashboard_stats"]
    assert stats["total_validations"] == 2
    assert stats["total_users"] == 1

    status_counts = {row["status"]: row["count"] for row in stats["status_breakdown"]}
    assert status_counts["Deliverable"] == 1
    assert status_counts["Undeliverable"] == 1


@pytest.mark.django_db
def test_stats_are_cached_and_dont_reflect_changes_immediately():
    cache.clear()
    User.objects.create_user(email="dev@example.com", password="x")
    assert get_dashboard_context()["dashboard_stats"]["total_users"] == 1

    User.objects.create_user(email="dev2@example.com", password="x")
    # still the cached value, not a fresh query
    assert get_dashboard_context()["dashboard_stats"]["total_users"] == 1

    cache.clear()
    assert get_dashboard_context()["dashboard_stats"]["total_users"] == 2
