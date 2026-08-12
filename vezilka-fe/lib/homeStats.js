import API_BASE_URL from "./api";
import { apiFetchJson } from "./http";

// Fetches the four counters shown on the landing page. Returns the same
// shape the BE emits - caller decides how to render. Throws on failure
// (consistent with the rest of lib/*); HomePage falls through to the
// hardcoded baselines on error so the section is never broken.
export async function getHomeStats() {
  return apiFetchJson(`${API_BASE_URL}/api/stats/home/`);
}
