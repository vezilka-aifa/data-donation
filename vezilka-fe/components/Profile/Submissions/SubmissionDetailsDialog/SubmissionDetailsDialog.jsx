"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect } from "react";
import { X } from "lucide-react";
import AudioDetailsBody from "./AudioDetailsBody";
import HandwritingDetailsBody from "./HandwritingDetailsBody";
import OCRDetailsBody from "./OCRDetailsBody";
import RawTextDetailsBody from "./RawTextDetailsBody";
import ScannedCheckDetailsBody from "./ScannedCheckDetailsBody";

import { useScrollLock } from "@/lib/useScrollLock";

export default function SubmissionDetailsDialog({ type, entry, onClose }) {
  const { submissionDetailsCopy } = useLocalizedCopy();
  const titleByType = submissionDetailsCopy.titles;
  // Body scroll lock via the shared hook; Esc-to-close stays local.
  useScrollLock();
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose]);

  const renderBody = () => {
    if (type === "audio") return <AudioDetailsBody entry={entry} />;
    if (type === "handwritten") return <HandwritingDetailsBody entry={entry} />;
    if (type === "ocr") return <OCRDetailsBody entry={entry} />;
    if (type === "raw_text") return <RawTextDetailsBody entry={entry} />;
    if (type === "scanned_checks") return <ScannedCheckDetailsBody entry={entry} />;
    return null;
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-xl bg-card p-6 shadow-lg"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
      >
        <div className="flex items-start justify-between gap-4 mb-4">
          <h2 className="font-display text-lg font-bold text-foreground">
            {titleByType[type] || submissionDetailsCopy.fallbackTitle}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={submissionDetailsCopy.close}
            className="rounded-lg bg-secondary p-1.5 text-muted-foreground transition-colors hover:bg-secondary/80 hover:text-foreground"
          >
            <X size={16} />
          </button>
        </div>
        {renderBody()}
      </div>
    </div>
  );
}
