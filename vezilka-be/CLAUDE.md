# Vezilka Backend - Claude Code Guide

Django 5+ REST API for the Vezilka donation platform. See
[../CLAUDE.md](../CLAUDE.md) for the monorepo-level overview.

## Stack

- **Python 3.12** on Django 6.0 with Django REST Framework.
- **Auth**: `djangorestframework-simplejwt` (access in `Authorization: Bearer`,
  refresh as HttpOnly cookie).
- **Async**: Celery 5 with Redis 7 broker + result backend. Two queues
  (`ocr`, `default`) run as separate worker containers plus a beat container -
  see the Celery section below.
- **DB**: Postgres 17.
- **OCR**: Tesseract OCR with `mkd`, `Latin`, and `Cyrillic` script packs
  installed in the backend image.
- **PDF**: PyMuPDF for ingest, ReportLab + python-bidi for the searchable PDF
  output.
- **Email**: Microsoft Graph (M365) via MSAL client-credentials by default
  (`vezilka_data_donations/email/m365_client.py`); falls back to the Django
  console backend when `AZURE_CLIENT_SECRET` is empty. The earlier Resend
  transport is retired.
- **Admin theme**: `django-unfold` (loaded before `django.contrib.admin` in
  `INSTALLED_APPS`; palette locked to the FE brand; dashboard mounted at
  `/admin/` via Unfold's `DASHBOARD_CALLBACK` → `donations.admin_dashboard`).

Lockfile: `requirements.lock` (pip-compile output). `requirements.txt` is the
abstract spec; bump there and recompile rather than editing the lock by hand.

## Local development

Two ways to run the backend:

1. **Full stack via the root compose file** (recommended - matches prod):
   ```bash
   cd ..
   docker compose up -d --build
   docker compose logs -f backend
   ```
   This starts postgres, redis, backend, celery, frontend, and nginx. Hit
   `http://localhost/api/health/` to verify.

2. **Backend only via `vezilka-be/docker-compose.dev.yml`** (handy for BE-only
   iteration without rebuilding the FE image). Renamed from `docker-compose.yml`
   so `docker compose up` in this directory no longer auto-loads it - pass the
   file explicitly so nobody mistakes it for the prod stack:
   ```bash
   docker compose -f docker-compose.dev.yml up -d --build
   ```

To run a manage.py command against the live stack, exec into the container:

```bash
docker compose exec backend python manage.py <cmd>          # full stack
docker compose -f vezilka-be/docker-compose.dev.yml exec backend python manage.py <cmd>
```

To run **without Docker** (rare; requires a local postgres + redis):

```bash
cd vezilka-be
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env  # fill in DB/Redis URLs
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

## App boundaries

```
vezilka-be/
├── authorization/                Custom email-based User, register, JWT, OAuth,
│   ├── models.py                 password reset, email confirmation.
│   ├── views.py
│   ├── tasks.py                  Email Celery tasks (password reset, confirmation)
│   ├── throttles.py
│   ├── management/commands/      seed_superuser
│   └── templates/                Email subject/body templates
│
├── donations/                    Core domain: source texts + submissions.
│   ├── models.py                 AvailableText, HandwrittenSubmission(+Image),
│   │                             AudioSubmission, OCRSubmission, RawTextDonation
│   │                             (+File), ScannedTextDocument, ScannedTextCheck.
│   ├── choices.py                Status enums + DonationModality + Dialect
│   ├── text_lifecycle.py         State machine for AvailableText reservations
│   │                             (read this before touching reservation logic)
│   ├── leaderboard_points.py     Per-modality point sync on review accept
│   ├── upload_limits.py          File-size + count validation
│   ├── throttles.py              Per-endpoint DRF throttles
│   ├── tasks.py                  Celery: OCR pipeline orchestration + emails
│   │                             + beat janitors (no separate pipeline.py)
│   ├── views.py                  Submission + text reservation REST endpoints
│   ├── views_ocr.py              OCR upload/preview/status/cancel/update/submit
│   ├── views_raw_text.py         Raw drag-and-drop file donations
│   ├── views_check_scanned.py    Scanned-text claim/verify (check-only) flow
│   ├── protected_media.py        Staff-gated + owner-token media serving
│   ├── admin.py                  Django admin registrations
│   ├── admin_dashboard.py        Unfold DASHBOARD_CALLBACK + release-stale view
│   ├── emails.py                 Email helper wrappers
│   ├── serializers.py
│   ├── urls.py
│   ├── management/commands/
│   │   ├── release_stale_text_reservations.py
│   │   ├── fix_stuck_ocr.py          Manual recovery for wedged OCR rows
│   │   ├── ocr_janitor.py            Reap stale PROCESSING / GC intermediates
│   │   └── load_available_texts.py   Bulk loader from JSONL
│   ├── ocr_scripts/              Orchestrated from tasks.py (no pipeline.py):
│   │   ├── tesseract_flow.py     Pre-processing + Tesseract invocation
│   │   ├── hocr_to_json.py       Tesseract hOCR → internal JSON
│   │   └── json_to_searchable_pdf.py  ReportLab + python-bidi output
│   ├── fixtures/                 e.g. available-text-fixture.json
│   ├── migrations/               Numbered + 0009/0011 are data migrations
│   └── templates/                Email + custom admin dashboard
│
├── vezilka_data_donations/       Django project: settings, urls, wsgi, celery
│   ├── settings.py               Env-driven; reads from `.env`
│   ├── urls.py                   Mounts admin + authorization + donations URLs
│   ├── celery.py                 App config: two-queue topology, priority,
│   │                             beat_schedule (tasks live in the apps)
│   ├── emailing.py               Template render + send_templated_email()
│   ├── email/m365_client.py      MSAL token cache + Graph sendMail
│   ├── wsgi.py
│   └── asgi.py
│
├── tests/                        Pytest tests (top-level, not per-app)
│   ├── test_health.py
│   ├── test_email_infra.py
│   └── test_settings_config.py
│
├── scripts/predeploy-check.sh    Smoke + system checks run pre-deploy
├── Dockerfile                    Multi-stage: python:3.12-slim base + tesseract
├── docker-entrypoint.sh          Waits for postgres, migrates + collectstatic
│                                 if RUN_DJANGO_BOOTSTRAP=1, then execs CMD
├── docker-compose.dev.yml        BE-only dev compose (not auto-loaded; pass with -f)
└── manage.py
```

## Donation lifecycle (read before touching `text_lifecycle.py`)

The `AvailableText` table is the source-of-truth pool. Each row has:

- `status` - `available` | `reserved` | `locked` | `consumed`.
- `reserved_by` / `reserved_at` / `reservation_token` - current reservation
  (token is for anonymous flows via `X-Donation-Reservation-Token`).
- `reservation_modality` - which pool the current reservation is held for
  (`audio` or `handwritten`).
- `donated_modalities` - array of accepted modalities; the text leaves the
  corresponding pool once a modality appears here.

Flow per modality:

1. **Reserve** - `GET /api/texts/random/?modality=audio` calls
   `reserve_next_text_for_actor(modality="audio")`. Excludes texts already
   donated for that modality. Sets status=RESERVED, stamps `reservation_modality`.
2. **Lock on submit** - `POST /api/submissions/audio/` calls
   `lock_text_for_pending_submission(modality="audio")` which validates
   ownership (user or token), modality match, then sets status=LOCKED.
3. **Admin review** - `PATCH /api/admin/submissions/audio/<uuid>/` runs
   `apply_text_status_from_submission_review(text, status, modality="audio")`.
   On ACCEPTED → appends modality to `donated_modalities` and sets status back
   to AVAILABLE (or CONSUMED if both modalities are now in the list). On
   REJECTED → status back to AVAILABLE. On PENDING → status stays LOCKED.
4. **Stale reservation cleanup** -
   `python manage.py release_stale_text_reservations` (also called lazily on
   each reserve). TTL is `TEXT_RESERVATION_TTL_HOURS`, default 24.

## Celery

- Broker + result backend: `redis://redis:6379/0` (configured via
  `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` env vars).
