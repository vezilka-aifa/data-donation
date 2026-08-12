import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import Image from "next/image";
import { Users, BookOpen } from "lucide-react";
import { getLocalizedCopy } from "@/i18n/getLocalizedCopy";

export function generateMetadata() {
  return getLocalizedPageMetadata("/about");
}

export default async function AboutPage() {
  const { aboutCopy } = await getLocalizedCopy();
  return (
    <section className="py-16">
      <div className="container max-w-3xl">
        <div className="text-center mb-10">
          <Image src="/images/vezilka-logo-v2.png" alt={aboutCopy.logoAlt} width={80} height={80} className="mx-auto mb-4" />
          <h1 className="font-display text-3xl font-bold text-foreground">{aboutCopy.title}</h1>
          <div className="section-divider mt-4" />
        </div>

        <div className="card-heritage-static space-y-6 text-muted-foreground leading-relaxed">
          <p>
            <strong className="text-foreground">{aboutCopy.leadStrong}</strong>{" "}
            {aboutCopy.leadRest}
          </p>
          {aboutCopy.paragraphs.map((paragraph) => (
            <p key={paragraph}>{paragraph}</p>
          ))}
        </div>

        <blockquote className="mt-10 mx-auto max-w-xl text-center font-display text-lg italic text-foreground/80">
          {aboutCopy.quote}
        </blockquote>

        <div className="mt-10 grid gap-6 md:grid-cols-2">
          {[
            { icon: Users, ...aboutCopy.values[0] },
            { icon: BookOpen, ...aboutCopy.values[1] },
          ].map((v) => (
            <div key={v.title} className="card-heritage text-center">
              <v.icon className="mx-auto mb-3 text-primary" size={24} />
              <h3 className="font-display text-base font-semibold text-foreground">{v.title}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{v.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
