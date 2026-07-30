import os

from celery import Celery
from celery.signals import task_postrun, task_prerun

from apps.common.logging import bind_request_id, reset_request_id

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("email_validation")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Queue routing: SMTP probing is deliberately isolated so its concurrency/rate
# limits can be tuned independently without affecting cheap DNS/default work.
app.conf.task_routes = {
    "apps.validation.tasks.check_dns.*": {"queue": "dns"},
    "apps.validation.tasks.check_smtp.*": {"queue": "smtp"},
    "apps.batch.tasks.*": {"queue": "batch"},
}

# One correlation id per task execution, stamped onto every log line the task
# emits — same contextvar/JSON log shape as HTTP requests (see
# apps/common/logging.py, apps/common/middleware.py). Keyed by Celery's own
# task_id: a worker process runs one task at a time, but prefork worker
# children each import this module, so a plain dict (not a contextvar) is
# what lets prerun/postrun find the matching token to reset.
_request_id_tokens: dict[str, object] = {}


@task_prerun.connect
def _bind_task_request_id(task_id, **kwargs):
    _request_id_tokens[task_id] = bind_request_id(task_id)


@task_postrun.connect
def _reset_task_request_id(task_id, **kwargs):
    token = _request_id_tokens.pop(task_id, None)
    if token is not None:
        reset_request_id(token)
