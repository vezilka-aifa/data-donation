"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { X } from "lucide-react";
import { Button } from "@/components/ui/button";

import { useScrollLock } from "@/lib/useScrollLock";

/**
 * Modal that plays the embedded video tutorial for a donation flow.
 * Same look as DialogConsent / DialogDonationMeta - fixed inset, card
 * centered, dimmed backdrop - sized wider (max-w-3xl) to give the
 * iframe a usable aspect ratio.
 *
 * Locks body scroll while mounted so the page behind doesn't shift
 * while the donor watches.
 *
 * Props:
 *   videoEmbed - full YouTube /embed/<id> URL.
 *   title     - optional Cyrillic heading; defaults to "Видео упатство".
 *   onClose   - called when the donor dismisses the overlay.
 */
export default function DialogVideoTutorial({ videoEmbed, title = dialogVideoCopy.defaultTitle, onClose }) {
  const { dialogVideoCopy } = useLocalizedCopy();
  useScrollLock();

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-xl bg-card p-6 shadow-lg space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <h2 className="font-display text-lg font-bold text-foreground">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={dialogVideoCopy.close}
            className="shrink-0 rounded-full p-1 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
          >
            <X size={20} />
          </button>
        </div>

        <div className="aspect-video w-full overflow-hidden rounded-lg bg-foreground/5">
          {videoEmbed ? (
            <iframe
              src={videoEmbed}
              title={title}
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              allowFullScreen
              className="w-full h-full border-0"
            />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
              {dialogVideoCopy.unavailable}
            </div>
          )}
        </div>

        <div className="flex justify-end">
          <Button variant="outline" size="sm" onClick={onClose}>{dialogVideoCopy.close}</Button>
        </div>
      </div>
    </div>
  );
}
