/**
 * Google Identity Services (GIS) helpers.
 * Client ID must be set in NEXT_PUBLIC_GOOGLE_CLIENT_ID (same as backend).
 */

const GSI_SCRIPT_URL = "https://accounts.google.com/gsi/client";

export function getGoogleClientId() {
  return process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? "";
}

export function isGoogleEnabled() {
  return Boolean(getGoogleClientId());
}

let scriptLoadPromise = null;

export function loadGoogleScript() {
  if (typeof window === "undefined") return Promise.resolve();
  if (window.google?.accounts?.id) return Promise.resolve();
  if (scriptLoadPromise) return scriptLoadPromise;
  scriptLoadPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = GSI_SCRIPT_URL;
    script.async = true;
    script.defer = true;
    script.onload = () => {
      if (window.google?.accounts?.id) resolve();
      else reject(new Error("Google Identity Services not available"));
    };
    script.onerror = () => reject(new Error("Failed to load Google script"));
    document.head.appendChild(script);
  });
  return scriptLoadPromise;
}

/**
 * #74 - Generate a fresh cryptographic nonce for a Google sign-in
 * attempt. Returns a base64url-encoded 32-byte random string. The
 * caller passes this to `initGoogleSignIn({ nonce })` AND includes it
 * verbatim in the POST body to /api/auth/google/. The BE compares the
 * value Google echoed back inside the signed ID token against the
 * body nonce; mismatch → replay.
 */
export function generateGoogleNonce() {
  if (typeof crypto === "undefined" || !crypto.getRandomValues) {
    // SSR / non-browser context - shouldn't reach prompt path here,
    // but bail out with an empty string so the caller can decide
    // whether to short-circuit.
    return "";
  }
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  // base64url (no padding) - fits inside Google's nonce length cap
  // and is URL-safe for any future query-string passthrough.
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/**
 * Initialize Google One Tap / Sign-In and return a function to show the prompt.
 * Call init once (e.g. when form mounts), then call prompt() when user clicks "Sign in with Google".
 * @param {string} clientId - NEXT_PUBLIC_GOOGLE_CLIENT_ID
 * @param {(credential: string) => void} onCredential - called with the ID token
 * @param {(message: string) => void} [onError] - optional error callback
 * @param {{ nonce?: string }} [options] - nonce embedded in the issued ID token
 *   for replay protection; see generateGoogleNonce. Optional for
 *   backward compatibility (BE accepts both-None as the transitional
 *   path) but always-on in current FE call sites (#74).
 * @returns {{ prompt: () => void, cancel: () => void }}
 */
export function initGoogleSignIn(clientId, onCredential, onError, options = {}) {
  if (typeof window === "undefined" || !window.google?.accounts?.id) {
    return {
      prompt: () => onError?.("Google Sign-In not loaded"),
      cancel: () => {},
    };
  }
  const callback = (response) => {
    if (response?.credential) {
      onCredential(response.credential);
    } else {
      onError?.("No credential received");
    }
  };
  try {
    const initOptions = {
      client_id: clientId,
      callback,
      auto_select: false,
      // Chrome 128+ shifted Google sign-in onto the FedCM browser API by
      // default. When FedCM is disabled (per-site by the user clicking
      // "don't allow third-party sign-in", by enterprise policy, or by
      // some third-party-cookie-blocker extensions), `prompt()` silently
      // fails with: "FedCM was disabled... NetworkError: Error retrieving
      // a token." Explicitly opting out of FedCM here makes GSI fall back
      // to the classic top-right popup, which works regardless of FedCM
      // state. Google has flagged this flag as eventually-deprecated, but
      // it's still honoured in current GSI; we'll revisit once they
      // publish a firm removal date.
      use_fedcm_for_prompt: false,
    };
    if (options.nonce) initOptions.nonce = options.nonce;
    window.google.accounts.id.initialize(initOptions);
  } catch (e) {
    onError?.(e?.message ?? "Google init failed");
    return { prompt: () => {}, cancel: () => {} };
  }
  return {
    prompt: () => {
      try {
        window.google.accounts.id.prompt();
      } catch (e) {
        onError?.(e?.message ?? "Sign-in prompt failed");
      }
    },
    cancel: () => {
      try {
        window.google.accounts.id.cancel();
      } catch (_) {}
    },
  };
}
