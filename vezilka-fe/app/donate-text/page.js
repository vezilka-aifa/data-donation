import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import DonateText from "@/components/DonateText/DonateText";
import { ToastProvider } from "@/components/ui/toast";

export function generateMetadata() {
  return getLocalizedPageMetadata("/donate-text");
}

export default function DonateTextPage() {
  return (
    <ToastProvider>
      <DonateText />
    </ToastProvider>
  );
}
