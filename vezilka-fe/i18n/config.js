export const LOCALE_COOKIE = "vezilka_locale";

export const localeRegistry = {
  mk: {
    isDefault: true,
    tag: "mk",
    formatLocale: "mk-MK",
    ogLocale: "mk_MK",
    endonym: "Македонски",
    flag: "/images/flags/mk.svg",
  },
  en: {
    isDefault: false,
    tag: "en",
    formatLocale: "en-US",
    ogLocale: "en_US",
    endonym: "English",
    flag: "/images/flags/us.svg",
  },
};

export const locales = Object.keys(localeRegistry);
export const defaultLocale = locales.find((locale) => localeRegistry[locale].isDefault);

if (!defaultLocale || locales.filter((locale) => localeRegistry[locale].isDefault).length !== 1) {
  throw new Error("Exactly one locale must be marked as the default");
}

export const ENGLISH_UI_ENABLED =
  process.env.NEXT_PUBLIC_ENABLE_ENGLISH_UI === "true";

export function isSupportedLocale(value) {
  return typeof value === "string" && Object.hasOwn(localeRegistry, value);
}

export function resolveLocale(value) {
  if (!ENGLISH_UI_ENABLED) return defaultLocale;
  return isSupportedLocale(value) ? value : defaultLocale;
}
