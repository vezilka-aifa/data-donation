"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState, useEffect, useRef } from "react";
import Image from "next/image";
import Link from "next/link";
import { Mail, ArrowLeft, CheckCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import Recaptcha from "@/components/ui/recaptcha";
import { isRecaptchaEnabled } from "@/lib/recaptcha";
import { requestPasswordReset } from "@/lib/passwordReset";

export default function ForgotPasswordForm() {
  const { authSharedCopy, errorCopy, forgotPasswordCopy, errorMessage } = useLocalizedCopy();
  const [sent, setSent] = useState(false);
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [captchaToken, setCaptchaToken] = useState(null);
  const recaptchaRef = useRef(null);

  useEffect(() => {
    if (!error) return undefined;
    const timer = setTimeout(() => setError(null), 4000);
    return () => clearTimeout(timer);
  }, [error]);

  const onSubmit = async (e) => {
    e.preventDefault();
    const email = e.target.email.value;

    setError(null);
    setIsSubmitting(true);
    try {
      await requestPasswordReset(email, captchaToken);
      setSent(true);
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.resetRequestFailed));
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
            <h1 className="font-display text-2xl font-bold text-foreground">{forgotPasswordCopy.title}</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              {forgotPasswordCopy.subtitle}
            </p>
          </div>

          <div className="card-heritage-static">
            {!sent ? (
              <form className="space-y-4" onSubmit={onSubmit}>
                <div>
                  <label htmlFor="email" className="mb-1.5 block text-sm font-medium text-foreground">
                    {authSharedCopy.emailLabel}
                  </label>
                  <input
                    id="email"
                    name="email"
                    type="email"
                    required
                    className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    placeholder={authSharedCopy.emailPlaceholder}
                  />
                </div>
                <Recaptcha ref={recaptchaRef} onChange={setCaptchaToken} />
                <Button
                  variant="default"
                  className="w-full gap-2"
                  type="submit"
                  disabled={isSubmitting || (isRecaptchaEnabled() && !captchaToken)}
                >
                  {isSubmitting ? forgotPasswordCopy.submitting : <><Mail size={16} /> {forgotPasswordCopy.submit}</>}
                </Button>
              </form>
            ) : (
              <div className="py-6 text-center">
                <CheckCircle className="mx-auto mb-4 text-primary" size={48} />
                <h3 className="font-display text-lg font-semibold text-foreground">{forgotPasswordCopy.sentTitle}</h3>
                <p className="mt-2 text-sm text-muted-foreground">
                  {forgotPasswordCopy.sentBody}
                </p>
              </div>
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
