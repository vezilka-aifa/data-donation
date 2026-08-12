"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { TermsSection } from "@/components/Terms/TermsSection";

export default function PrivacyComponent() {
  const { privacyCopy, legalTranslationNoticeCopy, locale } = useLocalizedCopy();
  return (
    <section className="py-16">
      <div className="container max-w-3xl">
        <h1 className="font-display text-3xl font-bold text-foreground text-center">{privacyCopy.title}</h1>
        <div className="section-divider mt-4 mb-10" />

        {locale === "en" && (
          <p className="mb-6 rounded-lg border border-border bg-secondary/40 p-4 text-sm text-foreground">
            {legalTranslationNoticeCopy.text}
          </p>
        )}

        <div className="card-heritage-static space-y-6 text-muted-foreground leading-relaxed text-sm">
          {privacyCopy.sections.map((section) => (
            <TermsSection key={section.title} title={section.title}>
              {section.paragraphs.map((paragraph) => (
                <p key={paragraph}>{paragraph}</p>
              ))}
            </TermsSection>
          ))}

          <TermsSection title={privacyCopy.contact.title}>
            <p>
              {privacyCopy.contact.prefix}{" "}
              <a
                href={`mailto:${privacyCopy.contact.email}`}
                className="text-primary hover:underline"
              >
                {privacyCopy.contact.email}
              </a>.
            </p>
          </TermsSection>
        </div>
      </div>
    </section>
  );
}
