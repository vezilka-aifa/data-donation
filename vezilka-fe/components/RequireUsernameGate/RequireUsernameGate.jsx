"use client";

import { useAuth } from "@/context/AuthContext";
import SetUsernameModal from "@/components/SetUsernameModal/SetUsernameModal";

/** True if the user has a non-empty username we can use. */
function hasValidUsername(user) {
  if (!user) return false;
  const name = user.username ?? user.user_name ?? user.display_name ?? "";
  return String(name).trim() !== "";
}

/**
 * Renders the mandatory SetUsernameModal when the user is authenticated
 * but has no username set (e.g. OAuth sign-in). Blocks the app until they set it.
 * Shows when: backend sends needs_username, or username is missing/empty.
 */
export default function RequireUsernameGate({ children }) {
  const { user, isAuthenticated, isLoading } = useAuth();

  const backendRequiresUsername = user?.needs_username === true;
  const hasUsername = hasValidUsername(user);
  const needsUsername =
    isAuthenticated &&
    user &&
    (backendRequiresUsername || !hasUsername);

  return (
    <>
      {!isLoading && needsUsername && <SetUsernameModal />}
      {children}
    </>
  );
}
