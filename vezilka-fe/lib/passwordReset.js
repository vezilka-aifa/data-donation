import API_BASE_URL from "./api";
import { createApiError } from "./apiErrors";

export async function requestPasswordReset(email, recaptchaToken) {
  const response = await fetch(`${API_BASE_URL}/api/auth/password-reset/request/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email, recaptcha_token: recaptchaToken || "" }),
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw createApiError(response, data, "auth.resetRequestFailed");
  }
  return data;
}

export async function confirmPasswordReset({
  uid,
  token,
  newPassword,
  confirmPassword,
  recaptchaToken,
}) {
  const response = await fetch(`${API_BASE_URL}/api/auth/password-reset/confirm/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      uid,
      token,
      new_password: newPassword,
      confirm_password: confirmPassword,
      recaptcha_token: recaptchaToken || "",
    }),
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw createApiError(response, data, "auth.resetLinkInvalid");
  }
  return data;
}
