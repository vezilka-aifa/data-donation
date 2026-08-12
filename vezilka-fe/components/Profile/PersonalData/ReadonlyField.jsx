"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

// A labelled, non-editable, greyed-out value box (fixed/disabled look).
export default function ReadonlyField({ label, value }) {
  const { personalDataCopy } = useLocalizedCopy();
  return (
    <div className="space-y-1.5">
      <label className="text-xs font-medium text-muted-foreground">{label}</label>
      <div className="w-full cursor-not-allowed select-none truncate rounded-lg border border-border bg-secondary/40 px-3 py-2 text-sm text-muted-foreground">
        {value || personalDataCopy.empty}
      </div>
    </div>
  );
}
