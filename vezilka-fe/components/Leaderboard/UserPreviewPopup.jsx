'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect } from "react";
import Link from "next/link";
import { User, X } from "lucide-react";
import { Button } from "@/components/ui/button";

// Lightweight centered popup shown when a leaderboard user row is clicked:
// enlarged avatar + username + a link to that user's public profile.
export default function UserPreviewPopup({ user, onClose }) {
  const { leaderboardCopy } = useLocalizedCopy();
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!user) return null;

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
            {user.avatar_url ? (
              // eslint-disable-next-line @next/next/no-img-element -- same-origin /media avatar
              <img
                src={user.avatar_url}
                alt={leaderboardCopy.avatarAlt(user.username)}
                className="h-full w-full object-cover"
              />
            ) : (
              <User size={40} className="text-muted-foreground" />
            )}
          </span>
          <p className="break-words font-display text-lg font-bold text-foreground">{user.username}</p>
          <Link href={`/u/${encodeURIComponent(user.username)}`} className="w-full" onClick={onClose}>
            <Button variant="default" className="w-full">{leaderboardCopy.viewProfile}</Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
