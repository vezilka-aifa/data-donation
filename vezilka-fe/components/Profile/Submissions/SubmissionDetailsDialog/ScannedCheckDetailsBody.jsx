"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { DetailField, DetailGrid, formatDateTime } from "./shared";
import { statusLabelFor } from "../submissionStatus";

export default function ScannedCheckDetailsBody({ entry }) {
  const { submissionDetailsCopy, submissionStatusCopy, formatLocale } = useLocalizedCopy();
  const statusHints = submissionDetailsCopy.scannedCheckHints;
  const status = entry.status?.toUpperCase();
  const pageCount =
    Number(entry.page_count ?? entry.claimed_page_indices?.length ?? 0) || 0;
  const pageIndices = Array.isArray(entry.claimed_page_indices)
    ? entry.claimed_page_indices.map((i) => i + 1).join(", ")
    : null;

  return (
    <div className="space-y-5">
      {statusHints[status] && (
        <p className="rounded-lg bg-secondary/40 px-3 py-2 text-sm text-muted-foreground">
          {statusHints[status]}
        </p>
      )}

      <DetailGrid>
        <DetailField label={submissionDetailsCopy.fields.status}>{statusLabelFor("scanned_checks", entry.status, submissionStatusCopy)}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.document}><span lang="mk">{entry.document_title || "-"}</span></DetailField>
        <DetailField label={submissionDetailsCopy.fields.pages}>{pageCount}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.points}>{entry.awarded_points ?? "-"}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.startedAt}>
          {formatDateTime(entry.claimed_at, formatLocale)}
        </DetailField>
        <DetailField label={submissionDetailsCopy.fields.submittedAt}>
          {formatDateTime(entry.submitted_at, formatLocale) || "-"}
        </DetailField>
      </DetailGrid>

      {pageIndices && (
        <DetailField label={submissionDetailsCopy.fields.reservedPages}>
          <p className="text-sm text-muted-foreground break-words">
            {pageIndices}
          </p>
        </DetailField>
      )}
    </div>
  );
}
