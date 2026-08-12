import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import MissionContent from "./MissionContent";

// #174 - page.js is a thin server-component wrapper so it can export
// metadata. The actual rendering (framer-motion entrances + Macedonian
// copy) lives in MissionContent which keeps its own "use client".
export function generateMetadata() {
  return getLocalizedPageMetadata("/mission");
}

export default function MissionPage() {
  return <MissionContent />;
}