- **Two queues, three containers** (see `vezilka_data_donations/celery.py` +
  `docker-compose.yml`). A 25-min OCR job must not head-of-line block a 200ms
  password-reset email, so OCR tasks are routed to a dedicated queue:
  ```
  celery-ocr     → worker -Q ocr      --concurrency=10   # Tesseract/PDF workhorse
  celery-default → worker -Q default  --concurrency=6    # emails + janitors + rest
  celery-beat    → beat (--schedule=/var/lib/celery/celerybeat-schedule)
  ```
  `task_routes` pins `prepare_ocr_submission`, `ocr_page_batch`,
  `finalize_ocr_submission`, and `prepare_scanned_text_document` to `ocr`;
  everything else falls through to `default`. Redis priority emulation is on
  (`priority_steps`), so a new submission's first batch is enqueued at
  priority 9 to get a fast first impression.
- Beat schedule: `mark_stale_processing_failed` (5 min),
  `cleanup_ocr_intermediates` (24 h), `expire_stale_scanned_text_claims`
  (5 min).
- Task soft/hard limits in env: `CELERY_TASK_SOFT_TIME_LIMIT` (default 25 min),
  `CELERY_TASK_TIME_LIMIT` (default 30 min); OCR jobs can be long.
- `CELERY_WORKER_MAX_TASKS_PER_CHILD=20` to defend against per-task memory
  growth; `CELERY_TASK_REJECT_ON_WORKER_LOST=True`.
