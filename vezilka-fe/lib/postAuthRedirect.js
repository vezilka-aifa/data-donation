// Where to send a user right after a successful login / social sign-in: into
// the one-shot post-signup onboarding step if they haven't finished it yet,
// otherwise home. Mirrors the gate in CompleteSignupClient.
export function postAuthPath(user) {
  return user && !user.onboarding_completed_at ? "/complete-signup" : "/";
}
