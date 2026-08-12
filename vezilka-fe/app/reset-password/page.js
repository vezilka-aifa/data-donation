import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import { Suspense } from "react";
import ResetPasswordForm from "@/components/ResetPasswordForm/ResetPasswordForm";

export function generateMetadata() {
  return getLocalizedPageMetadata("/reset-password");
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={null}>
      <ResetPasswordForm />
    </Suspense>
  );
}
