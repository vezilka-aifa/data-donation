"use client";

import { useMemo } from "react";
import { useLocale, useMessages, useTranslations } from "next-intl";
import { getLocalizedErrorMessage } from "@/lib/apiErrors";
import { localeRegistry } from "./config";
import { buildLocalizedCopy } from "./copy-core";

export function useLocalizedCopy() {
  const locale = useLocale();
  const messages = useMessages();
  const translate = useTranslations("copy");

  return useMemo(() => {
    const copy = buildLocalizedCopy(
      messages.copy,
      (key, values) => translate(key, values),
    );
    copy.locale = locale;
    copy.formatLocale = localeRegistry[locale].formatLocale;
    copy.errorMessage = (error, fallback) =>
      getLocalizedErrorMessage(error, fallback, locale);
    return copy;
  }, [locale, messages, translate]);
}
