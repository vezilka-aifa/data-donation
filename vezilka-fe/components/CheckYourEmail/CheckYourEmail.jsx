"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, MailCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";

export default function CheckYourEmail() {
  const { authSharedCopy, checkYourEmailCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const searchParams = useSearchParams();
  const email = searchParams.get("email") || "";
  const { resendConfirmation } = useAuth();
  const [error, setError] = useState(null);
  const [status, setStatus] = useState(null);
  const [isSending, setIsSending] = useState(false);

  useEffect(() => {
    if (!error) return undefined;
    const timer = setTimeout(() => setError(null), 4000);
    return () => clearTimeout(timer);
  }, [error]);

  useEffect(() => {
    if (!status) return undefined;
    const timer = setTimeout(() => setStatus(null), 4000);
    return () => clearTimeout(timer);
  }, [status]);

  const handleResend = async () => {
    if (!email || isSending) return;
    setIsSending(true);
    setError(null);
    try {
      await resendConfirmation(email);
      setStatus(authSharedCopy.resendSuccess);
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.resendFailed));
    } finally {
      setIsSending(false);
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
          {status && (
            <div className="mb-4 rounded-lg border border-primary/30 bg-primary/5 px-4 py-3 text-sm text-foreground">
              {status}
            </div>
          )}

          <div className="text-center mb-8">
            <Image
              src="/images/vezilka-logo-v2.png"
              alt={authSharedCopy.logoAlt}
              width={64}
              height={64}
              className="mx-auto mb-4"
            />
            <h1 className="font-display text-2xl font-bold text-foreground">
              {checkYourEmailCopy.title}
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">
              {checkYourEmailCopy.subtitle}
            </p>
          </div>

          <div className="card-heritage-static text-center">
            <MailCheck className="mx-auto mb-4 text-primary" size={48} />
            <p className="text-sm text-foreground">
              {email ? (
                <>
                  {checkYourEmailCopy.clickPrefix}{" "}
                  <span className="font-medium">{email}</span>{" "}
                  {checkYourEmailCopy.clickSuffix}
                </>
              ) : (
                <>{checkYourEmailCopy.bodyNoEmail}</>
              )}
            </p>
            <p className="mt-2 text-xs text-muted-foreground">
              {checkYourEmailCopy.spamNote}
            </p>

            {email && (
              <Button
                type="button"
                variant="default"
                className="mt-6 w-full"
                onClick={handleResend}
                disabled={isSending}
              >
                {isSending ? checkYourEmailCopy.resending : checkYourEmailCopy.resend}
              </Button>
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
