"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useMemo, useState } from "react";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { fetchProtectedMediaAsBlobUrl } from "@/lib/protectedMedia";
import { DetailField, DetailGrid, formatDateTime } from "./shared";
import { statusLabelFor } from "../submissionStatus";

export default function HandwritingDetailsBody({ entry }) {
  const { dialectLabel, errorCopy, submissionDetailsCopy, submissionStatusCopy, errorMessage } = useLocalizedCopy();
  const { accessToken } = useAuth();
  const [imageUrls, setImageUrls] = useState({});
  const [error, setError] = useState("");

  const images = useMemo(() => {
    if (Array.isArray(entry?.images) && entry.images.length > 0) {
      return entry.images;
    }
    return [];
  }, [entry?.images]);

  useEffect(() => {
    if (!entry?.id || !accessToken || images.length === 0) return;
    let active = true;
    const created = [];
    (async () => {
      try {
        for (const img of images) {
          if (!active) break;
          const url = await fetchProtectedMediaAsBlobUrl(
            `/api/submissions/handwritten/${entry.id}/images/${img.id}/`,
            { accessToken },
          );
          if (!active) {
            URL.revokeObjectURL(url);
            break;
          }
          created.push(url);
          setImageUrls((prev) => ({ ...prev, [img.id]: url }));
        }
      } catch (err) {
        if (!active) return;
        setError(errorMessage(err, errorCopy.profile.imagesLoadFailed));
      }
    })();
    return () => {
      active = false;
      for (const url of created) {
        try {
          URL.revokeObjectURL(url);
        } catch {
          // ignore
        }
      }
    };
  }, [entry?.id, accessToken, images, errorCopy.profile.imagesLoadFailed, errorMessage]);

  return (
    <div className="space-y-5">
      <div>
        {error && <p className="mb-2 text-sm text-destructive">{error}</p>}
        {images.length === 0 ? (
          <p className="text-sm text-muted-foreground">{submissionDetailsCopy.handwriting.noImages}</p>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {images.map((img) => {
              const url = imageUrls[img.id];
              return (
                <div
                  key={img.id}
                  className="aspect-square overflow-hidden rounded-lg bg-secondary/40"
                >
                  {url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={url}
                      alt={submissionDetailsCopy.handwriting.imageAlt(img.position + 1)}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full w-full items-center justify-center text-muted-foreground">
                      <Loader2 size={20} className="animate-spin" />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      <DetailGrid>
        <DetailField label={submissionDetailsCopy.fields.status}>{statusLabelFor("handwritten", entry.status, submissionStatusCopy)}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.dialect}>{dialectLabel(entry.dialect)}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.characters}>{entry.character_length}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.images}>
          {entry.image_count ?? images.length}
        </DetailField>
        <DetailField label={submissionDetailsCopy.fields.points}>{entry.awarded_points ?? "-"}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.created}>{formatDateTime(entry.created_at, formatLocale)}</DetailField>
      </DetailGrid>

      {entry.rejection_reason && (
        <DetailField label={submissionDetailsCopy.fields.rejectionReason}>
          <p className="whitespace-pre-wrap">{entry.rejection_reason}</p>
        </DetailField>
      )}

      {entry.digital_text && (
        <DetailField label={submissionDetailsCopy.fields.transcribedText}>
          <p lang="mk" className="whitespace-pre-wrap rounded-lg bg-secondary/40 p-3 text-sm leading-relaxed">
            {entry.digital_text}
          </p>
        </DetailField>
      )}
    </div>
  );
}
