import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import PublicMembershipProfile from "@/components/PublicProfile/PublicMembershipProfile";

export function generateMetadata() {
  return getLocalizedPageMetadata("/o/[id]");
}

export default async function PublicOrganizationPage({ params }) {
  const { id } = await params;
  return <PublicMembershipProfile id={id} kind="org" />;
}
