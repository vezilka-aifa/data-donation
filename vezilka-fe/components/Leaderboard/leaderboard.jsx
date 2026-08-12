"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import { Award, Crown, Medal, User } from "lucide-react";
import getLeaderboard from "@/lib/leaderboard";
import getGroupLeaderboard from "@/lib/groupLeaderboard";
import getOrganizationLeaderboard from "@/lib/organizationLeaderboard";
import Dropdown from "@/components/ui/dropdown";
import UserPreviewPopup from "./UserPreviewPopup";
import EntityPreviewPopup from "./EntityPreviewPopup";
import { useAuth } from "@/context/AuthContext";

import { isFeatureKeyHidden } from "@/lib/featureFlags";

// How long a cached leaderboard response is considered fresh enough
// to render instantly on a tab click without refetching. Public
// leaderboards don't need real-time accuracy - a minute is plenty.
const CACHE_TTL_MS = 60_000;

// Donation-type options for the dropdown. ids are FE-internal and map to
// BE metrics via TAB_TO_BE_METRIC below; labels mirror the /profile
// dropdown plus a "Вкупно" (total) default.
// Top-three rank uses a distinct lucide icon per tier - Crown for the
// outright leader, Medal for silver, Award (sash-ribbon) for bronze -
// each tinted with a tier-appropriate metallic hue and a soft
// drop-shadow for depth. No solid disc behind the glyph: the icon
// itself carries the signal, which keeps the row visually quiet at
// the same time as it gives the podium real character.
const PODIUM_STYLE = {
  1: {
    Icon: Crown,
    color: "hsl(38, 85%, 48%)",   // editorial gold
    shadow: "drop-shadow(0 1px 2px hsla(38, 60%, 32%, 0.45))",
    size: 24,
  },
  2: {
    Icon: Medal,
    color: "hsl(220, 8%, 56%)",   // brushed silver
    shadow: "drop-shadow(0 1px 2px hsla(220, 12%, 30%, 0.4))",
    size: 22,
  },
  3: {
    Icon: Award,
    color: "hsl(20, 65%, 44%)",   // burnished bronze
    shadow: "drop-shadow(0 1px 2px hsla(18, 50%, 22%, 0.45))",
    size: 22,
  },
};

function PodiumBadge({ rank }) {
  const { leaderboardCopy } = useLocalizedCopy();
  const labels = {
    1: leaderboardCopy.podium.first,
    2: leaderboardCopy.podium.second,
    3: leaderboardCopy.podium.third,
  };
  const tier = PODIUM_STYLE[rank];
  if (!tier) return null;
  const { Icon, color, shadow, size } = tier;
  const label = labels[rank];
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className="inline-flex items-center justify-center"
      style={{ color, filter: shadow }}
    >
      <Icon size={size} strokeWidth={1.75} />
    </span>
  );
}

// Circular avatar shown after the rank. Falls back to the generic User
// glyph (matching the profile + navbar treatment) when the donor has no
// avatar set. Public bytes served from /media/avatars/ (see nginx.conf).
function LeaderAvatar({ url, username }) {
  const { leaderboardCopy } = useLocalizedCopy();
  return (
    <span className="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-secondary">
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element -- same-origin /media URL; next/image optimizer adds config for no benefit at 36px
        <img
          src={url}
          alt={leaderboardCopy.avatarAlt(username)}
          className="h-full w-full object-cover"
        />
      ) : (
        <User size={18} className="text-muted-foreground" />
      )}
    </span>
  );
}

// FE tab id → BE metric query param. The BE owns ranking now (#86), so
// the FE re-fetches when the user switches tabs instead of re-sorting
// client-side.
const TAB_TO_BE_METRIC = {
  all: "total",
  audio: "audio",
  handwritten: "handwritten",
  ocr: "ocr",
  scanned_text: "scanned_text",
  raw_text: "raw_text",
};

const TAB_METRIC_FIELD = {
  all: "total_points",
  audio: "audio_points",
  handwritten: "handwritten_points",
  ocr: "ocr_points",
  scanned_text: "scanned_text_points",
  raw_text: "raw_text_points",
};

