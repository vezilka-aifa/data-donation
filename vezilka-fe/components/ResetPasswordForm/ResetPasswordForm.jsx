"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, CheckCircle, Eye, EyeOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import Recaptcha from "@/components/ui/recaptcha";
import { isRecaptchaEnabled } from "@/lib/recaptcha";
import { confirmPasswordReset } from "@/lib/passwordReset";

import FieldRules from "@/components/ui/FieldRules";

export default function ResetPasswordForm() {
  const { authSharedCopy, errorCopy, passwordRules, resetPasswordCopy, errorMessage } = useLocalizedCopy();
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [captchaToken, setCaptchaToken] = useState(null);
  const recaptchaRef = useRef(null);
  const searchParams = useSearchParams();
  const router = useRouter();

  const normalizeUid = (value) =>
    (value || "")
      .replace(/\s+/g, "")
      .replace(/^3D/, "")
      .replace(/^=/, "")
      .replace(/=+/g, "");

  const normalizeToken = (value) =>
    (value || "")
      .replace(/\s+/g, "")
      .replace(/^3D/, "")
      .replace(/^=/, "");

  const uid = normalizeUid(searchParams.get("uid") || "");
  const token = normalizeToken(
    searchParams.get("token") || searchParams.get("amp;token") || ""
  );
  const hasResetParams = uid.trim() !== "" && token.trim() !== "";

  useEffect(() => {
    if (!error) return undefined;
    const timer = setTimeout(() => setError(null), 4000);
    return () => clearTimeout(timer);
  }, [error]);

  // #146 - auto-redirect to /login after the success state lands.
  // Pre-fix, this was a `setTimeout` fired inline at the end of
  // onSubmit with no cleanup; if the user clicked "Back to login"
  // during the 1.8s success-message delay, the stale timer would
  // re-fire `router.push("/login")` from wherever they'd ended up.
  // Split into its own effect with cleanup.
  useEffect(() => {
    if (!success) return undefined;
    const t = setTimeout(() => router.push("/login"), 1800);
    return () => clearTimeout(t);
  }, [success, router]);

  const onSubmit = async (e) => {
    e.preventDefault();
    if (!hasResetParams) {
      setError(resetPasswordCopy.missingParams);
      return;
    }

    const newPassword = e.target.newPassword.value;
    const confirmPassword = e.target.confirmPassword.value;
    setError(null);
    setIsSubmitting(true);

    try {
      await confirmPasswordReset({
        uid,
        token,
        newPassword,
        confirmPassword,
        recaptchaToken: captchaToken,
      });
      setSuccess(true);
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.resetLinkInvalid));
    } finally {
      setIsSubmitting(false);
      recaptchaRef.current?.reset();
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

          <div className="mb-8 text-center">
            <Image
              src="/images/vezilka-logo-v2.png"
              alt={authSharedCopy.logoAlt}
              width={64}
              height={64}
              className="mx-auto mb-4"
            />
            <h1 className="font-display text-2xl font-bold text-foreground">{resetPasswordCopy.title}</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              {resetPasswordCopy.subtitle}
            </p>
          </div>

          <div className="card-heritage-static">
            {success ? (
              <div className="py-6 text-center">
                <CheckCircle className="mx-auto mb-4 text-primary" size={48} />
                <h3 className="font-display text-lg font-semibold text-foreground">{resetPasswordCopy.successTitle}</h3>
                <p className="mt-2 text-sm text-muted-foreground">
                  {resetPasswordCopy.successBody}
                </p>
              </div>
            ) : (
              <form className="space-y-4" onSubmit={onSubmit}>
                <div>
                  <label htmlFor="newPassword" className="mb-1.5 block text-sm font-medium text-foreground">
                    {resetPasswordCopy.newPasswordLabel}
                  </label>
                  <div className="relative">
                    <input
                      id="newPassword"
                      name="newPassword"
                      type={showPassword ? "text" : "password"}
                      required
                      className="w-full rounded-lg border border-input bg-background px-4 py-2.5 pr-10 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                      placeholder={authSharedCopy.passwordPlaceholder}
                    />
                    <button
                      type="button"
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                      onClick={() => setShowPassword((prev) => !prev)}
                    >
                      {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                    </button>
                  </div>
                  <FieldRules rules={passwordRules} />
                </div>

                <div>
                  <label htmlFor="confirmPassword" className="mb-1.5 block text-sm font-medium text-foreground">
                    {resetPasswordCopy.confirmPasswordLabel}
                  </label>
                  <div className="relative">
                    <input
                      id="confirmPassword"
                      name="confirmPassword"
                      type={showConfirmPassword ? "text" : "password"}
                      required
                      className="w-full rounded-lg border border-input bg-background px-4 py-2.5 pr-10 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                      placeholder={authSharedCopy.passwordPlaceholder}
                    />
                    <button
                      type="button"
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                      onClick={() => setShowConfirmPassword((prev) => !prev)}
                    >
                      {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                    </button>
                  </div>
                </div>

                <Recaptcha ref={recaptchaRef} onChange={setCaptchaToken} />
                <Button
                  variant="default"
                  className="w-full"
                  type="submit"
                  disabled={isSubmitting || !hasResetParams || (isRecaptchaEnabled() && !captchaToken)}
                >
                  {isSubmitting ? resetPasswordCopy.submitting : resetPasswordCopy.submit}
                </Button>
              </form>
            )}

            <div className="mt-6 text-center">
              <Link href="/login" className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
                <ArrowLeft size={14} /> {authSharedCopy.backToLogin}
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
