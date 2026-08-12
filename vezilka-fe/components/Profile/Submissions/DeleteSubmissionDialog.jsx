"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useScrollLock } from "@/lib/useScrollLock";

// Destructive confirm for deleting a profile submission. The parent owns the
// async delete + busy state; this is purely the confirm/cancel surface.
export default function DeleteSubmissionDialog({ onConfirm, onClose, isDeleting }) {
  const { submissionItemCopy } = useLocalizedCopy();
  const copy = submissionItemCopy.deleteDialog;
  useScrollLock();
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="w-full max-w-md rounded-xl bg-card p-6 shadow-lg space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Trash2 size={16} className="text-destructive" />
            <h2 className="font-display text-base font-bold text-foreground">{copy.title}</h2>
          </div>
          <button
            onClick={onClose}
            disabled={isDeleting}
            className="rounded-lg bg-secondary p-1.5 text-muted-foreground hover:bg-secondary/80"
          >
            <X size={16} />
          </button>
        </div>

        <p className="text-sm text-muted-foreground">{copy.message}</p>

        <div className="flex justify-end gap-2">
          <Button variant="outline" size="sm" type="button" onClick={onClose} disabled={isDeleting}>
            {copy.cancel}
          </Button>
          <Button
            variant="destructive"
            size="sm"
            type="button"
            onClick={onConfirm}
            disabled={isDeleting}
          >
            {isDeleting ? submissionItemCopy.deleting : copy.confirm}
          </Button>
        </div>
      </div>
    </div>
  );
}