function getMetricPoints(entry, tab) {
  const metricField = TAB_METRIC_FIELD[tab] ?? TAB_METRIC_FIELD.all;
  const metricValue = entry?.[metricField];
  if (typeof metricValue === "number") return metricValue;

  if (tab === "all") {
    const legacyTotal = entry?.leaderboard_points;
    return typeof legacyTotal === "number" ? legacyTotal : 0;
  }
  return 0;
}

export default function LeaderboardPage() {
  const { leaderboardCopy } = useLocalizedCopy();
  const typeOptions = [
    { value: "all", label: leaderboardCopy.tabs.all },
    { value: "audio", label: leaderboardCopy.tabs.audio },
    { value: "handwritten", label: leaderboardCopy.tabs.handwritten },
    { value: "ocr", label: leaderboardCopy.tabs.ocr },
    { value: "scanned_text", label: leaderboardCopy.tabs.scanned_text },
    { value: "raw_text", label: leaderboardCopy.tabs.raw_text },
  ].filter((option) => !isFeatureKeyHidden(option.value));
  const periodOptions = [
    { value: "all", label: leaderboardCopy.periods.all },
    { value: "today", label: leaderboardCopy.periods.today },
    { value: "week", label: leaderboardCopy.periods.week },
    { value: "month", label: leaderboardCopy.periods.month },
  ];
  const { isAuthenticated, user, accessToken } = useAuth();
  // BE now returns { top: [...], viewer: {...}|null }. We track them
  // separately so the "Your position" panel can render even when the
  // viewer is outside the top-20 slice.
  const [topEntries, setTopEntries] = useState([]);
  const [viewerEntry, setViewerEntry] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [active, setActive] = useState("all");
  // Scope toggle: the donor board (users) vs the entity boards - groups or
  // organizations (members' points summed). `isEntity` covers both entity
  // boards, which render identically (avatar + name + member count).
  const [scope, setScope] = useState("donors");
  const isEntity = scope !== "donors";
  // Time-window filter: all | today | week | month.
  const [period, setPeriod] = useState("all");
  // User clicked on the donor board → small preview popup ({id, username, avatar_url}).
  const [previewUser, setPreviewUser] = useState(null);
  // Group/org row clicked → entity preview popup ({id, name, avatar_url, member_count, kind}).
  const [previewEntity, setPreviewEntity] = useState(null);

  // Per-metric response cache. Key = BE metric string ("total" | "ocr"
  // | "handwritten" | "audio"); value = { data, ts }. Switching back
  // to a previously-viewed tab renders instantly from this cache;
  // stale entries (>60s) trigger a background refresh that swaps in
  // the new data when ready. Stored in a ref so React re-renders
  // don't drop the cache. Auth-scoped: when accessToken changes (login
  // / logout) we wipe everything because the viewer row is auth-keyed.
  const cacheRef = useRef(new Map());
  const lastTokenRef = useRef(accessToken);
  if (lastTokenRef.current !== accessToken) {
    cacheRef.current.clear();
    lastTokenRef.current = accessToken;
  }

  useEffect(() => {
    let cancelled = false;
    const metric = TAB_TO_BE_METRIC[active] ?? "total";
    const cacheKey = `${scope}:${metric}:${period}`;
    const cached = cacheRef.current.get(cacheKey);
    const isFresh = cached && Date.now() - cached.ts < CACHE_TTL_MS;

    // Serve from cache immediately if we have anything for this
    // metric, regardless of staleness - the perceived-latency win is
    // the whole point. Background refetch handles freshness.
    if (cached) {
      setTopEntries(Array.isArray(cached.data?.top) ? cached.data.top : []);
      setViewerEntry(cached.data?.viewer ?? null);
      setError(null);
      setIsLoading(false);
    } else {
      setIsLoading(true);
    }
    if (isFresh) return;

    (async () => {
      try {
        const data =
          scope === "groups"
            ? await getGroupLeaderboard({ metric, period })
            : scope === "organizations"
              ? await getOrganizationLeaderboard({ metric, period })
              : await getLeaderboard({ metric, period, accessToken });
        if (cancelled) return;
        cacheRef.current.set(cacheKey, { data, ts: Date.now() });
        setTopEntries(Array.isArray(data?.top) ? data.top : []);
        setViewerEntry(data?.viewer ?? null);
        setError(null);
      } catch (err) {
        if (!cancelled && !cached) {
          // Only surface the error if we have nothing to show. If a
          // cached copy is on screen, keep displaying it rather than
          // wiping the UI for a transient network error.
          setError(leaderboardCopy.loadFailed);
          setTopEntries([]);
          setViewerEntry(null);
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [active, accessToken, scope, isEntity, period, leaderboardCopy.loadFailed]);

  // Pre-ranked by BE. If the viewer is already inside the top slice we
  // surface their rank from there; otherwise viewerEntry carries it.
  const rankedUsers = topEntries;
  const currentUserEntry = !isEntity
    ? (viewerEntry ?? rankedUsers.find((entry) => entry.id === user?.id) ?? null)
    : null;
  const currentUser = !isEntity && isAuthenticated && user
    ? {
        id: user.id,
        username: user.username,
        rank: currentUserEntry?.rank ?? "-",
        // BE returns an explicit per-(metric, period) `points` on every row;
        // fall back to the denormalized compute only if it's absent.
        points: currentUserEntry?.points ?? getMetricPoints(user, active),
      }
    : null;
  // Viewer's group (BE returns it only when the group is outside the top slice).
  const myGroup = isEntity ? viewerEntry : null;
  const myEntityLabel =
    scope === "organizations" ? leaderboardCopy.yourOrganization : leaderboardCopy.yourGroup;

  return (
    <section className="py-16">
      <div className="container max-w-4xl">
        <h1 className="font-display text-3xl font-bold text-foreground text-center">{leaderboardCopy.title}</h1>
        <div className="section-divider mt-4 mb-8" />

        <div className="mb-6 flex justify-center gap-2">
          {[
            ["donors", leaderboardCopy.scopeDonors],
            ["groups", leaderboardCopy.scopeGroups],
            ["organizations", leaderboardCopy.scopeOrganizations],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setScope(key)}
              className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
                scope === key
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="mb-6 flex flex-col items-center">
          <p className="mb-2 text-sm text-muted-foreground">{leaderboardCopy.pickPeriod}</p>
          <div className="w-full max-w-xs">
            <Dropdown value={period} onChange={setPeriod} options={periodOptions} />
          </div>
        </div>

        <div className="mb-8 flex flex-col items-center">
          <p className="mb-2 text-sm text-muted-foreground">{leaderboardCopy.pickType}</p>
          <div className="w-full max-w-xs">
            <Dropdown value={active} onChange={setActive} options={typeOptions} />
          </div>
        </div>

        {currentUser && (
          <div className="mb-6">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">{leaderboardCopy.yourPosition}</p>
            <div className="flex items-center gap-4 rounded-lg bg-primary/5 border border-primary/20 px-4 py-3">
              <span className="shrink-0 font-display text-lg font-bold w-8 text-center text-primary">#{currentUser.rank}</span>
              <button
                type="button"
                onClick={() => setPreviewUser({ id: currentUser.id, username: currentUser.username, avatar_url: user?.avatar_url })}
                className="flex min-w-0 flex-1 items-center gap-4 rounded-md text-left transition-opacity hover:opacity-80"
              >
                <LeaderAvatar url={user?.avatar_url} username={currentUser.username} />
                <div className="flex min-w-0 flex-1 items-center gap-2">
                  <span className="truncate text-sm font-medium text-foreground">{currentUser.username}</span>
                  <span className="shrink-0 text-xs font-semibold rounded-full bg-primary/10 border border-primary/20 px-2 py-0.5 text-primary">{leaderboardCopy.you}</span>
                </div>
              </button>
              <span className="shrink-0 font-display font-bold text-foreground tabular-nums">{(currentUser.points ?? 0).toLocaleString()}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{leaderboardCopy.pointsWord}</span>
            </div>
          </div>
        )}

        {myGroup && (
          <div className="mb-6">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">{myEntityLabel}</p>
            <div className="flex items-center gap-4 rounded-lg bg-primary/5 border border-primary/20 px-4 py-3">
              <span className="shrink-0 font-display text-lg font-bold w-8 text-center text-primary">#{myGroup.rank}</span>
              <button
                type="button"
                onClick={() =>
                  setPreviewEntity({
                    id: myGroup.id,
                    name: myGroup.name,
                    avatar_url: myGroup.avatar_url,
                    member_count: myGroup.member_count,
                    kind: scope === "organizations" ? "org" : "group",
                  })
                }
                className="flex min-w-0 flex-1 items-center gap-4 rounded-md text-left transition-opacity hover:opacity-80"
              >
                <LeaderAvatar url={myGroup.avatar_url} username={myGroup.name} />
                <div className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate text-sm font-medium text-foreground">{myGroup.name}</span>
                  <span className="text-xs text-muted-foreground">{leaderboardCopy.membersWord(myGroup.member_count)}</span>
                </div>
              </button>
              <span className="shrink-0 font-display font-bold text-foreground tabular-nums">{(myGroup.points ?? 0).toLocaleString()}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{leaderboardCopy.pointsWord}</span>
            </div>
          </div>
        )}

        {isLoading && <p className="text-center text-muted-foreground py-8">{leaderboardCopy.loading}</p>}
        {error && <p className="text-center text-destructive py-8">{error}</p>}

        {!isLoading && !error && (
          <div className="card-heritage-static">
            <div className="space-y-1">
              {rankedUsers.map((l) => (
                <div
                  key={l.id}
                  className={`flex items-center gap-4 rounded-lg px-4 py-3 ${
                    l.rank <= 3 ? "bg-secondary/70" : ""
                  } ${currentUser?.id === l.id ? "ring-1 ring-primary/30 bg-primary/5" : ""}`}
                >
                  <span className="flex w-8 items-center justify-center">
                    {l.rank <= 3 ? (
                      <PodiumBadge rank={l.rank} />
                    ) : (
                      <span className="font-display text-lg font-bold text-muted-foreground">
                        #{l.rank}
                      </span>
                    )}
                  </span>
                  {isEntity ? (
                    <button
                      type="button"
                      onClick={() =>
                        setPreviewEntity({
                          id: l.id,
                          name: l.name,
                          avatar_url: l.avatar_url,
                          member_count: l.member_count,
                          kind: scope === "organizations" ? "org" : "group",
                        })
                      }
                      className="flex min-w-0 flex-1 items-center gap-4 rounded-md text-left transition-opacity hover:opacity-80"
                    >
                      <LeaderAvatar url={l.avatar_url} username={l.name} />
                      <div className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate text-sm font-medium text-foreground">{l.name}</span>
                        <span className="text-xs text-muted-foreground">{leaderboardCopy.membersWord(l.member_count)}</span>
                      </div>
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setPreviewUser({ id: l.id, username: l.username, avatar_url: l.avatar_url })}
                      className="flex min-w-0 flex-1 items-center gap-4 rounded-md text-left transition-opacity hover:opacity-80"
                    >
                      <LeaderAvatar url={l.avatar_url} username={l.username} />
                      <div className="flex min-w-0 flex-1 flex-col">
                        <div className="flex min-w-0 items-center gap-2">
                          <span className="truncate text-sm font-medium text-foreground">{l.username}</span>
                          {currentUser?.id === l.id && (
                            <span className="shrink-0 text-xs font-semibold rounded-full bg-primary/10 px-2 py-0.5 text-primary">{leaderboardCopy.you}</span>
                          )}
                        </div>
                      </div>
                    </button>
                  )}
                  <span className="shrink-0 font-display font-bold text-foreground tabular-nums">{(l.points ?? (isEntity ? 0 : getMetricPoints(l, active))).toLocaleString()}</span>
                  <span className="shrink-0 text-xs text-muted-foreground">{leaderboardCopy.pointsWord}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <UserPreviewPopup user={previewUser} onClose={() => setPreviewUser(null)} />
      <EntityPreviewPopup entity={previewEntity} onClose={() => setPreviewEntity(null)} />
    </section>
  );
}
