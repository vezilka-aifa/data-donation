"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { Bug, CheckCircle2, Send, X } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import Recaptcha from "@/components/ui/recaptcha";
import { isRecaptchaEnabled } from "@/lib/recaptcha";
import { API_BASE_URL } from "@/lib/api";
import { useMediaQuery } from "@/lib/useMediaQuery";

export default function BugReportWidget() {
  const { bugReportCopy } = useLocalizedCopy();
  const { user } = useAuth();
  const panelRef = useRef(null);
  // Hidden on the phone donate-audio screen, where the fixed StickyRecordBar
  // owns the bottom of the viewport (the bug pill would overlap it).
  const pathname = usePathname();
  const isDesktop = useMediaQuery("(min-width: 1024px)");
  const hideForRecordBar = pathname === "/donate-audio" && !isDesktop;
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [website, setWebsite] = useState(""); // honeypot
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [captchaToken, setCaptchaToken] = useState(null);
  const recaptchaRef = useRef(null);

  // Click-outside to dismiss (desktop). The button itself is outside the
  // panel so clicks on it would propagate as "outside" - gate by `open`.
  useEffect(() => {
    if (!open) return undefined;
    const handleClick = (e) => {
      if (panelRef.current && !panelRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [open]);

  // Auto-close 4s after a successful submission and reset the form so the
  // next open is clean.
  useEffect(() => {
    if (!success) return undefined;
    const id = setTimeout(() => {
      setOpen(false);
      setSuccess(false);
      setName("");
      setEmail("");
      setMessage("");
      setWebsite("");
    }, 4000);
    return () => clearTimeout(id);
  }, [success]);

  // Prefill name + email for signed-in users each time the panel opens (the
  // form is reset after a successful submit, so reopen should re-fill). Only
  // fills blanks - never clobbers what the user typed.
  useEffect(() => {
    if (!open || !user) return;
    const fullName = [user.first_name, user.last_name].filter(Boolean).join(" ").trim();
    if (fullName) setName((cur) => cur || fullName);
    if (user.email) setEmail((cur) => cur || user.email);
  }, [open, user]);

  // ESC key closes the panel.
  useEffect(() => {
    if (!open) return undefined;
    const handler = (e) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [open]);

  const onSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const pageUrl =
        typeof window !== "undefined" ? window.location.pathname : "/";
      const res = await fetch(`${API_BASE_URL}/api/contact/messages/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim(),
          message: message.trim(),
          source: "bug_report",
          page_url: pageUrl,
          website,
          recaptcha_token: captchaToken || "",
        }),
      });
      if (!res.ok) {
        if (res.status === 429) {
          setError(bugReportCopy.errorRateLimit);
          return;
        }
        const data = await res.json().catch(() => ({}));
        const firstField = Object.values(data || {})[0];
        const msg = Array.isArray(firstField) ? firstField[0] : null;
        setError(msg || bugReportCopy.errorGeneric);
        return;
      }
      setSuccess(true);
    } catch {
      setError(bugReportCopy.errorNetwork);
    } finally {
      setSubmitting(false);
      recaptchaRef.current?.reset();
    }
  };

  if (hideForRecordBar) return null;

  return (
    <>
      <AnimatePresence>
        {!open && (
          <motion.button
            key="bug-fab"
            type="button"
            onClick={() => setOpen(true)}
            aria-label={bugReportCopy.fab}
            initial={{ scale: 0.6, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.6, opacity: 0 }}
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.96 }}
            transition={{ type: "spring", stiffness: 260, damping: 20 }}
            className="fixed bottom-5 right-5 z-50 flex h-11 items-center gap-2 rounded-full pl-3 pr-4 text-sm font-medium text-white shadow-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            style={{
              background: "hsl(0 65% 38%)",
              boxShadow: "0 8px 24px -8px hsl(0 65% 38% / 0.55)",
            }}
          >
            <Bug size={18} />
            <span>{bugReportCopy.fab}</span>
          </motion.button>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {open && (
          <motion.div
            key="bug-panel"
            ref={panelRef}
            role="dialog"
            aria-modal="false"
            aria-labelledby="bug-widget-heading"
            initial={{ opacity: 0, y: 24, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 24, scale: 0.98 }}
            transition={{ type: "spring", stiffness: 280, damping: 28 }}
            className="card-heritage-static fixed bottom-5 right-5 z-50 w-[calc(100vw-2.5rem)] max-w-[380px] rounded-xl p-5 shadow-2xl"
          >
            <div className="mb-3 flex items-start justify-between gap-3">
              <h3
                id="bug-widget-heading"
                className="font-display text-lg font-semibold text-foreground"
              >
                {bugReportCopy.heading}
              </h3>
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label={bugReportCopy.close}
                className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
              >
                <X size={16} />
              </button>
            </div>

            {success ? (
              <div className="flex flex-col items-center py-4 text-center">
                <CheckCircle2 size={36} className="mb-2 text-primary" />
                <p className="font-medium text-foreground">{bugReportCopy.successTitle}</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {bugReportCopy.successBody}
                </p>
              </div>
            ) : (
              <form className="space-y-3" onSubmit={onSubmit}>
                {error && (
                  <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                    {error}
                  </div>
                )}

                <div>
                  <label htmlFor="bug-name" className="mb-1 block text-xs font-medium text-foreground">
                    {bugReportCopy.nameLabel}
                  </label>
                  <input
                    id="bug-name"
                    name="name"
                    type="text"
                    required
                    minLength={2}
                    maxLength={120}
                    autoComplete="name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    placeholder={bugReportCopy.namePlaceholder}
                  />
                </div>

                <div>
                  <label htmlFor="bug-email" className="mb-1 block text-xs font-medium text-foreground">
                    {bugReportCopy.emailLabel}
                  </label>
                  <input
                    id="bug-email"
                    name="email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    placeholder={bugReportCopy.emailPlaceholder}
                  />
                </div>

                <div>
                  <label htmlFor="bug-message" className="mb-1 block text-xs font-medium text-foreground">
                    {bugReportCopy.messageLabel}
                  </label>
                  <textarea
                    id="bug-message"
                    name="message"
                    required
                    minLength={5}
                    maxLength={5000}
                    rows={4}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    className="min-h-[96px] w-full resize-y rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    placeholder={bugReportCopy.messagePlaceholder}
                  />
                </div>

                {/* Honeypot - visually hidden via .hpfield class (#189). */}
                <div aria-hidden="true" className="hpfield">
                  <label htmlFor="bug-website">Website</label>
                  <input
                    id="bug-website"
                    name="website"
                    type="text"
                    tabIndex={-1}
                    autoComplete="off"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                  />
                </div>

                <Recaptcha ref={recaptchaRef} onChange={setCaptchaToken} />

                <Button
                  type="submit"
                  disabled={submitting || (isRecaptchaEnabled() && !captchaToken)}
                  className="w-full gap-2"
                >
                  <Send size={14} />
                  {submitting ? bugReportCopy.submitting : bugReportCopy.submit}
                </Button>
                <p className="pt-1 text-center text-[10px] text-muted-foreground">
                  {bugReportCopy.footnote}
                </p>
              </form>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
