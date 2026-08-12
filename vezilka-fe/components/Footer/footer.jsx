"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import Image from "next/image";
import Link from "next/link";
import SocialLinks from "@/components/SocialLinks/SocialLinks";

function FooterColumn({ heading, links }) {
  return (
    <div>
      <h4 className="mb-3 font-display text-sm font-semibold text-foreground">{heading}</h4>
      <div className="flex flex-col gap-2">
        {links.map((link) => (
          <Link
            key={link.path}
            href={link.path}
            className="text-sm text-muted-foreground hover:text-primary transition-colors"
          >
            {link.label}
          </Link>
        ))}
      </div>
    </div>
  );
}

export default function Footer() {
  const { footerCopy, siteCopy } = useLocalizedCopy();
  return (
    <footer className="border-t border-border bg-secondary/50">
      <div className="container py-12">
        <div className="grid gap-8 md:grid-cols-4">
          <div className="space-y-4">
            <p className="text-sm text-muted-foreground">
              {footerCopy.tagline}
            </p>
            <SocialLinks size={16} gap="gap-3" />
          </div>

          <FooterColumn {...footerCopy.platform} />
          <FooterColumn {...footerCopy.information} />
          <FooterColumn {...footerCopy.legal} />
        </div>

        {/* Branding + funding/programme logos, centered below the columns.
            The Везилка lockup leads the row; the EU programme logos follow
            at a matched height (auto width keeps each one's aspect ratio). */}
        <div className="mt-10 flex flex-wrap items-center justify-center gap-x-8 gap-y-4">
          <div className="flex items-center gap-2 leading-none">
            <Image
              src="/images/vezilka-logo-v2.png"
              alt={siteCopy.name}
              width={48}
              height={48}
              className="block h-12 w-12 shrink-0 object-contain"
            />
            <span className="font-display text-2xl font-bold text-foreground leading-none">
              {siteCopy.name}
            </span>
          </div>
          {footerCopy.funders.map((f) => (
            <Image
              key={f.src}
              src={f.src}
              alt={f.alt}
              width={f.width}
              height={f.height}
              className="h-12 w-auto object-contain"
            />
          ))}
        </div>

        {/* EU / EuroHPC funding disclaimer, under the funder logos. */}
        <p className="mx-auto mt-6 max-w-3xl text-center text-xs leading-relaxed text-muted-foreground">
          {footerCopy.fundingNotice}
        </p>

        <div className="mt-8 border-t border-border pt-6 text-center text-sm text-muted-foreground">
          {/* #177: hard-coded year (in footerCopy.copyright). Footer is a
              server component, so the prior `new Date().getFullYear()` was
              evaluated per-request on the Node container's timezone - cached
              visitors after midnight on Jan 1 would see a stale year. Bump
              it on Jan 1 each year or move to a tiny client component if
              that becomes a chore. */}
          {footerCopy.copyright}
        </div>
      </div>
    </footer>
  );
}
