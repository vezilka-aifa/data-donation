"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import Link from "next/link";
import { Button } from "@/components/ui/button";

import { useScrollLock } from "@/lib/useScrollLock";

export default function DialogAuth({ step, setStep }) {
  const { dialogAuthCopy } = useLocalizedCopy();
  useScrollLock();
  const handleDeclineAuth = () => setStep("consent");

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="w-full max-w-md rounded-xl bg-card p-6 shadow-lg space-y-5">
        <div className="space-y-3">
          <h2 className="font-display text-lg font-bold text-foreground">{dialogAuthCopy.heading}</h2>
          <p className="text-sm text-muted-foreground">
            {dialogAuthCopy.intro}
          </p>
          <ul className="list-disc pl-5 space-y-1 text-sm text-muted-foreground">
            {dialogAuthCopy.perks.map((perk) => (
              <li key={perk}>{perk}</li>
            ))}
          </ul>
        </div>

        <div className="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between">
          <Button variant="ghost" size="sm" onClick={handleDeclineAuth} className="-ml-3">
            {dialogAuthCopy.continueAnonymously}
          </Button>
          <div className="flex gap-2">
            <Link href="/login">
              <Button variant="outline" size="sm">{dialogAuthCopy.login}</Button>
            </Link>
            <Link href="/register">
              <Button variant="default" size="sm">{dialogAuthCopy.register}</Button>
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
