import HomeComponent from "@/components/HomePage/HomePage";

// Render the homepage per-request so the SSR fetch runs against the
// live backend (not at build time, when the BE container isn't up
// yet - that path bakes baselines into a static HTML and the ISR
// background revalidate doesn't pick up reliably on a freshly
// recreated container). The fetch itself is dirt cheap: same docker
// network, ~5ms, no TLS handshake. The fetch result is still cached
// in Next's data cache for 60s via the `revalidate` option below, so
// multiple concurrent requests share one upstream call.
export const dynamic = "force-dynamic";

async function getInitialStats() {
  const base = process.env.BE_INTERNAL_URL || "http://backend:8000";
  try {
    // Internal-network call to the BE. X-Forwarded-Proto: https so
    // SECURE_SSL_REDIRECT doesn't 301 us (Django reads the proxy
    // header named in SECURE_PROXY_SSL_HEADER_NAME). The Host header
    // is set automatically by Node fetch to "backend" - that entry is
    // present in the backend's ALLOWED_HOSTS for exactly this path.
    const res = await fetch(`${base}/api/stats/home/`, {
      headers: { "x-forwarded-proto": "https" },
      next: { revalidate: 60 },
    });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

export default async function Home() {
  const initialStats = await getInitialStats();
  return <HomeComponent initialStats={initialStats} />;
}
