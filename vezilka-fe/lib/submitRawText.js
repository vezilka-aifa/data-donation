import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError, createClientError } from "./apiErrors";

const RAW_TEXT_OWNER_TOKEN_HEADER = "X-Raw-Text-Donation-Token";

/**
 * Submit a multi-file raw text donation (Донирај текст).
 *
 * Files are stored as-is by the backend for admin review - no OCR, no
 * editing pipeline. Anonymous callers receive an `ownerToken` in the
 * response so they can later link their submission to a profile.
 *
 * @param {Object} opts
 * @param {File[]} opts.files - Files to donate (PDF / image / Word).
 * @param {AbortSignal} [opts.signal] - Cancel an in-flight upload.
 */
export async function submitRawTextDonation({ files, signal = null }) {
  if (!files || files.length === 0) {
    throw createClientError("rawText.noFiles");
  }

  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));

  let response;
  try {
    response = await authFetch(`${API_BASE_URL}/api/donations/raw-text/`, {
      method: "POST",
      body: formData,
      signal,
    });
  } catch (err) {
    if (err?.name === "AbortError") throw err;
    console.error("Raw text donation network error:", err);
    throw createClientError("network");
  }

  if (!response.ok) {
    let payload = {};
    try {
      payload = await response.json();
    } catch {
      // non-JSON error - fall through to status-based message
    }
    throw createApiError(response, payload, "rawText.uploadFailed");
  }

  const data = await response.json();
  return {
    id: data.id,
    fileCount: data.fileCount,
    // Points credited for this donation (0 for anonymous submitters).
    awardedPoints: data.awarded_points ?? 0,
    ownerToken: response.headers.get(RAW_TEXT_OWNER_TOKEN_HEADER) || null,
  };
}
