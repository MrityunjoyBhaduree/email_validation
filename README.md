# Email Validation SaaS

[![CI](https://github.com/MrityunjoyBhaduree/email_validation/actions/workflows/ci.yml/badge.svg)](https://github.com/MrityunjoyBhaduree/email_validation/actions/workflows/ci.yml)

Production-ready email validation service (syntax, DNS, SMTP, disposable/free/role/catch-all
detection, risk scoring) built with Django, DRF, PostgreSQL, Redis, and Celery.

Status: **feature-complete** against the original spec, plus a customer-facing portal built on
top of it. `/admin/` opens on a stats overview (validations today/this week,
status/disposable/free/role breakdowns, batch job summary, top domains, recent jobs) above the
standard Django admin, plus small ops QoL additions (Redis-cache-refresh actions, API keys
inlined on the user page). Logging is structured JSON (`apps/common/logging.py`) with a
request/task correlation id threaded through HTTP requests (`RequestIDMiddleware`) and Celery
tasks (`task_prerun`/`task_postrun` signals in `config/celery.py`).

### Customer portal

Session-authenticated Django views at `/portal/` (`apps/portal`) for signed-up customers, separate
from both `/admin/` and the JSON API's JWT auth:

- `/portal/signup/`, `/portal/login/`, `/portal/logout/` — email + password auth (assigns the
  default `Plan` on signup).
- `/portal/` — dashboard: a single-email test box plus the caller's recent validations.
- `/portal/batch/`, `/portal/batch/{id}/` — upload a CSV and watch job status/progress live
  (polls `GET /api/batch/{id}/` client-side; a "Download results CSV" link appears once
  `export_ready`).
- `/portal/api-keys/` — create/revoke the caller's own API keys (the raw secret is shown once,
  via a flash message, at creation).

The portal's JS (`static/portal/portal.js`) calls the existing `/api/validate/` and `/api/batch/`
endpoints directly via `fetch()` rather than duplicating pipeline logic, so DRF's auth classes
include `SessionAuthentication` alongside JWT — a logged-in portal session can call those
endpoints too, JWT clients are unaffected. Every portal view scopes its queryset to
`request.user`, so cross-user access to another customer's batch job or API key 404s.

### Batch validation API

- `POST /api/batch/` — multipart CSV upload (field `input_file`; header row with an `email`
  column, or a plain single-column list). Max size/row-count via `BATCH_MAX_UPLOAD_SIZE_BYTES` /
  `BATCH_MAX_EMAILS_PER_JOB`. Returns the job immediately; validation runs asynchronously.
- `GET /api/batch/` — list your own jobs (paginated).
- `GET /api/batch/{id}/` — status/progress/counts for one job.
- `GET /api/batch/{id}/export/` — downloads the results CSV once `export_ready` is true.
  Streamed through an authenticated view, not a public `/media/` URL — batch results are
  customer contact lists plus validation outcomes, not something to leave statically servable.

## Stack

Django 5 · DRF · PostgreSQL 16 · Redis 7 · Celery (+ django-celery-beat) · Nginx · Docker

## Local development

```bash
cp .env.example .env      # adjust as needed
docker compose up -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py load_seed_domains   # seeds disposable/free-provider lists
docker compose exec web python manage.py createsuperuser
```

- API: http://localhost:8000/
- Health check: http://localhost:8000/health/
- Swagger UI: http://localhost:8000/api/docs/
- Admin: http://localhost:8000/admin/
- Customer portal: http://localhost:8000/portal/

Redis is published on host port `6380` (not `6379`) to avoid clashing with a locally running
Redis instance. Only the host-side mapping is affected — containers still talk to each other over
`redis:6379`.

## Without Docker

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

Requires a local PostgreSQL and Redis matching the connection settings in `.env`.

## Tests / lint

Tests run against a real PostgreSQL + Redis (the disposable/free-provider checks use raw Redis
`SADD`/`SISMEMBER`, which locmem/mocks can't back), on `localhost:5432` / `localhost:6380` — the
host ports `docker compose up -d db redis` publishes, not the `db`/`redis` in-network hostnames
`.env` uses.

```bash
docker compose up -d db redis
DATABASE_URL=postgres://email_validation:email_validation@localhost:5432/email_validation \
REDIS_URL=redis://localhost:6380/0 \
  uv run pytest
uv run ruff check .
```

SMTP-facing checks (`smtp_check.py`, `catch_all.py`) are fully mocked in tests — no real network
calls. `dns_check.py` tests mock `dns.resolver`.

## Contributing

`main` is protected: changes land via pull request, the `test` CI check (ruff + pytest) must
pass, and the branch must be up to date with `main` before merging. Direct pushes and force
pushes to `main` are blocked, including for admins.

```bash
git checkout -b your-branch
# make changes
git push -u origin your-branch
gh pr create
```

## Production

```bash
docker compose -f docker-compose.prod.yml up -d
```

Fronts the app with Nginx, runs Gunicorn, and splits Celery workers across queues
(`default,dns,batch` vs. an isolated low-concurrency `smtp` queue — see `config/celery.py`).
Requires `DJANGO_SECRET_KEY` and `ALLOWED_HOSTS` set explicitly in `.env` (no insecure defaults
in `config/settings/prod.py`).
