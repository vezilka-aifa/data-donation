'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useCallback, useEffect, useState } from "react";
import { Plus, LogOut, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import GroupAvatar from "../Groups/GroupAvatar";
import JoinMembershipForm from "../JoinMembershipForm";
import {
  listOrganizations,
  createOrganization,
  leaveOrganization,
  searchOrganizations,
  joinOrganization,
} from "@/lib/organizations";

export default function OrganizationsHub({ onSelect }) {
  const { errorCopy, organizationsCopy, errorMessage } = useLocalizedCopy();
  const [organizations, setOrganizations] = useState(null);
  const [error, setError] = useState(null);
  const [creating, setCreating] = useState(false);
  const [joining, setJoining] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  // Inline leave confirmation (no browser prompt) - holds the organization id
  // whose confirm row is open.
  const [confirmingLeaveId, setConfirmingLeaveId] = useState(null);
  const [leaveBusy, setLeaveBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setOrganizations(await listOrganizations());
    } catch (e) {
      setError(errorMessage(e, errorCopy.organizations.loadFailed));
    }
  }, [errorCopy.organizations.loadFailed, errorMessage]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const organization = await createOrganization(name.trim());
      setName("");
      setCreating(false);
      onSelect(organization.id);
    } catch (err) {
      setError(errorMessage(err, errorCopy.organizations.createFailed));
    } finally {
      setBusy(false);
    }
  };

  const handleLeave = async (id) => {
    if (leaveBusy) return;
    setLeaveBusy(true);
    setError(null);
    try {
      await leaveOrganization(id);
      setConfirmingLeaveId(null);
      await load();
    } catch (err) {
      setError(errorMessage(err, errorCopy.organizations.leaveFailed));
    } finally {
      setLeaveBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-lg font-bold text-foreground">{organizationsCopy.hubTitle}</h2>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => { setJoining((v) => !v); setCreating(false); }} className="gap-1.5">
            <UserPlus size={14} /> {organizationsCopy.join}
          </Button>
          <Button variant="outline" size="sm" onClick={() => { setCreating((v) => !v); setJoining(false); }} className="gap-1.5">
            <Plus size={14} /> {organizationsCopy.create}
          </Button>
        </div>
      </div>

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}

      {joining && (
        <JoinMembershipForm
          searchFn={searchOrganizations}
          joinFn={joinOrganization}
          copy={{ ...organizationsCopy, joinFailed: errorCopy.organizations.joinFailed }}
          onJoined={load}
        />
      )}

      {creating && (
        <form onSubmit={handleCreate} className="flex gap-2 rounded-lg border border-border bg-background p-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={organizationsCopy.createPlaceholder}
            maxLength={128}
            className="min-w-0 flex-1 rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          />
          <Button variant="default" size="sm" type="submit" disabled={busy || !name.trim()}>
            {organizationsCopy.createSubmit}
          </Button>
        </form>
      )}

      {organizations === null ? null : organizations.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">{organizationsCopy.empty}</p>
      ) : (
        <ul className="space-y-2">
          {organizations.map((o) => (
            <li key={o.id} className="rounded-lg bg-secondary/50">
              <div className="flex items-center gap-2 pr-2 hover:bg-secondary rounded-lg">
                <button
                  type="button"
                  onClick={() => onSelect(o.id)}
                  className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left"
                >
                  <GroupAvatar url={o.avatar_url} name={o.name} size={40} />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-foreground">{o.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {organizationsCopy.membersCount(o.member_count)} · {organizationsCopy.roles[o.role]}
                    </p>
                  </div>
                </button>
                {o.role !== "owner" && confirmingLeaveId !== o.id && (
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setConfirmingLeaveId(o.id)}
                    aria-label={organizationsCopy.leave}
                    title={organizationsCopy.leave}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <LogOut size={16} />
                  </Button>
                )}
              </div>
              {confirmingLeaveId === o.id && (
                <div className="space-y-3 rounded-b-lg border-t border-destructive/30 bg-destructive/5 px-4 py-3">
                  <p className="text-sm text-foreground">{organizationsCopy.leaveConfirm}</p>
                  <div className="flex justify-end gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      type="button"
                      onClick={() => setConfirmingLeaveId(null)}
                      disabled={leaveBusy}
                    >
                      {organizationsCopy.cancel}
                    </Button>
                    <Button
                      variant="destructive"
                      size="sm"
                      type="button"
                      onClick={() => handleLeave(o.id)}
                      disabled={leaveBusy}
                    >
                      {organizationsCopy.leave}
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
