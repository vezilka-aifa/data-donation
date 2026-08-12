import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import DonateAudioContent from "./DonateAudioContent";

export function generateMetadata() {
  return getLocalizedPageMetadata("/donate-audio");
}

export default function DonateAudioPage() {
  return <DonateAudioContent />;
}
