"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import Image from "next/image";
import Link from "next/link";
import { useState, useEffect, useRef } from "react";
import { Eye, EyeOff, MailCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { GoogleSignInButton } from "../AuthComponents/GoogleSignInButton";
import { FacebookSignInButton } from "../AuthComponents/FacebookSignInButton";
import { Button } from "@/components/ui/button";
import Recaptcha from "@/components/ui/recaptcha";
import { isRecaptchaEnabled } from "@/lib/recaptcha";

import { postAuthPath } from "@/lib/postAuthRedirect";

export default function LoginForm() {
  const { authSharedCopy, errorCopy, loginCopy, errorMessage } = useLocalizedCopy();
  const { login, loginWithGoogle, loginWithFacebook, resendConfirmation } = useAuth();
  const [error, setError] = useState(null);
  const [pendingEmail, setPendingEmail] = useState(null);
  const [resendStatus, setResendStatus] = useState(null);
  const [showPass, setShowPass] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [captchaToken, setCaptchaToken] = useState(null);
  const recaptchaRef = useRef(null);
  const router = useRouter();

  useEffect(() => {
    if (error) {
      const timer = setTimeout(() => setError(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [error]);

  useEffect(() => {
    if (resendStatus) {
      const timer = setTimeout(() => setResendStatus(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [resendStatus]);

  const onSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;
    setIsSubmitting(true);
    const email = e.target.email.value;
    const password = e.target.password.value;
    setPendingEmail(null);
    try {
      const user = await login(email, password, captchaToken);
      router.push(postAuthPath(user));
    } catch (err) {
      if (err?.code === "email_not_confirmed") {
        // #149: only echo the BE-returned email if it matches what the
        // user typed (case-insensitive, trimmed). Today the BE only
        // echoes the caller's own input, but the defensive check costs
        // nothing and shuts the door on a confused-deputy regression
        // where a future BE change accidentally surfaces a different
        // account's email. If the echo doesn't match, fall back to
        // re-using what the user typed - never render an untrusted
        // value from the response.
        const echoed = String(err.email || "").toLowerCase().trim();
        const typed = String(email || "").toLowerCase().trim();
        setPendingEmail(echoed && echoed === typed ? typed : typed || null);
        // Always show our Macedonian copy, keyed off err.code - never echo
        // the BE's raw `detail` (simplejwt's default invalid-credentials
        // string is English, as are the LOGIN_* detail constants).
        setError(loginCopy.errors.emailNotConfirmed);
      } else if (err?.code === "account_disabled") {
        setError(loginCopy.errors.accountDisabled);
      } else {
        setError(loginCopy.errors.invalidCredentials);
      }
    } finally {
      setIsSubmitting(false);
      recaptchaRef.current?.reset();
    }
  };

  const handleResendConfirmation = async () => {
    if (!pendingEmail) return;
    try {
      await resendConfirmation(pendingEmail);
      setResendStatus(authSharedCopy.resendSuccess);
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.resendFailed));
    }
  };

  const handleGoogleCredential = async (credential, nonce) => {
    try {
      setError(null);
      const user = await loginWithGoogle(credential, nonce);
      // New users (onboarding_completed_at == null) land on /complete-signup
      // for the onboarding step - which also folds in email setup for the
      // rare Google-no-email case (revoked email scope / hidden workspace
      // email), so they can add an email or skip with a recovery-risk note.
      const hasName = user && (user.username ?? user.user_name ?? "").toString().trim() !== "";
      if (user && (!user.onboarding_completed_at || hasName)) {
        router.push(postAuthPath(user));
      }
    } catch (err) {
      setError(errorMessage(err, loginCopy.errors.googleFailed));
    }
  };

  // New users route to /complete-signup for onboarding (which folds in email
  // setup for the FB-no-email case); returning users go home.
  const handleFacebookAccessToken = async (fbAccessToken) => {
    try {
      setError(null);
      const user = await loginWithFacebook(fbAccessToken);
      router.push(postAuthPath(user));
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.facebookLoginFailed));
    }
  };

  return (
    <section className="py-16">
      <div className="container flex justify-center">
        <div className="w-full max-w-md">
          {error && (
            <div className="mb-4 rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
              {error}
            </div>
          )}

          {pendingEmail && (
            <div className="mb-4 rounded-lg border border-primary/30 bg-primary/5 px-4 py-3 text-sm text-foreground">
              <div className="flex items-start gap-2">
                <MailCheck size={18} className="mt-0.5 shrink-0 text-primary" />
                <div className="flex-1">
                  <p>{loginCopy.pendingConfirmation(pendingEmail)}</p>
                  <button
                    type="button"
                    onClick={handleResendConfirmation}
                    className="mt-2 text-sm font-medium text-primary hover:underline"
                  >
                    {loginCopy.resendLink}
                  </button>
                  {resendStatus && (
                    <p className="mt-2 text-xs text-muted-foreground">{resendStatus}</p>
                  )}
                </div>
              </div>
            </div>
          )}

          <div className="text-center mb-8">
            <Image src="/images/vezilka-logo-v2.png" alt={authSharedCopy.logoAlt} width={64} height={64} className="mx-auto mb-4" />
            <h1 className="font-display text-2xl font-bold text-foreground">{loginCopy.title}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{loginCopy.subtitle}</p>
          </div>

          <div className="card-heritage-static">
            <form className="space-y-4" onSubmit={onSubmit}>
              <div>
                <label htmlFor="email" className="mb-1.5 block text-sm font-medium text-foreground">{authSharedCopy.emailLabel}</label>
                <input
                  id="email"
                  name="email"
                  type="email"
                  required
                  className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  placeholder={authSharedCopy.emailPlaceholder}
                />
              </div>
              <div>
                <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-foreground">{loginCopy.passwordLabel}</label>
                <div className="relative">
                  <input
                    id="password"
                    name="password"
                    type={showPass ? "text" : "password"}
                    required
                    className="w-full rounded-lg border border-input bg-background px-4 py-2.5 pr-10 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    placeholder={authSharedCopy.passwordPlaceholder}
                  />
                  <button
                    type="button"
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                    onClick={() => setShowPass(!showPass)}
                  >
                    {showPass ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>
              <div className="flex items-center justify-between">
                <label className="flex items-center gap-2 text-sm text-muted-foreground">
                  <input type="checkbox" className="rounded border-input" /> {loginCopy.rememberMe}
                </label>
                <Link href="/forgot-password" className="text-sm text-primary hover:underline">
                  {loginCopy.forgotPassword}
                </Link>
              </div>
              <Recaptcha ref={recaptchaRef} onChange={setCaptchaToken} />
              <Button
                variant="default"
                className="w-full"
                type="submit"
                disabled={isSubmitting || (isRecaptchaEnabled() && !captchaToken)}
              >
                {isSubmitting ? loginCopy.submitting : loginCopy.submit}
              </Button>
            </form>

            <div className="my-6 flex items-center gap-3" aria-hidden="true">
              <div className="h-px flex-1 bg-border" />
              <span className="text-xs uppercase tracking-wider text-muted-foreground">{authSharedCopy.or}</span>
              <div className="h-px flex-1 bg-border" />
            </div>

            <div className="space-y-2">
              <GoogleSignInButton
                label={loginCopy.google}
                onCredential={handleGoogleCredential}
                onError={(msg) => setError(msg || loginCopy.errors.googleFailed)}
              />
              <FacebookSignInButton
                label={loginCopy.facebook}
                onAccessToken={handleFacebookAccessToken}
                onError={(msg) => setError(msg || errorCopy.auth.facebookLoginFailed)}
              />
            </div>

            <p className="mt-3 text-center text-xs text-muted-foreground">
              {authSharedCopy.legalNotice.prefix}{" "}
              <Link href="/terms" className="underline hover:text-foreground">
                {authSharedCopy.legalNotice.terms}
              </Link>
              {" "}{authSharedCopy.legalNotice.and}{" "}
              <Link href="/privacy" className="underline hover:text-foreground">
                {authSharedCopy.legalNotice.privacy}
              </Link>
              .
            </p>

            <div className="mt-6 text-center text-sm text-muted-foreground">
              {loginCopy.noAccount}{" "}
              <Link href="/register" className="text-primary font-medium hover:underline">
                {loginCopy.registerLink}
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
