"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { PlayCircle } from "lucide-react";

/**
 * Shared header for the donation flows. Renders only the inner heading
 * block - each page keeps its own `<section className="py-10">` and
 * container (max-widths differ per page: container / max-w-3xl /
 * max-w-4xl / max-w-7xl).
 *
 * `title` / `description` must come from the page's entry in
 * lib/copy/donations.js so the header stays strictly identical to the
 * card on / and /contribute.
 *
 * No "use client": the `onShowVideoTutorial` function prop means this
 * can only ever mount inside a client tree, which all five flows are.
 */
export default function DonationPageHeader({
  title,
  description,
  onShowVideoTutorial,
}) {
  const { donationFlowCopy } = useLocalizedCopy();
  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h1 className="font-display text-2xl font-bold text-foreground md:text-3xl">
          {title}
        </h1>
        {onShowVideoTutorial && (
          <button
            type="button"
            onClick={onShowVideoTutorial}
            className="inline-flex translate-y-0.5 items-center gap-1.5 rounded-full border border-input bg-background px-3 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
          >
            <PlayCircle size={14} /> {donationFlowCopy.showVideoTutorial}
          </button>
        )}
      </div>
      <p className="mt-2 text-muted-foreground">{description}</p>
    </div>
  );
}
