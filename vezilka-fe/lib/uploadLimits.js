// Mirror of the BE defaults in vezilka-be/donations/upload_limits.py +
// settings.py. If those env-driven values change, update here. 600 MB
// matches the nginx `client_max_body_size 600M;` floor so the FE pre-flight
// rejects the same set the proxy + BE would.
export const OCR_MAX_TOTAL_BYTES = 600 * 1024 * 1024;
export const HANDWRITING_MAX_TOTAL_BYTES = 600 * 1024 * 1024;
export const HANDWRITING_MAX_COUNT = 10;
export const AUDIO_MAX_BYTES = 600 * 1024 * 1024;
// Donor-uploaded source-text file (PDF/PNG/JPG) for self-text mode.
// Mirrors SOURCE_TEXT_MAX_BYTES in vezilka-be/donations/upload_limits.py.
export const SOURCE_TEXT_MAX_BYTES = 50 * 1024 * 1024;
export const SOURCE_TEXT_ALLOWED_EXTS = [".pdf", ".png", ".jpg", ".jpeg"];
// Profile avatar. Mirrors AVATAR_MAX_UPLOAD_SIZE_BYTES + AVATAR_ALLOWED_EXTS
// in vezilka-be/donations/upload_limits.py + settings.py.
export const AVATAR_MAX_BYTES = 5 * 1024 * 1024;
export const AVATAR_ALLOWED_EXTS = [".jpg", ".jpeg", ".png"];

export function formatBytes(n) {
  const mb = n / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(0)} MB`;
  const kb = n / 1024;
  if (kb >= 1) return `${kb.toFixed(0)} KB`;
  return `${n} B`;
}

function totalSize(files) {
  return files.reduce((sum, f) => sum + (f?.size ?? 0), 0);
}

export function validateOCRUpload(files, errorCopy) {
  if (!files || files.length === 0) return null;
  const total = totalSize(files);
  if (total > OCR_MAX_TOTAL_BYTES) {
    return errorCopy.upload.totalTooBig(formatBytes(total), formatBytes(OCR_MAX_TOTAL_BYTES));
  }
  return null;
}

export function validateHandwritingUpload(files, errorCopy) {
  if (!files || files.length === 0) return null;
  if (files.length > HANDWRITING_MAX_COUNT) {
    return errorCopy.upload.tooManyImages(HANDWRITING_MAX_COUNT, files.length);
  }
  const total = totalSize(files);
  if (total > HANDWRITING_MAX_TOTAL_BYTES) {
    return errorCopy.upload.totalTooBig(formatBytes(total), formatBytes(HANDWRITING_MAX_TOTAL_BYTES));
  }
  return null;
}

export function validateAudioSize(sizeBytes, errorCopy) {
  if (sizeBytes > AUDIO_MAX_BYTES) {
    return errorCopy.upload.audioTooBig(formatBytes(sizeBytes), formatBytes(AUDIO_MAX_BYTES));
  }
  return null;
}

export function validateAvatarFile(file, errorCopy) {
  if (!file) return null;
  const name = (file.name || "").toLowerCase();
  const ext = name.slice(name.lastIndexOf("."));
  if (!AVATAR_ALLOWED_EXTS.includes(ext)) {
    return errorCopy.upload.avatarBadType;
  }
  if ((file.size ?? 0) > AVATAR_MAX_BYTES) {
    return errorCopy.upload.avatarTooBig(formatBytes(file.size), formatBytes(AVATAR_MAX_BYTES));
  }
  return null;
}

export function validateSourceTextFile(file, errorCopy) {
  if (!file) return null;
  const name = (file.name || "").toLowerCase();
  const ext = name.slice(name.lastIndexOf("."));
  if (!SOURCE_TEXT_ALLOWED_EXTS.includes(ext)) {
    return errorCopy.upload.badSourceTextExt(file.name);
  }
  if ((file.size ?? 0) > SOURCE_TEXT_MAX_BYTES) {
    return errorCopy.upload.sourceTextTooBig(formatBytes(file.size), formatBytes(SOURCE_TEXT_MAX_BYTES));
  }
  return null;
}
