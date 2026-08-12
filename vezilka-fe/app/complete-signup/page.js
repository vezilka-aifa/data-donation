import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import CompleteSignupClient from "./CompleteSignupClient";

export function generateMetadata() {
  return getLocalizedPageMetadata("/complete-signup");
}

export default function CompleteSignupPage() {
  return <CompleteSignupClient />;
}
