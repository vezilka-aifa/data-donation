/**
 * Facebook JS SDK helpers.
 *
 * App ID must be set in NEXT_PUBLIC_FACEBOOK_APP_ID (same value as the
 * backend's FACEBOOK_APP_ID). Loaded lazily - only mounted on pages that
 * actually need it (login, register, profile's connected-accounts modal).
 */

import { createClientError } from "./apiErrors";

const FB_SDK_URL = "https://connect.facebook.net/en_US/sdk.js";
const FB_SDK_VERSION = "v21.0";

export function getFacebookAppId() {
  return process.env.NEXT_PUBLIC_FACEBOOK_APP_ID ?? "";
}

export function isFacebookEnabled() {
  return Boolean(getFacebookAppId());
}

let scriptLoadPromise = null;
let initPromise = null;

export function loadFacebookScript() {
  if (typeof window === "undefined") return Promise.resolve();
  if (window.FB) return Promise.resolve();
  if (scriptLoadPromise) return scriptLoadPromise;
  scriptLoadPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = FB_SDK_URL;
    script.async = true;
    script.defer = true;
    script.crossOrigin = "anonymous";
    script.onload = () => {
      if (window.FB) resolve();
      else reject(new Error("Facebook SDK not available"));
    };
    script.onerror = () => reject(new Error("Failed to load Facebook script"));
    document.head.appendChild(script);
  });
  return scriptLoadPromise;
}

export function initFacebook(appId) {
  if (initPromise) return initPromise;
  initPromise = loadFacebookScript().then(() => {
    if (typeof window === "undefined" || !window.FB) return;
    window.FB.init({
      appId,
      version: FB_SDK_VERSION,
      cookie: false,
      xfbml: false,
    });
  });
  return initPromise;
}

/**
 * Open the FB login popup with email+public_profile scope.
 *
 * Resolves with the access token; rejects on cancel, denied permissions,
 * or SDK errors. The caller is responsible for POSTing the token to the
 * appropriate BE endpoint (/api/auth/facebook/ for anon login, /api/auth/
 * social-accounts/facebook/ for linking from /profile).
 */
export function loginWithFacebookPopup() {
  if (typeof window === "undefined" || !window.FB) {
    return Promise.reject(new Error("Facebook SDK not loaded"));
  }
  return new Promise((resolve, reject) => {
    window.FB.login(
      (response) => {
        if (response?.authResponse?.accessToken) {
          resolve(response.authResponse.accessToken);
        } else if (response?.status === "not_authorized") {
          reject(createClientError("auth.facebookPermissionDenied"));
        } else {
          reject(createClientError("auth.facebookLoginFailed"));
        }
      },
      { scope: "email,public_profile" }
    );
  });
}
