'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import { Trash2, Plus } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import {
  getGoogleClientId,
  isGoogleEnabled,
  loadGoogleScript,
  initGoogleSignIn,
  generateGoogleNonce,
} from "@/lib/googleAuth";
import {
  getFacebookAppId,
  initFacebook,
  isFacebookEnabled,
  loginWithFacebookPopup,
} from "@/lib/facebookAuth";
import { linkProvider, unlinkProvider } from "@/lib/socialAccounts";

/**
 * Inline (no-modal) connected-accounts panel. Ported verbatim from
 * ConnectedAccountsDialog - same GIS nonce/prompt, Facebook popup,
 * last-login-method disable guard, link/unlink + refreshUser - just rendered
 * inline (no overlay/scroll-lock/header/close).
 */
export default function ConnectedAccountsPanel() {
  const { connectedAccountsCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const { user, accessToken, refreshUser } = useAuth();
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [pending, setPending] = useState(null); // provider being acted on
  const googlePromptRef = useRef(null);
  const [googleReady, setGoogleReady] = useState(false);
  const [facebookReady, setFacebookReady] = useState(false);

  const linkedByProvider = (user?.social_accounts || []).reduce((acc, s) => {
    acc[s.provider] = s;
    return acc;
  }, {});

  // Mirror of the BE last-login-method check.
  const linkedCount = Object.keys(linkedByProvider).length;
  const hasPassword = Boolean(user?.has_usable_password);
  const isLastLoginMethod = (provider) => {
    if (!linkedByProvider[provider]) return false;
    if (hasPassword) return false;
    return linkedCount <= 1;
  };

  // #74 - nonce pinned at first render; passed to GIS and propagated to linkProvider.
  const googleNonceRef = useRef(null);
  if (googleNonceRef.current === null) {
    googleNonceRef.current = generateGoogleNonce();
  }

  useEffect(() => {
    const clientId = getGoogleClientId();
    if (!clientId) return;
    let cancelled = false;

    loadGoogleScript()
      .then(() => {
        if (cancelled || typeof window === "undefined") return;
        const { prompt } = initGoogleSignIn(
          clientId,
          async (credential) => {
            setError(null);
            setSuccess(null);
            setPending("google");
            try {
              await linkProvider({
                provider: "google",
                token: credential,
                accessToken,
                nonce: googleNonceRef.current,
              });
              await refreshUser();
              setSuccess(connectedAccountsCopy.googleLinked);
            } catch (err) {
              if (err.code === "provider_account_already_linked") {
                setError(connectedAccountsCopy.googleLinkedElsewhere);
              } else if (err.code === "already_linked") {
                setError(connectedAccountsCopy.googleAlreadyLinked);
              } else {
                setError(errorMessage(err, errorCopy.auth.linkFailed));
              }
            } finally {
              setPending(null);
            }
          },
          (msg) => setError(msg || errorCopy.auth.linkFailed),
          { nonce: googleNonceRef.current }
        );
        googlePromptRef.current = prompt;
        setGoogleReady(true);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err, connectedAccountsCopy.googleUnavailable));
      });

    return () => {
      cancelled = true;
      googlePromptRef.current = null;
    };
    // GIS callback wired once; accessToken/refreshUser are stable.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const fbAppId = getFacebookAppId();
    if (!fbAppId) return;
    let cancelled = false;
    initFacebook(fbAppId)
      .then(() => {
        if (!cancelled) setFacebookReady(true);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err, errorCopy.auth.facebookUnavailable));
      });
    return () => {
      cancelled = true;
    };
  }, [errorCopy.auth.facebookUnavailable, errorMessage]);

  const handleConnectFacebook = async () => {
    setError(null);
    setSuccess(null);
    setPending("facebook");
    try {
      const fbToken = await loginWithFacebookPopup();
      await linkProvider({ provider: "facebook", token: fbToken, accessToken });
      await refreshUser();
      setSuccess(connectedAccountsCopy.facebookLinked);
    } catch (err) {
      if (err.code === "provider_account_already_linked") {
        setError(connectedAccountsCopy.facebookLinkedElsewhere);
      } else if (err.code === "already_linked") {
        setError(connectedAccountsCopy.facebookAlreadyLinked);
      } else {
        setError(errorMessage(err, connectedAccountsCopy.facebookLinkFailed));
      }
    } finally {
      setPending(null);
    }
  };

  const handleDisconnect = async (provider) => {
    setError(null);
    setSuccess(null);
    setPending(provider);
    try {
      await unlinkProvider({ provider, accessToken });
      await refreshUser();
      setSuccess(connectedAccountsCopy.unlinked);
    } catch (err) {
      if (err.code === "last_login_method") {
        setError(connectedAccountsCopy.lastLoginMethod);
      } else {
        setError(errorMessage(err, errorCopy.auth.unlinkFailed));
      }
    } finally {
      setPending(null);
    }
  };

  const providers = [
    {
      key: "google",
      label: "Google",
      available: isGoogleEnabled(),
      ready: googleReady,
      onConnect: () => googlePromptRef.current?.(),
    },
    {
      key: "facebook",
      label: "Meta (Facebook)",
      available: isFacebookEnabled(),
      ready: facebookReady,
      onConnect: handleConnectFacebook,
    },
  ];

  return (
    <div className="space-y-3">
      {error && (
        <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>
      )}
      {success && (
        <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">{success}</p>
      )}

      <ul className="space-y-3">
        {providers.map((p) => {
          const linked = linkedByProvider[p.key];
          const last = isLastLoginMethod(p.key);
          const isPending = pending === p.key;
          return (
            <li
              key={p.key}
              className="flex items-center justify-between gap-3 rounded-lg border border-border bg-background p-3"
            >
              <div className="min-w-0">
                <p className="text-sm font-medium text-foreground">{p.label}</p>
                {linked ? (
                  <p className="truncate text-xs text-muted-foreground">
                    {connectedAccountsCopy.linked}
                    {linked.email_at_link ? ` · ${linked.email_at_link}` : ""}
                  </p>
                ) : !p.available ? (
                  <p className="text-xs text-muted-foreground">{connectedAccountsCopy.comingSoon}</p>
                ) : (
                  <p className="text-xs text-muted-foreground">{connectedAccountsCopy.notLinked}</p>
                )}
              </div>
              {linked ? (
                <span title={last ? connectedAccountsCopy.lastLoginTooltip : ""}>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleDisconnect(p.key)}
                    disabled={isPending || last}
                    className="gap-1.5"
                  >
                    <Trash2 size={14} /> {connectedAccountsCopy.disconnect}
                  </Button>
                </span>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={p.onConnect}
                  disabled={!p.available || !p.ready || isPending}
                  className="gap-1.5"
                >
                  <Plus size={14} /> {connectedAccountsCopy.connect}
                </Button>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
