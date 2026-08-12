import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import ContributeContent from "./ContributeContent";

export function generateMetadata() {
  return getLocalizedPageMetadata("/contribute");
}

export default function ContributePage() {
  return <ContributeContent />;
}
