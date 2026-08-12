"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import OnboardingForm from "@/components/Onboarding/OnboardingForm";

/**
 * Auto-route landing for the post-signup onboarding step (municipality +
 * group/organization join; email folded in for OAuth-no-email users). Shown
 * once to every new user.
 *
 * Route gates:
 *   - unauthed                       → /login
 *   - onboarding_completed_at set    → /   (already done; voluntary edits live in /profile)
 *   - otherwise → render OnboardingForm
 *
 * proxy.js also blocks unauthed visitors at the edge, but the in-page gate
 * handles the window before the AuthContext refresh completes.
 */
export default function CompleteSignupClient() {
  const router = useRouter();
  const { isLoading, isAuthenticated, user } = useAuth();

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) {
      router.replace("/login");
      return;
    }
    if (user?.onboarding_completed_at) {
      router.replace("/");
    }
  }, [isLoading, isAuthenticated, user, router]);

  if (isLoading || !isAuthenticated || user?.onboarding_completed_at) {
    return null;
  }

  return <OnboardingForm />;
}
