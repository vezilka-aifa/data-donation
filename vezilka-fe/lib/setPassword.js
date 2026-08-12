import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

/**
 * Set a password for the first time on an OAuth-only account.
 *
 * The BE refuses with code="email_required_for_password" if the user has
 * no email, and code="password_already_set" if they already have one. The
 * caller should surface both as user-facing messages.
 */
export default async function setPassword({
  newPassword,
  confirmPassword,
}) {
  const res = await authFetch(`${API_BASE_URL}/api/users/me/set-password/`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      new_password: newPassword,
      confirm_password: confirmPassword,
    }),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    // #152: route through getErrorMessage for per-field error shapes.
    const err = createApiError(res, error, "auth.setPasswordFailed");
    err.code = error?.code || null;
    err.fields = error;
    err.status = res.status;
    throw err;
  }
  return res.json();
}
