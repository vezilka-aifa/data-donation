import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import PublicProfileContent from "@/components/PublicProfile/PublicProfileContent";

export function generateMetadata() {
  return getLocalizedPageMetadata("/u/[username]");
}

export default async function PublicProfilePage({ params }) {
  const { username } = await params;
  return <PublicProfileContent username={decodeURIComponent(username)} />;
}
