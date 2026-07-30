from datetime import timedelta

from django.core.cache import cache
from django.db.models import Avg, Count
from django.utils import timezone

from apps.accounts.models import APIKey, User
from apps.batch.models import BatchJob
from apps.validation.models import EmailValidation

CACHE_KEY = "admin:dashboard_stats"
CACHE_TTL_SECONDS = 60


def get_dashboard_context() -> dict:
    """Cached for a minute — these are several aggregate queries over
    tables that grow without bound, and admins reload this page a lot more
    often than the numbers meaningfully change."""
    stats = cache.get(CACHE_KEY)
    if stats is None:
        stats = _compute_stats()
        cache.set(CACHE_KEY, stats, timeout=CACHE_TTL_SECONDS)
    return {"dashboard_stats": stats}


def _compute_stats() -> dict:
    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())

    validations = EmailValidation.objects.all()
    total_validations = validations.count()

    status_counts = {
        row["status"]: row["count"]
        for row in validations.values("status").annotate(count=Count("id"))
    }
    status_breakdown = [
        {
            "status": label,
            "count": status_counts.get(value, 0),
            "percent": _percent(status_counts.get(value, 0), total_validations),
        }
        for value, label in EmailValidation.Status.choices
    ]

    def rate(field_name):
        return _percent(validations.filter(**{field_name: True}).count(), total_validations)

    average_score = validations.aggregate(avg=Avg("score"))["avg"] or 0

    batch_counts = {
        row["status"]: row["count"]
        for row in BatchJob.objects.values("status").annotate(count=Count("id"))
    }
    batch_breakdown = [
        {"status": label, "count": batch_counts.get(value, 0)}
        for value, label in BatchJob.Status.choices
    ]

    top_domains = list(
        validations.exclude(domain="")
        .values("domain")
        .annotate(count=Count("id"))
        .order_by("-count")[:10]
    )

    recent_batch_jobs = list(BatchJob.objects.select_related("user").order_by("-created_at")[:5])

    return {
        "total_validations": total_validations,
        "validations_today": validations.filter(created_at__gte=today_start).count(),
        "validations_this_week": validations.filter(created_at__gte=week_start).count(),
        "average_score": round(average_score, 1),
        "status_breakdown": status_breakdown,
        "disposable_rate": rate("disposable"),
        "free_provider_rate": rate("free_provider"),
        "role_account_rate": rate("role_account"),
        "batch_breakdown": batch_breakdown,
        "top_domains": top_domains,
        "recent_batch_jobs": recent_batch_jobs,
        "total_users": User.objects.count(),
        "total_api_keys": APIKey.objects.filter(is_active=True).count(),
    }


def _percent(count: int, total: int) -> float:
    return round(count / total * 100, 1) if total else 0.0
