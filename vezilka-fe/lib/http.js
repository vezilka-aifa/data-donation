import { createApiError, createClientError } from "./apiErrors";

export async function apiFetch(url, init = {}) {
  let response;
  try {
    response = await fetch(url, init);
  } catch (cause) {
    const err = createClientError("network");
    err.cause = cause;
    err.networkFailure = true;
    throw err;
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const err = createApiError(response, body, "api.requestFailed");
    err.status = response.status;
    err.body = body;
    throw err;
  }
  return response;
}

export async function apiFetchJson(url, init = {}) {
  const response = await apiFetch(url, init);
  return response.json();
}
