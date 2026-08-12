// Release feature gates for the OCR (`/ocr`) and scanned-text check /
// "correct OCR" (`/check-text`) flows. Both ship HIDDEN at launch and are
// turned back on by setting their NEXT_PUBLIC_* var to "true" and rebuilding
// the FE (NEXT_PUBLIC_* values are inlined by `next build`). See
// docker-compose.yml frontend build args + vezilka-fe/Dockerfile.
//
// Pure module: reads only process.env, no "use client" - safe to import from
// client components, server components, and proxy.js (middleware).
//
// Fail-safe: a feature is enabled ONLY when its flag is explicitly "true".
// Unset / anything else ⇒ hidden, so a build that forgets the var stays safe.
export const OCR_ENABLED = process.env.NEXT_PUBLIC_OCR_ENABLED === "true";
export const CHECK_TEXT_ENABLED =
  process.env.NEXT_PUBLIC_CHECK_TEXT_ENABLED === "true";
export const ENGLISH_UI_ENABLED =
  process.env.NEXT_PUBLIC_ENABLE_ENGLISH_UI === "true";

// Per-surface keys to hide while a feature is off. OCR uses the key "ocr"
// everywhere; check-text appears under three aliases across surfaces:
//   - "checkText"      → donation cards, tutorial
//   - "scanned_checks" → profile submissions, group donation modality
//   - "scanned_text"   → points grid, leaderboard
const hiddenKeys = new Set();
if (!OCR_ENABLED) {
  hiddenKeys.add("ocr");
}
if (!CHECK_TEXT_ENABLED) {
  hiddenKeys.add("checkText");
  hiddenKeys.add("scanned_checks");
  hiddenKeys.add("scanned_text");
}

export const isFeatureKeyHidden = (key) => hiddenKeys.has(key);
