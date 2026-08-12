import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import TermsComponent from "@/components/Terms/terms";

export function generateMetadata() {
  return getLocalizedPageMetadata("/terms");
}

export default function TermsPage() {
  return <TermsComponent />;
}
