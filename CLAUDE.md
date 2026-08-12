# Vezilka - Claude Code Guide (root)

This file is the entry point Claude Code reads when working in this repo. It
sticks to monorepo-wide context; for stack-specific guidance load:

- [vezilka-be/CLAUDE.md](vezilka-be/CLAUDE.md) - Django + Celery + Postgres + Redis + OCR pipeline.
- [vezilka-fe/CLAUDE.md](vezilka-fe/CLAUDE.md) - Next.js 16 + React 19 + Tailwind + Zustand.
- [ocr-api/CLAUDE.md](ocr-api/CLAUDE.md) - FastAPI dots.ocr OCR engine (runs on the GPU box, called over Tailscale; new for the OCR-service work).

## What this platform does

Vezilka is a crowdsourced **Macedonian-language text donation platform**.
Users contribute through five flows, surfaced as donation cards on `/` and
`/contribute` (single source of truth: `vezilka-fe/lib/donation-cards.js`):

1. **Audio recordings** (`/donate-audio`) - reading a source text aloud.
2. **Handwriting transcriptions** (`/donate-handwriting`) - typing the contents
   of a handwritten image or transcribing one against a system-provided source
   text.
3. **OCR submissions** (`/ocr`) - uploading scanned documents; the system runs
   Tesseract (`mkd` + `Latin` + `Cyrillic` script packs) and the user
   proof-reads / edits the recognised text before generating a searchable PDF.
4. **Raw text donations** (`/donate-text`) - drag-and-drop of files (PDF / image
   / Word docs) stored as-is for admin review; no OCR, no editor
   (`RawTextDonation`, `donations/views_raw_text.py`).
5. **Scanned-text checks** (`/check-text`) - admins pre-OCR a PDF into the
   `ScannedTextDocument` pool; users lease a slice of pages and verify the
   recognised text page-by-page in the OCR editor (check-only mode)
   (`ScannedTextCheck`, `donations/views_check_scanned.py`).

(A seventh donation card, `/check-donations` - community review of donated
content - is still an under-construction placeholder.)

Only **audio** and **handwriting** draw from the shared `AvailableText` corpus
and its reservation lifecycle; OCR, raw text, and scanned-text checks each have
their own models. Contributors earn leaderboard points; admins review
submissions and award them. A single `AvailableText` can be donated
**independently** through audio and handwriting and is only retired once both
modalities are accepted - see issue #11 and `donations/text_lifecycle.py`.

## Topology

```mermaid
flowchart LR
    user[Browser]
    nginx[nginx :80 / :443]
    fe[Next.js standalone :3000]
    be[Django + gunicorn :8000]
    celery[Celery worker]
    pg[(Postgres 17)]
    redis[(Redis 7)]
    media[(/mnt/data/vezilka/media)]

    user --> nginx
    nginx -- /api/, /admin/ --> be
    nginx -- /static/, /media/ --> media
    nginx -- everything else --> fe
    be --> pg
    be --> redis
    be --> media
    celery --> redis
    celery --> pg
    celery --> media
```

- nginx is the only port published to the host (port 80).
- Backend and frontend never talk to each other directly - everything goes
  through nginx so `Host`, `X-Forwarded-Proto`, and same-origin cookies work.

## Host paths (authoritative)

**Uploaded media does NOT live under `./data/`.** It was relocated to the 1 TB
volume on 2026-06-22; everything else stayed on the root disk. Document this
here and reference it elsewhere rather than restating a path - the drift between
this table and reality is what makes for expensive mistakes.

| Bind mount | Host path | Disk |
|---|---|---|
| **media** (uploads, generated PDFs) | **`/mnt/data/vezilka/media`** | `/dev/vdb` - 1 TB volume |
| static (`collectstatic` output) | `./data/static` | `/dev/vda1` - root |
| postgres | `./data/postgres` | root (owned `uid:999`) |
| redis | `./data/redis` | root |
| celery-beat schedule | `./data/celery-beat` | root |

All are gitignored. Media is mounted into `backend`, `celery-ocr`,
`celery-default` (rw) and `nginx` (ro); `backend` and celery run as **uid 1001**,
so both media and static must be writable by that uid.

> `docker-compose.yml` is the authority, not this file. Prose drifts - verify
> with `docker compose config` or `docker inspect <container>`.
>
> `docker-compose.dev.yml` deliberately uses a **separate** `./data/media-dev`
> so a dev stack can never write into production donations.

## Repo layout

```
.
├── vezilka-be/                  Django backend (see its CLAUDE.md)
├── vezilka-fe/                  Next.js frontend (see its CLAUDE.md)
├── docker/                      nginx.conf for the reverse proxy
├── docker-compose.yml           Full stack: postgres + redis + backend + celery + frontend + nginx
├── data/                        Runtime bind mounts (postgres, redis, static) - gitignored
│                                NOTE: media lives at /mnt/data/vezilka/media, not here.
│                                See "Host paths (authoritative)" above.
├── .env.docker.example          Template for the production `.env`
├── .env                         Real secrets - gitignored
└── .claude/                     Subagents and project-level Claude Code config
```

Note: `vezilka-be/docker-compose.dev.yml` also exists; it is a BE-only dev
convenience and is **not** the production stack. It is *not* auto-loaded -
pass it explicitly: `docker compose -f vezilka-be/docker-compose.dev.yml up`.
Use the root `docker-compose.yml` for anything that includes the frontend or
nginx.