- Tasks live in `donations/tasks.py` (OCR + donation emails + janitors) and
  `authorization/tasks.py` / `contact/tasks.py` (auth + contact emails).

To dispatch a one-off task from the running stack:
```bash
docker compose exec backend python manage.py shell
>>> from donations.tasks import prepare_ocr_submission
>>> prepare_ocr_submission.delay(<submission_id>)
```

## OCR pipeline

Upload → preprocess → Tesseract → hOCR → JSON → preview PDF →
(user edits) → searchable PDF.

- Languages installed: `mkd` (Macedonian), `script/Latin`, `script/Cyrillic`.
  Choose with `?lang=` on upload (FE maps `latin` / `cyrillic` to the
  appropriate Tesseract identifier).
- Batching: each PDF is split into pages, each page processed independently;
  `completed_batch_count` / `total_batch_count` drive the FE progress bar.
- Output retention: searchable PDFs live for `OCR_DOWNLOAD_RETENTION_DAYS`
  (default 10) after which they may be GC'd.
- Edits: the FE can mutate `latest_ocr_json` via `PATCH /api/ocr/update/<id>/`
  before the final submit.

For Tesseract-quality work, hop into the `ocr-pipeline` subagent - it's scoped
to `donations/ocr_scripts/` and knows about hOCR + python-bidi quirks.

## Database conventions

- Postgres 17, single schema. No multi-tenant separation.
- UUID primary keys throughout (`models.UUIDField(default=uuid.uuid4)`).
- All status enums are `TextChoices` in `donations/choices.py` (e.g.
  `TextAvailabilityStatus`, `SubmissionStatus`, `OCRSubmissionStatus`,
  `DonationModality`).
- `created_at` / `updated_at` are `db_index=True` everywhere - donations admin
  routinely sorts by them.
- For arrays / Postgres-specific fields: `django.contrib.postgres` is in
  `INSTALLED_APPS`; use `ArrayField` and add a `GinIndex` if you query with
  `__contains`.

### Migration etiquette

- New schema changes → add a numbered file under `donations/migrations/` or
  `authorization/migrations/`. Make sure dependencies line up.
- Heavy data migrations (e.g. backfill, reset) → `RunPython` with a
  `reverse_code` (or `migrations.RunPython.noop` if irreversible). Wrap any
  loop in batches if the table is big - we have ~5,500 `AvailableText` rows
  today but that will grow.
- Migration runs automatically on backend container start when
  `RUN_DJANGO_BOOTSTRAP=1` is set (only the web container, never celery).
- Take a `pg_dump --data-only -t <table>` to `~/backups/` before any migration
  that touches existing rows in production.
- The `migration-reviewer` subagent is a read-only auditor - invoke it on new
  migrations before merging.

## Testing

```bash
# Inside the backend container
docker compose exec backend pytest -x

# Single file
docker compose exec backend pytest tests/test_health.py -x

# Single test
docker compose exec backend pytest tests/test_health.py::test_health_endpoint -x
```

