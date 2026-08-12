"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import Link from "next/link";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";

import { useScrollLock } from "@/lib/useScrollLock";

// Modal shown when an anonymous donor hits the daily cap (429 anon_daily_limit).
// Explains the limit + the per-network caveat and points to registration.
// Dismissable (the donor stays blocked server-side regardless).
export default function DialogAnonLimit({ open, onClose }) {
  const { donationFlowCopy } = useLocalizedCopy();
  useScrollLock(Boolean(open));
  if (!open) return null;
  const copy = donationFlowCopy.anonLimit;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="relative w-full max-w-md rounded-xl bg-card p-6 shadow-lg space-y-5">
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label={copy.close}
            className="absolute right-4 top-4 text-muted-foreground transition-colors hover:text-foreground"
          >
            <X size={18} />
          </button>
        )}
        <div className="space-y-3">
          <h2 className="font-display text-lg font-bold text-foreground">
            {copy.title}
          </h2>
          <p className="text-sm leading-relaxed text-muted-foreground">
            {copy.body}
          </p>
        </div>
        <div className="flex justify-end gap-3">
          <Link href="/login">
            <Button variant="outline" size="sm">{copy.login}</Button>
          </Link>
          <Link href="/register">
            <Button variant="default" size="sm">{copy.register}</Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
