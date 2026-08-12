/**
 * Stable client-side envelope for failed API requests. Backend detail is kept
 * for Macedonian legacy presentation, but it is never the identifier used by
 * rendering code.
 */
export class ApiError extends Error {
  constructor({ code = null, fallbackCode, status = null, detail = null, fields = null }) {
    super(code || fallbackCode || "api.unknown");
    this.name = "ApiError";
    this.code = code;
    this.fallbackCode = fallbackCode || "api.unknown";
    this.status = status;
    this.detail = detail;
    this.fields = fields;
  }
}

export function getErrorMessage(data, fallbackMessage = null) {
  if (!data || typeof data !== "object") return fallbackMessage;
  if (typeof data.detail === "string") return data.detail;
  if (typeof data.error === "string") return data.error;
  if (typeof data.message === "string") return data.message;
  if (Array.isArray(data.non_field_errors) && data.non_field_errors.length > 0) {
    return data.non_field_errors[0];
  }
  for (const value of Object.values(data)) {
    if (typeof value === "string") return value;
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return fallbackMessage;
}

export function createApiError(response, payload, fallbackCode) {
  return new ApiError({
    code: typeof payload?.code === "string" ? payload.code : null,
    fallbackCode,
    status: response?.status ?? null,
    detail: getErrorMessage(payload),
    fields: payload && typeof payload === "object" ? payload : null,
  });
}

export async function apiErrorFromResponse(response, fallbackCode) {
  const payload = await response.json().catch(() => ({}));
  return createApiError(response, payload, fallbackCode);
}

export function createClientError(fallbackCode, { code = null, detail = null } = {}) {
  return new ApiError({ code, fallbackCode, detail });
}

const CYRILLIC = /[\u0400-\u04ff]/u;

export function getLocalizedErrorMessage(error, fallback, locale) {
  if (!error) return fallback;
  if (error instanceof ApiError || error?.fallbackCode) {
    if (locale === "mk" && typeof error.detail === "string" && error.detail.trim()) {
      return error.detail;
    }
    return fallback;
  }

  const message = typeof error?.message === "string" ? error.message.trim() : "";
  if (!message) return fallback;
  if (/^[a-z][A-Za-z]*(?:\.[A-Za-z][A-Za-z]*)+$/u.test(message)) return fallback;
  if (locale === "en" && CYRILLIC.test(message)) return fallback;
  return message;
}