Tests live at the top-level `tests/` directory (not per-app). pytest-django
discovers them. Database is created/destroyed per test session.

## Lint / format

- `ruff` via pre-commit (`.pre-commit-config.yaml`). `ruff check --fix`,
  then `ruff format`. Migrations are excluded.
- Install hooks locally: `pre-commit install` inside `vezilka-be/`.

## Dependency hygiene

`requirements.txt` is the abstract spec; `requirements.lock` is the
pip-compile output that's actually installed. Bump in the txt, recompile
the lock:

```bash
cd vezilka-be
docker run --rm -v "$PWD":/src -w /src python:3.12-slim sh -c \
  "pip install --quiet pip-tools && \
   pip-compile --upgrade --output-file=requirements.lock \
               --strip-extras --no-annotate --no-header requirements.txt"
```

Before merging a dep bump, scan for known CVEs against the resulting lock:

```bash
docker run --rm -v "$PWD":/src -w /src python:3.12-slim sh -c \
  "pip install --quiet pip-audit && pip-audit -r requirements.lock --format columns"
```

A clean `pip-audit` is the pre-merge bar for any PR that touches
`requirements.txt` / `requirements.lock`. After a bump, rebuild *and*
recreate the backend image's containers - `backend`, `celery-ocr`,
`celery-default`, `celery-beat` (see Common pitfalls) - then smoke
the affected paths: OCR (Pillow / PyMuPDF / ReportLab), auth
(cryptography / Django), and email (M365 Graph - see
`vezilka_data_donations/email/m365_client.py`; the earlier Resend
integration was retired).

## Common pitfalls

- **`backend` and the three celery services build SEPARATE images** - each has
  its own `build:` from `./vezilka-be` (`vezilka-backend`, `vezilka-celery-ocr`,
  `vezilka-celery-default`, `vezilka-celery-beat`). `docker compose build backend`
  rebuilds ONLY the backend image; `up --force-recreate` of the celery services
  then recreates them from their own STALE images, leaving workers on old code.
  This silently breaks task-layer changes (e.g. a new `ContactSource` value made
  the partner-support email task raise `ValueError` only in the worker). On ANY
  BE code change, **build all four, then recreate all four**:
  ```
  docker compose build backend celery-ocr celery-default celery-beat
  docker compose up -d --no-deps --force-recreate backend celery-ocr celery-default celery-beat
  ```
  Web-only changes (views/serializers) need just `backend`; anything a Celery
  task imports needs the celery images rebuilt too. To confirm parity:
  `docker compose images backend celery-default` (compare CREATED timestamps).
- **The backend container runs as uid 1001 (`app`)**, not root. The media and
  static bind mounts must be readable/writable by that uid on the host. **They
  are on different disks** - media was relocated to the 1 TB volume on
  2026-06-22 and is **not** under `./data/`:
  - media  → `/mnt/data/vezilka/media` (1 TB volume `/dev/vdb`)
  - static → `./data/static` (root disk)

  See the authoritative host-path table in [../CLAUDE.md](../CLAUDE.md). On the
  existing deploy host the ownership already matches (verify with
  `stat -c %u /mnt/data/vezilka/media`). For a fresh host, or after restoring a
  backup written by a root container, run a one-time chown via a throwaway
  container:
  ```bash
  docker run --rm \
      -v "$PWD/data/static:/s" -v "/mnt/data/vezilka/media:/m" \
      alpine chown -R 1001:1001 /s /m
  ```
  Override the image's uid at build time with
  `docker compose build --build-arg APP_UID=<n> --build-arg APP_GID=<n>`
  if a different host uid owns those dirs.
- **Settings reload requires container restart.** Adding to `INSTALLED_APPS`
  (e.g. `django.contrib.postgres`) means rebuild + recreate, not just code copy.
- **DRF's `bulk_create` skips `Model.save()`** - set `character_length` and
  any other save-time fields manually before bulk insert.
- **Anonymous donation tokens are passed as a request header**, not a body
  field: `X-Donation-Reservation-Token: <hex>`. Don't try to bake them into
  the JSON.
