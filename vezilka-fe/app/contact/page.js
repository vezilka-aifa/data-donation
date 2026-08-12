import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import ContactContent from "./ContactContent";

export function generateMetadata() {
  return getLocalizedPageMetadata("/contact");
}

export default function ContactPage() {
  return <ContactContent />;
}
