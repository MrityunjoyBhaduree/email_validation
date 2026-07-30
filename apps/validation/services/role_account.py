# Role-based local-parts are a fixed linguistic convention, not per-tenant
# data — unlike disposable/free-provider domains, there's no case for making
# this DB-editable, so it's a plain constant.
ROLE_LOCAL_PARTS = frozenset(
    {
        "admin", "administrator", "webmaster", "postmaster", "hostmaster",
        "info", "support", "sales", "noreply", "no-reply", "donotreply",
        "contact", "help", "helpdesk", "marketing", "billing", "accounts",
        "abuse", "security", "hr", "jobs", "careers", "press", "media",
        "office", "feedback", "newsletter", "subscribe", "unsubscribe",
        "mailer-daemon", "root", "sysadmin", "it", "legal", "privacy",
        "compliance", "enquiries", "inquiries", "customerservice", "service",
        "team", "staff", "orders", "order", "shipping", "returns", "refunds",
    }
)  # fmt: skip


def is_role_account(local_part: str) -> bool:
    return local_part.strip().lower() in ROLE_LOCAL_PARTS
