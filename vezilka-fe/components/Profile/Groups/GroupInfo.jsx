'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import Link from "next/link";
import { Pencil, Trash2, UserMinus, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import GroupAvatar from "./GroupAvatar";
import AvatarUploadDialog from "../AvatarUploadDialog/AvatarUploadDialog";
import { renameGroup, deleteGroup, inviteToGroup, kickMember } from "@/lib/groups";
import { uploadGroupAvatar, removeGroupAvatar } from "@/lib/groupAvatar";

export default function GroupInfo({ group, onChanged, onDeleted }) {
  const { errorCopy, groupsCopy, errorMessage } = useLocalizedCopy();
  const isOwner = group.my_role === "owner";
  const [showAvatar, setShowAvatar] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(group.name);
  const [identifier, setIdentifier] = useState("");
  const [inviteMsg, setInviteMsg] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  // Inline confirmations (no browser prompt boxes - mirrors the /profile
  // personal-data forms). `confirmingDelete` gates the delete-group prompt;
  // `confirmingKickId` holds the member id whose kick prompt is open.
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [confirmingKickId, setConfirmingKickId] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);

  const handleRename = async (e) => {
    e.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await renameGroup(group.id, name.trim());
      setRenaming(false);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err, errorCopy.groups.renameFailed));
    } finally {
      setBusy(false);
    }
  };

  const handleInvite = async (e) => {
    e.preventDefault();
    if (!identifier.trim() || busy) return;
    setBusy(true);
    setError(null);
    setInviteMsg(null);
    try {
      const res = await inviteToGroup(group.id, identifier.trim());
      setIdentifier("");
      setInviteMsg(res?.detail || groupsCopy.inviteSuccess);
    } catch (err) {
      setError(errorMessage(err, errorCopy.groups.inviteFailed));
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    if (actionBusy) return;
    setActionBusy(true);
    setError(null);
    try {
      await deleteGroup(group.id);
      onDeleted(); // navigates away - this component unmounts on success.
    } catch (err) {
      setError(errorMessage(err, errorCopy.groups.deleteFailed));
      setConfirmingDelete(false);
      setActionBusy(false);
    }
  };

  const handleKick = async (userId) => {
    if (actionBusy) return;
    setActionBusy(true);
    setError(null);
    try {
      await kickMember(group.id, userId);
      setConfirmingKickId(null);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err, errorCopy.groups.kickFailed));
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {showAvatar && (
        <AvatarUploadDialog
          onClose={() => setShowAvatar(false)}
          currentAvatarUrl={group.avatar_url}
          onUploadBlob={(blob) => uploadGroupAvatar({ groupId: group.id, blob })}
          onRemove={() => removeGroupAvatar({ groupId: group.id })}
          onUploaded={() => onChanged()}
        />
      )}

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}

      {/* Header: avatar + name (+ owner controls) */}
      <section className="card-heritage-static space-y-4">
        <div className="flex items-center gap-4">
          <GroupAvatar url={group.avatar_url} name={group.name} size={72} />
          <div className="min-w-0 flex-1">
            {renaming ? (
              <form onSubmit={handleRename} className="flex gap-2">
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  maxLength={128}
                  className="min-w-0 flex-1 rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                />
                <Button variant="default" size="sm" type="submit" disabled={busy || !name.trim()}>
                  {groupsCopy.renameSubmit}
                </Button>
              </form>
            ) : (
              <h2 className="truncate font-display text-xl font-bold text-foreground">{group.name}</h2>
            )}
            <p className="mt-1 text-sm text-muted-foreground">
              {groupsCopy.membersCount(group.member_count)} · {groupsCopy.pointsLabel}:{" "}
              <span className="font-semibold tabular-nums text-foreground">
                {(group.total_points ?? 0).toLocaleString()}
              </span>{" "}
              · {groupsCopy.rank(group.rank)}
            </p>
          </div>
        </div>

        {isOwner && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => setShowAvatar(true)} className="gap-1.5">
              <Pencil size={14} /> {groupsCopy.changeAvatar}
            </Button>
            <Button variant="outline" size="sm" onClick={() => setRenaming((v) => !v)} className="gap-1.5">
              <Pencil size={14} /> {groupsCopy.rename}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirmingDelete(true)}
              className="gap-1.5 text-destructive hover:text-destructive"
            >
              <Trash2 size={14} /> {groupsCopy.delete}
            </Button>
          </div>
        )}

        {isOwner && confirmingDelete && (
          <div className="space-y-3 rounded-lg border border-destructive/30 bg-destructive/5 p-4">
            <p className="text-sm text-foreground">{groupsCopy.deleteConfirm}</p>
            <div className="flex justify-end gap-2">
              <Button
                variant="outline"
                size="sm"
                type="button"
                onClick={() => setConfirmingDelete(false)}
                disabled={actionBusy}
              >
                {groupsCopy.cancel}
              </Button>
              <Button variant="destructive" size="sm" type="button" onClick={handleDelete} disabled={actionBusy}>
                {groupsCopy.delete}
              </Button>
            </div>
          </div>
        )}

        {isOwner && (
          <div className="border-t border-border pt-4">
            <p className="mb-2 text-sm font-medium text-foreground">{groupsCopy.inviteHeading}</p>
            <form onSubmit={handleInvite} className="flex gap-2">
              <input
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder={groupsCopy.invitePlaceholder}
                className="min-w-0 flex-1 rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              />
              <Button variant="default" size="sm" type="submit" disabled={busy || !identifier.trim()} className="gap-1.5">
                <Send size={14} /> {groupsCopy.invite}
              </Button>
            </form>
            {inviteMsg && <p className="mt-2 text-sm text-green-700">{inviteMsg}</p>}
          </div>
        )}
      </section>

      {/* Members */}
      <section className="card-heritage-static space-y-3">
        <h3 className="font-display text-base font-bold text-foreground">{groupsCopy.members}</h3>
        <ul className="space-y-2">
          {group.members.map((m) => (
            <li key={m.id} className="rounded-lg bg-secondary/50">
              <div className="flex items-center gap-3 px-4 py-3">
                <Link
                  href={`/u/${encodeURIComponent(m.username)}`}
                  className="flex min-w-0 flex-1 items-center gap-3 hover:underline"
                >
                  <GroupAvatar url={m.avatar_url} name={m.username} size={36} />
                  <span className="min-w-0 truncate text-sm font-medium text-foreground">{m.username}</span>
                </Link>
                <span className="text-xs text-muted-foreground">{groupsCopy.roles[m.role]}</span>
                {isOwner && m.role !== "owner" && confirmingKickId !== m.id && (
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setConfirmingKickId(m.id)}
                    aria-label={groupsCopy.kick}
                    title={groupsCopy.kick}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <UserMinus size={16} />
                  </Button>
                )}
              </div>
              {confirmingKickId === m.id && (
                <div className="space-y-3 rounded-b-lg border-t border-destructive/30 bg-destructive/5 px-4 py-3">
                  <p className="text-sm text-foreground">{groupsCopy.kickConfirm(m.username)}</p>
                  <div className="flex justify-end gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      type="button"
                      onClick={() => setConfirmingKickId(null)}
                      disabled={actionBusy}
                    >
                      {groupsCopy.cancel}
                    </Button>
                    <Button
                      variant="destructive"
                      size="sm"
                      type="button"
                      onClick={() => handleKick(m.id)}
                      disabled={actionBusy}
                    >
                      {groupsCopy.kick}
                    </Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
