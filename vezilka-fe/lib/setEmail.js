import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

/**
 * Set / change the user's email.
 *
 * Used by both /complete-signup (first-time Meta-no-email user) and
 * /profile/add-email (returning user wanting to add one).
 *
 * BE may return code="email_already_registered" if another user has it.
 * On success the BE dispatches a welcome+cancel email to the new address.
 */
export default async function setEmail({ email }) {
  const res = await authFetch(`${API_BASE_URL}/api/users/me/set-email/`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    // #152: route through getErrorMessage so per-field shapes
    // (`{email: ["already exists"]}`, `non_field_errors`) surface in the
    // UI instead of falling back to the generic Macedonian string when
    // the BE forgot a top-level `detail`.
    const err = createApiError(res, error, "auth.setEmailFailed");
    err.code = error?.code || null;
    err.fields = error;
    err.status = res.status;
    throw err;
  }
  return res.json();
}
