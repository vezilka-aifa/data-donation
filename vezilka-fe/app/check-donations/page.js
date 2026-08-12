import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import ReviewDonations from "@/components/ReviewDonations/ReviewDonations";

export function generateMetadata() {
  return getLocalizedPageMetadata("/check-donations");
}

export default function CheckDonationsPage() {
  return <ReviewDonations />;
}
