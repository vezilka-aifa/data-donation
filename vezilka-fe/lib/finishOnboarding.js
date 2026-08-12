import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

// Marks the post-signup onboarding step resolved (Finish or Skip). Stamps
// onboarding_completed_at on the server so the auto-route never fires again.
// Idempotent; returns 204.
export async function finishOnboarding() {
  const res = await authFetch(`${API_BASE_URL}/api/users/me/finish-onboarding/`, {
    method: "POST",
    credentials: "include",
  });
  if (!res.ok) {
    throw await apiErrorFromResponse(res, "auth.finishOnboardingFailed");
  }
  return null;
}
