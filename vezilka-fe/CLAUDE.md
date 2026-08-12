# Vezilka Frontend - Claude Code Guide

Next.js 16 (App Router) + React 19 frontend for the Vezilka donation platform.
See [../CLAUDE.md](../CLAUDE.md) for the monorepo-level overview.

## Stack

- **Next.js 16.2** with the App Router and `output: "standalone"` (server-side
  rendering, no static export).
- **React 19.2** with the react-compiler enabled.
- **Tailwind CSS** for all styling (no CSS modules / styled-components).
- **State**: React `useContext` for cross-tree state (auth, current donation
  text). `zustand` (^5) is a declared dependency but **currently unused** -
  there is no `stores/` directory and nothing imports it. Reach for Context
  first; see State management below.
- **Framer Motion** for animations.
- **lucide-react** for icons.
- **react-media-recorder** for audio recording - note: requires a secure
  context (HTTPS or `localhost`), see issue #10.
- **react-pdf** for PDF viewing in the OCR flow.
- **@react-email/components** for transactional email templates; rendered
  server-side via the `render-emails` script.

Lockfile: `package-lock.json`. Use `npm`, not yarn / pnpm.

## Local development

```bash
cd vezilka-fe
npm install
npm run dev                 # next dev - fast refresh on localhost:3000
```

The dev server expects the backend at the **same origin** (relative `/api/`
URLs through nginx). For pure-FE iteration, you can either:

1. Run the full stack via the root `docker-compose.yml` and hit
   `http://localhost/` (nginx fronts both).
2. Override `API_BASE_URL` for dev by setting `NEXT_PUBLIC_API_URL=http://localhost:8000`
   in a local `.env` and running the backend on the same host.

Other scripts:

```bash
npm run build               # Production build → .next/standalone + .next/static
npm run start               # Run the built standalone server
npm run lint                # eslint (config in eslint.config.mjs)
npm run render-emails       # Render React-email templates via tsx
```

## App Router layout

```
app/
├── layout.js               Root layout. Wraps AuthProvider + global styles.
├── page.js                 Home / landing.
├── globals.css             Tailwind imports + global CSS variables.
├── not-found.js            404 page.
├── about/, contact/, mission/, partners/, terms/, privacy/
├── login/, register/, forgot-password/, reset-password/, confirm-email/,
│  check-your-email/, complete-signup/      Auth flows.
├── tutorial/               Interactive onboarding.
├── leaderboard/            Public points board.
├── profile/                Authenticated user dashboard (gated by proxy.js).
├── contribute/             Hub page linking to the donation flows.
├── donate-audio/           Reads ReadingTextCard + records via react-media-recorder.
│                           DonationProvider modality="audio".
├── donate-handwriting/     Image upload + transcription form.
│                           DonationProvider modality="handwritten".
├── donate-text/            Raw drag-and-drop file donation (DonateText). No
│                           AvailableText reservation - posts to /api/donations/raw-text/.
├── ocr/                    OCR upload, editor, finalise.
├── check-text/             Scanned-text check/verify flow (CheckScanned) -
│                           leases pages from a ScannedTextDocument.
└── check-donations/        Community review of donations - under-construction
                            placeholder (not yet wired to a backend).
```

Each `donate-*` page mounts its own `DonationProvider` with the appropriate
`modality` prop - that determines which pool the random-text endpoint pulls
from and tells the lifecycle which modality to credit on accept.

## Component conventions

```
components/
├── ui/                     Generic primitives: Button, Toast.
│                           Variant + size tokens; uses `cn()` from lib/utils.
├── AudioRecorder/          react-media-recorder integration + waveform canvas.
├── DonateHandwriting/      Handwriting page composition.
├── OCR/                    OCR upload + viewer + controls.
├── RenderText/             Reusable "card with source text + controls" used
│                           by both donation flows.
├── HomePage/, LoadDialogs/, etc.
└── auth pages, layouts, navbars in their own folders.
```

Guidelines:
- A component owns its sub-components in a folder of the same name. Put
  per-component CSS (Tailwind class strings or rare `*.css`) inside that
  folder.
- `'use client'` only on components that need it (state, effects, event
  handlers). Server components are the default.
- Macedonian copy lives in `lib/copy/` (no i18n framework - plain JS
  modules with named exports, e.g. `homeCopy`, `donationCopy`,
  `commonCopy`). Strings only, **no `"use client"`**: server `page.js`
  files import them for `metadata` (route SEO copy is keyed by path in
  `lib/copy/meta.js`). Don't add new Cyrillic literals inline - put them
  in the matching copy module. The migration is complete - every
  user-facing string lives in lib/copy/ (modules: common, home,
  donations, errors, auth, profile, pages, legal, meta).
