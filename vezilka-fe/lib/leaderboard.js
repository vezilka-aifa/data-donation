import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

/**
 * Fetch the leaderboard top-20 for a metric. If `accessToken` is supplied,
 * the BE will append the viewer's own row (with their true rank) when
 * they're not already in the top slice - matches the "Your position"
 * panel above the list.
 *
 * Returns `{ top: [...], viewer: {...}|null, metric, limit }`.
 *
 * `metric` is one of: "total", "audio", "handwritten", "ocr". Unknown
 * values fall back to "total" on the BE.
 */
export default async function getLeaderboard({ metric = "total", period = "all" } = {}) {
    const url = `${API_BASE_URL}/api/leaderboard/?metric=${encodeURIComponent(metric)}&period=${encodeURIComponent(period)}`;
    // authFetch attaches the viewer's JWT when logged in (→ BE appends their
    // row) and refresh-retries a stale token; logged-out → public top slice.
    const res = await authFetch(url);
    if (!res.ok) {
        throw await apiErrorFromResponse(res, "leaderboard.loadFailed");
    }
    return res.json();
}
