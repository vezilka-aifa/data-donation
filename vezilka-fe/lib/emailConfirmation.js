import API_BASE_URL from "./api";
import { createApiError } from "./apiErrors";

export async function confirmEmail({ uid, token }) {
  const response = await fetch(`${API_BASE_URL}/api/auth/email/confirm/`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ uid, token }),
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = createApiError(response, data, "auth.confirmLinkInvalid");
    error.code = data?.code || null;
    error.status = response.status;
    throw error;
  }
  return data;
}

export async function resendConfirmationEmail(email) {
  const response = await fetch(
    `${API_BASE_URL}/api/auth/email/resend-confirmation/`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    }
  );

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw createApiError(response, data, "auth.resendFailed");
  }
  return data;
}
