"use client";

import Image from "next/image";
import { Check, ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import {
  ENGLISH_UI_ENABLED,
  LOCALE_COOKIE,
  localeRegistry,
  locales,
} from "@/i18n/config";

const COOKIE_MAX_AGE = 365 * 24 * 60 * 60;

function persistLocale(nextLocale) {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${LOCALE_COOKIE}=${nextLocale}; Max-Age=${COOKIE_MAX_AGE}; Path=/; SameSite=Lax${secure}`;
}

export default function LocalePicker({ mobile = false }) {
  const locale = useLocale();
  const t = useTranslations("copy.localePickerCopy");
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);
  const buttonRef = useRef(null);
  const optionRefs = useRef([]);

  useEffect(() => {
    if (!open) return undefined;
    const activeIndex = Math.max(0, locales.indexOf(locale));
    optionRefs.current[activeIndex]?.focus();

    function onPointerDown(event) {
      if (!rootRef.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [locale, open]);

  if (!ENGLISH_UI_ENABLED) return null;

  const active = localeRegistry[locale] || localeRegistry.mk;

  function choose(nextLocale) {
    if (nextLocale === locale) {
      setOpen(false);
      buttonRef.current?.focus();
      return;
    }
    persistLocale(nextLocale);
    window.location.reload();
  }

  function onOptionKeyDown(event, index) {
    let nextIndex = null;
    if (event.key === "ArrowDown") nextIndex = (index + 1) % locales.length;
    if (event.key === "ArrowUp") nextIndex = (index - 1 + locales.length) % locales.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = locales.length - 1;
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      buttonRef.current?.focus();
      return;
    }
    if (nextIndex !== null) {
      event.preventDefault();
      optionRefs.current[nextIndex]?.focus();
    }
  }

  return (
    <div ref={rootRef} className={`relative ${mobile ? "w-full" : ""}`}>
      <button
        ref={buttonRef}
        type="button"
        aria-label={t("current", { locale: active.endonym })}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className={`flex items-center justify-center gap-2 rounded-md border border-border bg-background px-2.5 py-2 text-sm font-medium text-foreground transition-colors hover:bg-secondary ${mobile ? "w-full" : ""}`}
      >
        <Image src={active.flag} alt="" width={24} height={18} className="h-[18px] w-6 rounded-[2px] object-cover" />
        <span>{active.endonym}</span>
        <ChevronDown size={14} aria-hidden="true" />
      </button>

      {open && (
        <div
          role="menu"
          aria-label={t("open")}
          className={`absolute z-50 mt-2 min-w-44 rounded-md border border-border bg-background p-1 shadow-lg ${mobile ? "left-0 right-0" : "right-0"}`}
        >
          {locales.map((optionLocale, index) => {
            const option = localeRegistry[optionLocale];
            const selected = optionLocale === locale;
            return (
              <button
                key={optionLocale}
                ref={(node) => { optionRefs.current[index] = node; }}
                type="button"
                role="menuitemradio"
                aria-checked={selected}
                tabIndex={-1}
                onClick={() => choose(optionLocale)}
                onKeyDown={(event) => onOptionKeyDown(event, index)}
                className="flex w-full items-center gap-2 rounded-sm px-3 py-2 text-left text-sm text-foreground hover:bg-secondary focus:bg-secondary focus:outline-none"
              >
                <Image src={option.flag} alt="" width={24} height={18} className="h-[18px] w-6 rounded-[2px] object-cover" />
                <span className="flex-1">{option.endonym}</span>
                {selected && <Check size={15} aria-hidden="true" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
