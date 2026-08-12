'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import Link from "next/link";
import { User } from "lucide-react";
import ModalityPointsGrid from "@/components/Profile/ModalityPointsGrid";
import GroupAvatar from "@/components/Profile/Groups/GroupAvatar";
import ContributionHeatmap, {
  ContributionStreakBadge,
} from "@/components/ContributionHeatmap/ContributionHeatmap";
import { getPublicProfile } from "@/lib/publicProfile";
import { getPublicContributions } from "@/lib/contributions";

export default function PublicProfileContent({ username }) {
  const { groupsCopy, organizationsCopy, personalDataCopy, publicProfileCopy } = useLocalizedCopy();
  const [profile, setProfile] = useState(null);
  const [contributions, setContributions] = useState(null);
  const [state, setState] = useState("loading"); // loading | ok | notfound

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setState("loading");
      try {
        const data = await getPublicProfile(username);
        if (!cancelled) {
          setProfile(data);
          setState("ok");
        }
      } catch {
        if (!cancelled) setState("notfound");
      }
    })();
    // Contributions load independently - a failure here shouldn't 404 the page.
    getPublicContributions(username)
      .then((data) => !cancelled && setContributions(data))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [username]);

  return (
    <section className="py-16">
      <div className="container max-w-3xl space-y-6">
        {state === "loading" && (
          <p className="py-12 text-center text-sm text-muted-foreground">{publicProfileCopy.loading}</p>
        )}

        {state === "notfound" && (
          <div className="card-heritage-static py-12 text-center text-sm text-muted-foreground">
            {publicProfileCopy.notFound}
          </div>
        )}

        {state === "ok" && profile && (
          <>
            {/* Header - avatar + username */}
            <section className="card-heritage-static flex items-center gap-4">
              <span className="flex h-24 w-24 shrink-0 items-center justify-center overflow-hidden rounded-full bg-secondary">
                {profile.avatar_url ? (
                  // eslint-disable-next-line @next/next/no-img-element -- same-origin /media avatar
                  <img
                    src={profile.avatar_url}
                    alt={publicProfileCopy.avatarAlt(profile.username)}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <User size={44} className="text-muted-foreground" />
                )}
              </span>
              <h1 className="min-w-0 break-words font-display text-2xl font-bold text-foreground">
                {profile.username}
              </h1>
              {contributions?.current_streak > 0 && (
                <span className="ml-auto">
                  <ContributionStreakBadge streak={contributions.current_streak} />
                </span>
              )}
            </section>

            {/* Points */}
            <section className="card-heritage-static space-y-3">
              <h2 className="font-display text-base font-bold text-foreground">{publicProfileCopy.pointsHeading}</h2>
              <p className="text-sm text-muted-foreground">
                {publicProfileCopy.pointsTotal}:{" "}
                <span className="font-semibold tabular-nums text-foreground">
                  {(profile.points?.total ?? 0).toLocaleString()}
                </span>
              </p>
              <ModalityPointsGrid points={profile.points} />
            </section>

            {/* Activity heatmap */}
            {contributions && (
              <section className="card-heritage-static space-y-3">
                <h2 className="font-display text-base font-bold text-foreground">
                  {personalDataCopy.heatmap.heading}
                </h2>
                <ContributionHeatmap data={contributions} />
              </section>
            )}

            {/* Organizations */}
            <section className="card-heritage-static space-y-3">
              <h2 className="font-display text-base font-bold text-foreground">{publicProfileCopy.organizationsHeading}</h2>
              {profile.organizations?.length ? (
                <ul className="space-y-2">
                  {profile.organizations.map((o) => (
                    <li key={o.id}>
                      <Link
                        href={`/o/${o.id}`}
                        className="flex items-center gap-3 rounded-lg bg-secondary/50 px-4 py-3 transition-colors hover:bg-secondary"
                      >
                        <GroupAvatar url={o.avatar_url} name={o.name} size={40} />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-foreground">{o.name}</p>
                          <p className="text-xs text-muted-foreground">{organizationsCopy.membersCount(o.member_count)}</p>
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">{publicProfileCopy.organizationsEmpty}</p>
              )}
            </section>

            {/* Groups */}
            <section className="card-heritage-static space-y-3">
              <h2 className="font-display text-base font-bold text-foreground">{publicProfileCopy.groupsHeading}</h2>
              {profile.groups?.length ? (
                <ul className="space-y-2">
                  {profile.groups.map((g) => (
                    <li key={g.id}>
                      <Link
                        href={`/g/${g.id}`}
                        className="flex items-center gap-3 rounded-lg bg-secondary/50 px-4 py-3 transition-colors hover:bg-secondary"
                      >
                        <GroupAvatar url={g.avatar_url} name={g.name} size={40} />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-foreground">{g.name}</p>
                          <p className="text-xs text-muted-foreground">{groupsCopy.membersCount(g.member_count)}</p>
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">{publicProfileCopy.groupsEmpty}</p>
              )}
            </section>
          </>
        )}
      </div>
    </section>
  );
}
