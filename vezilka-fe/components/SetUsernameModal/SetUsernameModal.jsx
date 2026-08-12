"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { User } from "lucide-react";
import changeUsername from "@/lib/changeUsername";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";

import FieldRules from "@/components/ui/FieldRules";
import { useScrollLock } from "@/lib/useScrollLock";

export default function SetUsernameModal() {
  const { errorCopy, setUsernameCopy, usernameRules, errorMessage } = useLocalizedCopy();
  useScrollLock();
  const router = useRouter();
  const { user, accessToken, updateUser } = useAuth();
  const [username, setUsername] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    const trimmed = username.trim();
    if (!trimmed) { setError(errorCopy.auth.usernameEmpty); return; }
    setSubmitting(true);
    try {
      const data = await changeUsername({ newUsername: trimmed, accessToken, userId: user.id });
      updateUser({ username: data.username ?? trimmed });
      router.push("/");
    } catch (err) {
      // changeUsername throws the BE's per-field message directly (via
      // getErrorMessage), e.g. „Корисничкото име мора да има најмалку 3 знаци."
      setError(errorMessage(err, setUsernameCopy.saveUsernameFailed));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-foreground/40 p-4" role="dialog" aria-modal="true" aria-labelledby="set-username-title">
      <div className="w-full max-w-md rounded-xl bg-card p-6 shadow-lg space-y-5">
        <div className="flex items-center gap-2">
          <User size={16} className="text-muted-foreground" />
          <h2 id="set-username-title" className="font-display text-base font-bold text-foreground">{setUsernameCopy.title}</h2>
        </div>

        <p className="text-sm text-muted-foreground">
          {setUsernameCopy.intro}
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
          <div className="space-y-1.5">
            <label htmlFor="set-username-input" className="text-xs font-medium text-foreground">{setUsernameCopy.label}</label>
            <input
              id="set-username-input"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={setUsernameCopy.placeholder}
              required
              autoFocus
              disabled={submitting}
              autoComplete="username"
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            />
            <FieldRules rules={usernameRules} />
          </div>
          <Button variant="default" className="w-full" type="submit" disabled={submitting || !username.trim()}>
            {submitting ? setUsernameCopy.submitting : setUsernameCopy.submit}
          </Button>
        </form>
      </div>
    </div>
  );
}
