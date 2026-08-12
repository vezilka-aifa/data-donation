import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

export async function submitHandwriting({
    image,
    images,
    consentAccepted,
    digitalText,
    typeOfText,
    sourceDigitalText,
    sourceTextFile,
    dialect,
    isDigital,
}){
    const formData = new FormData();
    const normalizedImages = Array.isArray(images)
        ? images.filter(Boolean)
        : (image ? [image] : []);

    // #163 - send only `image_files` (the multi field). Pre-fix the
    // first image was ALSO appended as `image_file` (the legacy single
    // field), which doubled it on the wire - a 50 MB first image with
    // 10 images total wasted 50 MB of bandwidth and could push a
    // legit upload past nginx's 600 MB client_max_body_size even
    // though the client-side validator (which counts once) said it
    // was fine. The BE serializer already does
    // `image_files = data.get("image_files") or [data["image_file"]]`
    // (donations/serializers.py:124), so `image_files` alone covers
    // both single- and multi-image submissions.
    if (normalizedImages.length > 0) {
        normalizedImages.forEach((img) => formData.append("image_files", img));
    }

    formData.append("digital_text", digitalText);
    formData.append("consent_accepted", consentAccepted);
    formData.append("type_of_text", typeOfText);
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
    try{
        const response = await authFetch(`${API_BASE_URL}/api/submissions/handwritten/`, {
        method: "POST",
        body: formData,
        });
        if(!response.ok){
            let body = {};
            try {
                body = await response.json();
            } catch {
                // Keep the fallback message when backend returns non-JSON errors.
            }
            throw createApiError(response, body, "donation.submitFailed");

        }
    const data = await response.json();
    return data;
    } catch (err){
        console.error("Handwritten submission error:", err);
        throw err;
    }

}
