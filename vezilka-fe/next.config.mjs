/** @type {import('next').NextConfig} */

import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./i18n/request.js");

// Defence-in-depth backstop for the nginx headers in docker/nginx.conf (#19).
// Same set so that any deploy that doesn't front the FE with the project's
// nginx (e.g. a hosted Next platform, or a different reverse proxy in
// front of the standalone server) still gets the baseline browser-hardening
// posture. Keep the CSP string BYTE-IDENTICAL to the nginx one so a single
// audit covers both layers - if you tighten one, tighten the other in the
// same commit. #194 flipped this from -Report-Only to enforcing; the
// inline-style + react-compiler combo still needs `'unsafe-inline'` /
// `'unsafe-eval'` until the nonces-or-hashes refactor lands, but
// enforcing with relaxed source lists is materially better than
// logging-only - an actual XSS sink is blocked instead of just reported.
const CSP =
  "default-src 'self'; " +
  "img-src 'self' data: blob: https://*.fbcdn.net https://*.googleusercontent.com; " +
  "media-src 'self' blob:; " +
  // `https://www.google.com https://www.gstatic.com`: reCAPTCHA v2 loads
  // api.js + its widget resources from these hosts (see lib/recaptcha.js).
  "script-src 'self' 'unsafe-inline' 'unsafe-eval' blob: https://accounts.google.com https://connect.facebook.net https://www.google.com https://www.gstatic.com; " +
  "style-src 'self' 'unsafe-inline' https://accounts.google.com; " +
  "worker-src 'self' blob:; " +
  // `connect-src blob:`: the audio recorder hands a recorded blob URL
  // to fetch() during submit (lib/submitAudio.js reads the blob to
  // post it as multipart). Without blob:, every audio submission gets
  // "Refused to connect" and the POST never fires.
  "connect-src 'self' blob: https://accounts.google.com https://graph.facebook.com https://www.facebook.com; " +
  // `frame-src` lists YouTube origins because the /tutorial page
  // embeds videos via <iframe src="https://www.youtube.com/embed/...">.
  // -nocookie variant included as a future-proofing fallback if we
  // ever switch the embed origin.
  // `https://www.google.com` (also under frame-src): the reCAPTCHA v2
  // checkbox + challenge render inside an iframe served from www.google.com.
  // `blob:`: the donation-review page previews donated PDFs in
  // `<iframe src="blob:...">` (the file is fetched with the bearer token and
  // wrapped in an object URL); without blob: the frame is CSP-blocked.
  "frame-src 'self' blob: https://accounts.google.com https://www.facebook.com https://www.youtube.com https://www.youtube-nocookie.com https://www.google.com; " +
  "frame-ancestors 'none'; " +
  "base-uri 'self'; " +
  "form-action 'self';";

const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  {
    key: "Permissions-Policy",
    value: "camera=(self), microphone=(self), geolocation=(), payment=()",
  },
  // #145: belt-and-braces CSP so the FE container is hardened even when
  // deployed without the project's nginx. Flipped to enforcing in #194
  // (was -Report-Only); same set as nginx so neither layer permits
  // anything the other forbids.
  { key: "Content-Security-Policy", value: CSP },
];

const nextConfig = {
  // Emit a self-contained server bundle at .next/standalone so the production
  // Docker image can run with just node + a tiny set of files.
  output: "standalone",

  reactCompiler: true,

  experimental: {
    // Rewrites `import { Mic, Trophy } from "lucide-react"` etc. into
    // per-icon deep imports at build time, so only the symbols actually
    // used end up in the route chunk. lucide-react and framer-motion
    // both export big barrel files; without this, edge cases in
    // tree-shaking can leave whole-package bytes in the bundle.
    optimizePackageImports: ["lucide-react", "framer-motion"],
    // Client-side router cache lifetimes for prefetched RSC payloads.
    // Default for dynamic routes is 30s - too short once we added
    // loading.jsx to /donate-*, /ocr, /profile, /leaderboard (which
    // bumps them from "not-prefetched-on-visibility" to
    // "prefetched-on-visibility-but-cached-30s"). On /contribute the
    // 30s window caused every hover-over-a-card to re-fire a prefetch
    // after the TTL expired, producing 13 RSC requests on a single
    // visit. 5 minutes is plenty fresh for the donation funnel and
    // dramatically cuts duplicate prefetches.
    staleTimes: {
      dynamic: 300,
      static: 300,
    },
  },

  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default withNextIntl(nextConfig);
