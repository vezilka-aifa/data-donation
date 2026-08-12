import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import PartnersContent from "@/components/Partners/PartnersContent";

export function generateMetadata() {
  return getLocalizedPageMetadata("/partners");
}

export default function PartnersPage() {
  return <PartnersContent />;
}
