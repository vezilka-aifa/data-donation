"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useRef, useEffect, useState, useCallback } from "react";
import {
  getGoogleClientId,
  isGoogleEnabled,
  loadGoogleScript,
  initGoogleSignIn,
  generateGoogleNonce,
} from "@/lib/googleAuth";
import { Button } from "@/components/ui/button";

function GoogleLogoIcon({ size = 20, className }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden>
      <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
      <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
      <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
      <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
    </svg>
  );
}

export function GoogleSignInButton({ label, onCredential, onError, disabled }) {
  const { authSharedCopy, errorMessage } = useLocalizedCopy();
  const [isReady, setIsReady] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const promptRef = useRef(null);
  const loadingTimeoutRef = useRef(null);
  const onCredentialRef = useRef(onCredential);
  const onErrorRef = useRef(onError);
  // #74 - fresh nonce per component mount. GIS embeds it in the
  // issued ID token; we pass it back to onCredential so the parent
  // includes it in the POST body, and the BE compares the two for
  // replay protection. One nonce per mount is enough - each prompt
  // yields a fresh ID token containing the same nonce, the BE check
  // is `body.nonce == token.nonce` so reuse-within-mount is safe;
  // tighter would require server-side seen-nonce tracking.
  const nonceRef = useRef(null);
  if (nonceRef.current === null) {
    nonceRef.current = generateGoogleNonce();
  }

  useEffect(() => {
    onCredentialRef.current = onCredential;
    onErrorRef.current = onError;
  }, [onCredential, onError]);

  const mountedRef = useRef(true);

  const clearLoadingTimeout = useCallback(() => {
    if (loadingTimeoutRef.current) {
      clearTimeout(loadingTimeoutRef.current);
      loadingTimeoutRef.current = null;
    }
  }, []);

  const handleCredential = useCallback((credential) => {
    clearLoadingTimeout();
    // Second arg carries the nonce up to the parent so it can be
    // included in the POST body alongside the credential (#74).
    const p = onCredentialRef.current?.(credential, nonceRef.current);
    Promise.resolve(p).finally(() => {
      if (mountedRef.current) setIsLoading(false);
    });
  }, [clearLoadingTimeout]);

  const handleError = useCallback((message) => {
    clearLoadingTimeout();
    onErrorRef.current?.(message);
    if (mountedRef.current) setIsLoading(false);
  }, [clearLoadingTimeout]);

  useEffect(() => {
    const clientId = getGoogleClientId();
    if (!clientId) return;
    let cancelled = false;
    loadGoogleScript()
      .then(() => {
        if (cancelled || typeof window === "undefined") return;
        const { prompt } = initGoogleSignIn(clientId, handleCredential, handleError, {
          nonce: nonceRef.current,
        });
        promptRef.current = prompt;
        setIsReady(true);
      })
      .catch((err) => {
        if (!cancelled) handleError(errorMessage(err, "Google Sign-In unavailable"));
      });
    return () => { cancelled = true; promptRef.current = null; mountedRef.current = false; };
  }, [handleCredential, handleError, errorMessage]);

  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; clearLoadingTimeout(); };
  }, [clearLoadingTimeout]);

  const handleClick = () => {
    if (!isReady || isLoading || disabled) return;
    setIsLoading(true);
    clearLoadingTimeout();
    loadingTimeoutRef.current = setTimeout(() => { if (mountedRef.current) setIsLoading(false); }, 90000);
    try { promptRef.current?.(); } catch (e) { clearLoadingTimeout(); handleError(errorMessage(e, "Sign-in failed")); }
  };

  if (!isGoogleEnabled()) return null;

  return (
    <Button
      type="button"
      variant="outline"
      className="w-full gap-2"
      onClick={handleClick}
      disabled={!isReady || disabled || isLoading}
    >
      <GoogleLogoIcon size={20} />
      {isLoading ? authSharedCopy.loadingButton : label}
    </Button>
  );
}
