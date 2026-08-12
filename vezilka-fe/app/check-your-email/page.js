import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import { Suspense } from "react";
import CheckYourEmail from "@/components/CheckYourEmail/CheckYourEmail";

export function generateMetadata() {
  return getLocalizedPageMetadata("/check-your-email");
}

export default function CheckYourEmailPage() {
  return (
    <Suspense fallback={null}>
      <CheckYourEmail />
    </Suspense>
  );
}
