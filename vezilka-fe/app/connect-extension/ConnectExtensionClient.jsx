"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";
import { mintExtensionToken } from "@/lib/extensionAuth";

// The extension opens this page inside chrome.identity.launchWebAuthFlow. The
// user signs in with the normal website flow; on "Authorize" we mint a dedicated
// extension token and hand it back to the extension through its redirect channel
// (redirect_uri#refresh=…&access=…), which launchWebAuthFlow captures.
export default function ConnectExtensionClient() {
  const { extensionCopy } = useLocalizedCopy();
  const { isAuthenticated, isLoading } = useAuth();
  const searchParams = useSearchParams();
  const redirectUri = searchParams.get("redirect_uri") || "";
  const state = searchParams.get("state") || "";

  const [status, setStatus] = useState("idle"); // idle | working | done | error
  const [error, setError] = useState(null);

  async function handleAuthorize() {
    setStatus("working");
    setError(null);
    try {
      const data = await mintExtensionToken(redirectUri);
      const fragment = new URLSearchParams({
        refresh: data.refresh,
        access: data.access,
        access_expires_in: String(data.accessExpiresIn ?? ""),
      });
      if (state) fragment.set("state", state);
      // Hand the token to the extension via its own redirect URL.
      window.location.replace(`${data.redirectUri}#${fragment.toString()}`);
      setStatus("done");
    } catch (e) {
      setError(e.status === 400 ? extensionCopy.errorNotAllowed : extensionCopy.errorGeneric);
      setStatus("error");
    }
  }

  return (
    <main className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center gap-4 px-4 text-center">
      {!redirectUri ? (
        <p className="text-muted-foreground">{extensionCopy.errorInvalidRequest}</p>
      ) : isLoading ? (
        <p className="text-muted-foreground">{extensionCopy.loadingSession}</p>
      ) : !isAuthenticated ? (
        <>
          <h1 className="text-xl font-semibold">{extensionCopy.title}</h1>
          <p className="text-muted-foreground">{extensionCopy.needLogin}</p>
          <Link
            href={`/login?next=${encodeURIComponent(`/connect-extension?${searchParams.toString()}`)}`}
          >
            <Button>{extensionCopy.loginCta}</Button>
          </Link>
        </>
      ) : status === "done" ? (
        <>
          <h1 className="text-xl font-semibold">{extensionCopy.title}</h1>
          <p className="text-muted-foreground">{extensionCopy.success}</p>
        </>
      ) : (
        <>
          <h1 className="text-xl font-semibold">{extensionCopy.title}</h1>
          <p className="text-muted-foreground">{extensionCopy.intro}</p>
          <Button onClick={handleAuthorize} disabled={status === "working"}>
            {status === "working" ? extensionCopy.authorizing : extensionCopy.authorizeCta}
          </Button>
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
        </>
      )}
    </main>
  );
}
