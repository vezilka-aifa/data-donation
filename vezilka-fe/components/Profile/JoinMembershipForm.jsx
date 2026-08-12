'use client';

import { useEffect, useState } from "react";
import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { Check, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import GroupAvatar from "@/components/Profile/Groups/GroupAvatar";

// Inline type-to-search + join form shared by the Groups and Organizations hubs
// (mirrors the inline create-form pattern). `searchFn(query)` returns
// [{ id, name, avatar_url, member_count, is_member }]; `joinFn(id)` joins
// (idempotent). On a successful join the row is marked joined and `onJoined()`
// reloads the hub's "my" list. `copy` carries the localized strings (incl.
// membersCount + joinFailed). GroupAvatar is reused for both types.
export default function JoinMembershipForm({ searchFn, joinFn, copy, onJoined }) {
  const { errorMessage } = useLocalizedCopy();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null); // null until the first search
  const [searching, setSearching] = useState(false);
  const [joiningId, setJoiningId] = useState(null);
  const [error, setError] = useState(null);

  // Debounced search; empty query clears the results.
  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setResults(null);
      setSearching(false);
      return undefined;
    }
    setSearching(true);
    const timer = setTimeout(async () => {
      try {
        setResults(await searchFn(q));
      } catch (e) {
        setError(errorMessage(e, copy.joinFailed));
        setResults([]);
      } finally {
        setSearching(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [query, searchFn, copy.joinFailed, errorMessage]);

  const handleJoin = async (id) => {
    if (joiningId) return;
    setJoiningId(id);
    setError(null);
    try {
      await joinFn(id);
      setResults((rs) =>
        rs?.map((r) => (r.id === id ? { ...r, is_member: true } : r))
      );
      onJoined?.();
    } catch (e) {
      setError(errorMessage(e, copy.joinFailed));
    } finally {
      setJoiningId(null);
    }
  };

  return (
    <div className="space-y-3 rounded-lg border border-border bg-background p-3">
      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder={copy.joinSearchPlaceholder}
        maxLength={128}
        autoFocus
        className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
      />

      {error && (
        <p className="rounded-lg bg-destructive/10 p-2 text-xs text-destructive">{error}</p>
      )}

      {!query.trim() ? (
        <p className="py-2 text-center text-xs text-muted-foreground">{copy.joinPrompt}</p>
      ) : searching && results === null ? (
        <div className="flex items-center justify-center gap-2 py-3 text-xs text-muted-foreground">
          <Loader2 size={14} className="animate-spin" /> {copy.joinSearching}
        </div>
      ) : results && results.length === 0 ? (
        <p className="py-2 text-center text-xs text-muted-foreground">{copy.joinEmpty}</p>
      ) : (
        <ul className="max-h-64 space-y-1.5 overflow-y-auto">
          {results?.map((r) => (
            <li
              key={r.id}
              className="flex items-center gap-3 rounded-lg bg-secondary/50 px-3 py-2"
            >
              <GroupAvatar url={r.avatar_url} name={r.name} size={32} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-foreground">{r.name}</p>
                <p className="text-xs text-muted-foreground">
                  {copy.membersCount(r.member_count)}
                </p>
              </div>
              {r.is_member ? (
                <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <Check size={14} /> {copy.alreadyMember}
                </span>
              ) : (
                <Button
                  variant="default"
                  size="sm"
                  type="button"
                  onClick={() => handleJoin(r.id)}
                  disabled={joiningId === r.id}
                >
                  {joiningId === r.id ? copy.joining : copy.joinSubmit}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
