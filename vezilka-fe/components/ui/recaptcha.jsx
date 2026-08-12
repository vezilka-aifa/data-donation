'use client';
import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';
import { isRecaptchaEnabled, getRecaptchaSiteKey, loadRecaptchaScript } from '@/lib/recaptcha';

/**
 * reCAPTCHA v2 checkbox. Renders nothing when no site key is configured
 * (dormant). Calls `onChange(token | null)` as the user solves / the token
 * expires. Parent holds a ref and calls `.reset()` after each submit - v2
 * tokens are single-use.
 */
const Recaptcha = forwardRef(function Recaptcha({ onChange, className = '' }, ref) {
  const containerRef = useRef(null);
  const widgetIdRef = useRef(null);
  const onChangeRef = useRef(onChange);
  useEffect(() => {
    onChangeRef.current = onChange;
  });

  useEffect(() => {
    if (!isRecaptchaEnabled()) return undefined;
    let cancelled = false;
    loadRecaptchaScript()
      .then(() => {
        if (cancelled || !window.grecaptcha?.ready) return;
        window.grecaptcha.ready(() => {
          if (cancelled || !containerRef.current || widgetIdRef.current !== null) return;
          widgetIdRef.current = window.grecaptcha.render(containerRef.current, {
            sitekey: getRecaptchaSiteKey(),
            callback: (token) => onChangeRef.current?.(token),
            'expired-callback': () => onChangeRef.current?.(null),
            'error-callback': () => onChangeRef.current?.(null),
          });
        });
      })
      .catch(() => {
        /* script blocked / offline - leave the widget unrendered */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useImperativeHandle(
    ref,
    () => ({
      reset() {
        if (widgetIdRef.current !== null && window.grecaptcha?.reset) {
          try {
            window.grecaptcha.reset(widgetIdRef.current);
          } catch {
            /* noop */
          }
        }
        onChangeRef.current?.(null);
      },
    }),
    [],
  );

  if (!isRecaptchaEnabled()) return null;
  return <div ref={containerRef} className={`flex justify-center ${className}`} />;
});

export default Recaptcha;
