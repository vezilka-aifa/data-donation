import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import TutorialComponent from "@/components/Tutorial/tutorial";

export function generateMetadata() {
  return getLocalizedPageMetadata("/tutorial");
}

export default function TutorialPage() {
  return (
    <>
      <TutorialComponent />
    </>
  );
}