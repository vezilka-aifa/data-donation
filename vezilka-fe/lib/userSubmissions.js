import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { apiErrorFromResponse, createClientError } from "./apiErrors";

export async function fetchSubmissions() {
    const res = await authFetch(`${API_BASE_URL}/api/users/me/`);
    if (!res.ok) {
        throw await apiErrorFromResponse(res, "profile.submissionsLoadFailed");
    }
    return res.json();
}

export async function downloadOCRSubmissionArtifact({ downloadUrl }) {
    if (!downloadUrl) {
        throw createClientError("profile.downloadUnavailable");
    }
    // The BE only returns relative paths from `reverse("ocr-download", ...)`.
    // Reject anything else - an absolute or protocol-relative URL would send
    // the user's Bearer token to a third-party origin (token-leak / open-
    // redirect surface).
    if (!downloadUrl.startsWith("/") || downloadUrl.startsWith("//")) {
        throw createClientError("profile.downloadInvalidUrl");
    }

    const response = await authFetch(`${API_BASE_URL}${downloadUrl}`, {
        method: "GET",
    });

    if (!response.ok) {
        throw await apiErrorFromResponse(response, "profile.downloadFailed");
    }

    const blob = await response.blob();
    const contentDisposition = response.headers.get("content-disposition") || "";
    const filenameMatch = contentDisposition.match(/filename="?([^"]+)"?/i);
    const filename = filenameMatch?.[1] || "searchable.pdf";
    return { blob, filename };
}