- The 7 donation cards (icons/images/paths + copy) come from
  `lib/donation-cards.js`, rendered on both `/` and `/contribute`. Each
  donation page's header (`components/ui/donation-page-header.jsx`)
  renders the *same* `donationCopy` entry as its card - title and
  description must stay strictly identical between card and page.
- Exception: `emails/` keeps its copy inline (separate React-Email
  render pipeline).

## State management

- **`context/AuthContext.jsx`** - wraps the whole app in `app/layout.js`.
  Holds `accessToken` in memory, refresh token in HttpOnly cookie, exposes
  `login`, `logout`, `isAuthenticated`. Token refresh runs silently on app
  mount.
- **`context/TextContext.jsx`** - donation source-text context. Wraps the
  `donate-audio` and `donate-handwriting` pages. Takes a `modality` prop
  (`audio` | `handwritten`), keys its in-memory cache by modality, and passes
  modality through to `/api/texts/random/`.
- **Zustand** - declared in `package.json` (^5) but **not currently used**:
  there is no `stores/` directory and nothing imports it. In-page shared state
  today lives in Context or local component state. If a future flow genuinely
  needs a store, create `stores/` + a `useXxxStore()` hook - but prefer Context
  for the small cross-tree needs this app has.

## Data fetching

- **Base URL**: `lib/api.js` exports `API_BASE_URL` which is the empty string
  by default → calls become relative (`/api/...`) and nginx routes them to
  the backend. Don't hard-code `http://...` URLs in components.
- **Auth header**: pass `accessToken` from `useAuth()` to fetch helpers; they
  attach `Authorization: Bearer ...`.
- **Refresh-token cookie**: always include `credentials: "include"` when
  calling `/api/token/refresh/` so the cookie reaches the backend.
- **Donation reservation token (anonymous)**: stored on the `currentText`
  object inside `TextContext`; resent as `X-Donation-Reservation-Token` on
  submission.

Library helpers:
- `lib/submitAudio.js`, `lib/submitHandwriting.js` - POST to the submission
  endpoints with `multipart/form-data` and the modality-aware token.
- `lib/ocr.js` - wraps the OCR API surface (upload, preview, status, cancel,
  update, submit, download).

## Auth flow (visual)

```
                       ┌──────────────────────────────────────┐
                       │ Browser                              │
                       │                                      │
   user types creds → /login (POST /api/token/)               │
                       │     ↓                                │
                       │ JSON access token  +  Set-Cookie     │
                       │ stored in memory     refresh_token   │
                       │ (AuthContext)        (HttpOnly)      │
                       │                                      │
                       │ proxy.js (Next middleware) sees      │
                       │ refresh_token cookie → may visit     │
                       │ protected routes (/profile)          │
                       │                                      │
                       │ Page load → AuthContext silently     │
                       │ calls /api/token/refresh/ with       │
                       │ credentials: include → fresh access  │
                       └──────────────────────────────────────┘
```

`proxy.js` is a Next.js middleware (despite the filename) - it gates
`/profile` for unauthenticated visitors based on the presence of the refresh
cookie.

## Tailwind + theme

- Theme tokens (background, foreground, primary, secondary, accent, etc.) are
  defined in `app/globals.css` as CSS variables and exposed through Tailwind
  utilities (`bg-primary`, `text-muted-foreground`, …).
- Standard radii: `rounded-md` / `rounded-lg` for content, `rounded-full` for
  badges.
- Buttons via `components/ui/button.jsx` - never instantiate raw `<button>` if
  the existing component fits.

## Lint / format

- `eslint.config.mjs` - flat config, Next + React presets.
- No Prettier; rely on editor formatting and ESLint's autofix.
- Run `npm run lint` before committing FE work.

## Common pitfalls

- **`getUserMedia` needs HTTPS.** The audio recorder will fail silently on
  plain HTTP origins other than `localhost` / `127.0.0.1`. Issue #10 tracks
  the HTTPS migration.
- **Don't put server-only secrets in `NEXT_PUBLIC_*` env vars.** Anything
  prefixed `NEXT_PUBLIC_` is inlined into the client bundle.
- **App Router + `'use client'`**: a component imported by a server component
  becomes the root of a client tree. Don't sprinkle `'use client'` higher
  than necessary - it disables server rendering for everything below.
- **`react-media-recorder` reuses module state.** When changing tracks /
  remounting the recorder, bump a `recorderKey` (see
  `components/AudioRecorder/audio-recorder.jsx`) rather than fighting the
  internal state machine.
- **Post-submission cache invalidation**: `TextContext` keeps a 6-hour
  modality-keyed cache of the current donation text. After a successful
  submission, call the context's `onSubmitSuccess()` (it busts the cache
  *and* fetches the next text) - don't roll your own
  `loadNewText({ force: true })`. This is the contract every new donation
  flow needs to wire in. See `components/AudioRecorder/audio-recorder.jsx`
  and `components/DonateHandwriting/FileUpload/FileUpload.jsx` for
  examples.
