import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import { Suspense } from "react";
import CheckScanned from "@/components/CheckScanned/CheckScanned";
import { ToastProvider } from "@/components/ui/toast";

export function generateMetadata() {
  return getLocalizedPageMetadata("/check-text");
}

export default function CheckTextPage() {
  return (
    <ToastProvider>
      {/* CheckScanned reads ?resumeClaimId via useSearchParams; Next
          requires that under a Suspense boundary so the static shell can
          prerender. */}
      <Suspense fallback={null}>
        <CheckScanned />
      </Suspense>
    </ToastProvider>
  );
}
