"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import Image from "next/image";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight } from "lucide-react";
import HoverPrefetchLink from "@/components/ui/hover-prefetch-link";
import { getDonationCards } from "@/lib/donation-cards";

/**
 * The 7 contribution types as an asymmetric bento. Single source of truth is
 * lib/donation-cards.js, so the card title/description stay identical to each
 * donation page's header.
 *
 * Wide tiles (index 0 + 6) render as horizontal feature cards on large
 * screens; the rest are vertical cards. Spans give exactly 7 cells with no
 * empty slots at any breakpoint:
 *   lg (3 cols): [0+0+1] [2 3 4] [5 6+6]
 *   md (2 cols): [0 0] [1 2] [3 4] [5 6]
 */
function spanClass(i) {
  if (i === 0) return "md:col-span-2 lg:col-span-2";
  if (i === 6) return "lg:col-span-2";
  return "";
}

function FeaturedCard({ item }) {
  return (
    <HoverPrefetchLink href={item.path} className="group block h-full">
      <article className="card-heritage flex h-full flex-col overflow-hidden p-0 lg:flex-row">
        <div className="relative h-48 w-full shrink-0 overflow-hidden lg:h-auto lg:w-1/2">
          <Image
            src={item.image}
            alt={item.title}
            fill
            sizes="(max-width: 1024px) 100vw, 33vw"
            className="object-cover transition-transform duration-500 group-hover:scale-105"
          />
        </div>
        <div className="flex flex-1 flex-col p-6 lg:p-8">
          <h3 className="font-display text-2xl font-bold tracking-tight text-foreground">
            {item.title}
          </h3>
          <p className="mt-3 flex-1 text-[15px] leading-relaxed text-muted-foreground">
            {item.description}
          </p>
          <span className="mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-primary transition-all group-hover:gap-2.5">
            {item.cta} <ArrowRight size={16} />
          </span>
        </div>
      </article>
    </HoverPrefetchLink>
  );
}

function StandardCard({ item }) {
  return (
    <HoverPrefetchLink href={item.path} className="group block h-full">
      <article className="card-heritage flex h-full flex-col overflow-hidden p-0">
        <div className="relative h-44 w-full overflow-hidden">
          <Image
            src={item.image}
            alt={item.title}
            fill
            sizes="(max-width: 768px) 100vw, (max-width: 1024px) 50vw, 33vw"
            className="object-cover transition-transform duration-500 group-hover:scale-105"
          />
        </div>
        <div className="flex flex-1 flex-col p-6">
          <h3 className="font-display text-xl font-bold tracking-tight text-foreground">
            {item.title}
          </h3>
          <p className="mt-2.5 flex-1 text-sm leading-relaxed text-muted-foreground">
            {item.description}
          </p>
          <span className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-primary transition-all group-hover:gap-2.5">
            {item.cta} <ArrowRight size={14} />
          </span>
        </div>
      </article>
    </HoverPrefetchLink>
  );
}

export default function DonationBento() {
  const { donationCopy } = useLocalizedCopy();
  const donationCards = getDonationCards(donationCopy);
  const reduce = useReducedMotion();
  const reveal = (delay) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 24 },
          whileInView: { opacity: 1, y: 0 },
          viewport: { once: true, amount: 0.2 },
          transition: { duration: 0.6, delay, ease: [0.16, 1, 0.3, 1] },
        };

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2 md:gap-6 lg:grid-cols-3">
      {donationCards.map((item, i) => (
        <motion.div key={item.key} {...reveal(Math.min(i, 5) * 0.06)} className={spanClass(i)}>
          {i === 0 || i === 6 ? <FeaturedCard item={item} /> : <StandardCard item={item} />}
        </motion.div>
      ))}
    </div>
  );
}