## How the services talk

- **FE → BE**: relative URLs through nginx. The FE reads `API_BASE_URL` from
  `lib/api.js`, which is empty by default → calls go to `/api/...` on the same
  origin and nginx proxies them to `backend:8000`.
- **Auth**: JWT pair from `djangorestframework-simplejwt`.
  - Access token is held in memory by `AuthContext.jsx` and sent as
    `Authorization: Bearer …`.
  - Refresh token is an `HttpOnly` cookie set by `/api/token/` and read by
    `/api/token/refresh/` (credentials: include).
  - Anonymous flows use a per-resource ownership header instead of a session,
    one per flow: `X-Donation-Reservation-Token` (reserved `AvailableText`),
    `X-OCR-Submission-Token` (OCR job), `X-Raw-Text-Donation-Token` (raw
    upload), and `X-Scanned-Text-Claim-Token` (scanned-text page lease).
- **Async work**: Celery + Redis (broker + result backend). OCR pipeline and
  email delivery are the two main task families.

## Conventions

### Commit messages

Conventional-commit style - `type(scope): subject`. Recent history shows:

```
feat(donations): allow AvailableText to be donated in both modalities
feat(fe):        pass donation modality through random-text fetch
fix(ocr):        disable Ажурирај for anonymous users with hover tooltip
chore(repo):     harden root .gitignore against credential leaks
deploy:          dockerize stack (postgres, redis, gunicorn, celery, next, nginx)
```

Types we use: `feat`, `fix`, `chore`, `deploy`. Scopes follow the directory or
domain (e.g. `donations`, `ocr`, `fe`, `repo`). Keep the subject in imperative
mood under ~70 chars and put detail in the body - multi-paragraph descriptions
are welcome.

### Branch naming

Recent feature work used `fix/<slug>` (e.g. `fix/ocr-anon-update-button`).
Use `feat/<slug>`, `fix/<slug>`, `chore/<slug>`, `deploy/<slug>` to match the
commit type. Push directly to `main` is accepted for small, single-author work
on this team; anything substantive should go through a PR for review.

### Secrets

- `.env` (project root) - production secrets, gitignored.
- `.env.docker.example` (project root) - sanitised template for the same.
- `vezilka-be/.env.example` - BE-only dev fallback template.
- `vezilka-fe/.env` is rarely needed; the FE inherits `NEXT_PUBLIC_*` at build
  time and uses relative URLs for the API.
- The repo-level `.gitignore` is defence-in-depth - it blocks `.env`, `*.pem`,
  `*.key`, `.git-credentials`, `.netrc`, cloud-provider creds, DB dumps, and
  bind-mounted runtime data. Keep it that way.

### Environments

Only one deployment currently:
- **Production** - `https://doniraj.vezilka.ai/`, fronted by nginx with a
  Let's Encrypt cert. nginx redirects port 80 → 443 and forwards
  `X-Forwarded-Proto` so Django sees the request as secure
  (`SECURE_PROXY_SSL_HEADER_NAME=HTTP_X_FORWARDED_PROTO` in `.env`).
  Refresh / session / CSRF cookies all ship with `Secure=True`; HSTS is
  on for one year + `includeSubDomains` + `preload` via the nginx
  response header. `DJANGO_ENV` is still `staging` because the Microsoft
  365 / Graph credentials (`AZURE_TENANT_ID` / `AZURE_CLIENT_ID` /
  `AZURE_CLIENT_SECRET` / `M365_SENDER_UPN`) haven't been provisioned
  yet - the prod-mode boot guard refuses to come up without them.
  Flip `DJANGO_ENV=production` once M365 is wired. (The earlier
  Resend transport was replaced by the M365 Graph client - see
  `vezilka_data_donations/email/m365_client.py`.)

### Where things live (quick map)

- DB models: `vezilka-be/donations/models.py`, `vezilka-be/authorization/models.py`.
- Donation lifecycle state machine: `vezilka-be/donations/text_lifecycle.py`.
- OCR pipeline scripts: `vezilka-be/donations/ocr_scripts/`.
- Submission throttles: `vezilka-be/donations/throttles.py`.
- Frontend pages (App Router): `vezilka-fe/app/`.
- Auth context + token refresh: `vezilka-fe/context/AuthContext.jsx`.
- Donation text context: `vezilka-fe/context/TextContext.jsx`.

## Tasks Claude is good at, project-flavoured

- Adding fields to existing Django models + writing safe Postgres migrations.
- Editing the donation lifecycle (`text_lifecycle.py`) and verifying the change
  in the running container via `manage.py shell` smoke tests.
- Frontend component edits in the App Router (Tailwind + Zustand).
- OCR pipeline debugging (Tesseract language packs, batch progress, searchable
  PDF generation via ReportLab).

For deep work in either stack, hop into its CLAUDE.md first.

## Subagents

Specialist agents live in `.claude/agents/`:

- `be-django-expert` - Django/DRF/Celery backend changes.
- `fe-next-expert` - Next.js 16 / React 19 / Tailwind / Zustand frontend changes.
- `ocr-pipeline` - narrow specialist for `donations/ocr_scripts/` and Tesseract.
- `migration-reviewer` - read-only auditor for new Django migrations.
- `security-reviewer` - read-only review for secrets, OWASP, auth/authz issues.

Invoke explicitly when the task fits - they have curated tool allowlists and
project context the generic agent lacks.
