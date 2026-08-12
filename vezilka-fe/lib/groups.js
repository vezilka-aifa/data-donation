import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

const base = `${API_BASE_URL}/api/groups`;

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

export function listGroups() {
  return authFetch(`${base}/`).then((r) => handle(r, "groups.loadFailed"));
}

export function createGroup(name) {
  return authFetch(`${base}/`, json("POST", { name })).then((r) =>
    handle(r, "groups.createFailed")
  );
}

export function getGroup(id) {
  return authFetch(`${base}/${id}/`).then((r) => handle(r, "groups.loadFailed"));
}

export function renameGroup(id, name) {
  return authFetch(`${base}/${id}/`, json("PATCH", { name })).then((r) =>
    handle(r, "groups.renameFailed")
  );
}

export function deleteGroup(id) {
  return authFetch(`${base}/${id}/`, json("DELETE")).then((r) =>
    handle(r, "groups.deleteFailed")
  );
}

export function inviteToGroup(id, identifier) {
  return authFetch(`${base}/${id}/invite/`, json("POST", { identifier })).then((r) =>
    handle(r, "groups.inviteFailed")
  );
}

export function leaveGroup(id) {
  return authFetch(`${base}/${id}/leave/`, json("POST")).then((r) =>
    handle(r, "groups.leaveFailed")
  );
}

export function kickMember(id, userId) {
  return authFetch(`${base}/${id}/members/${userId}/`, json("DELETE")).then((r) =>
    handle(r, "groups.kickFailed")
  );
}

export function getGroupDonations(id, { member, type } = {}) {
  const params = new URLSearchParams();
  if (member && member !== "all") params.set("member", member);
  if (type && type !== "all") params.set("type", type);
  const q = params.toString();
  return authFetch(`${base}/${id}/donations/${q ? `?${q}` : ""}`).then((r) =>
    handle(r, "groups.loadFailed")
  );
}

// Open name search across ALL groups (onboarding discovery). Returns
// [{ id, name, avatar_url, member_count, is_member }].
export function searchGroups(query) {
  return authFetch(`${base}/search/?q=${encodeURIComponent(query)}`).then((r) =>
    handle(r, "groups.loadFailed")
  );
}

// Self-service join by id (idempotent).
export function joinGroup(id) {
  return authFetch(`${base}/${id}/join/`, json("POST")).then((r) =>
    handle(r, "groups.joinFailed")
  );
}
