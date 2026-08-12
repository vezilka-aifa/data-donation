import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import LeaderboardPage from "@/components/Leaderboard/leaderboard";

// #174 - flipped to a server component (the imported LeaderboardPage
// still has its own "use client") so this file can export `metadata`.
// Trivially correct: page.js previously did no client-only work itself.
export function generateMetadata() {
  return getLocalizedPageMetadata("/leaderboard");
}

export default function Leaderboard() {
  return <LeaderboardPage />;
}
