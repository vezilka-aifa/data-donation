"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import {
  getFacebookAppId,
  initFacebook,
  isFacebookEnabled,
  loginWithFacebookPopup,
} from "@/lib/facebookAuth";
import { Button } from "@/components/ui/button";

function FacebookLogoIcon({ size = 20, className }) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden
    >
      <path
        fill="#1877F2"
        d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854V15.563H7.078V12.073h3.047V9.413c0-3.007 1.792-4.668 4.533-4.668 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.875v2.265h3.328l-.532 3.49h-2.796v8.385c5.737-.9 10.125-5.864 10.125-11.854z"
      />
    </svg>
  );
}

/**
 * Facebook login button mirroring the GoogleSignInButton shape.
 *
 * Lazily loads the FB SDK on mount, then opens a popup on click. Returns
 * an access token to the parent via ``onAccessToken``; the parent POSTs
 * it to the appropriate BE endpoint (anon login or link-from-/profile).
 */
export function FacebookSignInButton({ label, onAccessToken, onError, disabled }) {
  const { authSharedCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const [isReady, setIsReady] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    const appId = getFacebookAppId();
    if (!appId) return;
    let cancelled = false;
    initFacebook(appId)
      .then(() => {
        if (!cancelled) setIsReady(true);
      })
      .catch((err) => {
        if (!cancelled) onError?.(errorMessage(err, errorCopy.auth.facebookUnavailable));
      });
    return () => {
      cancelled = true;
    };
  }, [onError, errorCopy.auth.facebookUnavailable, errorMessage]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const handleClick = async () => {
    if (!isReady || isLoading || disabled) return;
    setIsLoading(true);
    try {
      const accessToken = await loginWithFacebookPopup();
      const p = onAccessToken?.(accessToken);
      await Promise.resolve(p);
    } catch (err) {
      onError?.(errorMessage(err, errorCopy.auth.facebookLoginFailed));
    } finally {
      if (mountedRef.current) setIsLoading(false);
    }
  };

  if (!isFacebookEnabled()) return null;

  return (
    <Button
      type="button"
      variant="outline"
      className="w-full gap-2"
      onClick={handleClick}
      disabled={!isReady || disabled || isLoading}
    >
      <FacebookLogoIcon size={20} />
      {isLoading ? authSharedCopy.loadingButton : label}
    </Button>
  );
}
