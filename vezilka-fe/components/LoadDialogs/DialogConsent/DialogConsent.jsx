"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Button } from "@/components/ui/button";

import { useScrollLock } from "@/lib/useScrollLock";

export default function DialogConsent({ step, setStep }) {
  const { dialogConsentCopy } = useLocalizedCopy();
  useScrollLock(Boolean(step));
  const handleAcceptConsent = () => {
    try { localStorage.setItem("user-consent", "true"); } catch (e) {}
    setStep(null);
  };

  const handleDeclineConsent = () => {
    window.location.href = "/";
  };

  if (!step) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="w-full max-w-md rounded-xl bg-card p-6 shadow-lg space-y-5">
        <div className="space-y-3">
          <h2 className="font-display text-lg font-bold text-foreground">{dialogConsentCopy.heading}</h2>
          <p className="text-sm text-muted-foreground leading-relaxed">
            {dialogConsentCopy.bodyBeforeTerms}{" "}
            <a href="/terms" className="text-primary hover:underline">{dialogConsentCopy.termsLink}</a>{" "}
            {dialogConsentCopy.bodyBetween}{" "}
            <a href="/privacy" className="text-primary hover:underline">{dialogConsentCopy.privacyLink}</a>.
          </p>
        </div>

        <div className="flex justify-end gap-3">
          <Button variant="outline" size="sm" onClick={handleDeclineConsent}>
            {dialogConsentCopy.decline}
          </Button>
          <Button variant="default" size="sm" onClick={handleAcceptConsent}>
            {dialogConsentCopy.accept}
          </Button>
        </div>
      </div>
    </div>
  );
}
