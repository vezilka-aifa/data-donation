"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { fetchProtectedMediaAsBlobUrl } from "@/lib/protectedMedia";
import { DetailField, DetailGrid, formatDateTime } from "./shared";
import { statusLabelFor } from "../submissionStatus";

export default function AudioDetailsBody({ entry }) {
  const { dialectLabel, errorCopy, submissionDetailsCopy, submissionStatusCopy, errorMessage } = useLocalizedCopy();
  const { accessToken } = useAuth();
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!entry?.id || !accessToken) return;
    let active = true;
    let urlForCleanup = null;
    (async () => {
      try {
        const url = await fetchProtectedMediaAsBlobUrl(
          `/api/submissions/audio/${entry.id}/file/`,
          { accessToken },
        );
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        urlForCleanup = url;
        setBlobUrl(url);
      } catch (err) {
        if (!active) return;
        setError(errorMessage(err, errorCopy.profile.audioLoadFailed));
      }
    })();
    return () => {
      active = false;
      if (urlForCleanup) URL.revokeObjectURL(urlForCleanup);
    };
  }, [entry?.id, accessToken, errorCopy.profile.audioLoadFailed, errorMessage]);

  return (
    <div className="space-y-5">
      <div>
        {error ? (
          <p className="text-sm text-destructive">{error}</p>
        ) : blobUrl ? (
          <audio controls src={blobUrl} className="w-full" />
        ) : (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 size={16} className="animate-spin" />
            {submissionDetailsCopy.audio.loading}
          </div>
        )}
      </div>

      <DetailGrid>
        <DetailField label={submissionDetailsCopy.fields.status}>{statusLabelFor("audio", entry.status, submissionStatusCopy)}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.dialect}>{dialectLabel(entry.dialect)}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.duration}>
          {entry.audio_duration ? submissionDetailsCopy.audio.durationSeconds(entry.audio_duration) : "-"}
        </DetailField>
        <DetailField label={submissionDetailsCopy.fields.characters}>{entry.character_length}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.points}>{entry.awarded_points ?? "-"}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.created}>{formatDateTime(entry.created_at, formatLocale)}</DetailField>
      </DetailGrid>

      {entry.rejection_reason && (
        <DetailField label={submissionDetailsCopy.fields.rejectionReason}>
          <p className="whitespace-pre-wrap">{entry.rejection_reason}</p>
        </DetailField>
      )}

      {entry.digital_text && (
        <DetailField label={submissionDetailsCopy.fields.sourceText}>
          <p lang="mk" className="whitespace-pre-wrap rounded-lg bg-secondary/40 p-3 text-sm leading-relaxed">
            {entry.digital_text}
          </p>
        </DetailField>
      )}
    </div>
  );
}
