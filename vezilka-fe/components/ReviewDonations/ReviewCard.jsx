"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { fetchProtectedMediaAsBlobUrl } from "@/lib/protectedMedia";
import InlineMediaViewer from "./InlineMediaViewer";

// A donated file rendered inline (raw-text document, or a donor's self-uploaded
// source file). PDFs/images preview in the card; other formats fall back to a
// new-tab link inside the viewer. Filename stays anonymized (extension only).
function OpenFileCard({ file, heading }) {
  if (!file) return null;
  return (
    <div className="card-heritage-static">
      <h3 className="mb-3 font-display text-base font-bold text-foreground">
        {heading}
      </h3>
      <InlineMediaViewer key={file.url} url={file.url} extension={file.extension} />
    </div>
  );
}

// One "Изворен текст" (source) card per audio/handwritten donation: shows the
// donor-uploaded source FILE inline when present, otherwise the source TEXT
// (a system text, or the donor's own typed text). Never both - the source is
// whichever the donor provided.
function SourceCard({ donation }) {
  const { reviewCopy } = useLocalizedCopy();
  const file = donation?.source_file?.url ? donation.source_file : null;
  const text = donation?.text || donation?.digital_text;
  if (!file && !text) return null;
  return (
    <div className="card-heritage-static">
      <h3 className="mb-2 font-display text-base font-bold text-foreground">
        {reviewCopy.sourceFileHeading}
      </h3>
      {donation?.source_book && (
        <p lang="mk" className="mb-2 text-xs italic text-muted-foreground">{donation.source_book}</p>
      )}
      {file ? (
        <InlineMediaViewer key={file.url} url={file.url} extension={file.extension} />
      ) : (
        <p lang="mk" className="whitespace-pre-wrap rounded-lg bg-secondary/40 p-3 text-sm leading-relaxed text-foreground">
          {text}
        </p>
      )}
    </div>
  );
}

function AudioReview({ donation }) {
  const { errorCopy, reviewCopy, errorMessage } = useLocalizedCopy();
  const { accessToken } = useAuth();
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!donation?.audio_url) return undefined;
    let active = true;
    let created = null;
    (async () => {
      try {
        const url = await fetchProtectedMediaAsBlobUrl(donation.audio_url, { accessToken });
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        created = url;
        setBlobUrl(url);
      } catch (e) {
        if (active) setError(errorMessage(e, errorCopy.review.mediaFailed));
      }
    })();
    return () => {
      active = false;
      if (created) URL.revokeObjectURL(created);
    };
  }, [donation?.audio_url, accessToken, errorCopy.review.mediaFailed, errorMessage]);

  return (
    <div className="space-y-4">
      <div className="card-heritage-static">
        <h3 className="mb-3 font-display text-base font-bold text-foreground">
          {reviewCopy.donorAudioHeading}
        </h3>
        {error ? (
          <p className="text-sm text-destructive">{error}</p>
        ) : blobUrl ? (
          <audio controls src={blobUrl} className="w-full" />
        ) : (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 size={16} className="animate-spin" /> {reviewCopy.mediaLoading}
          </div>
        )}
      </div>
      <SourceCard donation={donation} />
    </div>
  );
}

function HandwritingReview({ donation }) {
  const { reviewCopy } = useLocalizedCopy();
  // Same layout as audio: media on top, a single text card below. The donor's
  // handwriting images render inline.
  const images = donation?.images ?? [];

  return (
    <div className="space-y-4">
      {images.length > 0 && (
        <div className="card-heritage-static space-y-3">
          <h3 className="font-display text-base font-bold text-foreground">
            {reviewCopy.imagesHeading}
          </h3>
          {/* Multiple handwriting pages live in one scrollable box (an iframe
              can't hold several separate image blobs; a scroll container gives
              the same "one scrollable view"). Single image: no inner scroll. */}
          <div
            className={
              images.length > 1
                ? "max-h-[75vh] space-y-4 overflow-y-auto rounded-lg border border-border bg-secondary/20 p-3"
                : "space-y-4"
            }
          >
            {images.map((img, i) => (
              <div key={img.id} className="space-y-1.5">
                <p className="text-xs text-muted-foreground">{reviewCopy.imageItem(i + 1)}</p>
                <InlineMediaViewer key={img.url} url={img.url} />
              </div>
            ))}
          </div>
        </div>
      )}
      <SourceCard donation={donation} />
    </div>
  );
}

function TextReview({ donation }) {
  const { reviewCopy } = useLocalizedCopy();
  const file = donation?.file ?? null;
  if (!file) return null;
  return <OpenFileCard file={file} heading={reviewCopy.filesHeading} />;
}

export default function ReviewCard({ type, donation }) {
  const { reviewCopy } = useLocalizedCopy();
  const body =
    type === "audio" ? (
      <AudioReview donation={donation} />
    ) : type === "handwritten" ? (
      <HandwritingReview donation={donation} />
    ) : (
      <TextReview donation={donation} />
    );
  return (
    <div className="space-y-3">
      {typeof donation?.donor_is_anonymous === "boolean" && (
        <p className="text-xs italic text-muted-foreground">
          {donation.donor_is_anonymous
            ? reviewCopy.donorAnonymous
            : reviewCopy.donorRegistered}
        </p>
      )}
      {body}
    </div>
  );
}
