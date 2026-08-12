import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

// Delete one of the authenticated user's own submissions of any type.
// `kind` is the profile feed's `type` value verbatim:
//   audio | handwritten | ocr | raw_text | scanned_checks
export async function deleteSubmission({ kind, id }) {
  const res = await authFetch(
    `${API_BASE_URL}/api/users/me/submissions/${kind}/${id}/`,
    {
      method: "DELETE",
      credentials: "include",
    }
  );
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, "profile.deleteFailed");
    err.status = res.status;
    throw err;
  }
  return true;
}
