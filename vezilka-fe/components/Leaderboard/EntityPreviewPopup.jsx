'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect } from "react";
import Link from "next/link";
import { Users, X } from "lucide-react";
import { Button } from "@/components/ui/button";

// Preview popup shown when a leaderboard group/organization row is clicked:
// enlarged avatar + name + member count + a link to the public profile. Mirrors
// UserPreviewPopup. `entity` = { id, name, avatar_url, member_count, kind }
// where kind is "group" | "org".
export default function EntityPreviewPopup({ entity, onClose }) {
  const { leaderboardCopy } = useLocalizedCopy();
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!entity) return null;

  const isOrg = entity.kind === "org";
  const href = isOrg ? `/o/${entity.id}` : `/g/${entity.id}`;
  const label = isOrg ? leaderboardCopy.viewOrganization : leaderboardCopy.viewGroup;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xs rounded-xl bg-card p-6 shadow-lg"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex justify-end">
          <button
            type="button"
            onClick={onClose}
            aria-label={leaderboardCopy.close}
            className="rounded-lg bg-secondary p-1.5 text-muted-foreground hover:bg-secondary/80"
          >
            <X size={16} />
          </button>
        </div>
        <div className="flex flex-col items-center gap-4 text-center">
          <span className="flex h-20 w-20 items-center justify-center overflow-hidden rounded-full bg-secondary">
            {entity.avatar_url ? (
              // eslint-disable-next-line @next/next/no-img-element -- same-origin /media avatar
              <img src={entity.avatar_url} alt={entity.name} className="h-full w-full object-cover" />
            ) : (
              <Users size={40} className="text-muted-foreground" />
            )}
          </span>
          <div>
            <p className="break-words font-display text-lg font-bold text-foreground">{entity.name}</p>
            <p className="text-xs text-muted-foreground">
              {leaderboardCopy.membersWord(entity.member_count)}
            </p>
          </div>
          <Link href={href} className="w-full" onClick={onClose}>
            <Button variant="default" className="w-full">{label}</Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
