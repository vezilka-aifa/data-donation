import "server-only";

import { getLocale } from "next-intl/server";
import { getLocalizedCopy } from "./getLocalizedCopy";
import { localeRegistry } from "./config";
import { buildPageMetadata } from "@/lib/seoMetadata";

export async function getLocalizedPageMetadata(path) {
  const [locale, copy] = await Promise.all([getLocale(), getLocalizedCopy()]);
  return buildPageMetadata({
    ...copy.pageMeta[path],
    path,
    siteCopy: copy.siteCopy,
    locale: localeRegistry[locale],
  });
}

export async function getLocalizedRootMetadata() {
  const [locale, copy] = await Promise.all([getLocale(), getLocalizedCopy()]);
  const { siteCopy } = copy;

  return {
    metadataBase: new URL("https://doniraj.vezilka.ai"),
    title: {
      default: siteCopy.defaultTitle,
      template: siteCopy.titleTemplate,
    },
    description: siteCopy.description,
    applicationName: siteCopy.name,
    openGraph: {
      type: "website",
      locale: localeRegistry[locale].ogLocale,
      siteName: siteCopy.name,
      url: "/",
      title: siteCopy.defaultTitle,
      description: siteCopy.description,
      images: [
        {
          url: "/images/vezilka-logo-v2.png",
          width: 1200,
          height: 630,
          alt: siteCopy.name,
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: siteCopy.defaultTitle,
      description: siteCopy.description,
      images: ["/images/vezilka-logo-v2.png"],
    },
  };
}
