// Google reCAPTCHA v2 ("I'm not a robot") loader + feature gate. Mirrors
// lib/googleAuth.js: gated by a NEXT_PUBLIC_* key, lazy single script inject.
// When the site key is absent everything is dormant (widget renders nothing,
// backend verifier passes through).

export function getRecaptchaSiteKey() {
  return process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY ?? "";
}

export function isRecaptchaEnabled() {
  return Boolean(getRecaptchaSiteKey());
}

let scriptLoadPromise = null;

export function loadRecaptchaScript() {
  if (typeof window === "undefined") return Promise.resolve();
  if (window.grecaptcha?.render) return Promise.resolve();
  if (scriptLoadPromise) return scriptLoadPromise;

  scriptLoadPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    // explicit render so we control when/where the widget mounts (one per form)
    script.src = "https://www.google.com/recaptcha/api.js?render=explicit";
    script.async = true;
    script.defer = true;
    script.onload = () => {
      if (window.grecaptcha) resolve();
      else reject(new Error("reCAPTCHA script loaded but grecaptcha missing"));
    };
    script.onerror = () => {
      scriptLoadPromise = null; // allow a retry on next mount
      reject(new Error("Failed to load reCAPTCHA script"));
    };
    document.head.appendChild(script);
  });
  return scriptLoadPromise;
}
