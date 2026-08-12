// Single source of truth for submission status -> badge (label + color
// classes for the row pill). Labels come from lib/copy/profile.js
// (submissionStatusCopy); this module pairs them with the presentation
// classes. Used by both SubmissionItem (the row) and the detail-overlay
// bodies so the two never drift.
//
// Statuses come straight from the BE enums:
//   - audio / handwritten / raw_text -> SubmissionStatus (pending/accepted/rejected)
//   - ocr                            -> OCRSubmissionStatus
//   - scanned_checks                 -> ScannedTextCheckStatus

const FALLBACK_BADGE = { label: null, cls: "bg-secondary text-muted-foreground" };

export function statusMapFor(type, copy) {
  const review = {
    PENDING: { label: copy.review.PENDING, cls: "bg-accent/20 text-accent-foreground" },
    ACCEPTED: { label: copy.review.ACCEPTED, cls: "bg-green-100 text-green-700" },
    REJECTED: { label: copy.review.REJECTED, cls: "bg-destructive/10 text-destructive" },
  };
  const ocr = {
    PROCESSING: { label: copy.ocr.PROCESSING, cls: "bg-accent/20 text-accent-foreground" },
    READY: { label: copy.ocr.READY, cls: "bg-blue-100 text-blue-700" },
    EDITED: { label: copy.ocr.EDITED, cls: "bg-blue-100 text-blue-700" },
    COMPLETED: { label: copy.ocr.COMPLETED, cls: "bg-green-100 text-green-700" },
    FAILED: { label: copy.ocr.FAILED, cls: "bg-destructive/10 text-destructive" },
    CANCELLED: { label: copy.ocr.CANCELLED, cls: "bg-secondary text-muted-foreground" },
  };
  const scannedChecks = {
    ACTIVE: { label: copy.scannedChecks.ACTIVE, cls: "bg-accent/20 text-accent-foreground" },
    SUBMITTED: { label: copy.scannedChecks.SUBMITTED, cls: "bg-green-100 text-green-700" },
    EXPIRED: { label: copy.scannedChecks.EXPIRED, cls: "bg-destructive/10 text-destructive" },
    CANCELLED: { label: copy.scannedChecks.CANCELLED, cls: "bg-secondary text-muted-foreground" },
  };
  if (type === "ocr") return ocr;
  if (type === "scanned_checks") return scannedChecks;
  // raw_text + audio + handwritten share the PENDING/ACCEPTED/REJECTED set.
  return review;
}

// Returns { label, cls } for the row status pill. Falls back to the raw
// status string (and a neutral pill) for any value not in the map.
export function statusBadgeFor(type, rawStatus, copy) {
  const key = rawStatus?.toUpperCase();
  const hit = statusMapFor(type, copy)[key];
  if (hit) return hit;
  return { label: rawStatus ?? "-", cls: FALLBACK_BADGE.cls };
}

// Returns just the Macedonian label string for detail fields. Falls back
// to the raw status string for unmapped values.
export function statusLabelFor(type, rawStatus, copy) {
  const key = rawStatus?.toUpperCase();
  return statusMapFor(type)[key]?.label ?? rawStatus ?? "-";
}
