"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Handshake, X } from "lucide-react";
import ContactForm from "@/components/ContactForm/ContactForm";
import { useScrollLock } from "@/lib/useScrollLock";

// "Support this initiative" dialog. Reuses the exact contact form, but
// posts with source="partner_support" so the backend sends a
// partner-flavored notification email to the same mailbox.
export default function SupportDialog({ onClose }) {
  const { partnersCopy } = useLocalizedCopy();
  useScrollLock();
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-xl bg-card p-6 shadow-lg space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Handshake size={18} className="text-muted-foreground" />
            <h2 className="font-display text-base font-bold text-foreground">
              {partnersCopy.support.dialogTitle}
            </h2>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg bg-secondary p-1.5 text-muted-foreground hover:bg-secondary/80"
          >
            <X size={16} />
          </button>
        </div>
        <p className="text-sm text-muted-foreground">{partnersCopy.support.dialogIntro}</p>
        <ContactForm source="partner_support" />
      </div>
    </div>
  );
}
