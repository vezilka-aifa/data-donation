"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import SupportDialog from "./SupportDialog";

// Three partner lockups, each rendered in an identical white tile (uniform
// width + height, object-contain) so the mixed source art - transparent PNGs
// (UKIM, MDT) and the opaque-white FINKI JPG - reads consistently on the card
// and in dark mode. UKIM + FINKI were split from a single combined lockup.
export default function PartnersContent() {
  const { partnersCopy } = useLocalizedCopy();
  const [showSupport, setShowSupport] = useState(false);
  const partnerLogos = [
    { src: "/images/partners/ukim.png", alt: partnersCopy.logos.ukim },
    { src: "/images/partners/finki.jpg", alt: partnersCopy.logos.finki },
    { src: "/images/partners/mdt.png", alt: partnersCopy.logos.mdt },
  ];

  return (
    <section className="py-16">
      <div className="container max-w-3xl">
        <h1 className="font-display text-3xl font-bold text-foreground text-center">{partnersCopy.title}</h1>
        <div className="section-divider mt-4 mb-8" />
        <p className="mx-auto mb-10 max-w-xl text-center text-sm text-muted-foreground">{partnersCopy.lead}</p>

        {/* Uniform logo tiles - stacked + centered, identical box per logo. */}
        <div className="card-heritage-static space-y-5 py-10">
          {partnerLogos.map((logo) => (
            <div
              key={logo.src}
              className="mx-auto flex h-28 w-full max-w-xl items-center justify-center rounded-lg border border-border bg-white p-5"
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- local /public logo lockup; next/image needs intrinsic dims for arbitrary art */}
              <img
                src={logo.src}
                alt={logo.alt}
                className="max-h-full max-w-full object-contain"
              />
            </div>
          ))}
        </div>

        <div className="mt-10 text-center">
          <Button variant="default" onClick={() => setShowSupport(true)}>
            {partnersCopy.supportButton}
          </Button>
        </div>
      </div>

      {showSupport && <SupportDialog onClose={() => setShowSupport(false)} />}
    </section>
  );
}
