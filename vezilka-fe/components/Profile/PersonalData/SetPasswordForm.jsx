'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import setPasswordRequest from "@/lib/setPassword";

import FieldRules from "@/components/ui/FieldRules";

// Inline (no modal) first-password set for an OAuth-only account. Mirrors
// SetPasswordDialog: refreshUser on success (so the button flips to „Промени
// лозинка"), NO logout.
export default function SetPasswordForm({ onClose }) {
  const { accountDialogsCopy, errorCopy, passwordRules, errorMessage } = useLocalizedCopy();
  const { accessToken, refreshUser } = useAuth();
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError(errorCopy.auth.passwordsMismatch);
      return;
    }
    setSubmitting(true);
    try {
      await setPasswordRequest({ newPassword, confirmPassword, accessToken });
      setSuccess(true);
      await refreshUser();
      setTimeout(() => onClose?.(), 1500);
    } catch (err) {
      if (err.code === "email_required_for_password") {
        setError(accountDialogsCopy.setPassword.errors.emailRequired);
      } else if (err.code === "password_already_set") {
        setError(accountDialogsCopy.setPassword.errors.alreadySet);
      } else {
        setError(errorMessage(err, accountDialogsCopy.setPassword.errors.generic));
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (success) {
    return (
      <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
        {accountDialogsCopy.setPassword.success}
      </p>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3 rounded-lg border border-border bg-background p-4">
      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
      <p className="text-xs text-muted-foreground">{accountDialogsCopy.setPassword.intro}</p>
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-foreground">{accountDialogsCopy.setPassword.newPasswordLabel}</label>
        <input
          type="password"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          required
          className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        />
        <FieldRules rules={passwordRules} />
      </div>
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-foreground">{accountDialogsCopy.setPassword.confirmPasswordLabel}</label>
        <input
          type="password"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          required
          className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>
      <div className="flex justify-end gap-2">
        <Button variant="outline" size="sm" type="button" onClick={onClose}>{accountDialogsCopy.cancel}</Button>
        <Button variant="default" size="sm" type="submit" disabled={submitting}>{accountDialogsCopy.save}</Button>
      </div>
    </form>
  );
}
