import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

const base = `${API_BASE_URL}/api/organizations/invitations`;

export function listOrgInvitations() {
  return authFetch(`${base}/`).then(async (r) => {
    if (!r.ok) {
      throw await apiErrorFromResponse(r, "organizations.invitations.loadFailed");
    }
    return r.json();
  });
}

export function acceptOrgInvitation(id) {
  return authFetch(`${base}/${id}/accept/`, {
    method: "POST",
    credentials: "include",
  }).then(async (r) => {
    if (!r.ok) {
      throw await apiErrorFromResponse(r, "organizations.invitations.acceptFailed");
    }
    return r.status === 204 ? null : r.json();
  });
}

export function declineOrgInvitation(id) {
  return authFetch(`${base}/${id}/decline/`, {
    method: "POST",
    credentials: "include",
  }).then(async (r) => {
    if (!r.ok) {
      throw await apiErrorFromResponse(r, "organizations.invitations.declineFailed");
    }
    return null;
  });
}
