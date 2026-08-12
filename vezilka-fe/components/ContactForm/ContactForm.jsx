"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Send } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import Recaptcha from "@/components/ui/recaptcha";
import { isRecaptchaEnabled } from "@/lib/recaptcha";
import { API_BASE_URL } from "@/lib/api";

// Shared contact form - used on /contact and inside the partners support
// dialog. The `source` prop is forwarded to the BE, which renders a
// different notification-email format per source; the honeypot (`website`)
// and all field copy stay identical regardless of source.
export default function ContactForm({ source = "contact_form", onSuccess }) {
  const { contactCopy, errorCopy } = useLocalizedCopy();
  const { user } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [website, setWebsite] = useState(""); // honeypot
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [captchaToken, setCaptchaToken] = useState(null);
  const recaptchaRef = useRef(null);
  const prefilledRef = useRef(false);

  // Prefill name + email for signed-in users, once their account loads (auth
  // resolves async on mount). Only fill blanks - never clobber what the user
  // typed - and run once so it won't overwrite later edits.
  useEffect(() => {
    if (prefilledRef.current || !user) return;
    prefilledRef.current = true;
    const fullName = [user.first_name, user.last_name].filter(Boolean).join(" ").trim();
    if (fullName) setName((cur) => cur || fullName);
    if (user.email) setEmail((cur) => cur || user.email);
  }, [user]);

  const onSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const res = await fetch(`${API_BASE_URL}/api/contact/messages/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim(),
          message: message.trim(),
          source,
          website,
          recaptcha_token: captchaToken || "",
        }),
      });
      if (!res.ok) {
        if (res.status === 429) {
          setError(contactCopy.errors.rateLimit);
          return;
        }
        const data = await res.json().catch(() => ({}));
        const firstField = Object.values(data || {})[0];
        const msg = Array.isArray(firstField) ? firstField[0] : null;
        setError(msg || contactCopy.errors.sendFailed);
        return;
      }
      setSuccess(true);
      if (onSuccess) onSuccess();
    } catch {
      setError(errorCopy.network);
    } finally {
      setSubmitting(false);
      recaptchaRef.current?.reset();
    }
  };

  if (success) {
    return (
      <div className="flex flex-col items-center py-8 text-center">
        <CheckCircle2 size={48} className="mb-4 text-primary" />
        <h2 className="font-display text-xl font-semibold text-foreground">
          {contactCopy.successTitle}
        </h2>
        <p className="mt-2 text-sm text-muted-foreground max-w-md">
          {contactCopy.successBody}
        </p>
      </div>
    );
  }

  return (
    <form className="space-y-4" onSubmit={onSubmit}>
      {error && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <label htmlFor="contact-name" className="mb-1.5 block text-sm font-medium text-foreground">
            {contactCopy.nameLabel}
          </label>
          <input
            id="contact-name"
            name="name"
            type="text"
            required
            minLength={2}
            maxLength={120}
            autoComplete="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            placeholder={contactCopy.namePlaceholder}
          />
        </div>
        <div>
          <label htmlFor="contact-email" className="mb-1.5 block text-sm font-medium text-foreground">
            {contactCopy.emailLabel}
          </label>
          <input
            id="contact-email"
            name="email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            placeholder={contactCopy.emailPlaceholder}
          />
        </div>
      </div>

      <div>
        <label htmlFor="contact-message" className="mb-1.5 block text-sm font-medium text-foreground">
          {contactCopy.messageLabel}
        </label>
        <textarea
          id="contact-message"
          name="message"
          required
          minLength={5}
          maxLength={5000}
          rows={5}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring min-h-[120px] resize-y"
          placeholder={contactCopy.messagePlaceholder}
        />
      </div>

      {/* Honeypot - visually hidden via .hpfield class (#189). */}
      <div aria-hidden="true" className="hpfield">
        <label htmlFor="contact-website">Website</label>
        <input
          id="contact-website"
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
        variant="default"
        className="w-full gap-2"
        type="submit"
        disabled={submitting || (isRecaptchaEnabled() && !captchaToken)}
      >
        <Send size={16} />
        {submitting ? contactCopy.submitting : contactCopy.submit}
      </Button>
    </form>
  );
}
