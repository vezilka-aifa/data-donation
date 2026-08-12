import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

export default async function getGroupLeaderboard({ metric = "total", period = "all" } = {}) {
  const url = `${API_BASE_URL}/api/leaderboard/groups/?metric=${encodeURIComponent(metric)}&period=${encodeURIComponent(period)}`;
  const res = await authFetch(url);
  if (!res.ok) {
    throw await apiErrorFromResponse(res, "leaderboard.groupLoadFailed");
  }
  return res.json();
}
