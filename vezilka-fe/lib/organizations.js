import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

const base = `${API_BASE_URL}/api/organizations`;

async function handle(res, fallback) {
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, fallback);
    err.code = error?.code || null;
    err.status = res.status;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

const json = (method, body) => ({
  method,
  credentials: "include",
  headers: { "Content-Type": "application/json" },
  ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
});

export function listOrganizations() {
  return authFetch(`${base}/`).then((r) => handle(r, "organizations.loadFailed"));
}

export function createOrganization(name) {
  return authFetch(`${base}/`, json("POST", { name })).then((r) =>
    handle(r, "organizations.createFailed")
  );
}

export function getOrganization(id) {
  return authFetch(`${base}/${id}/`).then((r) =>
    handle(r, "organizations.loadFailed")
  );
}

export function renameOrganization(id, name) {
  return authFetch(`${base}/${id}/`, json("PATCH", { name })).then((r) =>
    handle(r, "organizations.renameFailed")
  );
}

export function deleteOrganization(id) {
  return authFetch(`${base}/${id}/`, json("DELETE")).then((r) =>
    handle(r, "organizations.deleteFailed")
  );
}

export function inviteToOrganization(id, identifier) {
  return authFetch(`${base}/${id}/invite/`, json("POST", { identifier })).then((r) =>
    handle(r, "organizations.inviteFailed")
  );
}

export function leaveOrganization(id) {
  return authFetch(`${base}/${id}/leave/`, json("POST")).then((r) =>
    handle(r, "organizations.leaveFailed")
  );
}

export function kickMember(id, userId) {
  return authFetch(`${base}/${id}/members/${userId}/`, json("DELETE")).then((r) =>
    handle(r, "organizations.kickFailed")
  );
}

export function getOrganizationDonations(id, { member, type } = {}) {
  const params = new URLSearchParams();
  if (member && member !== "all") params.set("member", member);
  if (type && type !== "all") params.set("type", type);
  const q = params.toString();
  return authFetch(`${base}/${id}/donations/${q ? `?${q}` : ""}`).then((r) =>
    handle(r, "organizations.loadFailed")
  );
}

// Open name search across ALL organizations (onboarding discovery). Returns
// [{ id, name, avatar_url, member_count, is_member }].
export function searchOrganizations(query) {
  return authFetch(`${base}/search/?q=${encodeURIComponent(query)}`).then((r) =>
    handle(r, "organizations.loadFailed")
  );
}

// Self-service join by id (idempotent).
export function joinOrganization(id) {
  return authFetch(`${base}/${id}/join/`, json("POST")).then((r) =>
    handle(r, "organizations.joinFailed")
  );
}
