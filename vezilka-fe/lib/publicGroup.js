import API_BASE_URL from "./api";
import { apiFetchJson } from "./http";

// Public, logged-out-viewable profile of a group (avatar, name, members,
// points-per-modality). Looked up by id. Plain public fetch - no auth.
export function getPublicGroup(id) {
  return apiFetchJson(`${API_BASE_URL}/api/groups/${encodeURIComponent(id)}/public/`);
}
