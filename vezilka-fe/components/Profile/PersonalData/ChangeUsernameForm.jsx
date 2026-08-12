'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import changeUsername from "@/lib/changeUsername";

import FieldRules from "@/components/ui/FieldRules";

// Inline (no modal) username change. Mirrors ChangeUsernameDialog's logic:
// updates the username in AuthContext, no logout.
export default function ChangeUsernameForm({ onClose }) {
  const { accountDialogsCopy, errorCopy, usernameRules, errorMessage } = useLocalizedCopy();
  const { user, accessToken, updateUser } = useAuth();
  const [username, setUsername] = useState(user?.username ?? "");
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (!username.trim()) {
      setError(errorCopy.auth.usernameEmpty);
      return;
    }
    setSubmitting(true);
    try {
      const data = await changeUsername({ newUsername: username, accessToken, userId: user.id });
      updateUser({ username: data.username });
      setSuccess(true);
      setTimeout(() => onClose?.(), 1200);
    } catch (err) {
      console.warn("[change-username] failed:", err);
      setError(errorMessage(err, errorCopy.auth.changeUsernameFailed));
    } finally {
      setSubmitting(false);
    }
  };

  if (success) {
    return (
      <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
        {accountDialogsCopy.changeUsername.success}
      </p>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3 rounded-lg border border-border bg-background p-4">
      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-foreground">{accountDialogsCopy.changeUsername.newUsernameLabel}</label>
        <input
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
          className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        />
        <FieldRules rules={usernameRules} />
      </div>
      <div className="flex justify-end gap-2">
        <Button variant="outline" size="sm" type="button" onClick={onClose}>{accountDialogsCopy.cancel}</Button>
        <Button variant="default" size="sm" type="submit" disabled={submitting}>{accountDialogsCopy.save}</Button>
      </div>
    </form>
  );
}
