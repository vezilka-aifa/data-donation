# Vezilka Donate

**An open-source platform for crowdsourcing language data.**

Vezilka collects text, speech, and handwriting from native speakers of a
language so that the resulting corpus can be used to train and evaluate AI
models. It runs in production for **Macedonian** at
<https://doniraj.vezilka.ai/>, built at the Faculty of Computer Science and
Engineering, Ss. Cyril and Methodius University in Skopje.

This repository is the full stack behind it: backend, frontend, OCR pipeline,
and deployment. It is published so that teams working on **other
under-resourced languages** can run the same thing for their own country
instead of rebuilding it.

Built by [Stefan Trajanovski](https://github.com/trajanovski77), sole developer
on the project ([LinkedIn](https://www.linkedin.com/in/stefan-trajanovski-183416420/)).

> **New here?** Read [Quick start](#quick-start) to get it running locally in
> about ten minutes, then
> [Adapting Vezilka to your language](#adapting-vezilka-to-your-language) for
> the checklist of everything that is Macedonia-specific.

---

## Table of contents

1. [What the platform does](#what-the-platform-does)
2. [Architecture](#architecture)
3. [Quick start](#quick-start)
4. [Adapting Vezilka to your language](#adapting-vezilka-to-your-language)
5. [Loading your source corpus](#loading-your-source-corpus)
6. [Repository map](#repository-map)
7. [Configuration](#configuration)
8. [Going to production](#going-to-production)
9. [Day-to-day operations](#day-to-day-operations)
10. [Testing](#testing)
11. [Troubleshooting](#troubleshooting)
12. [Deeper documentation](#deeper-documentation)
13. [Author](#author)
14. [Contributing, licence, contact](#contributing-licence-contact)

---

## What the platform does

Contributors, anonymous or signed in, donate language data through several
flows, surfaced as cards on the home page and `/contribute`:

| Flow | Route | What the contributor does |
|---|---|---|
| **Raw text donation** | `/donate-text` | Drag-and-drops PDFs, images or Word documents; stored as-is for admin review. |
| **Audio recording** | `/donate-audio` | Reads a source text aloud and records it in the browser. |
| **Handwriting** | `/donate-handwriting` | Uploads a photo of handwriting and types its contents, or transcribes a system-provided text. |
| **OCR submission** | `/ocr` | Uploads a scan; the system OCRs it, the user proof-reads the recognised text, and a searchable PDF is produced. |
| **Scanned-text check** | `/check-text` | Admins pre-OCR a document; users lease a slice of pages and verify the recognised text page-by-page. |
| **Community review** | `/check-donations` | Peer review of other people's donations. |

Supporting systems that come with it:

- **Accounts and auth.** Email/password with confirmation, Google and Facebook
  sign-in, JWT sessions, password reset.
- **Gamification.** Points per accepted donation, an individual leaderboard,
  plus **groups** (e.g. school classes) and **organizations** (e.g. companies,
  universities) with their own leaderboards and invitation flows.
- **Admin back-office.** A django-unfold admin for reviewing and accepting
  submissions, with an append-only audit log.
- **Public donation API.** Versioned endpoints so AI crawlers and a browser
  extension can donate programmatically. See
  [`docs/public-donation-api.md`](docs/public-donation-api.md).
- **Anonymous participation.** Every flow works without an account, using a
  per-resource ownership token instead of a session.

Audio and handwriting donations draw from a shared corpus of source texts
(`AvailableText`) with a reservation lifecycle, so two people never get the same
text at the same time. The other flows carry their own models.

## Architecture

```mermaid
flowchart LR
    user[Browser]
    nginx[nginx :80 / :443]
    fe[Next.js standalone :3000]
    be[Django + gunicorn :8000]
    celery[Celery workers]
    pg[(Postgres 17)]
    redis[(Redis 7)]
    media[(media volume)]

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

| Service | Routing | Purpose |
|---|---|---|
| nginx | `:80` / `:443` on the host | Reverse proxy, TLS, security headers, rate limits |
| frontend | `/` | Next.js 16 (App Router), React 19, Tailwind |
| backend | `/api/`, `/admin/` | Django 6 + DRF under gunicorn |
| celery-ocr | internal | `ocr` queue: Tesseract and PDF work |
| celery-default | internal | `default` queue: email, janitors, everything else |
| celery-beat | internal | Scheduled jobs (stale reservations, OCR janitor) |
| postgres | internal | Database |
| redis | internal | Celery broker and result store |

nginx is the only port published to the host. The frontend and backend never
talk directly. Everything goes through nginx so that cookies, `Host` and
`X-Forwarded-Proto` behave the same way in dev and in production.

**Stack:** Python 3.12, Django 6.0, DRF, Celery 5, Postgres 17, Redis 7,
Tesseract, Next.js 16, React 19, Tailwind. An optional GPU-hosted FastAPI OCR
engine (`ocr-api/`) can replace Tesseract for higher accuracy; it is not
required.

## Quick start

**Prerequisites:** Docker and Docker Compose v2, and about 5 GB of free disk.

```bash
git clone https://github.com/trajanovski77/vezilka-data-platform-oss.git vezilka
cd vezilka

# 1. Copy the env template and fill in the secrets.
#    Minimum to edit: SECRET_KEY and DB_PASSWORD. Everything else has a
#    working default; leave AZURE_CLIENT_SECRET empty and outgoing email
#    falls back to Django's console backend (printed to the logs).
cp .env.docker.example .env
$EDITOR .env

# 2. Create the media directory and give it to the container's uid.
#    docker-compose.yml still carries the original deployment's absolute
#    path (/mnt/data/vezilka/media, a dedicated 1 TB volume). Either point
#    it somewhere local, or create that path. The backend runs as uid 1001
#    and cannot write a directory that Docker auto-creates as root.
sudo mkdir -p /mnt/data/vezilka/media && sudo chown -R 1001:1001 /mnt/data/vezilka/media

# 3a. Dev stack: Django runserver plus `next dev`, source bind-mounted,
#     hot reload through nginx (including HMR over WebSocket).
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d

# 3b. ...or the production-shaped stack: gunicorn plus Next standalone.
docker compose up -d
```

> The dev override deliberately uses a separate `./data/media-dev` directory, so
> a dev stack can never write into production donations.

The app is then at <http://localhost/>, and `curl localhost/api/health/` should
return OK.

Create an admin account for `/admin/`:

```bash
docker compose exec backend python manage.py createsuperuser
```

Create a normal, email-confirmed contributor account without going through the
email flow:

```bash
docker compose exec backend python manage.py shell -c "
from django.contrib.auth import get_user_model
from django.utils import timezone
u = get_user_model().objects.create_user(
    email='you@example.com', password='ChangeMe!23',
    username='you', first_name='You', last_name='Smith')
u.email_confirmed_at = timezone.now(); u.save()"
```

At this point you have a running Macedonian platform. The next section is how
you make it yours.

## Adapting Vezilka to your language

Nothing about the domain logic is Macedonian. Donations, reservations, points,
review, groups and OCR are all language-agnostic. The language-specific parts
are concentrated in the places below. Work down the list; the first three get
you a usable platform in your language, and the rest are polish.

### 1. Interface language and copy

The frontend ships a small i18n layer. Macedonian (`mk`) is the default locale
and English (`en`) is a complete second translation, so you have a worked
example of adding a locale rather than an empty file to start from.

| What | Where |
|---|---|
| Locale registry (add your language, set the default) | `vezilka-fe/i18n/config.js` |
| Message catalogues | `vezilka-fe/messages/mk.json`, `en.json` |
| Source copy modules (titles, descriptions, errors, legal pages) | `vezilka-fe/lib/copy/` |
| Toggle for showing the language switcher | `NEXT_PUBLIC_ENABLE_ENGLISH_UI` in `.env` |

The practical path: copy `messages/mk.json` to `messages/<your-locale>.json`,
translate the values, add an entry to `localeRegistry` in `i18n/config.js` with
`isDefault: true`, and drop a flag SVG into `vezilka-fe/public/images/flags/`.
Exactly one locale must be marked as the default, or the config throws at build
time.

Emails are separate React templates in `vezilka-fe/emails/` and Django
templates under `vezilka-be/*/templates/`. Both need translating.

### 2. Language gate on donated text

Donated text is checked so that the corpus stays in the target language. The
gate uses [Lingua](https://github.com/pemistahl/lingua-py), which distinguishes
closely related languages that simpler detectors confuse.

- `vezilka-be/donations/language_detect.py`: set the target language and the
  candidate set. Keep the languages your contributors are most likely to submit
  by mistake, such as neighbouring or colonial languages.
- `PUBLIC_DONATION_MIN_LANG_CONFIDENCE` in `.env`: the confidence threshold,
  default `0.5`. Raise it if unrelated text gets through, lower it if genuine
  donations are being rejected.

### 3. OCR language packs

- `vezilka-be/Dockerfile` installs `tesseract-ocr-mkd` plus the Latin and
  Cyrillic script packs. Swap in the
  [Tesseract language pack](https://github.com/tesseract-ocr/tessdata) for your
  language and the script or scripts it uses.
- `vezilka-be/donations/ocr_scripts/tesseract_flow.py` defaults to `lang="mkd"`.
  Change the default to your Tesseract language code.
- If your writing system is right-to-left, check the searchable-PDF generator
  (`json_to_searchable_pdf.py`). It already uses `python-bidi`, but the layout
  will need testing.
- Higher accuracy is available through the optional GPU OCR service in
  `ocr-api/` (`OCR_RECOGNITION_BACKEND=remote`). See
  [`ocr-api/CLAUDE.md`](ocr-api/CLAUDE.md).

### 4. Geography and demography

Contributors optionally record where they live, which is used for coverage
statistics.

- `vezilka-be/authorization/municipalities.py`: the 80 municipalities of North
  Macedonia plus an "outside the country" sentinel.
- `vezilka-fe/lib/municipalities.js`: the frontend mirror. **The two lists must
  match**, or saving a profile returns a 400.

### 5. Dialects

Audio and handwriting donors are asked whether the text is in the standard
language, and if not, which regional variety.

- The `Dialect` enum in `vezilka-be/donations/choices.py`. Replace it with your
  language's varieties.
- `DIALECT_GROUPS` in the frontend's `DialogDonationMeta.jsx`, which is the
  grouped presentation of the same list. Both sides must be updated together.

If dialect collection is not relevant for you, leaving only `STANDARD` and
`UNKNOWN` is a valid configuration.

### 6. Branding, legal and institutional text

- Logos, illustrations and fonts live in `vezilka-fe/public/`.
- Terms and Privacy Policy are the `/terms` and `/privacy` routes in
  `vezilka-fe/app/`, with copy in `vezilka-fe/lib/copy/legal.js`. **Have these
  reviewed against your own jurisdiction's data-protection law.** The current
  text is written for GDPR as applied in North Macedonia and names the
  originating university.
- The `/about`, `/mission`, `/partners` and `/tutorial` pages carry
  project-specific narrative and partner logos.
- Footer attribution and the site name appear throughout the copy modules and
  in the `NEXT_PUBLIC_*` metadata.

### 7. Feature flags

Two of the flows ship disabled by default, so you can launch with a smaller
surface and enable them once your OCR setup is tuned:

```dotenv
NEXT_PUBLIC_OCR_ENABLED=false
NEXT_PUBLIC_CHECK_TEXT_ENABLED=false
```

Cards for disabled features disappear from the home page and `/contribute`
automatically.

### 8. Locale-adjacent settings

```dotenv
TIME_ZONE=Europe/Skopje          # your timezone
ALLOWED_HOSTS=...                # your domain
CORS_ALLOWED_ORIGINS=...         # your domain
CSRF_TRUSTED_ORIGINS=...         # your domain
PUBLIC_BASE_URL=...              # your domain, used in outgoing email links
DEFAULT_FROM_EMAIL=...           # your sender address
```

## Loading your source corpus

Audio and handwriting donations are read from `AvailableText` rows: short
passages, one per row, that contributors are asked to read aloud or transcribe.
You need a few thousand of these before launch. The production Macedonian
instance runs on roughly 5,500 passages sourced from public-domain literature.

Prepare a JSONL file, one JSON object per line, each with a `digital_text`
field:

```jsonl
{"digital_text": "A passage of two to four sentences in your language ..."}
{"digital_text": "Another passage ..."}
```

Then load it:

```bash
docker compose cp corpus.jsonl backend:/tmp/corpus.jsonl

# Validate first. Parses, length-checks and de-dupes without writing.
docker compose exec backend python manage.py load_available_texts \
    /tmp/corpus.jsonl --dry-run

docker compose exec backend python manage.py load_available_texts \
    /tmp/corpus.jsonl --book "Title of the source work"
```

Options: `--min-len` and `--max-len` bound the passage length (defaults 200 and
380 characters, tuned so that a passage takes roughly 20 to 30 seconds to read
aloud), `--batch-size` controls the insert batch, and `--book` attributes every
loaded row to a source work. Exact-duplicate texts are skipped, so the command
is safe to re-run.

Choose sources you have the right to redistribute. Donated recordings and
transcriptions are published as an open dataset, and the source text travels
with them.

## Repository map

```
.
├── vezilka-be/              Django backend
│   ├── authorization/       Users, JWT, OAuth, email confirmation, onboarding
│   ├── donations/           Core domain: texts, submissions, OCR, review
│   │   ├── models.py            AvailableText + every submission type
│   │   ├── text_lifecycle.py    Reservation state machine (read before editing)
│   │   ├── leaderboard_points.py
│   │   ├── ocr_scripts/         Tesseract, hOCR, JSON, searchable PDF
│   │   ├── tasks.py             Celery: OCR orchestration, email, janitors
│   │   └── management/commands/ load_available_texts, janitors, API keys
│   ├── groups/              Group leaderboards and invitations
│   ├── organizations/       Organization leaderboards and invitations
│   ├── contact/             Contact form
│   ├── audit/               Append-only audit log
│   ├── tests/               pytest suite
│   └── vezilka_data_donations/  Settings, URLs, Celery app, email transport
│
├── vezilka-fe/              Next.js frontend
│   ├── app/                 App Router routes (one directory per page)
│   ├── components/          UI components
│   ├── context/             AuthContext (JWT), TextContext (donation flow)
│   ├── lib/                 API clients, copy modules, feature flags
│   ├── i18n/                Locale registry and message loading
│   ├── messages/            Translation catalogues
│   └── emails/              React-Email templates
│
├── ocr-api/                 Optional FastAPI OCR engine for a GPU box
├── docker/                  nginx configuration
├── docs/                    Public API guide
├── docker-compose.yml       Production-shaped stack
├── docker-compose.dev.yml   Dev override (hot reload)
├── docker-compose.test.yml  Isolated stack for the test suite
└── .env.docker.example      Annotated template for .env
```

## Configuration

Everything is environment-driven through a single `.env` at the repository
root. [`.env.docker.example`](.env.docker.example) is the annotated template and
the authoritative list; every variable is documented inline there. The main
groups:

- **Django core.** `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DJANGO_ENV`.
- **Security.** Cookie flags, HSTS, SSL redirect, proxy SSL header.
- **Database and Redis.** Connection details for both.
- **Email.** Microsoft 365 Graph by default (`AZURE_*`, `M365_SENDER_UPN`),
  falling back to the console backend when unset. Any SMTP provider can be
  substituted through `EMAIL_BACKEND`.
- **Social auth and captcha.** `GOOGLE_CLIENT_ID`, `RECAPTCHA_*`.
- **Throttles.** A named rate for every sensitive endpoint (login,
  registration, password reset, each upload flow).
- **Upload limits.** Maximum size and file count per flow.
- **Celery.** Concurrency, prefetch, time limits, queue routing.
- **Feature flags.** `NEXT_PUBLIC_OCR_ENABLED`,
  `NEXT_PUBLIC_CHECK_TEXT_ENABLED`, `NEXT_PUBLIC_ENABLE_ENGLISH_UI`.

`DJANGO_ENV=production` activates a boot guard that refuses to start if
production-critical settings (a real secret key, non-debug, a working email
transport) are missing. Use `staging` while you are still filling things in.

## Going to production

The reference deployment is a single Linux VM running the compose stack behind
nginx with a Let's Encrypt certificate. Broad strokes:

1. Point your domain at the host and put the real values in `.env`
   (`ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`,
   `PUBLIC_BASE_URL`).
2. Issue a TLS certificate and mount it into the nginx container. The config in
   [`docker/nginx.conf`](docker/nginx.conf) already redirects `:80` to `:443`,
   forwards `X-Forwarded-Proto`, and sets HSTS and the security headers.
3. Decide where uploads live. Media is a bind mount and it grows fast, with
   audio and scans dominating. `docker-compose.yml` currently points at
   `/mnt/data/vezilka/media`, the dedicated volume on the original host. Change
   it to your own path in the `backend`, `celery-ocr`, `celery-default` and
   `nginx` services (nginx mounts it read-only). Static output goes to
   `./data/static`. Both must be writable by **uid 1001**, which is what the
   backend and Celery containers run as.
4. `docker compose up -d --build`. The backend entrypoint runs `migrate` and
   `collectstatic` at boot when `RUN_DJANGO_BOOTSTRAP=1`.
5. Set up `pg_dump` backups before you have real donations to lose.

Rebuilding after a code change needs care: the backend and the three Celery
services build **separate images from the same source**, so all four must be
rebuilt and recreated together, or the workers will silently keep running old
code.

```bash
docker compose build backend celery-ocr celery-default celery-beat frontend
docker compose up -d --no-deps --force-recreate \
    backend celery-ocr celery-default celery-beat frontend
docker compose restart nginx    # so nginx re-resolves the new container IPs
```

## Day-to-day operations

```bash
# Logs
docker compose logs -f                    # everything
docker compose logs -f backend            # one service

# Django management
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py shell
docker compose exec backend python manage.py createsuperuser

# Release reservations abandoned by contributors who never submitted
docker compose exec backend python manage.py release_stale_text_reservations

# Recover OCR jobs wedged in PROCESSING
docker compose exec backend python manage.py fix_stuck_ocr

# Stop
docker compose down                       # keep data
docker compose down --volumes             # also wipe postgres / redis state
```

Scheduled jobs run automatically through celery-beat: stale OCR reaping every
five minutes, expired scanned-text claims every five minutes, and
intermediate-file cleanup daily.

## Testing

```bash
# Backend (pytest)
docker compose exec backend pytest -x
docker compose exec backend pytest tests/test_health.py -x

# Frontend (vitest)
cd vezilka-fe && npm test
```

`docker-compose.test.yml` brings up an isolated stack with a separate database
and media directory, if you want to run the suite without touching your dev
data.

Linting: `ruff` on the backend through pre-commit, ESLint on the frontend.

## Troubleshooting

**Permission errors writing to media or static on a fresh host.**
The backend container runs as uid 1001. Fix the ownership once with a throwaway
container:

```bash
docker run --rm -v "$PWD/data/static:/s" -v "/mnt/data/vezilka/media:/m" \
    alpine chown -R 1001:1001 /s /m
```

Substitute whatever media path you set in `docker-compose.yml`. You can also
build with a different uid:
`docker compose build --build-arg APP_UID=<n> --build-arg APP_GID=<n>`.

**nginx returns 502 right after recreating a container.**
nginx caches upstream IPs at startup. Run `docker compose restart nginx`.

**`$DB_PASSWORD must be set in .env (no fallback)`.**
There is deliberately no default database password. Set it in `.env`.

**The frontend container exits with code 0 after switching back from dev mode.**
The dev override builds the frontend image at the `builder` stage, which has no
`server.js` for production mode to run. Rebuild once:
`docker compose build frontend && docker compose up -d --no-deps
--force-recreate frontend && docker compose restart nginx`.

**Migrations did not run.** `RUN_DJANGO_BOOTSTRAP=1` triggers migrate at boot
for the backend web container only. Run it manually with
`docker compose exec backend python manage.py migrate`.

**Email is not being delivered.** With `AZURE_CLIENT_SECRET` empty, Django uses
the console backend and prints messages to the backend logs, confirmation links
included. That is expected in development.

## Deeper documentation

Beyond this file, the repository carries its working documentation:

- **[`CLAUDE.md`](CLAUDE.md)**: platform overview, topology, conventions, and
  the secrets policy. Written for AI coding assistants, but it is also the
  densest orientation document in the repo for humans.
- **[`vezilka-be/CLAUDE.md`](vezilka-be/CLAUDE.md)**: Django app boundaries, the
  donation lifecycle in detail, Celery topology, migration etiquette, dependency
  hygiene, and the pitfalls that cost us time.
- **[`vezilka-fe/CLAUDE.md`](vezilka-fe/CLAUDE.md)**: App Router layout, state
  and auth conventions, the copy system.
- **[`ocr-api/CLAUDE.md`](ocr-api/CLAUDE.md)**: the optional GPU OCR engine.
- **[`docs/public-donation-api.md`](docs/public-donation-api.md)**: the public
  donation API for crawlers and the browser extension.

The `CLAUDE.md` files and `.claude/agents/` are configuration for
[Claude Code](https://claude.com/claude-code), which was used heavily to build
this. They are harmless if you do not use it, and useful if you do.

## Author

Vezilka Donations was designed and built by **Stefan Trajanovski**, the sole developer on
the project. Backend, frontend, OCR pipeline, infrastructure and deployment are
all his work.

- GitHub: [@trajanovski77](https://github.com/trajanovski77)
- LinkedIn: [stefan-trajanovski](https://www.linkedin.com/in/stefan-trajanovski-183416420/)

If you are adapting the platform for another language, he is the person to talk
to. Reaching out directly will get you a faster and more useful answer than
opening an issue.

Built at the Faculty of Computer Science and Engineering (FINKI), Ss. Cyril and
Methodius University in Skopje.

## Contributing, licence, contact

**Licence:** see [`LICENSE`](LICENSE) for the terms this code is released
under.

**If you are adapting Vezilka for another language, we would like to hear from
you.** We have made most of the mistakes already, in corpus sourcing, recording
quality, moderation load and contributor retention, and would rather you skip
them. Open an issue, write to [doniraj@vezilka.ai](mailto:doniraj@vezilka.ai),
or contact the author directly through the links above.

Improvements that make the platform less Macedonia-specific, such as pulling
hardcoded lists into configuration, adding locales, or supporting other writing
systems, are especially welcome as pull requests.
