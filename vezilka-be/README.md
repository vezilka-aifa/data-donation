# Vezilka-DataDonations

Django backend for the Vezilka donation platform. For local development
and architectural orientation, read [CLAUDE.md](CLAUDE.md) - it covers
the app layout, donation lifecycle, OCR pipeline, DB conventions, and
common pitfalls.

## Audit logging

Every security- or product-relevant action is recorded in the
`audit_auditevent` table via a single helper:

```python
import audit

audit.log(
    "auth.user.created",
    actor=user,
    target=user,
    request=request,
    metadata={"via": "password"},
)
```

The helper fails soft - a DB problem inside the audit path is logged
via Python `logging` and swallowed; the calling view / task is never
broken by an audit failure.

### Action naming

Use **dot-separated lowercase** with three or so segments. The first
segment maps onto the `category` field automatically:

| Action prefix    | Category   | Examples                                                 |
| ---------------- | ---------- | -------------------------------------------------------- |
| `auth.*`         | `auth`     | `auth.user.created`, `auth.user.login.success/failed`    |
| `donation.*`     | `donation` | `donation.uploaded`, `donation.created`, `donation.deleted` |
| `ocr.*`          | `ocr`      | `ocr.started`, `ocr.completed`, `ocr.failed`             |
| `admin.*`        | `admin`    | `admin.availabletext.changed` (auto from LogEntry signal)|
| `throttle.*`     | `throttle` | `throttle.blocked` (auto from DRF exception handler)     |

Keep action strings stable - dashboards and stats commands group by
them. If a new event variant is meaningfully different, use a new
suffix (`auth.user.login.failed` vs. `auth.user.login.success`).

### Adding a new audit action

1. Pick a stable, dot-namespaced name (`donation.exported`, etc.).
2. In the view, task, or signal where the action happens, call:
   ```python
   import audit
   audit.log(
       "donation.exported",
       actor=request.user if request.user.is_authenticated else None,
       target=submission,
       request=request,
       metadata={"size_bytes": output.size, "format": "csv"},
   )
   ```
3. Required: `action` (positional). Optional: `actor`, `target`,
   `metadata`, `request`, `success`, `error`.
4. If the event is a failure path, pass `success=False` and an
   `error=` (string or `Exception`).

### What goes in `metadata`

**Do** include: object IDs, sizes, MIME types, durations, language
codes, counts, retry numbers, modality tags, "via" labels.

**Never** include: raw passwords, JWTs, full document bodies, raw OCR
text, full reservation tokens, anything you wouldn't be comfortable
seeing in a SQL `SELECT *` from staff. Anonymous reservation tokens
are captured as the first 8 hex chars only
(`reservation_token_prefix`).

### Capture points already wired

- **Auth (`authorization/views.py`)**: register / activate /
  login.success / login.failed / logout / password_changed /
  password_reset.requested / password_reset.completed / user.deleted /
  Google OAuth registration + login.
- **Donations (`donations/views.py`)**: anonymous + authenticated
  audio + handwriting submission (`donation.uploaded` +
  `donation.created`); admin status change; admin delete.
- **OCR (`donations/views_ocr.py` + `donations/tasks.py`)**: upload
  start, user cancel, Celery completion, Celery failure (with retry
  count).
- **Raw text donations (`donations/views_raw_text.py`)**:
  `raw_text_donation.created` on each drag-and-drop upload.
- **Scanned-text checks (`donations/views_check_scanned.py`)**:
  `scanned_text_check.claimed` / `.submitted` / `.cancelled`.
- **Admin actions**: `django.contrib.admin.models.LogEntry` post-save
  signal in `audit/signals.py` translates every admin add / change /
  delete into `admin.<model>.<verb>`. No HTTP request is in scope at
  signal time, so request_id / IP / UA are blank on those rows.
- **Throttle blocks**: DRF's `audit.exception_handler` catches
  `Throttled` exceptions and emits `throttle.blocked` with the view
  name and wait time.

### Querying

Three management commands for terminal use, plus the Django admin and
raw SQL for ad-hoc work. All commands run inside the backend container:
`docker compose exec backend python manage.py <cmd>`.

#### `audit_stats` - aggregate summary

Counts per category and action, top actors, overall error rate. Best
for "what's been happening" overviews.

```bash
python manage.py audit_stats --since 7d         # default window
python manage.py audit_stats --since 24h
python manage.py audit_stats --since 1h --top 20
```

Flags: `--since <Nu>` (s/m/h/d/w), `--top <N>` (default 10 actors).

#### `audit_show` - full entries, flexible filters

Prints every field of each matching event (timestamp, actor, IP, UA,
request_id, target, success, error_message, metadata pretty-printed).

```bash
python manage.py audit_show                                # latest 20
python manage.py audit_show --limit 50
python manage.py audit_show --since 24h
python manage.py audit_show --action auth.user.login.failed
python manage.py audit_show --category donation
python manage.py audit_show --request-id 3698c1f3ce7444609a04fac222d37d52
python manage.py audit_show --user alice@example.com --since 7d
python manage.py audit_show --failures-only --since 1h
python manage.py audit_show --id 1234                      # one event by PK
python manage.py audit_show --oldest-first --since 24h     # ascending order
```

Filters can be combined freely (e.g.
`--category ocr --failures-only --since 7d`). Default limit is 20;
default ordering is newest-first.

#### `audit_user_activity` - single-user timeline

Convenience wrapper for "what did user X do?". Matches on both the
live FK and the frozen email snapshot, so events for already-deleted
users still surface.

```bash
python manage.py audit_user_activity --user alice@example.com
python manage.py audit_user_activity --user alice@example.com --since 30d --limit 100
```

#### Django admin

`/admin/audit/auditevent/` - read-only list, filterable by category,
action, success, and date. Search across actor email, IP, request_id,
target_repr, target_id, target_type. Click any row for the full entry
with pretty-printed metadata.

#### Raw SQL

```bash
docker compose exec postgres psql -U vezilka -d vezilka_data_donations \
  -c "SELECT created_at, category, action, actor_email_snapshot, actor_ip, success
        FROM audit_auditevent
       ORDER BY created_at DESC
       LIMIT 20;"
```

### request_id correlation

`audit.middleware.RequestIdMiddleware` generates a `uuid4().hex` per
incoming request, stashes it on `request.audit_request_id`, and echoes
it as the `X-Request-ID` response header. If a client (or upstream
proxy) sends `X-Request-ID`, we propagate that instead. All audit
events emitted inside a single request share the same `request_id`
which makes correlating multi-event flows trivial:

```sql
SELECT * FROM audit_auditevent
 WHERE request_id = 'abc123…'
 ORDER BY created_at;
```

### Retention

Audit rows are kept forever by default. There is no cleanup task - if
storage becomes an issue we'll add a per-category retention beat task
in a follow-up issue.
