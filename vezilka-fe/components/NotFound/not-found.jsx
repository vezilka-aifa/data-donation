"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import Link from "next/link";
import { Button } from "@/components/ui/button";

// #183: dropped the "Назад" button - `window.history.back()` is a no-op
// (or worse, leaves the site) when the user arrived via an external link
// with no in-app history. "Дома" is the unambiguous safe CTA. Now also
// safely a server component since no event handler is left.
export default function NotFound() {
  const { notFoundCopy } = useLocalizedCopy();
  return (
    <section className="flex flex-1 items-center justify-center py-20">
      <div className="text-center">
        <div className="font-display text-7xl font-bold text-primary mb-4">404</div>
        <h1 className="font-display text-2xl font-bold text-foreground mb-2">{notFoundCopy.title}</h1>
        <p className="text-muted-foreground mb-8">{notFoundCopy.body}</p>
        <div className="flex justify-center gap-3">
          <Link href="/">
            <Button variant="default">{notFoundCopy.home}</Button>
          </Link>
        </div>
      </div>
    </section>
  );
}
