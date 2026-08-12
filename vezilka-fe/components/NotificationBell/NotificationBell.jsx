'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, Check, X } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { listInvitations, acceptInvitation, declineInvitation } from "@/lib/groupInvitations";
import {
  listOrgInvitations,
  acceptOrgInvitation,
  declineOrgInvitation,
} from "@/lib/organizationInvitations";

const POLL_MS = 60_000;

// Authenticated-only bell. Polls pending group AND organization invitations and
// lets the user accept/decline inline, grouped into two labelled sections.
// Self-contained (no app-wide context).
export default function NotificationBell() {
  const { notificationsCopy, orgNotificationsCopy } = useLocalizedCopy();
  const { isAuthenticated } = useAuth();
  const [groupInvites, setGroupInvites] = useState([]);
  const [orgInvites, setOrgInvites] = useState([]);
  const [open, setOpen] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const ref = useRef(null);

  const refresh = useCallback(async () => {
    // Independent calls - a failure of one source keeps the other's last
    // good list rather than wiping the bell.
    try {
      setGroupInvites(await listInvitations());
    } catch {
      /* transient - keep the last good list */
    }
    try {
      setOrgInvites(await listOrgInvitations());
    } catch {
      /* transient - keep the last good list */
    }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      setGroupInvites([]);
      setOrgInvites([]);
      return undefined;
    }
    refresh();
    const id = setInterval(refresh, POLL_MS);
    const onFocus = () => refresh();
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener("focus", onFocus);
    };
  }, [isAuthenticated, refresh]);

  useEffect(() => {
    if (!open) return undefined;
    const onClick = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  if (!isAuthenticated) return null;

  const act = async (id, fn, setList) => {
    setBusyId(id);
    try {
      await fn(id);
      setList((cur) => cur.filter((i) => i.id !== id));
    } catch {
      /* ignore - the row stays so the user can retry */
    } finally {
      setBusyId(null);
    }
  };

  const count = groupInvites.length + orgInvites.length;

  // One invite row, shared between the two sections.
  const renderRow = (inv, line, onAccept, onDecline, setList) => (
    <li key={inv.id} className="rounded-lg p-2 hover:bg-secondary/50">
      <p className="text-sm text-foreground">{line}</p>
      <div className="mt-2 flex gap-2">
        <button
          type="button"
          disabled={busyId === inv.id}
          onClick={() => act(inv.id, onAccept, setList)}
          className="flex items-center gap-1 rounded-md bg-primary px-2 py-1 text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
        >
          <Check size={12} /> {notificationsCopy.accept}
        </button>
        <button
          type="button"
          disabled={busyId === inv.id}
          onClick={() => act(inv.id, onDecline, setList)}
          className="flex items-center gap-1 rounded-md border border-input px-2 py-1 text-xs font-medium text-muted-foreground hover:bg-secondary disabled:opacity-50"
        >
          <X size={12} /> {notificationsCopy.decline}
        </button>
      </div>
    </li>
  );

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={notificationsCopy.ariaLabel}
        className="relative rounded-md p-2 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
      >
        <Bell size={18} />
        {count > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-primary px-1 text-[10px] font-semibold text-primary-foreground">
            {count}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 max-h-96 w-72 overflow-y-auto rounded-lg border border-input bg-background p-2 shadow-lg">
          <p className="px-2 py-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {notificationsCopy.title}
          </p>
          {count === 0 ? (
            <p className="px-2 py-4 text-center text-sm text-muted-foreground">{notificationsCopy.empty}</p>
          ) : (
            <div className="space-y-2">
              {groupInvites.length > 0 && (
                <div>
                  <p className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground/80">
                    {orgNotificationsCopy.sectionGroups}
                  </p>
                  <ul className="space-y-1">
                    {groupInvites.map((inv) =>
                      renderRow(
                        inv,
                        notificationsCopy.inviteLine(inv.group?.name),
                        acceptInvitation,
                        declineInvitation,
                        setGroupInvites
                      )
                    )}
                  </ul>
                </div>
              )}
              {orgInvites.length > 0 && (
                <div>
                  <p className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground/80">
                    {orgNotificationsCopy.sectionOrganizations}
                  </p>
                  <ul className="space-y-1">
                    {orgInvites.map((inv) =>
                      renderRow(
                        inv,
                        orgNotificationsCopy.inviteLine(inv.organization?.name),
                        acceptOrgInvitation,
                        declineOrgInvitation,
                        setOrgInvites
                      )
                    )}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
