"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { isFeatureKeyHidden } from "@/lib/featureFlags";

const POINT_ROWS = [
  "audio",
  "handwritten",
  "ocr",
  "scanned_text",
  "raw_text",
  "review",
].filter((key) => !isFeatureKeyHidden(key));

// Presentational 5-tile grid of points per modality. `points` is keyed by
// modality (audio/handwritten/ocr/scanned_text/raw_text). Shared by the
// private /profile view (PersonalData) and the public profile page.
export default function ModalityPointsGrid({ points }) {
  const { personalDataCopy } = useLocalizedCopy();
  const labels = personalDataCopy.points;
  return (
    <ul className="mt-1 grid gap-1.5 sm:grid-cols-2">
      {POINT_ROWS.map((key) => (
        <li
          key={key}
          className="flex items-center justify-between rounded-lg bg-secondary/40 px-3 py-2 text-sm"
        >
          <span className="text-muted-foreground">{labels[key]}</span>
          <span className="font-semibold tabular-nums text-foreground">
            {(points?.[key] ?? 0).toLocaleString()}
          </span>
        </li>
      ))}
    </ul>
  );
}
