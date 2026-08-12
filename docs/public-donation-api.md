# Public Donation API — integration guide

Public, versioned endpoints for donating **text / image / video / audio** to
Vezilka. Two consumers:

- **AI crawlers** (server-side) — authenticate with a **DB-issued API key**.
- **Browser extension** (in end-users' browsers) — authenticate with a
  **per-user token** obtained via the sign-in flow below (or donate anonymously).

Base path: `/api/public/v1/donations/`. All requests/responses are JSON unless
uploading media bytes (multipart).

---

## Authentication — who may reach what

| Mode | How | Endpoints | Attribution | Points |
|---|---|---|---|---|
| Agent / crawler | header `X-Donation-Api-Key: <key>` | **all four** | the key's label | none |
| Signed-in user (extension) | header `Authorization: Bearer <access>` | **`text/` only** | the user | **yes** (capped/day) |
| Anonymous | — | **none** | — | — |

- **Anonymous donation is off** (`PUBLIC_DONATION_ALLOW_ANONYMOUS=false`): every
  donation is attributable to a key or an account. Unauthenticated → `401`.
- **Media is key-only.** `image/ video/ audio/` auto-accept on URL dedup alone —
  there is no language or quality gate to pass — so a points-earning Bearer path
  there would pay out for a pasted URL. A signed-in user posting to a media
  endpoint gets `403` (authenticated, but not permitted); the read-back endpoint
  stays open to them. The rule is `allow_user_bearer` on each view in
  `donations/views_public.py`.
- An **invalid/revoked** key → `401`.
- Issue a key:
  `docker compose exec backend python manage.py create_public_api_key --label "coworker-A crawler"`
  (prints the raw key **once**), or create one in the admin
  (Donations → Public API keys). Revoke by unticking `is_active`.
- `--key '<secret>'` supplies the secret instead of generating one, for a shared
  key handed to a known group. Prefer per-holder keys: a shared key cannot be
  revoked for one holder without cutting off everyone.

---

## Submit endpoints

```
POST /api/public/v1/donations/text/
POST /api/public/v1/donations/image/
POST /api/public/v1/donations/video/
POST /api/public/v1/donations/audio/
GET  /api/public/v1/donations/<id>/     # owner/key-scoped read-back
```

Each accepts **one item** (a JSON object) or a **batch** (a JSON array, or
`{"items": [...]}`; max `PUBLIC_DONATION_MAX_BATCH`, default 100). Media **bytes**
are optional and only via `multipart/form-data` (one item per request); the
**source URL is always required**.

### Text — JSON
```json
{ "source_url": "https://example.mk/article",
  "text": "Целосниот македонски текст…",
  "page_title": "optional", "page_language": "mk", "license": "optional",
  "retrieved_at": "2026-07-22T10:00:00Z" }
```

**`text` is optional when `texts` is present.** The browser extension's
`schema_version: 2` payload sends the page as individually identified prose blocks
(`{"texts": {"t1": "…", "t2": "…"}}`, in document order) and omits `text`, which was
a verbatim join of the same blocks and roughly doubled every request body. The server
derives the page string by joining the values in payload order — byte-for-byte what
`text` used to carry, so `content_hash` and therefore dedup stay comparable across the
change. A payload with neither is rejected `text_too_short`, as before.

### Image / Video / Audio — JSON (URL only)
```json
{ "source_url": "https://example.mk/page",
  "media_url": "https://example.mk/asset.jpg",
  "caption": "optional alt/transcript", "license": "optional" }
```

### Image / Video / Audio — multipart (with bytes)
`source_url` (field) + `file` (the bytes) + optional `caption`, `media_url`, …
Max stored size `PUBLIC_DONATION_MAX_UPLOAD_BYTES` (default 100 MB). Image
dimensions are probed automatically.

### Response
```json
{ "results": [
    { "id": "uuid|null", "status": "accepted|rejected",
      "contentType": "text", "deduped": false,
      "awardedPoints": 10, "rejectionReason": null } ],
  "total": 1, "accepted": 1, "rejected": 0, "duplicates": 0 }
```
HTTP `201` if anything was accepted, else `200`. Per-item `rejectionReason`
values: `missing_source_url`, `text_too_short`, `text_too_long`,
`not_macedonian`, `file_too_large`, `duplicate`/`conflict`.

---

## Moderation = automated, auto-accept

- **Dedup**: a SHA-256 `content_hash` (normalized text; file bytes; or asset URL)
  must be novel — a repeat of any non-rejected donation returns `deduped:true`
  (no new row, no points). Optional `Idempotency-Key` header for safe retries.
- **Language gate (text)**: the text must be detected **Macedonian** at ≥
  `PUBLIC_DONATION_MIN_LANG_CONFIDENCE` (default 0.5). Non-Macedonian is
  **rejected and not stored**. Detector: Lingua (separates Macedonian from
  Serbian/Bulgarian/Russian).
- **Media**: language can't be verified from bytes here, so media auto-accepts
  (a caption/transcript, if present, is recorded with its detected language).
- **No human review queue** — this is deliberately high-throughput.

## Points (signed-in users only)

`PUBLIC_DONATION_POINTS_PER_ITEM` (**20**) per accepted, novel item, credited
instantly to the user, bounded by `PUBLIC_DONATION_DAILY_POINT_CAP` (**400**)/day —
so the first 20 pages of a day earn, which is about one active reading hour at the
extension's own 20/hour automatic-donation throttle. Past the cap donations are
still accepted and stored; they just score 0. Keyed (agent) donations earn 0 always.
Flows into `User.public_donation_points` → `total_points` → leaderboard.

For scale: handwriting and audio award 1 point per *word*, so a 45-word
transcription scores 45. A page donated with one click should not out-earn that.

## Rate limits

Per-key / per-user / per-IP hourly buckets
(`PUBLIC_DONATION_KEY_THROTTLE_RATE` 1000/h, `_USER_` 300/h, `_ANON_` 30/h).
Over-limit → `429`.

---

## Browser-extension sign-in (`launchWebAuthFlow`)

So the extension can donate **as the logged-in user** without ever holding the
website's cookie:

1. Extension:
   ```js
   const redirectUri = chrome.identity.getRedirectURL(); // https://<ext-id>.chromiumapp.org/
   const url = `https://doniraj.vezilka.ai/connect-extension?redirect_uri=${encodeURIComponent(redirectUri)}&state=<random>`;
   const finalUrl = await chrome.identity.launchWebAuthFlow({ url, interactive: true });
   const frag = new URLSearchParams(new URL(finalUrl).hash.slice(1));
   const refresh = frag.get("refresh");   // store in chrome.storage.local
   const access  = frag.get("access");    // use now; refresh later
   ```
   (Firefox: `browser.identity.launchWebAuthFlow` — same shape.)
2. `/connect-extension` loads on our site; the user logs in with the normal flow,
   clicks **Authorize**; we mint a dedicated token and redirect back to
   `redirect_uri#refresh=…&access=…&state=…`.
3. Later, refresh access tokens **body-based** (the extension holds the token, not
   a cookie):
   ```
   POST /api/extension/token/refresh/   { "refresh": "<refresh>" }  → { "access": "…" }
   ```
4. Disconnect / revoke:
   ```
   POST /api/extension/token/revoke/    { "refresh": "<refresh>" }  → 204
   ```

> 🔒 The mint endpoint issues a token **only** for an allow-listed `redirect_uri`
> (`EXTENSION_REDIRECT_URI_ALLOWLIST`) so a malicious page can't trick a signed-in
> user into leaking a token to an attacker's extension. **Add the extension's
> `getRedirectURL()` value to that env var before the flow works.**

`host_permissions` for the extension must include `https://doniraj.vezilka.ai/*`
so its background fetches to the donation endpoints carry the Bearer.

---

## Deploy / config checklist

1. **Migrate**: `donations/0036_publicapikey_publicdonation.py`,
   `authorization/0018_user_public_donation_points.py`. Back up first (BE guide).
2. **New dependency** `lingua-language-detector` (in `requirements.txt` +
   `requirements.lock`): rebuild **all four** BE images
   (`backend celery-ocr celery-default celery-beat`), then recreate.
3. **Env** (see the "Public donation API" + "Browser-extension sign-in" blocks in
   `vezilka-be/vezilka_data_donations/settings.py`): tune `PUBLIC_DONATION_*` and
   set `EXTENSION_REDIRECT_URI_ALLOWLIST` to the extension's redirect URL. That
   allowlist is **required for the extension to work at all**, not just for points:
   anonymous donation is off, so no sign-in means no donation.
4. **Issue keys** to the agent authors (`create_public_api_key`).
5. **nginx (recommended)**: `/api/public/` already routes through the existing
   `/api/` proxy. For crawler volume, add a dedicated `limit_req_zone` for
   `/api/public/` in `docker/nginx.conf` and confirm `client_max_body_size`
   covers media uploads; then `docker compose up -d --force-recreate nginx`.
   (Re-declare the full security-header set in any new `location` block — nginx
   cancels `add_header` inheritance per-location.)

## Not in v1 (follow-ups)
- ASR/OCR re-gating of media language (leverage `ocr-api/`).
- NSFW/malware scanning of uploaded media bytes.
- A "connected apps" list + one-click revoke UI on `/profile` (revoke endpoint
  already exists).
- Promotion of vetted donated text into the `AvailableText` reading corpus.
