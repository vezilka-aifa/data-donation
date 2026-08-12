"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import { Loader2, ExternalLink, FileText } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { fetchProtectedMediaAsBlobUrl } from "@/lib/protectedMedia";

const IMAGE_EXTS = new Set([".png", ".jpg", ".jpeg"]);

// Render one bearer-protected review file inline. The endpoints are auth-gated,
// so we fetch the bytes as a blob URL (which carries the file's content-type and
// sidesteps nginx's X-Frame-Options). PDFs render in the browser's native
// iframe viewer, images in an <img>; TIFF/unknown fall back to a new-tab link.
// `extension` is the lowercased ".pdf"/".png"/… (absent for handwriting images,
// which are always validated jpg/png → treated as an image).
export default function InlineMediaViewer({ url, extension }) {
  const { errorCopy, reviewCopy, errorMessage } = useLocalizedCopy();
  const { accessToken } = useAuth();
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!url) return undefined;
    let active = true;
    let created = null;
    (async () => {
      try {
        const u = await fetchProtectedMediaAsBlobUrl(url, { accessToken });
        if (!active) {
          URL.revokeObjectURL(u);
          return;
        }
        created = u;
        setBlobUrl(u);
      } catch (e) {
        if (active) setError(errorMessage(e, errorCopy.review.mediaFailed));
      }
    })();
    return () => {
      active = false;
      if (created) URL.revokeObjectURL(created);
    };
  }, [url, accessToken, errorCopy.review.mediaFailed, errorMessage]);

  if (error) {
    return <p className="text-sm text-destructive">{error}</p>;
  }
  if (!blobUrl) {
    return (
      <div className="flex items-center gap-2 py-3 text-sm text-muted-foreground">
        <Loader2 size={16} className="animate-spin" /> {reviewCopy.mediaLoading}
      </div>
    );
  }

  const ext = (extension || "").toLowerCase();
  const isPdf = ext === ".pdf";
  const isImage = ext === "" || IMAGE_EXTS.has(ext);
  // Mobile browsers (iOS WebKit, Android Chrome) can't render a PDF inside an
  // iframe - it shows blank. navigator.pdfViewerEnabled is false there; fall
  // back to a tap-to-open card (opening the blob as a top-level navigation,
  // which phones DO render). Undefined (old browsers) → assume inline works.
  const canInlinePdf =
    typeof navigator === "undefined" || navigator.pdfViewerEnabled !== false;

  const newTab = (
    <a
      href={blobUrl}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
    >
      <ExternalLink size={12} /> {reviewCopy.openInNewTab}
    </a>
  );

  // PDF on a browser without an inline viewer (phones): a tap-to-open card
  // instead of a blank iframe.
  if (isPdf && !canInlinePdf) {
    return (
      <a
        href={blobUrl}
        target="_blank"
        rel="noopener noreferrer"
        className="flex flex-col items-center gap-2 rounded-lg border border-border bg-secondary/30 p-6 text-center text-sm text-foreground transition-colors hover:bg-secondary/50"
      >
        <FileText size={28} className="text-muted-foreground" />
        <span>{reviewCopy.previewMobilePdf}</span>
        <span className="inline-flex items-center gap-1 font-medium text-primary">
          <ExternalLink size={14} /> {reviewCopy.openInNewTab}
        </span>
      </a>
    );
  }

  return (
    <div className="space-y-2">
      {isPdf ? (
        <iframe
          src={blobUrl}
          title={reviewCopy.openInNewTab}
          className="h-[75vh] w-full rounded-lg border border-border"
        />
      ) : isImage ? (
        // eslint-disable-next-line @next/next/no-img-element -- blob: URL, not an optimizable asset
        <img
          src={blobUrl}
          alt=""
          className="max-h-[75vh] w-full rounded-lg bg-secondary/30 object-contain"
        />
      ) : (
        <p className="text-sm text-muted-foreground">{reviewCopy.previewUnavailable}</p>
      )}
      <div className="flex justify-end">{newTab}</div>
    </div>
  );
}
