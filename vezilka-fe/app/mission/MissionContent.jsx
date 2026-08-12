"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import Image from "next/image";
import Link from "next/link";
import { motion } from "framer-motion";
import { BookOpen, Globe, GraduationCap, Heart, ArrowRight, AlertTriangle, Lightbulb, Users } from "lucide-react";
import { Button } from "@/components/ui/button";

const fadeIn = {
  hidden: { opacity: 0, y: 30 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.6 } },
};

export default function MissionContent() {
  const { missionCopy } = useLocalizedCopy();
  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0">
          <Image src="/images/hero-manuscripts.png" alt="" fill className="object-cover" priority />
          <div className="absolute inset-0 bg-foreground/75" />
        </div>
        <div className="container relative z-10 py-24 text-center md:py-32">
          <motion.div initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7 }}>
            <h1 className="font-display text-4xl font-bold text-primary-foreground md:text-5xl">
              {missionCopy.heroTitle}
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-lg text-primary-foreground/80">
              {missionCopy.heroSubtitle}
            </p>
          </motion.div>
        </div>
      </section>

      {/* The Problem */}
      <section className="py-20">
        <div className="container">
          <motion.div initial="hidden" whileInView="visible" viewport={{ once: true }} variants={fadeIn} className="mx-auto max-w-3xl">
            <div className="flex items-center gap-3 mb-6">
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-destructive/10">
                <AlertTriangle className="text-destructive" size={20} />
              </div>
              <h2 className="font-display text-2xl font-bold text-foreground md:text-3xl">{missionCopy.problemTitle}</h2>
            </div>
            <div className="space-y-4 text-muted-foreground leading-relaxed">
              {missionCopy.problemParagraphs.map((paragraph) => (
                <p key={paragraph}>{paragraph}</p>
              ))}
            </div>
          </motion.div>

          <div className="my-12 flex justify-center">
            <Image src="/images/handwriting.jpg" alt={missionCopy.handwritingAlt} width={800} height={256} className="h-64 w-full max-w-2xl rounded-xl object-cover shadow-lg" />
          </div>

          <motion.div initial="hidden" whileInView="visible" viewport={{ once: true }} variants={fadeIn} className="mx-auto max-w-3xl">
            <div className="flex items-center gap-3 mb-6">
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-accent/20">
                <Lightbulb className="text-accent" size={20} />
              </div>
              <h2 className="font-display text-2xl font-bold text-foreground md:text-3xl">{missionCopy.solutionTitle}</h2>
            </div>
            <div className="space-y-4 text-muted-foreground leading-relaxed">
              {missionCopy.solutionParagraphs.map((paragraph) => (
                <p key={paragraph}>{paragraph}</p>
              ))}
            </div>
          </motion.div>
        </div>
      </section>

      {/* Impact areas */}
      <section className="bg-secondary/50 py-20">
        <div className="container">
          <h2 className="text-center font-display text-3xl font-bold text-foreground mb-4">{missionCopy.whyTitle}</h2>
          <div className="section-divider mb-12" />
          <div className="grid gap-8 md:grid-cols-4">
            {[
              { icon: BookOpen, ...missionCopy.impactItems[0] },
              { icon: GraduationCap, ...missionCopy.impactItems[1] },
              { icon: Globe, ...missionCopy.impactItems[2] },
              { icon: Heart, ...missionCopy.impactItems[3] },
            ].map((item) => (
              <div key={item.title} className="card-heritage text-center">
                <item.icon className="mx-auto mb-3 text-primary" size={28} />
                <h3 className="font-display text-lg font-semibold text-foreground">{item.title}</h3>
                <p className="mt-2 text-sm text-muted-foreground">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="py-20">
        <div className="container text-center">
          <Users className="mx-auto mb-4 text-primary" size={36} />
          <h2 className="font-display text-3xl font-bold text-foreground">{missionCopy.ctaTitle}</h2>
          <p className="mx-auto mt-4 max-w-xl text-muted-foreground">
            {missionCopy.ctaBody}
          </p>
          <div className="mt-8">
            <Link href="/contribute">
              <Button variant="hero" className="gap-2">{missionCopy.ctaButton} <ArrowRight size={18} /></Button>
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
