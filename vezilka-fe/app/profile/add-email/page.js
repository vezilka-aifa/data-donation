import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import AddEmailClient from "./AddEmailClient";

export function generateMetadata() {
  return getLocalizedPageMetadata("/profile/add-email");
}

export default function AddEmailPage() {
  return <AddEmailClient />;
}
