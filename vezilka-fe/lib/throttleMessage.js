// Localized message for a throttled (HTTP 429) error, or null when the error
// isn't a 429 (so callers fall back to their own message). The anonymous
// daily-donation cap (code "anon_daily_limit") is handled separately by the
// donation flows via the <DialogAnonLimit/> modal, not this string - this
// covers the generic per-hour throttles.
export function throttleMessage(err, errorCopy) {
  if (err?.status !== 429) return null;
  return errorCopy.throttledGeneric;
}

// True when the error is the anonymous daily-donation cap, which the donation
// flows render as a persistent notice instead of a toast.
export function isAnonDailyLimit(err) {
  return err?.status === 429 && err?.code === "anon_daily_limit";
}
