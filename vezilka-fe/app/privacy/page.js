import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import PrivacyComponent from "@/components/Privacy/privacy";

export function generateMetadata() {
  return getLocalizedPageMetadata("/privacy");
}

export default function PrivacyPage() {
  return <PrivacyComponent />;
}
