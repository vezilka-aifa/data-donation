// Central helper for per-route Next.js metadata. Metadata copy and locale are
// resolved per request by i18n/localizedMetadata.js.

const DEFAULT_OG_IMAGE = "/images/vezilka-logo-v2.png";

export function buildPageMetadata({
  title,
  description,
  path = "/",
  ogImage,
  siteCopy,
  locale,
}) {
  const siteName = siteCopy.name;
  const fullTitle = `${title} - ${siteName}`;
  const url = path === "/" ? "/" : path;
  const image = ogImage || DEFAULT_OG_IMAGE;

  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      title: fullTitle,
      description,
      url,
      siteName,
      locale: locale.ogLocale,
      type: "website",
      images: [{ url: image, width: 1200, height: 630, alt: siteName }],
    },
    twitter: {
      card: "summary_large_image",
      title: fullTitle,
      description,
      images: [image],
    },
  };
}
