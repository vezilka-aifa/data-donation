import API_BASE_URL from "./api";
import { apiFetchJson } from "./http";

// Public, logged-out-viewable profile of a user (avatar, username,
// points-per-modality, groups, organizations). Looked up by username
// (exact-case). Plain public fetch - no auth.
export function getPublicProfile(username) {
  return apiFetchJson(
    `${API_BASE_URL}/api/users/by-username/${encodeURIComponent(username)}/public/`,
  );
}
