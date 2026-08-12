'use client'

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { createContext, useContext, useState, useRef, useEffect, useMemo, useCallback } from "react";
import API_BASE_URL from "@/lib/api";
import { createApiError } from "@/lib/apiErrors";
import { confirmEmail as confirmEmailRequest, resendConfirmationEmail } from "@/lib/emailConfirmation";

import { registerAuth, authFetch } from "@/lib/authClient";

const AuthContext = createContext(null);

// Initial state for the cached submissions payload. /api/users/me/
// returns { user, audio, handwritten, ocr } in one shot, so once
// AuthContext fetches it at app mount we can serve the /profile
// Submissions tab from this cache instead of re-fetching the same
// endpoint when Submissions mounts.
const EMPTY_SUBMISSIONS_STATE = { data: null, fetchedAt: 0, error: null };

// Refresh the access token this many ms before it actually expires, so an
// in-flight request never races the expiry boundary.
const PROACTIVE_REFRESH_LEAD_MS = 2 * 60 * 1000;
const ACCESS_TOKEN_FALLBACK_LIFETIME_MS = 30 * 60 * 1000;

// Decode a JWT's `exp` (epoch ms) without verifying - purely to schedule the
// proactive refresh. Returns null if the token is malformed.
function readTokenExpiryMs(token) {
    try {
        const payload = JSON.parse(atob(token.split(".")[1]));
        return typeof payload.exp === "number" ? payload.exp * 1000 : null;
    } catch {
        return null;
    }
}

