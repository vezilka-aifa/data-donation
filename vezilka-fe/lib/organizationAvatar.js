import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError, createClientError } from "./apiErrors";

// Upload an organization avatar (owner only). Mirrors lib/groupAvatar.js.
export async function uploadOrganizationAvatar({ organizationId, blob, filename = "avatar.jpg" }) {
  const form = new FormData();
  form.append("avatar", blob, filename);
  const res = await authFetch(`${API_BASE_URL}/api/organizations/${organizationId}/avatar/`, {
    method: "POST",
    credentials: "include",
    body: form,
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, "upload.avatarFailed");
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export async function removeOrganizationAvatar({ organizationId }) {
  const res = await authFetch(`${API_BASE_URL}/api/organizations/${organizationId}/avatar/`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!res.ok) {
    const err = createClientError("upload.avatarFailed");
    err.status = res.status;
    throw err;
  }
  return null;
}
