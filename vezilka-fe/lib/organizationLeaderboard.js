import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

export default async function getOrganizationLeaderboard({ metric = "total", period = "all" } = {}) {
  const url = `${API_BASE_URL}/api/leaderboard/organizations/?metric=${encodeURIComponent(metric)}&period=${encodeURIComponent(period)}`;
  const res = await authFetch(url);
  if (!res.ok) {
    throw await apiErrorFromResponse(res, "leaderboard.organizationLoadFailed");
  }
  return res.json();
}
