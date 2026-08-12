"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { Download, FileText, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";
import { fetchProtectedMediaAsBlobUrl } from "@/lib/protectedMedia";
import { DetailField, DetailGrid, formatBytes, formatDateTime } from "./shared";
import { statusLabelFor } from "../submissionStatus";

function triggerDownload(blobUrl, filename) {
  const anchor = document.createElement("a");
  anchor.href = blobUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  // Same Safari quirk as in SubmissionItem.triggerBlobDownload - defer
  // the revoke past the initiate-download window.
  setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
}

export default function RawTextDetailsBody({ entry }) {
  const { errorCopy, submissionDetailsCopy, submissionStatusCopy, errorMessage } = useLocalizedCopy();
  const { accessToken } = useAuth();
  const [activeDownloadId, setActiveDownloadId] = useState(null);
  const [error, setError] = useState("");

  const files = Array.isArray(entry?.files) ? entry.files : [];

  const handleDownload = async (file) => {
    if (!file?.download_url) return;
    setError("");
    setActiveDownloadId(file.id);
    try {
      const url = await fetchProtectedMediaAsBlobUrl(file.download_url, {
        accessToken,
      });
      triggerDownload(url, file.original_filename || "donation");
    } catch (err) {
      setError(errorMessage(err, errorCopy.profile.downloadFailed));
    } finally {
      setActiveDownloadId(null);
    }
  };

  const totalSize = files.reduce(
    (sum, f) => sum + (Number(f.size_bytes) || 0),
    0,
  );

  return (
    <div className="space-y-5">
      <DetailGrid>
        <DetailField label={submissionDetailsCopy.fields.status}>{statusLabelFor("raw_text", entry.status, submissionStatusCopy)}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.files}>{files.length}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.totalSize}>
          {formatBytes(totalSize) || "-"}
        </DetailField>
        <DetailField label={submissionDetailsCopy.fields.points}>{entry.awarded_points ?? "-"}</DetailField>
        <DetailField label={submissionDetailsCopy.fields.created}>
          {formatDateTime(entry.created_at, formatLocale)}
        </DetailField>
        <DetailField label={submissionDetailsCopy.fields.updated}>
          {formatDateTime(entry.updated_at, formatLocale)}
        </DetailField>
      </DetailGrid>

      {entry.rejection_reason && (
        <DetailField label={submissionDetailsCopy.fields.rejectionReason}>
          <p className="whitespace-pre-wrap">{entry.rejection_reason}</p>
        </DetailField>
      )}

      {error && <p className="text-sm text-destructive">{error}</p>}

      {files.length === 0 ? (
        <p className="text-sm text-muted-foreground">{submissionDetailsCopy.rawText.noFiles}</p>
      ) : (
        <ul className="divide-y divide-border rounded-lg bg-secondary/30">
          {files.map((file) => (
            <li
              key={file.id}
              className="flex items-center justify-between gap-3 px-3 py-2"
            >
              <div className="flex min-w-0 items-center gap-2">
                <FileText
                  size={16}
                  className="shrink-0 text-muted-foreground"
                />
                <div className="min-w-0">
                  <p className="truncate text-sm text-foreground">
                    {file.original_filename || "-"}
                  </p>
                  <p className="text-[11px] text-muted-foreground">
                    {file.mime_type || "-"}
                    {formatBytes(file.size_bytes)
                      ? ` · ${formatBytes(file.size_bytes)}`
                      : ""}
                  </p>
                </div>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => handleDownload(file)}
                disabled={activeDownloadId === file.id}
                className="gap-1.5"
              >
                {activeDownloadId === file.id ? (
                  <>
                    <Loader2 size={14} className="animate-spin" />
                    {submissionDetailsCopy.rawText.downloading}
                  </>
                ) : (
                  <>
                    <Download size={14} />
                    {submissionDetailsCopy.rawText.download}
                  </>
                )}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
