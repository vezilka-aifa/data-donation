"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { TermsSection } from "./TermsSection";

export default function TermsComponent() {
  const { termsCopy, legalTranslationNoticeCopy, locale } = useLocalizedCopy();
  return (
    <section className="py-16">
      <div className="container max-w-3xl">
        <h1 className="font-display text-3xl font-bold text-foreground text-center">{termsCopy.title}</h1>
        <div className="section-divider mt-4 mb-10" />

        {locale === "en" && (
          <p className="mb-6 rounded-lg border border-border bg-secondary/40 p-4 text-sm text-foreground">
            {legalTranslationNoticeCopy.text}
          </p>
        )}

        <div className="card-heritage-static space-y-6 text-muted-foreground leading-relaxed text-sm">
          {termsCopy.sections.map((section) => (
            <TermsSection key={section.title} title={section.title}>
              {section.paragraphs.map((paragraph) => (
                <p key={paragraph}>{paragraph}</p>
              ))}
            </TermsSection>
          ))}

          <TermsSection title={termsCopy.contact.title}>
            <p>
              {termsCopy.contact.prefix}{" "}
              <a
                href={`mailto:${termsCopy.contact.email}`}
                className="text-primary hover:underline"
              >
                {termsCopy.contact.email}
              </a>.
            </p>
          </TermsSection>
        </div>
      </div>
    </section>
  );
}
