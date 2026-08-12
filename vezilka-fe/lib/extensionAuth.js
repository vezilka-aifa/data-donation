import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse } from "./apiErrors";

// Mint a dedicated, revocable extension token for the signed-in user, scoped to
// the extension's redirect_uri (validated server-side against an allowlist).
// Returns { refresh, access, accessExpiresIn, redirectUri }. Used by the
// /connect-extension page during the launchWebAuthFlow handoff.
export async function mintExtensionToken(redirectUri) {
  const res = await authFetch(`${API_BASE_URL}/api/extension/token/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ redirect_uri: redirectUri }),
  });
  if (!res.ok) {
    throw await apiErrorFromResponse(res, "auth.extensionTokenFailed");
  }
  return res.json();
}
