"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import EmailSetupForm from "@/components/EmailSetupForm/EmailSetupForm";

/**
 * Voluntary entry for adding an email after the user previously skipped
 * (or had it cancelled by a welcome-email recipient).
 *
 * Route gates:
 *   - unauthed   → /login (proxy.js handles the edge case too)
 *   - has_email  → /profile (nothing to add)
 *   - otherwise  → render EmailSetupForm WITHOUT the Skip button.
 */
export default function AddEmailClient() {
  const router = useRouter();
  const { isLoading, isAuthenticated, user } = useAuth();

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) {
      router.replace("/login");
      return;
    }
    if (user?.has_email) {
      router.replace("/profile");
    }
  }, [isLoading, isAuthenticated, user, router]);

  if (isLoading || !isAuthenticated || user?.has_email) {
    return null;
  }

  return <EmailSetupForm mode="settings" showSkip={false} />;
}
