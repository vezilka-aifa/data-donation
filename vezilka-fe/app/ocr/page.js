import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import OcrPageClient from "./OcrPageClient";

// Previously this file was "use client" and exported no metadata at
// all; the client-only dynamic() import moved to OcrPageClient.jsx so
// /ocr gets title/OG tags like every other donation route.
export function generateMetadata() {
  return getLocalizedPageMetadata("/ocr");
}

export default function OcrPageRoute() {
  return <OcrPageClient />;
}
