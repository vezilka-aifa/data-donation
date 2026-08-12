'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import changePassword from "@/lib/changePassword";

import FieldRules from "@/components/ui/FieldRules";

// Inline (no modal) password change. Mirrors ChangePasswordDialog: on success
// it LOGS OUT and redirects to /login (changing your secret is a security event).
export default function ChangePasswordForm({ onClose }) {
  const { accountDialogsCopy, errorCopy, passwordRules, errorMessage } = useLocalizedCopy();
  const router = useRouter();
  const { accessToken, logout } = useAuth();
  const [oldPassword, setOldPassword] = useState("");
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
      await changePassword({ newPassword, confirmPassword, oldPassword, accessToken });
      setSuccess(true);
      setTimeout(() => {
        logout();
        router.push("/login");
      }, 1500);
    } catch (err) {
      console.warn("[change-password] failed:", err);
      setError(errorMessage(err, errorCopy.auth.changePasswordFailed));
      setSubmitting(false);
    }
  };

  if (success) {
    return (
      <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
        {accountDialogsCopy.changePassword.success}
      </p>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3 rounded-lg border border-border bg-background p-4">
      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-foreground">{accountDialogsCopy.changePassword.oldPasswordLabel}</label>
        <input
          type="password"
          value={oldPassword}
          onChange={(e) => setOldPassword(e.target.value)}
          required
          className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-foreground">{accountDialogsCopy.changePassword.newPasswordLabel}</label>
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
        <label className="text-xs font-medium text-foreground">{accountDialogsCopy.changePassword.confirmPasswordLabel}</label>
        <input
          type="password"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          required
          className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>
      <p className="text-xs text-muted-foreground">{accountDialogsCopy.changePassword.logoutNote}</p>
      <div className="flex justify-end gap-2">
        <Button variant="outline" size="sm" type="button" onClick={onClose}>{accountDialogsCopy.cancel}</Button>
        <Button variant="default" size="sm" type="submit" disabled={submitting}>{accountDialogsCopy.save}</Button>
      </div>
    </form>
  );
}
