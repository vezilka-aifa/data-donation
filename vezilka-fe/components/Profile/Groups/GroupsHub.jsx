'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useCallback, useEffect, useState } from "react";
import { Plus, LogOut, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import GroupAvatar from "./GroupAvatar";
import JoinMembershipForm from "../JoinMembershipForm";
import { listGroups, createGroup, leaveGroup, searchGroups, joinGroup } from "@/lib/groups";

export default function GroupsHub({ onSelect }) {
  const { errorCopy, groupsCopy, errorMessage } = useLocalizedCopy();
  const [groups, setGroups] = useState(null);
  const [error, setError] = useState(null);
  const [creating, setCreating] = useState(false);
  const [joining, setJoining] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  // Inline leave confirmation (no browser prompt) - holds the group id whose
  // confirm row is open.
  const [confirmingLeaveId, setConfirmingLeaveId] = useState(null);
  const [leaveBusy, setLeaveBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setGroups(await listGroups());
    } catch (e) {
      setError(errorMessage(e, errorCopy.groups.loadFailed));
    }
  }, [errorCopy.groups.loadFailed, errorMessage]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const group = await createGroup(name.trim());
      setName("");
      setCreating(false);
      onSelect(group.id);
    } catch (err) {
      setError(errorMessage(err, errorCopy.groups.createFailed));
    } finally {
      setBusy(false);
    }
  };

  const handleLeave = async (id) => {
    if (leaveBusy) return;
    setLeaveBusy(true);
    setError(null);
    try {
      await leaveGroup(id);
      setConfirmingLeaveId(null);
      await load();
    } catch (err) {
      setError(errorMessage(err, errorCopy.groups.leaveFailed));
    } finally {
      setLeaveBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-lg font-bold text-foreground">{groupsCopy.hubTitle}</h2>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => { setJoining((v) => !v); setCreating(false); }} className="gap-1.5">
            <UserPlus size={14} /> {groupsCopy.join}
          </Button>
          <Button variant="outline" size="sm" onClick={() => { setCreating((v) => !v); setJoining(false); }} className="gap-1.5">
            <Plus size={14} /> {groupsCopy.create}
          </Button>
        </div>
      </div>

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}

      {joining && (
        <JoinMembershipForm
          searchFn={searchGroups}
          joinFn={joinGroup}
          copy={{ ...groupsCopy, joinFailed: errorCopy.groups.joinFailed }}
          onJoined={load}
        />
      )}

      {creating && (
        <form onSubmit={handleCreate} className="flex gap-2 rounded-lg border border-border bg-background p-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={groupsCopy.createPlaceholder}
            maxLength={128}
            className="min-w-0 flex-1 rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          />
          <Button variant="default" size="sm" type="submit" disabled={busy || !name.trim()}>
            {groupsCopy.createSubmit}
          </Button>
        </form>
      )}

      {groups === null ? null : groups.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">{groupsCopy.empty}</p>
      ) : (
        <ul className="space-y-2">
          {groups.map((g) => (
            <li key={g.id} className="rounded-lg bg-secondary/50">
              <div className="flex items-center gap-2 pr-2 hover:bg-secondary rounded-lg">
                <button
                  type="button"
                  onClick={() => onSelect(g.id)}
                  className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left"
                >
                  <GroupAvatar url={g.avatar_url} name={g.name} size={40} />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-foreground">{g.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {groupsCopy.membersCount(g.member_count)} · {groupsCopy.roles[g.role]}
                    </p>
                  </div>
                </button>
                {g.role !== "owner" && confirmingLeaveId !== g.id && (
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setConfirmingLeaveId(g.id)}
                    aria-label={groupsCopy.leave}
                    title={groupsCopy.leave}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <LogOut size={16} />
                  </Button>
                )}
              </div>
              {confirmingLeaveId === g.id && (
                <div className="space-y-3 rounded-b-lg border-t border-destructive/30 bg-destructive/5 px-4 py-3">
                  <p className="text-sm text-foreground">{groupsCopy.leaveConfirm}</p>
                  <div className="flex justify-end gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      type="button"
                      onClick={() => setConfirmingLeaveId(null)}
                      disabled={leaveBusy}
                    >
                      {groupsCopy.cancel}
                    </Button>
                    <Button
                      variant="destructive"
                      size="sm"
                      type="button"
                      onClick={() => handleLeave(g.id)}
                      disabled={leaveBusy}
                    >
                      {groupsCopy.leave}
                    </Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
