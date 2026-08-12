"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Check, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { TermsSection } from "@/components/Terms/TermsSection";
import { useScrollLock } from "@/lib/useScrollLock";

// Full-text accept modal for a legal document shown during registration. The
// user reads the document and clicks Accept; the parent records that explicit
// acceptance. `kind` selects which document ("terms" | "privacy").
export default function LegalAcceptModal({ kind, onAccept, onClose }) {
  const { privacyCopy, registerCopy, termsCopy } = useLocalizedCopy();
  useScrollLock();
  const doc = kind === "privacy" ? privacyCopy : termsCopy;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col rounded-xl bg-card shadow-lg">
        <div className="flex items-center justify-between border-b border-border p-5">
          <h2 className="font-display text-lg font-bold text-foreground">{doc.title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={registerCopy.legal.close}
            className="rounded-lg bg-secondary p-1.5 text-muted-foreground hover:bg-secondary/80"
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 text-sm leading-relaxed text-muted-foreground space-y-6">
          {doc.sections.map((section) => (
            <TermsSection key={section.title} title={section.title}>
              {section.paragraphs.map((paragraph) => (
                <p key={paragraph}>{paragraph}</p>
              ))}
            </TermsSection>
          ))}
          <TermsSection title={doc.contact.title}>
            <p>
              {doc.contact.prefix}{" "}
              <a href={`mailto:${doc.contact.email}`} className="text-primary hover:underline">
                {doc.contact.email}
              </a>
              .
            </p>
          </TermsSection>
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-border p-4">
          <Button variant="outline" type="button" onClick={onClose}>
            {registerCopy.legal.close}
          </Button>
          <Button variant="default" type="button" className="gap-1.5" onClick={onAccept}>
            <Check size={16} /> {registerCopy.legal.acceptButton}
          </Button>
        </div>
      </div>
    </div>
  );
}
