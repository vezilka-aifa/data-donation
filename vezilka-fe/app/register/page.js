import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import RegisterForm from "@/components/RegisterForm/register";

export function generateMetadata() {
  return getLocalizedPageMetadata("/register");
}

export default function RegisterPage() {
  return <RegisterForm />;
}
