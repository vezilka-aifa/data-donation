import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

const base = `${API_BASE_URL}/api/review`;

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

// Next donation to review for the given type (audio|handwritten|raw_text).
// Returns { donation: {...} | null }.
export function getNextReview(type) {
  return authFetch(`${base}/next/?type=${encodeURIComponent(type)}`).then((r) =>
    handle(r, "review.loadFailed")
  );
}

// Submit a review. `answers` is a map of questionId -> boolean; the accept/reject
// decision is derived from these on the backend (no separate vote). For raw_text
// the review unit is one document, identified by `file_id`. Returns
// { awarded_points, donation_status }.
export function submitReview({ donation_type, donation_id, file_id, answers }) {
  return authFetch(`${base}/`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ donation_type, donation_id, file_id, answers }),
  }).then((r) => handle(r, "review.submitFailed"));
}
