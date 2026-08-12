// #175 - App-Router sitemap.xml generator. Lists the public-marketing
// URLs at canonical doniraj.vezilka.ai. Auth-gated routes (/profile,
// /ocr, /complete-signup) and form pages (/login, /register, etc.)
// are deliberately excluded - they're also Disallowed in robots.js, so
// listing them here would be incoherent. `lastModified` is set to
// build time (Date is evaluated on each request); for content that
// changes more frequently than build cadence (e.g. /leaderboard) the
// changeFrequency tells crawlers to come back daily.

const BASE = "https://doniraj.vezilka.ai";

export default function sitemap() {
  const lastModified = new Date();
  return [
    { url: `${BASE}/`,                  lastModified, changeFrequency: "weekly",  priority: 1.0 },
    { url: `${BASE}/about`,             lastModified, changeFrequency: "monthly", priority: 0.8 },
    { url: `${BASE}/mission`,           lastModified, changeFrequency: "monthly", priority: 0.8 },
    { url: `${BASE}/contribute`,        lastModified, changeFrequency: "monthly", priority: 0.8 },
    { url: `${BASE}/tutorial`,          lastModified, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/donate-audio`,      lastModified, changeFrequency: "monthly", priority: 0.7 },
    { url: `${BASE}/donate-handwriting`,lastModified, changeFrequency: "monthly", priority: 0.7 },
    { url: `${BASE}/leaderboard`,       lastModified, changeFrequency: "daily",   priority: 0.5 },
    { url: `${BASE}/partners`,          lastModified, changeFrequency: "yearly",  priority: 0.4 },
    { url: `${BASE}/contact`,           lastModified, changeFrequency: "yearly",  priority: 0.4 },
    { url: `${BASE}/terms`,             lastModified, changeFrequency: "yearly",  priority: 0.2 },
    { url: `${BASE}/privacy`,           lastModified, changeFrequency: "yearly",  priority: 0.2 },
  ];
}
