import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import LoginForm from "@/components/LoginForm/login";

export function generateMetadata() {
  return getLocalizedPageMetadata("/login");
}

export default function LoginPage() {
  return <LoginForm />;
}
