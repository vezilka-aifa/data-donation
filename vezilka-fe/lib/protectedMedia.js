import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

/**
 * Fetch a protected media resource (audio, image) and return a
 * `blob:` URL that can be assigned to `<audio src>`, `<img src>`, etc.
 *
 * The /protected-media/ tree is internal-only in nginx - clients can't
 * hit /media/ directly. This helper fetches the gated Django endpoint
 * with the user's JWT (or anon token) attached, then wraps the
 * resulting blob in a same-origin object URL.
 *
 * Callers MUST revoke the URL with `URL.revokeObjectURL` when no
 * longer needed (typically on dialog close / component unmount) so
 * the blob doesn't linger.
 *
 * @param {string} path - Absolute path on the same origin (e.g.
 *   `/api/donations/raw-text/<id>/files/<id>/`). Rejected if not a
 *   same-origin relative path - guards against token leakage.
 * @param {Object} [opts]
 * @param {string} [opts.accessToken]
 * @param {Record<string,string>} [opts.headers] - extra headers
 *   (e.g. `X-Raw-Text-Donation-Token`).
 * @returns {Promise<string>} blob URL.
 */
export async function fetchProtectedMediaAsBlobUrl(path, opts = {}) {
  const { headers: extraHeaders = {} } = opts;
  if (typeof path !== "string" || !path.startsWith("/") || path.startsWith("//")) {
    throw new Error("Protected media path must be a same-origin absolute path.");
  }
  // authFetch attaches the JWT for logged-in owners (and refresh-retries);
  // anon flows pass their X-*-Token via extraHeaders and send no JWT.
  const response = await authFetch(`${API_BASE_URL}${path}`, { headers: extraHeaders });
  if (!response.ok) {
    throw await apiErrorFromResponse(response, "profile.protectedMediaFailed");
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}
