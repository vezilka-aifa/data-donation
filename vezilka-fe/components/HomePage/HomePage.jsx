"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  Users,
  FileText,
  Files,
  Headphones,
  BookOpen,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import HoverPrefetchLink from "@/components/ui/hover-prefetch-link";
import DonationBento from "@/components/DonationBento/DonationBento";
import { getDonationCards } from "@/lib/donation-cards";

import { formatNumber } from "@/lib/utils";

// Static-friendly baselines mirror the BE `HOME_STATS_*_BASELINE` settings.
// They render immediately on first paint and stand in if the live fetch
// fails. The shape matches the BE response so we can swap in `data[key]`
// without reshaping.
export default function HomeComponent({ initialStats = null }) {
  const { contributeIntroCopy, donationCopy, homeCopy } = useLocalizedCopy();
  const donationCards = getDonationCards(donationCopy);
  const statTiers = [
    { icon: Users, key: "contributors", baseline: 500, label: homeCopy.stats.contributors },
    { icon: FileText, key: "digitized_pages", baseline: 18448, label: homeCopy.stats.digitized_pages },
    { icon: Files, key: "documents", baseline: 100, label: homeCopy.stats.documents },
    { icon: Headphones, key: "audio_recordings", baseline: 640, label: homeCopy.stats.audio_recordings },
    { icon: BookOpen, key: "words_read", baseline: 5000, label: homeCopy.stats.words_read },
  ];
  // Initial values come from the server fetch in app/page.js (ISR'd
  // for 60s). The baselines stand in if the SSR fetch failed so the
  // section is never empty. No client-side fetch / counter pop-in.
  const [statValues] = useState(() => {
    const start = Object.fromEntries(statTiers.map((t) => [t.key, t.baseline]));
    if (initialStats) {
      for (const tier of statTiers) {
        const value = initialStats[tier.key];
        if (typeof value === "number" && Number.isFinite(value)) {
          start[tier.key] = value;
        }
      }
    }
    return start;
  });

  const reduce = useReducedMotion();
  const reveal = (delay = 0) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 24 },
          whileInView: { opacity: 1, y: 0 },
          viewport: { once: true, amount: 0.2 },
          transition: { duration: 0.6, delay, ease: [0.16, 1, 0.3, 1] },
        };

  return (
    <>
      {/* Hero Section */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0">
          {/* alt="" is intentional: decorative background, screen readers should skip it. */}
          <Image src="/images/hero-manuscripts.png" alt="" fill className="object-cover" priority />
          <div className="absolute inset-0 bg-foreground/70" />
        </div>
        <div className="container relative z-10 py-20 md:py-28">
          <div className="grid items-center gap-12 lg:grid-cols-[minmax(0,1fr)_26rem]">
            <motion.div
              initial={{ opacity: 0, y: 40 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8 }}
              className="max-w-3xl"
            >
              <h1 className="font-display text-4xl font-bold leading-tight text-primary-foreground md:text-6xl">
                {homeCopy.hero.title}
              </h1>
              <p className="mt-6 text-lg leading-relaxed text-primary-foreground/85 md:text-xl">
                {homeCopy.hero.subtitle}
              </p>
              {/* Stacked CTA pair: ДОНИРАЈ is the oversized primary, the
                  mission button sits under it at the same width but visibly
                  smaller, so the size difference reads as hierarchy instead
                  of a one-off giant button. */}
              <div className="mt-8 flex w-full max-w-sm flex-col gap-3">
                <Link href="/contribute" className="block">
                  <Button
                    variant="hero"
                    className="h-auto w-full gap-3 py-5 text-2xl font-bold tracking-wider"
                  >
                    {homeCopy.hero.ctaPrimary} <ArrowRight size={24} />
                  </Button>
                </Link>
                <Link href="/mission" className="block">
                  <Button variant="gold" className="h-auto w-full py-3 text-base">
                    {homeCopy.hero.ctaSecondary}
                  </Button>
                </Link>
              </div>
            </motion.div>
            <motion.div
              initial={{ opacity: 0, y: 40 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.2 }}
              className="w-full max-w-md justify-self-center lg:justify-self-end"
            >
              {/* Same bulk-donation card that headlines /contribute; the
                  gold ring lifts the light card off the dark overlay. */}
              <HoverPrefetchLink href={donationCards[0].path} className="group block">
                <div className="card-heritage flex flex-col overflow-hidden shadow-2xl ring-1 ring-accent/40">
                  <div className="relative h-44 -mx-6 -mt-6 mb-5 overflow-hidden">
                    <Image
                      src={donationCards[0].image}
                      alt={donationCards[0].title}
                      fill
                      priority
                      className="object-cover transition-transform duration-500 group-hover:scale-105"
                    />
                    <div className="absolute inset-0 bg-foreground/20" />
                  </div>
                  <h3 className="font-display text-xl font-semibold text-foreground">
                    {donationCards[0].title}
                  </h3>
                  <p className="mt-3 flex-1 text-sm text-muted-foreground leading-relaxed">
                    {donationCards[0].description}
                  </p>
                  <div className="mt-5 flex items-center gap-1 text-sm font-medium text-primary transition-all group-hover:gap-2">
                    {donationCards[0].cta} <ArrowRight size={14} />
                  </div>
                </div>
              </HoverPrefetchLink>
            </motion.div>
          </div>
        </div>
      </section>

      {/* Stats - typographic band, no cards, hairline-separated. */}
      <section className="border-b border-border bg-secondary/30">
        <div className="container py-12 md:py-16">
          <div className="grid grid-cols-2 gap-y-10 md:grid-cols-5 md:gap-y-0 md:divide-x md:divide-border">
            {statTiers.map((s, i) => {
              const Icon = s.icon;
              return (
                <motion.div
                  key={s.key}
                  {...reveal(i * 0.08)}
                  className="flex flex-col items-center px-4 text-center"
                >
                  <Icon className="mb-3 text-primary" size={22} strokeWidth={1.75} />
                  <div className="font-display text-4xl font-black tracking-tight text-foreground md:text-5xl">
                    {formatNumber(statValues[s.key])}+
                  </div>
                  <div className="mt-1 text-sm text-muted-foreground">{s.label}</div>
                </motion.div>
              );
            })}
          </div>
        </div>
      </section>

      {/* How to contribute */}
      <section className="relative overflow-hidden py-20">
        <div className="absolute inset-0">
          <div className="absolute inset-0 bg-background/90" />
        </div>
        <div className="container relative z-10">
          <div className="mx-auto max-w-3xl text-center">
            <h2 className="font-display text-3xl font-bold text-foreground">{homeCopy.howTo.title}</h2>
            <div className="section-divider mt-4" />
            {contributeIntroCopy.paragraphs.map((paragraph, i) => (
              <p
                key={i}
                className={`${i === 0 ? "mt-6" : "mt-4"} text-muted-foreground leading-relaxed`}
              >
                {paragraph}
              </p>
            ))}
            <p className="mt-6 font-medium text-foreground">
              {contributeIntroCopy.closing}
            </p>
          </div>

          <div className="mt-14">
            <DonationBento />
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="relative overflow-hidden py-20">
        <div className="absolute inset-0">
          {/* alt="" is intentional: decorative background. */}
          <Image src="/images/handwriting.jpg" alt="" fill className="object-cover" />
          <div className="absolute inset-0 bg-foreground/80" />
        </div>
        <div className="container relative z-10 text-center">
          <h2 className="font-display text-3xl font-bold text-primary-foreground md:text-4xl">
            {homeCopy.finalCta.title}
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-primary-foreground/80">
            {homeCopy.finalCta.body}
          </p>
          <div className="mt-8">
            <Link href="/contribute">
              <Button variant="gold" className="gap-2">
                {homeCopy.finalCta.button} <ArrowRight size={18} />
              </Button>
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
