'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import Link from "next/link";
import { Pencil, Trash2, UserMinus, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import GroupAvatar from "../Groups/GroupAvatar";
import AvatarUploadDialog from "../AvatarUploadDialog/AvatarUploadDialog";
import {
  renameOrganization,
  deleteOrganization,
  inviteToOrganization,
  kickMember,
} from "@/lib/organizations";
import { uploadOrganizationAvatar, removeOrganizationAvatar } from "@/lib/organizationAvatar";

export default function OrganizationInfo({ organization, onChanged, onDeleted }) {
  const { errorCopy, organizationsCopy, errorMessage } = useLocalizedCopy();
  const isOwner = organization.my_role === "owner";
  const [showAvatar, setShowAvatar] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(organization.name);
  const [identifier, setIdentifier] = useState("");
  const [inviteMsg, setInviteMsg] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  // Inline confirmations (no browser prompt boxes - mirrors the /profile
  // personal-data forms). `confirmingDelete` gates the delete-organization
  // prompt; `confirmingKickId` holds the member id whose kick prompt is open.
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [confirmingKickId, setConfirmingKickId] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);

  const handleRename = async (e) => {
    e.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await renameOrganization(organization.id, name.trim());
      setRenaming(false);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err, errorCopy.organizations.renameFailed));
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
      const res = await inviteToOrganization(organization.id, identifier.trim());
      setIdentifier("");
      setInviteMsg(res?.detail || organizationsCopy.inviteSuccess);
    } catch (err) {
      setError(errorMessage(err, errorCopy.organizations.inviteFailed));
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    if (actionBusy) return;
    setActionBusy(true);
    setError(null);
    try {
      await deleteOrganization(organization.id);
      onDeleted(); // navigates away - this component unmounts on success.
    } catch (err) {
      setError(errorMessage(err, errorCopy.organizations.deleteFailed));
      setConfirmingDelete(false);
      setActionBusy(false);
    }
  };

  const handleKick = async (userId) => {
    if (actionBusy) return;
    setActionBusy(true);
    setError(null);
    try {
      await kickMember(organization.id, userId);
      setConfirmingKickId(null);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err, errorCopy.organizations.kickFailed));
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {showAvatar && (
        <AvatarUploadDialog
          onClose={() => setShowAvatar(false)}
          currentAvatarUrl={organization.avatar_url}
          onUploadBlob={(blob) => uploadOrganizationAvatar({ organizationId: organization.id, blob })}
          onRemove={() => removeOrganizationAvatar({ organizationId: organization.id })}
          onUploaded={() => onChanged()}
        />
      )}

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}

      {/* Header: avatar + name (+ owner controls) */}
      <section className="card-heritage-static space-y-4">
        <div className="flex items-center gap-4">
          <GroupAvatar url={organization.avatar_url} name={organization.name} size={72} />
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
                  {organizationsCopy.renameSubmit}
                </Button>
              </form>
            ) : (
              <h2 className="truncate font-display text-xl font-bold text-foreground">{organization.name}</h2>
            )}
            <p className="mt-1 text-sm text-muted-foreground">
              {organizationsCopy.membersCount(organization.member_count)} · {organizationsCopy.pointsLabel}:{" "}
              <span className="font-semibold tabular-nums text-foreground">
                {(organization.total_points ?? 0).toLocaleString()}
              </span>{" "}
              · {organizationsCopy.rank(organization.rank)}
            </p>
          </div>
        </div>

        {isOwner && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => setShowAvatar(true)} className="gap-1.5">
              <Pencil size={14} /> {organizationsCopy.changeAvatar}
            </Button>
            <Button variant="outline" size="sm" onClick={() => setRenaming((v) => !v)} className="gap-1.5">
              <Pencil size={14} /> {organizationsCopy.rename}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirmingDelete(true)}
              className="gap-1.5 text-destructive hover:text-destructive"
            >
              <Trash2 size={14} /> {organizationsCopy.delete}
            </Button>
          </div>
        )}

        {isOwner && confirmingDelete && (
          <div className="space-y-3 rounded-lg border border-destructive/30 bg-destructive/5 p-4">
            <p className="text-sm text-foreground">{organizationsCopy.deleteConfirm}</p>
            <div className="flex justify-end gap-2">
              <Button
                variant="outline"
                size="sm"
                type="button"
                onClick={() => setConfirmingDelete(false)}
                disabled={actionBusy}
              >
                {organizationsCopy.cancel}
              </Button>
              <Button variant="destructive" size="sm" type="button" onClick={handleDelete} disabled={actionBusy}>
                {organizationsCopy.delete}
              </Button>
            </div>
          </div>
        )}

        {isOwner && (
          <div className="border-t border-border pt-4">
            <p className="mb-2 text-sm font-medium text-foreground">{organizationsCopy.inviteHeading}</p>
            <form onSubmit={handleInvite} className="flex gap-2">
              <input
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder={organizationsCopy.invitePlaceholder}
                className="min-w-0 flex-1 rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              />
              <Button variant="default" size="sm" type="submit" disabled={busy || !identifier.trim()} className="gap-1.5">
                <Send size={14} /> {organizationsCopy.invite}
              </Button>
            </form>
            {inviteMsg && <p className="mt-2 text-sm text-green-700">{inviteMsg}</p>}
          </div>
        )}
      </section>

      {/* Members */}
      <section className="card-heritage-static space-y-3">
        <h3 className="font-display text-base font-bold text-foreground">{organizationsCopy.members}</h3>
        <ul className="space-y-2">
          {organization.members.map((m) => (
            <li key={m.id} className="rounded-lg bg-secondary/50">
              <div className="flex items-center gap-3 px-4 py-3">
                <Link
                  href={`/u/${encodeURIComponent(m.username)}`}
                  className="flex min-w-0 flex-1 items-center gap-3 hover:underline"
                >
                  <GroupAvatar url={m.avatar_url} name={m.username} size={36} />
                  <span className="min-w-0 truncate text-sm font-medium text-foreground">{m.username}</span>
                </Link>
                <span className="text-xs text-muted-foreground">{organizationsCopy.roles[m.role]}</span>
                {isOwner && m.role !== "owner" && confirmingKickId !== m.id && (
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setConfirmingKickId(m.id)}
                    aria-label={organizationsCopy.kick}
                    title={organizationsCopy.kick}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <UserMinus size={16} />
                  </Button>
                )}
              </div>
              {confirmingKickId === m.id && (
                <div className="space-y-3 rounded-b-lg border-t border-destructive/30 bg-destructive/5 px-4 py-3">
                  <p className="text-sm text-foreground">{organizationsCopy.kickConfirm(m.username)}</p>
                  <div className="flex justify-end gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      type="button"
                      onClick={() => setConfirmingKickId(null)}
                      disabled={actionBusy}
                    >
                      {organizationsCopy.cancel}
                    </Button>
                    <Button
                      variant="destructive"
                      size="sm"
                      type="button"
                      onClick={() => handleKick(m.id)}
                      disabled={actionBusy}
                    >
                      {organizationsCopy.kick}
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
