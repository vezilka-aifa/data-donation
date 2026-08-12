// #175 - App-Router robots.txt generator. Replaces a static
// public/robots.txt; resolved at runtime against the request host but
// pinned here to the canonical doniraj.vezilka.ai for the Sitemap line.
//
// Disallow rationale:
//  - /profile, /complete-signup → auth-gated; any external link leak
//    would otherwise let bots crawl + index pages that would 401 in
//    their HTML, polluting SERPs with noindexable junk.
//  - /ocr, /check-text → the OCR + scanned-text-check editor surfaces;
//    dynamic per-submission, no value to index (and hidden this release).
//    Same prefixes cover the /ocr/[id] and /check-text/[id] routes.
//  - /api/, /admin/ → not crawl-worthy and may be sensitive.
//  - /login, /register, /forgot-password, /reset-password, /confirm-email,
//    /check-your-email → low SEO value, may carry tokens in query strings
//    that we don't want indexed.

export default function robots() {
  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: [
          "/profile",
          "/complete-signup",
          "/ocr",
          "/check-text",
          "/api/",
          "/admin/",
          "/login",
          "/register",
          "/forgot-password",
          "/reset-password",
          "/confirm-email",
          "/check-your-email",
        ],
      },
    ],
    sitemap: "https://doniraj.vezilka.ai/sitemap.xml",
    host: "https://doniraj.vezilka.ai",
  };
}
