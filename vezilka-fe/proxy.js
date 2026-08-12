import { NextResponse } from "next/server";

import { OCR_ENABLED, CHECK_TEXT_ENABLED } from "@/lib/featureFlags";

// #151: Presence-only check. We don't (and can't) verify the cookie's
// JWT signature here - the FE has no access to the BE signing key - so
// a hand-crafted `refresh_token=anything` passes the middleware. THAT IS
// BY DESIGN: the BE is the real gate (`/api/token/refresh/` rejects
// invalid tokens). The middleware's job is purely UX - keep users with
// no session out of the protected shell so they don't see a flash of
// half-rendered authenticated UI before AuthContext's silent refresh
// finishes. Components downstream of this still gate on
// `isAuthenticated && !isLoading` from `useAuth()` (see Profile.jsx).
//
// Matched with `startsWith` for protectedPrefixes so nested paths like
// /profile/add-email inherit the gate.
const protectedPrefixes = ["/profile", "/complete-signup"];

// Guest-only routes. Symmetric counterpart of `protectedPrefixes`: a
// user who already has a refresh_token cookie shouldn't see a login or
// signup form - it's confusing UX ("am I logged out?"). They're sent
// to home; explicit logout (which clears the cookie) is the way to
// reach these forms again. Exact-match only - there are no nested
// /login/* or /register/* routes that should inherit this.
const guestOnlyPaths = ["/login", "/register"];

// Routes for features hidden this release. Soft-blocked here so a typed or
// saved URL can't reach them while their donation card / links are hidden;
// flip the NEXT_PUBLIC_* flag to "true" + rebuild the FE to restore access.
function isDisabledFeatureRoute(pathname) {
  if (!OCR_ENABLED && (pathname === "/ocr" || pathname.startsWith("/ocr/"))) {
    return true;
  }
  if (
    !CHECK_TEXT_ENABLED &&
    (pathname === "/check-text" || pathname.startsWith("/check-text/"))
  ) {
    return true;
  }
  return false;
}

export function proxy(request) {
  const { pathname } = request.nextUrl;
  const isAuthenticated = request.cookies.get("refresh_token");

  if (isDisabledFeatureRoute(pathname)) {
    return NextResponse.redirect(new URL("/", request.url));
  }

  const isProtected = protectedPrefixes.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );

  if (isProtected && !isAuthenticated) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  if (isAuthenticated && guestOnlyPaths.includes(pathname)) {
    return NextResponse.redirect(new URL("/", request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/profile/:path*",
    "/complete-signup",
    "/login",
    "/register",
    "/ocr",
    "/ocr/:path*",
    "/check-text",
    "/check-text/:path*",
  ],
};
