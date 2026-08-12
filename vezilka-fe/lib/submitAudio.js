import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { validateAudioSize } from "./uploadLimits";
import { createApiError, createClientError } from "./apiErrors";

export async function submitAudioDonation({
  audioFile,
  consentAccepted,
  digitalText,
  typeOfText,
  sourceDigitalText,
  sourceTextFile,
  dialect,
  isDigital,
  errorCopy,
}) {
  const blobResponse = await fetch(audioFile);
  const blob = await blobResponse.blob();
  const sizeError = validateAudioSize(blob.size, errorCopy);
  if (sizeError) {
    throw createClientError("upload.audioTooBig", { detail: sizeError });
  }
  const formData = new FormData();
  // The recorder now emits real WAV (RecorderEngine forces the bundled WAV
  // encoder); name the upload to match its actual type so the stored file's
  // extension is correct. `blob.type` is already "audio/wav".
  formData.append("audio_file", blob, "recording.wav");
  formData.append("digital_text", digitalText);
  formData.append("consent_accepted", consentAccepted);
  if (typeOfText) {
    formData.append("type_of_text", typeOfText);
  }
  if (sourceDigitalText != null) {
    formData.append("source_digital_text", sourceDigitalText);
  }
  if (sourceTextFile) {
    formData.append("source_text_file", sourceTextFile);
  }
  if (dialect) {
    formData.append("dialect", dialect);
  }
  if (isDigital != null) {
    formData.append("is_digital", isDigital ? "true" : "false");
  }

  try {
    const response = await authFetch(`${API_BASE_URL}/api/submissions/audio/`, {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      let body = {};
      try {
        body = await response.json();
      } catch {
        // Keep fallback message if backend returned non-JSON error.
      }
      throw createApiError(response, body, "donation.submitFailed");
    }

    const data = await response.json();
    return data;
  } catch (err) {
    console.error("Audio submission error:", err);
    throw err;
  }
}
