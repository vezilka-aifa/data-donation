"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import Image from "next/image";
import Link from "next/link";
import { useState, useEffect, useRef } from "react";
import { Eye, EyeOff, Trophy, BarChart3, Check, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { GoogleSignInButton } from "@/components/AuthComponents/GoogleSignInButton";
import { FacebookSignInButton } from "@/components/AuthComponents/FacebookSignInButton";
import { Button } from "@/components/ui/button";
import LegalAcceptModal from "@/components/LegalAcceptModal/LegalAcceptModal";
import Recaptcha from "@/components/ui/recaptcha";
import { isRecaptchaEnabled } from "@/lib/recaptcha";

import FieldRules from "@/components/ui/FieldRules";
import { postAuthPath } from "@/lib/postAuthRedirect";

export default function RegisterForm() {
  const { authSharedCopy, errorCopy, passwordRules, registerCopy, usernameRules, errorMessage } = useLocalizedCopy();
  const benefits = [
    { icon: Trophy, text: registerCopy.benefits[0] },
    { icon: BarChart3, text: registerCopy.benefits[1] },
  ];
  const { register, loginWithGoogle, loginWithFacebook } = useAuth();
  const [error, setError] = useState(null);
  const [showPass, setShowPass] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // Terms + Privacy are each accepted explicitly via a full-text modal (not a
  // checkbox), so we can show the user saw the document. `openLegal` holds
  // which modal is open; `legalError` surfaces the requirement inline.
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [privacyAccepted, setPrivacyAccepted] = useState(false);
  const [openLegal, setOpenLegal] = useState(null); // null | "terms" | "privacy"
  const [legalError, setLegalError] = useState(false);
  const [captchaToken, setCaptchaToken] = useState(null);
  const recaptchaRef = useRef(null);
  const router = useRouter();

  useEffect(() => {
    if (error) {
      const timer = setTimeout(() => setError(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [error]);

  const onSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;
    // Front-end gate: email/password signups must explicitly accept BOTH the
    // Terms of Use and the Privacy Policy (via the modals) before we issue the
    // request. Social signups (Google/Facebook below) are intentionally exempt.
    if (!termsAccepted || !privacyAccepted) {
      setError(registerCopy.legal.required);
      setLegalError(true);
      return;
    }
    setIsSubmitting(true);
    try {
      const username = e.target.username.value;
      const email = e.target.email.value;
      const password = e.target.password.value;
      const confirmPassword = e.target.confirmPassword.value;
      const firstName = e.target.firstName.value;
      const lastName = e.target.lastName.value;
      const result = await register({
        username,
        first_name: firstName,
        last_name: lastName,
        email,
        password,
        password_confirm: confirmPassword,
        terms_accepted: termsAccepted,
        privacy_accepted: privacyAccepted,
        recaptcha_token: captchaToken,
      });
      const targetEmail = result?.email || email;
      router.push(`/check-your-email?email=${encodeURIComponent(targetEmail)}`);
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.registrationFailed));
      setIsSubmitting(false);
      recaptchaRef.current?.reset();
    }
  };

  const handleGoogleCredential = async (credential, nonce) => {
    try {
      setError(null);
      const user = await loginWithGoogle(credential, nonce);
      // New users route to /complete-signup for onboarding (which folds in
      // email setup for the Google-no-email case); returning users go home.
      const hasName = user && (user.username ?? user.user_name ?? "").toString().trim() !== "";
      if (user && (!user.onboarding_completed_at || hasName)) {
        router.push(postAuthPath(user));
      }
    } catch (err) {
      setError(errorMessage(err, registerCopy.errors.googleFailed));
    }
  };

  const handleFacebookAccessToken = async (fbAccessToken) => {
    try {
      setError(null);
      const user = await loginWithFacebook(fbAccessToken);
      router.push(postAuthPath(user));
    } catch (err) {
      setError(errorMessage(err, registerCopy.errors.facebookFailed));
    }
  };

  return (
    <section className="py-16">
      <div className="container flex justify-center">
        <div className="w-full max-w-lg">
          {error && (
            <div className="mb-4 rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
              {error}
            </div>
          )}

          <div className="text-center mb-8">
            <Image src="/images/vezilka-logo-v2.png" alt={authSharedCopy.logoAlt} width={64} height={64} className="mx-auto mb-4" />
            <h1 className="font-display text-2xl font-bold text-foreground">{registerCopy.title}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{registerCopy.subtitle}</p>
          </div>

          <div className="card-heritage-static">
            <div className="mb-6 grid grid-cols-2 gap-3">
              {benefits.map((b) => (
                <div key={b.text} className="flex items-center gap-2 rounded-lg bg-secondary p-3">
                  <b.icon size={16} className="text-primary shrink-0" />
                  <span className="text-xs text-foreground">{b.text}</span>
                </div>
              ))}
            </div>

            {/* Social sign-up first; the legal notice sits with it because
                social signups skip the explicit terms checkbox in the form. */}
            <p className="mb-4 text-center text-xs text-muted-foreground">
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

            <div className="space-y-2">
              <GoogleSignInButton
                label={registerCopy.google}
                onCredential={handleGoogleCredential}
                onError={(msg) => setError(msg || registerCopy.errors.googleFailed)}
              />
              <FacebookSignInButton
                label={registerCopy.facebook}
                onAccessToken={handleFacebookAccessToken}
                onError={(msg) => setError(msg || registerCopy.errors.facebookFailed)}
              />
            </div>

            <div className="my-6 flex items-center gap-3" aria-hidden="true">
              <div className="h-px flex-1 bg-border" />
              <span className="text-xs uppercase tracking-wider text-muted-foreground">{authSharedCopy.or}</span>
              <div className="h-px flex-1 bg-border" />
            </div>

            <form className="space-y-4" onSubmit={onSubmit}>
              <div>
                <label htmlFor="email" className="mb-1.5 block text-sm font-medium text-foreground">{authSharedCopy.emailLabel}</label>
                <input id="email" name="email" type="email" required className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring" placeholder={authSharedCopy.emailPlaceholder} />
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <label htmlFor="firstName" className="mb-1.5 block text-sm font-medium text-foreground">{registerCopy.firstNameLabel}</label>
                  <input id="firstName" name="firstName" type="text" required className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring" placeholder={registerCopy.firstNamePlaceholder} />
                </div>
                <div>
                  <label htmlFor="lastName" className="mb-1.5 block text-sm font-medium text-foreground">{registerCopy.lastNameLabel}</label>
                  <input id="lastName" name="lastName" type="text" required className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring" placeholder={registerCopy.lastNamePlaceholder} />
                </div>
              </div>
              <div>
                <label htmlFor="username" className="mb-1.5 block text-sm font-medium text-foreground">{registerCopy.usernameLabel}</label>
                <input id="username" name="username" type="text" required className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring" placeholder={registerCopy.usernamePlaceholder} />
                <FieldRules rules={usernameRules} />
              </div>
              <div>
                <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-foreground">{registerCopy.passwordLabel}</label>
                <div className="relative">
                  <input id="password" name="password" type={showPass ? "text" : "password"} required className="w-full rounded-lg border border-input bg-background px-4 py-2.5 pr-10 text-foreground focus:outline-none focus:ring-2 focus:ring-ring" placeholder={registerCopy.passwordPlaceholder} />
                  <button type="button" className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground" onClick={() => setShowPass(!showPass)}>
                    {showPass ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
                <FieldRules rules={passwordRules} />
              </div>
              <div>
                <label htmlFor="confirmPassword" className="mb-1.5 block text-sm font-medium text-foreground">{registerCopy.confirmPasswordLabel}</label>
                <input id="confirmPassword" name="confirmPassword" type="password" required className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring" placeholder={registerCopy.confirmPasswordPlaceholder} />
              </div>
              <div className={`space-y-3 rounded-lg border p-3 ${legalError ? "border-destructive" : "border-border"}`}>
                <p className="text-sm text-muted-foreground">{registerCopy.legal.intro}</p>
                {[
                  ["terms", registerCopy.legal.termsCta, termsAccepted, setTermsAccepted],
                  ["privacy", registerCopy.legal.privacyCta, privacyAccepted, setPrivacyAccepted],
                ].map(([kind, label, accepted, setAccepted]) => {
                  // The checkbox opens the document modal and shows a loading
                  // spinner until the user accepts (→ checked) or denies (→
                  // stays unchecked). Ticking is only possible via the modal;
                  // clicking an already-checked box un-accepts directly.
                  const loading = openLegal === kind;
                  return (
                    <div key={kind} className="flex items-start gap-2 text-sm">
                      <button
                        type="button"
                        role="checkbox"
                        aria-checked={accepted}
                        aria-busy={loading}
                        disabled={loading}
                        onClick={() => (accepted ? setAccepted(false) : setOpenLegal(kind))}
                        className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border transition-colors ${
                          accepted
                            ? "border-primary bg-primary text-primary-foreground"
                            : "border-input bg-background hover:border-primary"
                        } ${legalError && !accepted ? "ring-2 ring-destructive" : ""}`}
                      >
                        {loading ? (
                          <Loader2 size={14} className="animate-spin text-muted-foreground" />
                        ) : accepted ? (
                          <Check size={14} />
                        ) : null}
                      </button>
                      <button
                        type="button"
                        onClick={() => !accepted && !loading && setOpenLegal(kind)}
                        className="text-left text-foreground hover:text-primary"
                      >
                        {label}
                      </button>
                    </div>
                  );
                })}
              </div>
              {legalError && (
                <p role="alert" className="-mt-2 text-sm text-destructive">
                  {registerCopy.legal.required}
                </p>
              )}
              <Recaptcha ref={recaptchaRef} onChange={setCaptchaToken} />
              <Button
                variant="default"
                className="w-full"
                type="submit"
                disabled={
                  isSubmitting ||
                  !termsAccepted ||
                  !privacyAccepted ||
                  (isRecaptchaEnabled() && !captchaToken)
                }
              >
                {isSubmitting ? registerCopy.submitting : registerCopy.submit}
              </Button>
            </form>

            {openLegal && (
              <LegalAcceptModal
                kind={openLegal}
                onClose={() => setOpenLegal(null)}
                onAccept={() => {
                  if (openLegal === "terms") setTermsAccepted(true);
                  else setPrivacyAccepted(true);
                  setOpenLegal(null);
                  setLegalError(false);
                }}
              />
            )}

            <div className="mt-4 text-center text-sm text-muted-foreground">
              {registerCopy.haveAccount}{" "}
              <Link href="/login" className="text-primary font-medium hover:underline">{registerCopy.loginLink}</Link>
            </div>
            <div className="mt-3 text-center">
              <Link href="/contribute" className="text-xs text-muted-foreground hover:text-primary transition-colors">
                {registerCopy.anonymous}
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
