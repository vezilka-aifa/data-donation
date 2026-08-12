"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { DetailField, DetailGrid, formatDateTime } from "./shared";
import { statusLabelFor } from "../submissionStatus";

export default function OCRDetailsBody({ entry }) {
  const { submissionDetailsCopy, submissionStatusCopy, formatLocale } = useLocalizedCopy();
  const statusHints = submissionDetailsCopy.ocrHints;
  const status = entry.status?.toUpperCase();
  return (
    <div className="space-y-5">
      {statusHints[status] && (
        <p className="rounded-lg bg-secondary/40 px-3 py-2 text-sm text-muted-foreground">
          {statusHints[status]}
        </p>
      )}

      <DetailGrid>
        <DetailField label={submissionDetailsCopy.fields.status}>{statusLabelFor("ocr", entry.status, submissionStatusCopy)}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.pages}>{entry.page_count ?? "-"}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.created}>
          {formatDateTime(entry.created_at, formatLocale)}
        </DetailField>
        {/* These three are status-specific: a draft has no completion/download,
            a completed job has no edit window. Let DetailField hide whichever
            don't apply (no `|| "-"`) instead of printing empty rows. */}
        <DetailField label={submissionDetailsCopy.fields.completed}>
          {formatDateTime(entry.completed_at, formatLocale)}
        </DetailField>
        <DetailField label={submissionDetailsCopy.fields.downloadUntil}>
          {formatDateTime(entry.expires_at, formatLocale)}
        </DetailField>
        <DetailField label={submissionDetailsCopy.fields.editUntil}>
          {formatDateTime(entry.edit_expires_at, formatLocale)}
        </DetailField>
      </DetailGrid>

      {entry.is_download_available && entry.download_url && (
        <DetailField label={submissionDetailsCopy.fields.download}>
          <p className="text-sm text-muted-foreground">
            {submissionDetailsCopy.ocrDownloadNote}
          </p>
        </DetailField>
      )}
    </div>
  );
}
