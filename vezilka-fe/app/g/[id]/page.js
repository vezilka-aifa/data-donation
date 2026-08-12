import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import PublicMembershipProfile from "@/components/PublicProfile/PublicMembershipProfile";

export function generateMetadata() {
  return getLocalizedPageMetadata("/g/[id]");
}

export default async function PublicGroupPage({ params }) {
  const { id } = await params;
  return <PublicMembershipProfile id={id} kind="group" />;
}
