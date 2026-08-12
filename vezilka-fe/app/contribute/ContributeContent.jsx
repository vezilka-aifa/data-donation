"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import DonationBento from "@/components/DonationBento/DonationBento";

export default function ContributeContent() {
  const { contributeIntroCopy, contributePageCopy } = useLocalizedCopy();
  return (
    <section className="py-16 md:py-20">
      <div className="container">
        <div className="mx-auto max-w-3xl text-center">
          <h1 className="font-display text-3xl font-bold text-foreground md:text-4xl">
            {contributePageCopy.title}
          </h1>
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
  );
}
