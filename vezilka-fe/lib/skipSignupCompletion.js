import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

/**
 * Stamp email_setup_completed_at without setting an email.
 *
 * Used by the Skip button on /complete-signup. Idempotent - safe to call
 * even if the timestamp is already set. Returns 204; on success the user
 * is never auto-routed to /complete-signup again.
 */
export default async function skipSignupCompletion() {
  const res = await authFetch(
    `${API_BASE_URL}/api/users/me/skip-signup-completion/`,
    {
      method: "POST",
      credentials: "include",
    }
  );
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    // #152: structured message via getErrorMessage.
    throw createApiError(res, error, "auth.skipFailed");
  }
  return true;
}
