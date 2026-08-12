// Module-singleton auth client. AuthContext registers the live access-token
// getter + the refresh function here at mount; every authenticated lib helper
// routes its request through `authFetch`, which transparently refreshes the
// JWT and retries once on a 401.
//
// Why a module singleton instead of threading an `authFetch` from React context
// through every helper: the helpers are plain async functions called from many
// components. Registering the token getter once keeps helper signatures free of
// an `accessToken` param while always using the freshest token - and any future
// authed call is covered for free just by using `authFetch`.

let _getToken = () => null;
let _refresh = async () => null;

export function registerAuth({ getToken, refresh } = {}) {
  if (typeof getToken === "function") _getToken = getToken;
  if (typeof refresh === "function") _refresh = refresh;
}

// Merge an Authorization header into whatever headers the caller passed
// (Headers instance, array of pairs, or plain object) without mutating it.
function withBearer(headers, token) {
  const merged = new Headers(headers || {});
  merged.set("Authorization", `Bearer ${token}`);
  return merged;
}

/**
 * `fetch` for authenticated calls.
 *
 * Attaches the current JWT (if one is registered). On a 401 to a request that
 * actually carried a JWT, it refreshes once (the refresh itself is deduped in
 * AuthContext) and retries the request a single time with the new token.
 *
 * Requests with no JWT - anonymous flows, optional-JWT endpoints (leaderboard),
 * and anon-token-only calls (X-OCR-Submission-Token &c.) - send no Authorization
 * and are never retried, which is exactly what those flows want. Anon-token and
 * Content-Type headers the caller set are preserved on both attempts.
 *
 * Returns a `Response`; callers keep their own status/error handling.
 */
export async function authFetch(url, init = {}) {
  const token = _getToken();
  const hadToken = Boolean(token);

  const res = await fetch(
    url,
    hadToken ? { ...init, headers: withBearer(init.headers, token) } : init,
  );

  if (res.status !== 401 || !hadToken || init.signal?.aborted) {
    return res;
  }

  // Stale access token → refresh (deduped) and retry once. A 401 from JWT auth
  // fires before the view runs, so replaying the request can't double-submit.
  const fresh = await _refresh();
  if (!fresh || init.signal?.aborted) {
    return res; // refresh failed (session truly gone) or caller aborted
  }
  return fetch(url, { ...init, headers: withBearer(init.headers, fresh) });
}
