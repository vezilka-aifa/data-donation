import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

const SCANNED_TEXT_CLAIM_TOKEN_HEADER = "X-Scanned-Text-Claim-Token";

// Anonymous claims authenticate with a claim-token header; the JWT (for
// logged-in owners) is attached + refresh-retried by authFetch.
function claimHeaders(claimToken) {
  return claimToken ? { [SCANNED_TEXT_CLAIM_TOKEN_HEADER]: claimToken } : {};
}

async function readErrorOrThrow(response, fallback) {
  let payload = {};
  try {
    payload = await response.json();
  } catch {
    // non-JSON body
  }
  throw createApiError(response, payload, fallback);
}

export async function claimScannedPages({ pageCount }) {
  const response = await authFetch(`${API_BASE_URL}/api/check-scanned/claim/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pageCount }),
  });
  if (!response.ok) {
    await readErrorOrThrow(response, "checkScanned.claimFailed");
  }
  const data = await response.json();
  return {
    ...data,
    claimToken: response.headers.get(SCANNED_TEXT_CLAIM_TOKEN_HEADER) || null,
  };
}

export async function getScannedClaimStatus({ claimId, claimToken = null }) {
  const response = await authFetch(
    `${API_BASE_URL}/api/check-scanned/${claimId}/status/`,
    { headers: claimHeaders(claimToken) },
  );
  if (!response.ok) {
    await readErrorOrThrow(response, "checkScanned.loadFailed");
  }
  return await response.json();
}

export async function updateScannedCheck({ claimId, latestOcrJson, claimToken = null }) {
  const response = await authFetch(
    `${API_BASE_URL}/api/check-scanned/${claimId}/`,
    {
      method: "PATCH",
      headers: {
        ...claimHeaders(claimToken),
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ latestOcrJson }),
    },
  );
  if (!response.ok) {
    await readErrorOrThrow(response, "checkScanned.saveFailed");
  }
  return await response.json();
}

export async function submitScannedCheck({ claimId, latestOcrJson, claimToken = null }) {
  const response = await authFetch(
    `${API_BASE_URL}/api/check-scanned/${claimId}/submit/`,
    {
      method: "POST",
      headers: {
        ...claimHeaders(claimToken),
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ latestOcrJson }),
    },
  );
  if (!response.ok) {
    await readErrorOrThrow(response, "checkScanned.submitFailed");
  }
  return await response.json();
}

export async function cancelScannedCheck({ claimId, claimToken = null }) {
  const response = await authFetch(
    `${API_BASE_URL}/api/check-scanned/${claimId}/cancel/`,
    {
      method: "POST",
      headers: claimHeaders(claimToken),
    },
  );
  if (!response.ok) {
    await readErrorOrThrow(response, "checkScanned.cancelFailed");
  }
  return await response.json();
}

export async function fetchScannedPageImageBlob({ claimId, pageIndex, claimToken = null }) {
  const response = await authFetch(
    `${API_BASE_URL}/api/check-scanned/${claimId}/pages/${pageIndex}/image/`,
    { headers: claimHeaders(claimToken) },
  );
  if (!response.ok) {
    await readErrorOrThrow(response, "checkScanned.pageImageFailed");
  }
  return await response.blob();
}
