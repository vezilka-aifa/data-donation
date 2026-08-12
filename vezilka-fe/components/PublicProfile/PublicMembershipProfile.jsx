'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import ModalityPointsGrid from "@/components/Profile/ModalityPointsGrid";
import GroupAvatar from "@/components/Profile/Groups/GroupAvatar";

import { getPublicGroup } from "@/lib/publicGroup";
import { getPublicOrganization } from "@/lib/publicOrganization";
import { joinGroup, leaveGroup } from "@/lib/groups";
import { joinOrganization, leaveOrganization } from "@/lib/organizations";

// Public group/organization profile, mirroring the public user profile. `kind`
// ("group" | "org") selects the fetcher + copy + join/leave actions - a
// serializable prop, since a server page can't pass functions to this client
// component. Layout: avatar + name header (with a member-aware Join/Leave
// button), a fixed-height scrollable member list (each row → /u/<username>),
// then the per-modality points (OCR/scanned hidden by ModalityPointsGrid).
export default function PublicMembershipProfile({ id, kind }) {
  const { errorCopy, groupsCopy, organizationsCopy, publicGroupCopy, publicOrgCopy, errorMessage } = useLocalizedCopy();
  const cfg = kind === "group"
    ? {
        fetchFn: getPublicGroup, joinFn: joinGroup, leaveFn: leaveGroup,
        copy: publicGroupCopy, mCopy: groupsCopy,
        joinFailed: errorCopy.groups.joinFailed, leaveFailed: errorCopy.groups.leaveFailed,
      }
    : {
        fetchFn: getPublicOrganization, joinFn: joinOrganization, leaveFn: leaveOrganization,
        copy: publicOrgCopy, mCopy: organizationsCopy,
        joinFailed: errorCopy.organizations.joinFailed, leaveFailed: errorCopy.organizations.leaveFailed,
      };
  const { fetchFn, copy, mCopy } = cfg;
  const { isAuthenticated, user } = useAuth();
  const [data, setData] = useState(null);
  const [state, setState] = useState("loading"); // loading | ok | notfound
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const load = useCallback(async () => {
    try {
      const d = await fetchFn(id);
      setData(d);
      setState("ok");
    } catch {
      setState("notfound");
    }
  }, [fetchFn, id]);

  useEffect(() => {
    load();
  }, [load]);

  // Viewer membership derived from the public member list + the logged-in id.
  const myMembership =
    isAuthenticated && user
      ? data?.members?.find((m) => String(m.id) === String(user.id))
      : null;
  const isMember = !!myMembership;
  const isOwner = myMembership?.role === "owner";

  const act = async (fn, failMsg) => {
    if (busy) return;
    setBusy(true);
    setActionError("");
    try {
      await fn(id);
      await load();
    } catch (e) {
      setActionError(errorMessage(e, failMsg));
    } finally {
      setBusy(false);
    }
  };

  // Owners can't leave (they manage from /profile) → no button for them.
  let membershipButton = null;
  if (!isAuthenticated) {
    membershipButton = (
      <Link href="/login" className="shrink-0">
        <Button variant="default" size="sm">{mCopy.join}</Button>
      </Link>
    );
  } else if (!isOwner) {
    membershipButton = (
      <Button
        variant={isMember ? "outline" : "default"}
        size="sm"
        type="button"
        disabled={busy}
        className="shrink-0"
        onClick={() =>
          isMember ? act(cfg.leaveFn, cfg.leaveFailed) : act(cfg.joinFn, cfg.joinFailed)
        }
      >
        {busy ? (
          <Loader2 size={14} className="animate-spin" />
        ) : isMember ? (
          mCopy.leave
        ) : (
          mCopy.join
        )}
      </Button>
    );
  }

  return (
    <section className="py-16">
      <div className="container max-w-3xl space-y-6">
        {state === "loading" && (
          <p className="py-12 text-center text-sm text-muted-foreground">{copy.loading}</p>
        )}

        {state === "notfound" && (
          <div className="card-heritage-static py-12 text-center text-sm text-muted-foreground">
            {copy.notFound}
          </div>
        )}

        {state === "ok" && data && (
          <>
            {/* Header - avatar + name + Join/Leave */}
            <section className="card-heritage-static flex items-center gap-4">
              <GroupAvatar url={data.avatar_url} name={data.name} size={96} />
              <h1 className="min-w-0 flex-1 break-words font-display text-2xl font-bold text-foreground">
                {data.name}
              </h1>
              {membershipButton}
            </section>
            {actionError && (
              <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">
                {actionError}
              </p>
            )}

            {/* Members - fixed-height scrollable; each row → /u/<username> */}
            <section className="card-heritage-static space-y-3">
              <h2 className="font-display text-base font-bold text-foreground">
                {copy.membersHeading} · {groupsCopy.membersCount(data.member_count)}
              </h2>
              <ul className="max-h-80 space-y-2 overflow-y-auto">
                {data.members?.map((m) => (
                  <li key={m.id}>
                    <Link
                      href={`/u/${encodeURIComponent(m.username)}`}
                      className="flex items-center gap-3 rounded-lg bg-secondary/50 px-4 py-3 transition-colors hover:bg-secondary"
                    >
                      <GroupAvatar url={m.avatar_url} name={m.username} size={40} />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-foreground">{m.username}</p>
                        <p className="text-xs text-muted-foreground">{groupsCopy.roles[m.role]}</p>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>

            {/* Per-modality points */}
            <section className="card-heritage-static space-y-3">
              <h2 className="font-display text-base font-bold text-foreground">{copy.pointsHeading}</h2>
              <p className="text-sm text-muted-foreground">
                {copy.pointsTotal}:{" "}
                <span className="font-semibold tabular-nums text-foreground">
                  {(data.points?.total ?? 0).toLocaleString()}
                </span>
              </p>
              <ModalityPointsGrid points={data.points} />
            </section>
          </>
        )}
      </div>
    </section>
  );
}
