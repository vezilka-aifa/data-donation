"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Mail, MapPin } from "lucide-react";
import SocialLinks from "@/components/SocialLinks/SocialLinks";
import ContactForm from "@/components/ContactForm/ContactForm";

export default function ContactContent() {
  const { contactCopy } = useLocalizedCopy();
  return (
    <section className="py-16">
      <div className="container max-w-2xl">
        <h1 className="font-display text-3xl font-bold text-foreground text-center">{contactCopy.title}</h1>
        <div className="section-divider mt-4 mb-10" />

        <div className="mb-4 flex flex-wrap justify-center gap-6 text-sm text-muted-foreground">
          <a
            href={`mailto:${contactCopy.email}`}
            className="flex items-center gap-2 hover:text-foreground transition-colors"
          >
            <Mail size={16} className="text-primary" /> {contactCopy.email}
          </a>
          <span className="flex items-center gap-2">
            <MapPin size={16} className="text-primary" /> {contactCopy.location}
          </span>
        </div>
        <SocialLinks className="mb-8 justify-center" />

        <div className="card-heritage-static">
          <ContactForm />
        </div>
      </div>
    </section>
  );
}
