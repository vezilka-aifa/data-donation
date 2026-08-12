import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import DonateHandwritingComponent from "@/components/DonateHandwriting/DonateHandwriting";
import { DonationProvider } from "@/context/TextContext";
import { ToastProvider } from "@/components/ui/toast";

export function generateMetadata() {
  return getLocalizedPageMetadata("/donate-handwriting");
}

export default function DonateHandwriting() {
  return (
    <DonationProvider modality="handwritten">
      <ToastProvider>
        <DonateHandwritingComponent />
      </ToastProvider>
    </DonationProvider>
  );
}
