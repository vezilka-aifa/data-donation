import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError, createClientError } from "./apiErrors";

const OWNER_TOKEN_HEADER = "X-OCR-Submission-Token";

function buildApiError(response, payload, fallbackCode) {
  return createApiError(response, payload, fallbackCode);
}


// Anonymous OCR jobs authenticate with an owner-token header; the JWT (for
// logged-in owners) is attached + refresh-retried by authFetch, so callers no
// longer pass an accessToken.
function ownerHeaders(ownerToken) {
  return ownerToken ? { [OWNER_TOKEN_HEADER]: ownerToken } : {};
}

export async function uploadOCR(files, options = {}) {
  // #164: callers can pass `{ signal }` from an AbortController so the
  // in-flight multipart body is cancelled cleanly when the user aborts
  // mid-upload or navigates away. fetch throws AbortError on abort -
  // the caller handles that explicitly.
  const { signal = null } = options;
  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));

  try {
    const response = await authFetch(`${API_BASE_URL}/api/ocr/upload/`, {
      method: "POST",
      body: formData,
      signal,
    });

    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw buildApiError(response, payload, "ocr.uploadFailed");
    }

    const data = await response.json();
    // For anonymous uploads, the BE returns the ownership token (kept off
    // the JSON body so it doesn't leak via HARs / screenshots / logs).
    // Authenticated uploads don't carry one - ownership is the JWT.
    const ownerToken = response.headers.get(OWNER_TOKEN_HEADER);
    return { ...data, ownerToken: ownerToken || null };
  } catch (err) {
    console.error("OCR upload error:", err);
    throw err;
  }
}


export async function getOCRStatus(jobId, options = {}) {
  try {
    const {
      includePartialJson = false,
      ownerToken = null,
      // Delta-poll cursor: count of pages the caller already has
      // locally. The BE returns only pages with `page > since` in
      // partialJson, capping response size at one batch worth of
      // pages regardless of submission size.
      since = 0,
    } = options;
    const params = new URLSearchParams();
    if (includePartialJson) params.set("includePartialJson", "1");
    if (since > 0) params.set("since", String(since));
    const query = params.toString() ? `?${params.toString()}` : "";

    const response = await authFetch(`${API_BASE_URL}/api/ocr/status/${jobId}/${query}`, {
      method: "GET",
      headers: ownerHeaders(ownerToken),
    });

    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw buildApiError(response, payload, "ocr.statusFailed");
    }

    return payload;
  } catch (err) {
    console.error("OCR status check error:", err);
    throw err;
  }
}

export async function getOCRResumeSnapshot(jobId, ownerToken = null) {
  return getOCRStatus(jobId, { includePartialJson: true, ownerToken });
}


export function getOCRPreviewUrl(jobId) {
  return `${API_BASE_URL}/api/ocr/preview/${jobId}/`;
}

// react-pdf makes its OWN fetch from `{ url, httpHeaders }`, which authFetch
// can't wrap - so this single path still takes an explicit accessToken and
// builds the Authorization header directly. The proactive refresh + OCR
// autosave keep that token fresh; a preview re-fetch landing exactly at
// expiry may 401 once (documented limit).
function previewHeaders(accessToken, ownerToken) {
  const headers = {};
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;
  if (ownerToken) headers[OWNER_TOKEN_HEADER] = ownerToken;
  return headers;
}

export function getOCRPreviewDocument(
  jobId,
  { accessToken = null, ownerToken = null, cacheBuster = null } = {}
) {
  const baseUrl = `${API_BASE_URL}/api/ocr/preview/${jobId}/`;
  const url = cacheBuster ? `${baseUrl}?v=${cacheBuster}` : baseUrl;
  return { url, httpHeaders: previewHeaders(accessToken, ownerToken), withCredentials: false };
}


export async function updateOCR(jobId, latestOcrJson, ownerToken = null) {
  try {
    const response = await authFetch(`${API_BASE_URL}/api/ocr/update/${jobId}/`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...ownerHeaders(ownerToken) },
      body: JSON.stringify({ latest_ocr_json: latestOcrJson }),
    });

    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw buildApiError(response, payload, "ocr.updateFailed");
    }

    return payload;
  } catch (err) {
    console.error("OCR update error:", err);
    throw err;
  }
}


export async function submitOCR(jobId, latestOcrJson, ownerToken = null) {
  try {
    const response = await authFetch(`${API_BASE_URL}/api/ocr/submit/${jobId}/`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...ownerHeaders(ownerToken) },
      body: JSON.stringify({ latest_ocr_json: latestOcrJson }),
    });

    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw buildApiError(response, payload, "ocr.submitFailed");
    }

    // Points credited for this job ride back in a header (the body is the
    // PDF blob). 0 for anonymous submitters.
    const awardedPoints = Number(response.headers.get("X-Awarded-Points")) || 0;
    const blob = await response.blob();
    return { blob, awardedPoints };
  } catch (err) {
    console.error("OCR submit error:", err);
    throw err;
  }
}

export async function cancelOCR(jobId, ownerToken = null, options = {}) {
  // #155: `keepalive: true` lets the cancel request survive a tab-close
  // / SPA-unmount path. Body size is bounded (no body) so the 64KB
  // keepalive limit is not a concern.
  const { keepalive = false } = options;
  try {
    const response = await authFetch(`${API_BASE_URL}/api/ocr/cancel/${jobId}/`, {
      method: "POST",
      headers: ownerHeaders(ownerToken),
      keepalive,
    });

    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 404) {
        // The endpoint exists (post-#15); a 404 here means the job no
        // longer exists or doesn't belong to this caller - typical when
        // the user clicks cancel on an already-cancelled / expired job.
        throw createClientError("ocr.sessionGone");
      }
      throw buildApiError(response, payload, "ocr.cancelFailed");
    }

    return payload;
  } catch (err) {
    console.error("OCR cancel error:", err);
    throw err;
  }
}
