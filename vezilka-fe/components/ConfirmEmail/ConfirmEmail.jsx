"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, CheckCircle, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";

const STATE = {
  IDLE: "idle",
  WORKING: "working",
  SUCCESS: "success",
  ERROR: "error",
};

const normalize = (value) =>
  (value || "")
    .replace(/\s+/g, "")
    .replace(/^3D/, "")
    .replace(/^=/, "");

export default function ConfirmEmail() {
  const { authSharedCopy, confirmEmailCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const searchParams = useSearchParams();
  const router = useRouter();
  const { confirmEmail, resendConfirmation } = useAuth();
  const [state, setState] = useState(STATE.WORKING);
  const [error, setError] = useState(null);
  const [resendStatus, setResendStatus] = useState(null);
  const ranRef = useRef(false);

  const uid = normalize(searchParams.get("uid") || "");
  const token = normalize(
    searchParams.get("token") || searchParams.get("amp;token") || ""
  );

  useEffect(() => {
    if (ranRef.current) return;
    ranRef.current = true;
    if (!uid || !token) {
      setState(STATE.ERROR);
      setError(confirmEmailCopy.incompleteLink);
      return;
    }

    (async () => {
      try {
        await confirmEmail({ uid, token });
        setState(STATE.SUCCESS);
      } catch (err) {
        setState(STATE.ERROR);
        setError(errorMessage(err, errorCopy.auth.confirmLinkInvalid));
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // #146 - auto-redirect to home after the success state lands.
  // Previously this was a `setTimeout` inside the confirm-effect with
  // no cleanup, which left a dangling timer if the user navigated
  // away ("Back to login") during the 1.5s delay - the stale timer
  // would fire and yank them off the login page. Split into its own
  // effect keyed on `state` so the cleanup actually fires on unmount /
  // state change.
  useEffect(() => {
    if (state !== STATE.SUCCESS) return undefined;
    const t = setTimeout(() => router.push("/"), 1500);
    return () => clearTimeout(t);
  }, [state, router]);

  const handleResend = async (e) => {
    e.preventDefault();
    const email = e.target.email.value.trim();
    if (!email) return;
    try {
      await resendConfirmation(email);
      setResendStatus(confirmEmailCopy.resendSuccess);
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.resendFailed));
    }
  };

  return (
    <section className="py-16">
      <div className="container flex justify-center">
        <div className="w-full max-w-md">
          <div className="text-center mb-8">
            <Image
              src="/images/vezilka-logo-v2.png"
              alt={authSharedCopy.logoAlt}
              width={64}
              height={64}
              className="mx-auto mb-4"
            />
            <h1 className="font-display text-2xl font-bold text-foreground">
              {confirmEmailCopy.title}
            </h1>
          </div>

          <div className="card-heritage-static text-center">
            {state === STATE.WORKING && (
              <p className="text-sm text-muted-foreground">
                {confirmEmailCopy.working}
              </p>
            )}

            {state === STATE.SUCCESS && (
              <>
                <CheckCircle className="mx-auto mb-4 text-primary" size={48} />
                <h2 className="font-display text-lg font-semibold text-foreground">
                  {confirmEmailCopy.successTitle}
                </h2>
                <p className="mt-2 text-sm text-muted-foreground">
                  {confirmEmailCopy.successBody}
                </p>
              </>
            )}

            {state === STATE.ERROR && (
              <>
                <XCircle
                  className="mx-auto mb-4 text-destructive"
                  size={48}
                />
                <h2 className="font-display text-lg font-semibold text-foreground">
                  {confirmEmailCopy.errorTitle}
                </h2>
                <p className="mt-2 text-sm text-muted-foreground">
                  {error}
                </p>

                <form
                  onSubmit={handleResend}
                  className="mt-6 space-y-3 text-left"
                >
                  <label
                    htmlFor="email"
                    className="block text-sm font-medium text-foreground"
                  >
                    {confirmEmailCopy.resendLabel}
                  </label>
                  <input
                    id="email"
                    name="email"
                    type="email"
                    required
                    className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    placeholder={authSharedCopy.emailPlaceholder}
                  />
                  <Button type="submit" variant="default" className="w-full">
                    {confirmEmailCopy.resendSubmit}
                  </Button>
                  {resendStatus && (
                    <p className="text-xs text-muted-foreground">
                      {resendStatus}
                    </p>
                  )}
                </form>
              </>
            )}

            <div className="mt-6 text-center">
              <Link
                href="/login"
                className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
              >
                <ArrowLeft size={14} /> {authSharedCopy.backToLogin}
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
