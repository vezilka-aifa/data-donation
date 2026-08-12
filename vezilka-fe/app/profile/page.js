import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import Profile from "@/components/Profile/Profile";

export function generateMetadata() {
  return getLocalizedPageMetadata("/profile");
}

export default function ProfilePage() {
  return <Profile />;
}
