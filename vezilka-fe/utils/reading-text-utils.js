export function countWords(text) {
  if (!text) return 0;
  return text.trim().split(/\s+/).length;
}

// Mirrors the BE `compute_audio_points` / `compute_handwritten_points`
// formula in `vezilka-be/donations/leaderboard_points.py`: 1 point per
// word. Keep in sync whenever the BE weighting changes.
export function calcPoints(wordCount) {
  return wordCount;
}

// Mirrors the BE `OCR_POINTS_PER_PAGE` (10 points per uploaded page). The OCR
// end screen prefers the BE-sent `X-Awarded-Points` header, but nginx's
// X-Accel-Redirect can strip custom headers, so this is the display fallback.
// Keep in sync whenever the BE weighting changes.
export const OCR_POINTS_PER_PAGE = 10;

export function calcOcrPoints(pageCount) {
  const n = Number(pageCount) || 0;
  return n > 0 ? n * OCR_POINTS_PER_PAGE : 0;
}

export async function copyToClipboard(text) {
  if (!text) return;
  await navigator.clipboard.writeText(text);
}