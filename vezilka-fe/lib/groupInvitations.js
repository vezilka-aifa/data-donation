import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

const base = `${API_BASE_URL}/api/groups/invitations`;

export function listInvitations() {
  return authFetch(`${base}/`).then(async (r) => {
    if (!r.ok) {
      throw await apiErrorFromResponse(r, "groups.invitations.loadFailed");
    }
    return r.json();
  });
}

export function acceptInvitation(id) {
  return authFetch(`${base}/${id}/accept/`, {
    method: "POST",
    credentials: "include",
  }).then(async (r) => {
    if (!r.ok) {
      throw await apiErrorFromResponse(r, "groups.invitations.acceptFailed");
    }
    return r.status === 204 ? null : r.json();
  });
}

export function declineInvitation(id) {
  return authFetch(`${base}/${id}/decline/`, {
    method: "POST",
    credentials: "include",
  }).then(async (r) => {
    if (!r.ok) {
      throw await apiErrorFromResponse(r, "groups.invitations.declineFailed");
    }
    return null;
  });
}
