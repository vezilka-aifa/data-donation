# Vezilka - Frontend

Next.js 16 (App Router) + React 19 frontend for the Vezilka donation platform.
For architectural orientation - App Router layout, state, fetch conventions,
copy/i18n rules, and common pitfalls - read [CLAUDE.md](CLAUDE.md). The
monorepo overview lives in [../CLAUDE.md](../CLAUDE.md).

## Stack

- **Next.js 16.2** App Router, `output: "standalone"` (SSR, no static export).
- **React 19.2** with the react-compiler enabled.
- **Tailwind CSS** for styling; **Framer Motion** for animation;
  **lucide-react** for icons.
- **Context** for cross-tree state (`AuthContext`, `TextContext`). `zustand`
  is a declared dependency but currently unused.
- **react-media-recorder** (audio; needs a secure context) and **react-pdf**
  (OCR viewer).
- **@react-email/components** for transactional email templates, rendered
  server-side via `npm run render-emails`.

Use **npm** (lockfile: `package-lock.json`) - not yarn / pnpm / bun.

## Local development

```bash
npm install
npm run dev            # next dev on http://localhost:3000 (fast refresh)
```

The dev server expects the backend at the **same origin** (relative `/api/`
URLs proxied by nginx). The usual way to run end-to-end is the root
`docker-compose.yml`, which fronts both FE and BE on `http://localhost/` - see
[../README.md](../README.md).

Other scripts:

```bash
npm run build          # production build → .next/standalone + .next/static
npm run start          # run the built standalone server
npm run lint           # eslint (config in eslint.config.mjs)
npm run render-emails  # render React-email templates via tsx
```

## Deployment

The app is **self-hosted**: built into a standalone server image and served
behind nginx as part of the docker-compose stack (not Vercel). See the root
[README](../README.md) and [CLAUDE.md](../CLAUDE.md) for the topology.