export default function AuthProvider({ children, hasSession = true }){
  const { errorCopy } = useLocalizedCopy();
    const [user, setUser] = useState(null);
    const [accessToken, setAccessToken] = useState(null);
    const [isAuthenticated, setIsAuthenticated] = useState(false);
    const [isLoading, setIsLoading] = useState(true);
    const [submissionsState, setSubmissionsState] = useState(EMPTY_SUBMISSIONS_STATE);
    // True once a refresh has genuinely failed (refresh token dead) mid-session.
    // Editors read this to show a "log in again" message WITHOUT wiping the
    // in-browser draft, so re-login resumes the work.
    const [sessionExpired, setSessionExpired] = useState(false);
    const hasAttemptedInitialRefresh = useRef(false);
    // Keep accessToken in a ref so module helpers (authClient.getToken) and
    // memoized callbacks always read the latest token synchronously, without
    // waiting for a re-render and without listing accessToken in closure deps.
    const accessTokenRef = useRef(null);
    accessTokenRef.current = accessToken;
    // Dedupe concurrent refreshes: a burst of 401s (e.g. autosave + a manual
    // click) triggers exactly one /api/token/refresh/ call.
    const refreshPromiseRef = useRef(null);
    // setTimeout id for the proactive refresh.
    const refreshTimerRef = useRef(null);

    function clearRefreshTimer() {
        if (refreshTimerRef.current) {
            clearTimeout(refreshTimerRef.current);
            refreshTimerRef.current = null;
        }
    }

    // Schedule a refresh ~2 min before the token expires; self-perpetuating
    // (each refresh sets the next). Keeps the *rotating* refresh token alive
    // through long idle while the tab is open.
    const scheduleProactiveRefresh = useCallback((token) => {
        clearRefreshTimer();
        if (!token) return;
        const expMs = readTokenExpiryMs(token) ?? Date.now() + ACCESS_TOKEN_FALLBACK_LIFETIME_MS;
        const delay = Math.max(expMs - Date.now() - PROACTIVE_REFRESH_LEAD_MS, 15 * 1000);
        refreshTimerRef.current = setTimeout(() => {
            // refreshAccessTokenRef indirection avoids a TDZ/stale-closure on
            // the function defined below.
            refreshAccessTokenRef.current?.();
        }, delay);
    }, []);

    // Set a freshly-obtained access token everywhere it must be visible
    // immediately (state for renders, ref for module helpers), and (re)arm the
    // proactive timer. Does NOT fetch /api/users/me/ - the user is unchanged on
    // a token refresh.
    const applyAccessToken = useCallback((access) => {
        accessTokenRef.current = access;
        setAccessToken(access);
        scheduleProactiveRefresh(access);
    }, [scheduleProactiveRefresh]);

    const clearSession = useCallback(() => {
        clearRefreshTimer();
        accessTokenRef.current = null;
        setAccessToken(null);
        setUser(null);
        setIsAuthenticated(false);
    }, []);

    // Reactive + proactive refresh. Deduped. Returns the new access token, or
    // null if the refresh token is dead (→ session cleared + sessionExpired) or
    // a transient network error (→ session kept).
    const refreshAccessToken = useCallback(async () => {
        if (refreshPromiseRef.current) return refreshPromiseRef.current;
        const promise = (async () => {
            try {
                const res = await fetch(`${API_BASE_URL}/api/token/refresh/`, {
                    method: "POST",
                    credentials: "include",
                });
                if (res.ok) {
                    const data = await res.json();
                    applyAccessToken(data.access);
                    return data.access;
                }
                if (res.status === 400 || res.status === 401 || res.status === 403) {
                    // Refresh token genuinely dead - surface graceful expiry.
                    clearSession();
                    setSessionExpired(true);
                    return null;
                }
                console.warn(`[auth] /api/token/refresh/ returned ${res.status}`);
                return null; // 5xx - keep current session, let the caller's 401 stand
            } catch (err) {
                console.warn("[auth] /api/token/refresh/ network error:", err);
                return null;
            } finally {
                refreshPromiseRef.current = null;
            }
        })();
        refreshPromiseRef.current = promise;
        return promise;
    }, [applyAccessToken, clearSession]);

    // Stable indirection so scheduleProactiveRefresh / the visibility listener
    // (captured once) always call the latest refreshAccessToken.
    const refreshAccessTokenRef = useRef(refreshAccessToken);
    refreshAccessTokenRef.current = refreshAccessToken;

    // Register the live token getter + refresh fn with the module-level
    // authClient so every authFetch call uses the freshest token and can
    // self-heal a 401. Runs once.
    useEffect(() => {
        registerAuth({
            getToken: () => accessTokenRef.current,
            refresh: () => refreshAccessTokenRef.current(),
        });
    }, []);

    async function fetchCurrentUser(){
        // authFetch attaches the current JWT and transparently
        // refresh-retries a single 401, so /me works past the 30-min mark.
        const res = await authFetch(`${API_BASE_URL}/api/users/me/`);
        if (!res.ok) {
            throw createApiError(res, {}, "auth.userLoadFailed")
        }
        return res.json()
    }

    function ingestSubmissionsFromMe(me) {
        // /api/users/me/ returns { user, audio, handwritten, ocr,
        // raw_text, scanned_checks }. Some callers (e.g. confirm-email)
        // may surface a different shape - only ingest when at least one
        // submission array is present so we never overwrite cached data
        // with nothing.
        if (!me) return;
        if (
            me.audio === undefined &&
            me.handwritten === undefined &&
            me.ocr === undefined &&
            me.raw_text === undefined &&
            me.scanned_checks === undefined
        ) {
            return;
        }
        setSubmissionsState({
            data: {
                audio: Array.isArray(me.audio) ? me.audio : [],
                handwritten: Array.isArray(me.handwritten) ? me.handwritten : [],
                ocr: Array.isArray(me.ocr) ? me.ocr : [],
                raw_text: Array.isArray(me.raw_text) ? me.raw_text : [],
                scanned_checks: Array.isArray(me.scanned_checks)
                    ? me.scanned_checks
                    : [],
            },
            fetchedAt: Date.now(),
            error: null,
        });
    }

    async function applyAuthSession(access) {
        applyAccessToken(access);
        setSessionExpired(false);
        const me = await fetchCurrentUser();
        const resolvedUser = me?.user ?? me ?? null;
        setUser(resolvedUser);
        setIsAuthenticated(true);
        ingestSubmissionsFromMe(me);
        return resolvedUser;
    }

    /**
     * Re-fetch /api/users/me/ and update the user state.
     *
     * Used after operations that change the user's account-completion
     * state without re-issuing JWTs - e.g. linking/unlinking a provider,
     * setting a first password, adding an email. The UI's progressive
     * button slot (in /profile) and the connected-accounts list depend on
     * these flipping promptly.
     */
    async function refreshUser() {
        if (!accessTokenRef.current) return null;
        const me = await fetchCurrentUser();
        const resolvedUser = me?.user ?? me ?? null;
        setUser(resolvedUser);
        ingestSubmissionsFromMe(me);
        return resolvedUser;
    }

    // Re-fetch /api/users/me/ specifically to refresh the cached
    // Submissions payload. Used by the /profile Submissions tab when
    // its cache is stale or the user hits "Try again". Stable identity
    // (reads the token via authFetch/ref) so consumer effects listing it
    // as a dep don't re-fire across logins.
    const reloadSubmissions = useCallback(async () => {
        if (!accessTokenRef.current) return;
        try {
            const me = await fetchCurrentUser();
            ingestSubmissionsFromMe(me);
        } catch (err) {
            setSubmissionsState((prev) => ({
                ...prev,
                error: errorCopy.profile.submissionsLoadFailed,
            }));
        }
    }, [errorCopy.profile.submissionsLoadFailed]);

    useEffect(()=>{
        if (hasAttemptedInitialRefresh.current) return;
        hasAttemptedInitialRefresh.current = true;

        // #refresh-noise: no refresh_token cookie (per the server-read
        // `hasSession` hint) → the refresh call would just 400 and log a
        // console error on every page for logged-out visitors. Skip it and
        // settle straight into the logged-out state. Returning users always
        // have the cookie, so this never suppresses a real session restore.
        if (!hasSession) {
            clearSession();
            setIsLoading(false);
            return;
        }

        async function bootstrapSession() {
            try {
                const res = await fetch(`${API_BASE_URL}/api/token/refresh/`, {
                    method: "POST",
                    credentials: "include",
                });
                if (res.ok) {
                    const data = await res.json();
                    await applyAuthSession(data.access);
                    return;
                }
                if (res.status === 400 || res.status === 401 || res.status === 403) {
                    // Confirmed logged-out states. Settle quietly - this is an
                    // initial load, not a mid-session expiry, so no banner.
                    clearSession();
                    return;
                }
                console.warn(`[auth] /api/token/refresh/ returned ${res.status}`);
            } catch (err) {
                console.warn("[auth] /api/token/refresh/ network error:", err);
            } finally {
                setIsLoading(false);
            }
        }
        bootstrapSession();
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])

    // Refresh on tab-refocus when the access token is near/at expiry. Covers
    // background-tab setTimeout throttling and short sleeps that can blow past
    // the proactive timer. Captured once; calls the latest refresh via ref.
    useEffect(() => {
        function onVisibilityChange() {
            if (typeof document === "undefined") return;
            if (document.visibilityState !== "visible") return;
            const token = accessTokenRef.current;
            if (!token) return;
            const expMs = readTokenExpiryMs(token);
            if (expMs === null) return;
            if (expMs - Date.now() < PROACTIVE_REFRESH_LEAD_MS) {
                refreshAccessTokenRef.current();
            }
        }
        document.addEventListener("visibilitychange", onVisibilityChange);
        return () => document.removeEventListener("visibilitychange", onVisibilityChange);
    }, []);

    // Clear the proactive timer on unmount.
    useEffect(() => clearRefreshTimer, []);

    async function login (email, password, recaptchaToken){
        const res = await fetch(`${API_BASE_URL}/api/token/`,{
            method: "POST",
            credentials: 'include',
            headers:{
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ email, password, recaptcha_token: recaptchaToken || "" }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            // #149 - FE/BE contract on the 401/403 body:
            //   { detail: <localized string>, code?: <slug>, email?: <echo> }
            // The codes the UI branches on (LoginForm.onSubmit and the
            // password-confirm flow) are:
            //   - "email_not_confirmed"  → BE wants user to confirm email
            //                              first; we surface a "resend
            //                              confirmation" button.
            //   - "account_disabled"     → admin disabled the account.
            // Anything else falls through to a generic "Invalid credentials"
            // message - never enumeration-leaking. The `email` echo is
            // sanity-checked at the call site against what the user typed
            // (defence against a confused-deputy regression if the BE ever
            // accidentally returns a different account's email here). Keep
            // this contract in lockstep with `authorization/views.py`
            // (`CustomTokenObtainPairView.post`).
            const error = createApiError(res, data, "auth.invalidCredentials");
            error.email = data?.email || null;
            throw error;
        }
        // Return the resolved user so callers can route to onboarding when
        // onboarding_completed_at is null (mirrors loginWithGoogle/Facebook).
        return await applyAuthSession(data.access);
    }

    async function loginWithGoogle(idToken, nonce) {
        // #153 - pin the BE contract to `id_token` (BE also accepts
        // `credential` as a legacy fallback). #74 adds `nonce` - the
        // FE-generated random the user-side GoogleSignInButton passed
        // to Google Identity Services at init time. Google embedded
        // it in the issued ID token; we send it back here so the BE
        // can compare `id_info["nonce"]` against this body value as
        // anti-replay protection (an attacker who captured the
        // id_token from elsewhere - log, telemetry, dev-tools dump -
        // can't synthesise the matching body nonce).
        const res = await fetch(`${API_BASE_URL}/api/auth/google/`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id_token: idToken, nonce: nonce || "" }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw createApiError(res, data, "auth.googleLoginFailed");
        }
        return await applyAuthSession(data.access);
    }

    async function loginWithFacebook(fbAccessToken) {
        const res = await fetch(`${API_BASE_URL}/api/auth/facebook/`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ access_token: fbAccessToken }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw createApiError(res, data, "auth.facebookLoginFailed");
        }
        return await applyAuthSession(data.access);
    }
    async function logout(){
        try {
            await fetch(`${API_BASE_URL}/api/token/blacklist/`, {
                method: "POST",
                credentials: 'include',
            })
        } catch (error) {
            console.error(error);
        } finally {
            clearSession();
            setSessionExpired(false);
            setSubmissionsState(EMPTY_SUBMISSIONS_STATE);
        }
    }
    async function register({username, first_name, last_name, email, password, password_confirm, terms_accepted, privacy_accepted, recaptcha_token}){
        // Municipality is no longer collected at registration - it's part of
        // the post-signup onboarding step (/complete-signup) for all signups.
        const res = await fetch(`${API_BASE_URL}/api/register/`,{
            method: "POST",
            headers:{
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({username, first_name, last_name, email, password, password_confirm, terms_accepted, privacy_accepted, recaptcha_token: recaptcha_token || ""})
        });

        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw createApiError(res, data, "auth.registrationFailed");
        }
        // New flow: registration returns "pending_confirmation" with no tokens.
        // The user clicks the link in their inbox to activate.
        return {
            status: data.status || "pending_confirmation",
            email: data.email || email,
        };
    }

    async function confirmEmail({ uid, token }) {
        const data = await confirmEmailRequest({ uid, token });
        if (data?.access) {
            await applyAuthSession(data.access);
        }
        return data;
    }

    async function resendConfirmation(email) {
        return resendConfirmationEmail(email);
    }

    function updateUser(newData) {
        setUser(prev => ({ ...prev, ...newData }));
    }

    function clearSessionExpired() {
        setSessionExpired(false);
    }

    // Memoize the Provider value so consumers (NavBar, page bodies,
    // BugReportWidget, ...) don't re-render every time AuthProvider
    // itself re-renders for any reason. The function references (login,
    // logout, ...) are stable enough across renders that not deps-listing
    // them is fine for our consumers.
    // Function identities are intentionally excluded; consumers rely on the
    // stable provider value keyed by session state.
    const value = useMemo(() => ({
        user,
        accessToken,
        isAuthenticated,
        isLoading,
        sessionExpired,
        submissions: submissionsState.data,
        submissionsFetchedAt: submissionsState.fetchedAt,
        submissionsError: submissionsState.error,
        reloadSubmissions,
        login,
        loginWithGoogle,
        loginWithFacebook,
        logout,
        register,
        confirmEmail,
        resendConfirmation,
        updateUser,
        refreshUser,
        clearSessionExpired,
    // Function identities above deliberately read current render state; provider
    // memoization remains keyed to the session values below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }), [user, accessToken, isAuthenticated, isLoading, sessionExpired, submissionsState, reloadSubmissions]);

    return(
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    )
}
export function useAuth(){
    return useContext(AuthContext);
}
