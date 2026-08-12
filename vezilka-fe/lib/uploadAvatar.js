import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

// POST the cropped avatar blob (multipart) to the dedicated avatar endpoint.
// No Content-Type header - the browser sets the multipart boundary itself.
// Returns { avatar_url }. Mirrors the error-shape contract of changeUsername.js.
export async function uploadAvatar({ blob, filename = "avatar.jpg" }) {
  const form = new FormData();
  form.append("avatar", blob, filename);
  const res = await authFetch(`${API_BASE_URL}/api/users/me/avatar/`, {
    method: "POST",
    credentials: "include",
    body: form,
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, "upload.avatarFailed");
    err.fields = error;
    err.status = res.status;
    throw err;
  }
  return res.json();
}

// DELETE clears the avatar (reverts to the default icon). 204 No Content.
export async function removeAvatar() {
  const res = await authFetch(`${API_BASE_URL}/api/users/me/avatar/`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, "upload.avatarFailed");
    err.status = res.status;
    throw err;
  }
  return true;
}
