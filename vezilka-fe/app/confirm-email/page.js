import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import { Suspense } from "react";
import ConfirmEmail from "@/components/ConfirmEmail/ConfirmEmail";

export function generateMetadata() {
  return getLocalizedPageMetadata("/confirm-email");
}

export default function ConfirmEmailPage() {
  return (
    <Suspense fallback={null}>
      <ConfirmEmail />
    </Suspense>
  );
}
