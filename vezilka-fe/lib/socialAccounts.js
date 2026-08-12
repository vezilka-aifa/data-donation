import { createApiError } from "./apiErrors";
import API_BASE_URL from "./api";
import { authFetch } from "./authClient";

/**
 * Link an OAuth provider to the authenticated user.
 *
 * `token` is the provider-specific credential:
 *   - "google": the ID token from GIS (same shape POSTed to /api/auth/google/)
 *   - "facebook": the access token from the FB JS SDK
 *
 * The BE body key differs by provider (id_token vs access_token) but the
 * shape returned (204 on success, 4xx on failure with `code`) is identical.
 *
 * Error codes:
 *   - "already_linked" (400): the provider sub is already linked to THIS user
 *   - "provider_account_already_linked" (409): linked to someone else
 *   - "no_sub_at_idp" (400): defensive guard for malformed tokens
 */
export async function linkProvider({ provider, token, nonce }) {
  if (provider !== "google" && provider !== "facebook") {
    throw new Error(`Provider ${provider} not supported.`);
  }
  const bodyKey = provider === "google" ? "id_token" : "access_token";
  const body = { [bodyKey]: token };
  // #74 - Google link path also enforces nonce-vs-id_token match for
  // replay protection. The Facebook link path uses access tokens
  // (debug_token round-trip already harder to replay) and doesn't
  // carry a nonce claim, so the field is only set for google.
  if (provider === "google" && nonce) body.nonce = nonce;
  const res = await authFetch(
    `${API_BASE_URL}/api/auth/social-accounts/${provider}/`,
    {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    }
  );
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, "auth.linkFailed");
    err.code = error?.code || null;
    err.status = res.status;
    throw err;
  }
  return true; // 204 No Content
}

/**
 * Disconnect an OAuth provider from the authenticated user.
 *
 * Error codes:
 *   - "last_login_method" (400): would leave the user unable to log in;
 *     they must set a password or link another provider first.
 *   - 404: not currently linked.
 */
export async function unlinkProvider({ provider }) {
  const res = await authFetch(
    `${API_BASE_URL}/api/auth/social-accounts/${provider}/`,
    {
      method: "DELETE",
      credentials: "include",
    }
  );
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, "auth.unlinkFailed");
    err.code = error?.code || null;
    err.status = res.status;
    throw err;
  }
  return true; // 204 No Content
}
