import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

// Set / change the user's residence municipality (Општина).
// Value is a municipality name or the OUTSIDE_MK sentinel (see lib/municipalities.js).
export default async function setMunicipality({ municipality }) {
  const res = await authFetch(`${API_BASE_URL}/api/users/me/set-municipality/`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ municipality }),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const err = createApiError(res, error, "profile.setMunicipalityFailed");
    err.code = error?.code || null;
    err.fields = error;
    err.status = res.status;
    throw err;
  }
  return res.json();
}
