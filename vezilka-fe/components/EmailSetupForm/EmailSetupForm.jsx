"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import { Mail, ArrowRight } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import setEmail from "@/lib/setEmail";
import skipSignupCompletion from "@/lib/skipSignupCompletion";

/**
 * Shared form for both /complete-signup (first-time onboarding for
 * Meta-no-email users) and /profile/add-email (voluntary, returning user
 * who skipped or had their email cancelled).
 *
 * The route gates ensure this only renders for authenticated users
 * without an email. Behaviour differences:
 *   - ``showSkip``: only true on /complete-signup
 *   - copy varies by ``mode`` prop ("welcome" vs "settings")
 */
export default function EmailSetupForm({ mode = "welcome", showSkip = false }) {
  const { authSharedCopy, emailSetupCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const router = useRouter();
  const { user, isLoading, isAuthenticated, accessToken, refreshUser } = useAuth();
  const [emailValue, setEmailValue] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [skipping, setSkipping] = useState(false);

  // Defensive client-side gate (the pages also guard at mount).
  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) {
      router.replace("/login");
    } else if (user?.has_email) {
      router.replace(mode === "settings" ? "/profile" : "/");
    }
  }, [isLoading, isAuthenticated, user, mode, router]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    const trimmed = emailValue.trim();
    if (!trimmed) {
      setError(emailSetupCopy.emailRequired);
      return;
    }
    setSubmitting(true);
    try {
      await setEmail({ email: trimmed, accessToken });
      await refreshUser();
      router.push(mode === "settings" ? "/profile" : "/");
    } catch (err) {
      if (err.code === "email_already_registered") {
        setError(emailSetupCopy.emailTaken);
      } else {
        setError(errorMessage(err, errorCopy.auth.setEmailFailed));
      }
      setSubmitting(false);
    }
  };

  const handleSkip = async () => {
    if (skipping) return;
    setSkipping(true);
    try {
      await skipSignupCompletion({ accessToken });
      await refreshUser();
      router.push("/");
    } catch (err) {
      setError(errorMessage(err, errorCopy.auth.skipFailed));
      setSkipping(false);
    }
  };

  const heading =
    mode === "settings"
      ? emailSetupCopy.settingsTitle
      : emailSetupCopy.welcomeTitle;
  const intro =
    mode === "settings"
      ? emailSetupCopy.settingsIntro
      : emailSetupCopy.welcomeIntro;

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
            <h1 className="font-display text-2xl font-bold text-foreground">
              {heading}
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">{intro}</p>
          </div>

          <div className="card-heritage-static">
            <form className="space-y-4" onSubmit={handleSubmit}>
              <div>
                <label
                  htmlFor="setup-email"
                  className="mb-1.5 block text-sm font-medium text-foreground"
                >
                  {authSharedCopy.emailLabel}
                </label>
                <input
                  id="setup-email"
                  name="email"
                  type="email"
                  value={emailValue}
                  onChange={(e) => setEmailValue(e.target.value)}
                  required
                  className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  placeholder={authSharedCopy.emailPlaceholder}
                  autoComplete="email"
                />
              </div>
              <Button
                variant="default"
                className="w-full gap-2"
                type="submit"
                disabled={submitting || !emailValue.trim()}
              >
                {submitting ? (
                  emailSetupCopy.submitting
                ) : (
                  <>
                    <Mail size={16} /> {emailSetupCopy.submit}
                  </>
                )}
              </Button>
            </form>

            {showSkip && (
              <div className="mt-6 border-t border-border pt-4">
                <p className="mb-3 text-xs text-muted-foreground">
                  {emailSetupCopy.skipNote}
                </p>
                <Button
                  variant="outline"
                  className="w-full gap-2"
                  type="button"
                  onClick={handleSkip}
                  disabled={skipping}
                >
                  {skipping ? emailSetupCopy.submitting : (
                    <>
                      {emailSetupCopy.skip} <ArrowRight size={14} />
                    </>
                  )}
                </Button>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
