import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

async function handle(res) {
  if (!res.ok) {
    throw await apiErrorFromResponse(res, "profile.contributionsLoadFailed");
  }
  return res.json();
}

// The authenticated user's own contribution heatmap.
// → { start, end, days: {iso: count}, total, current_streak, longest_streak }
export function getMyContributions() {
  return authFetch(`${API_BASE_URL}/api/users/me/contributions/`).then(handle);
}

// Public contribution heatmap for any active user (logged-out-viewable).
export function getPublicContributions(username) {
  return authFetch(
    `${API_BASE_URL}/api/users/by-username/${encodeURIComponent(username)}/contributions/`
  ).then(handle);
}
