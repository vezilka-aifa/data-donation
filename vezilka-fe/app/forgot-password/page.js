import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import ForgotPasswordForm from "@/components/ForgotPasswordForm/ForgotPasswordForm";

export function generateMetadata() {
  return getLocalizedPageMetadata("/forgot-password");
}

export default function ForgotPasswordPage() {
  return <ForgotPasswordForm />;
}
