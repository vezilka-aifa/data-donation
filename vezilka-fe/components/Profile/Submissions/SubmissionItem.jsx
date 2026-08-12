"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import {
  Mic,
  PenTool,
  FileText,
  Upload,
  ClipboardCheck,
  Download,
  Info,
  Trash2,
  User,
} from "lucide-react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";
import { downloadOCRSubmissionArtifact } from "@/lib/userSubmissions";
import { statusBadgeFor } from "./submissionStatus";

import { deleteSubmission } from "@/lib/deleteSubmission";
import DeleteSubmissionDialog from "./DeleteSubmissionDialog";

function iconFor(type) {
  if (type === "audio") return Mic;
  if (type === "handwritten") return PenTool;
  if (type === "ocr") return FileText;
  if (type === "raw_text") return Upload;
  if (type === "scanned_checks") return ClipboardCheck;
  return FileText;
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return null;
  const mb = bytes / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(1)} MB`;
  return `${Math.round(bytes / 1024)} KB`;
}

function triggerBlobDownload(blob, fileName) {
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = fileName || "skeniran-dokument.pdf";
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  // #182: defer the revoke. Older Safari starts the download asynchronously
  // and a synchronous revoke can race the navigation, yielding a "Failed
  // to fetch" toast even though the click() succeeded. 1s is comfortably
  // longer than every browser's initiate-download window.
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

export default function SubmissionItem({ entry, type, displayIndex, onOpenDetails, member = null, readOnly = false }) {
  const { donationFlowCopy, errorCopy, formatLocale, submissionItemCopy, submissionStatusCopy, errorMessage } = useLocalizedCopy();
  const router = useRouter();
  const { accessToken, reloadSubmissions } = useAuth();
  const [isDownloading, setIsDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const isOcr = type === "ocr";
  const isRawText = type === "raw_text";
  const isScannedCheck = type === "scanned_checks";
  const status = entry.status?.toUpperCase();
  const { label, cls } = statusBadgeFor(type, entry.status, submissionStatusCopy);
  const Icon = iconFor(type);

  const expiresAt = entry.expires_at ? new Date(entry.expires_at) : null;
  const editExpiresAt = entry.edit_expires_at ? new Date(entry.edit_expires_at) : null;
  const isExpired = Boolean(
    isOcr &&
      expiresAt &&
      !Number.isNaN(expiresAt.getTime()) &&
      expiresAt.getTime() <= Date.now()
  );
  const isEditExpired = Boolean(
    isOcr &&
      editExpiresAt &&
      !Number.isNaN(editExpiresAt.getTime()) &&
      editExpiresAt.getTime() <= Date.now()
  );
  const canDownload = Boolean(
    isOcr &&
      entry.is_download_available &&
      entry.download_url &&
      !isExpired &&
      !isDownloading
  );
  const canResume = Boolean(isOcr && entry.can_resume && !isEditExpired);
  // Scanned-text corrections resume from /profile while the claim is
  // still ACTIVE and inside its TTL. Computed FE-side from the fields the
  // profile feed already exposes (status + expires_at) - no can_resume
  // serializer field needed. Resume is JWT-only (profile is auth-gated).
  const canResumeCheck = Boolean(
    isScannedCheck &&
      status === "ACTIVE" &&
      expiresAt &&
      !Number.isNaN(expiresAt.getTime()) &&
      expiresAt.getTime() > Date.now()
  );
  const isCompleted = status === "COMPLETED";

  let title;
  if (isOcr) title = entry.document_name || submissionItemCopy.ocrTitle(displayIndex);
  else if (isRawText) {
    // List the donated file names as the title (truncated with an ellipsis by
    // the `truncate` class below when they overflow - the full list is in the
    // „Повеќе" dialog). Fall back to the generic label if names are missing.
    const fileNames = (Array.isArray(entry.files) ? entry.files : [])
      .map((f) => f.original_filename)
      .filter(Boolean);
    title = fileNames.length
      ? fileNames.join(", ")
      : submissionItemCopy.rawTextTitle(displayIndex);
  } else if (isScannedCheck) title = entry.document_title || submissionItemCopy.checkTitle(displayIndex);
  else title = entry.digital_text;

  const titleLang = isRawText ? undefined : "mk";
  let subtitle = "";
  if (isOcr) {
    subtitle = [
      Number.isFinite(entry.page_count) ? submissionItemCopy.pages(entry.page_count) : null,
      canResume && editExpiresAt && !Number.isNaN(editExpiresAt.getTime())
        ? submissionItemCopy.editUntil(editExpiresAt.toLocaleDateString(formatLocale))
        : null,
      !canResume && expiresAt && !Number.isNaN(expiresAt.getTime())
        ? submissionItemCopy.expiresOn(expiresAt.toLocaleDateString(formatLocale))
        : null,
    ]
      .filter(Boolean)
      .join(" · ");
  } else if (isRawText) {
    const fileCount = Number(entry.file_count ?? entry.files?.length ?? 0);
    const sizeLabel = formatBytes(Number(entry.total_size_bytes));
    subtitle = [
      `${fileCount} ${donationFlowCopy.fileWord(fileCount)}`,
      sizeLabel,
    ]
      .filter(Boolean)
      .join(" · ");
  } else if (isScannedCheck) {
    const pageCount = Number(entry.page_count ?? entry.claimed_page_indices?.length ?? 0);
    subtitle = [
      `${pageCount} ${donationFlowCopy.pageWord(pageCount)}`,
      entry.awarded_points ? submissionItemCopy.points(entry.awarded_points) : null,
      canResumeCheck && expiresAt && !Number.isNaN(expiresAt.getTime())
        ? submissionItemCopy.deadline(expiresAt.toLocaleDateString(formatLocale))
        : null,
    ]
      .filter(Boolean)
      .join(" · ");
  } else {
    subtitle = `${submissionItemCopy.characters(entry.character_length)}${
      type === "audio" && entry.audio_duration
        ? submissionItemCopy.durationSuffix(entry.audio_duration)
        : ""
    }`;
  }

  const handleDownload = async () => {
    if (!isOcr || !canDownload) return;
    setIsDownloading(true);
    setDownloadError("");
    try {
      const { blob, filename } = await downloadOCRSubmissionArtifact({
        downloadUrl: entry.download_url,
        accessToken,
      });
      triggerBlobDownload(blob, filename || entry.file_name || "skeniran-dokument.pdf");
    } catch (error) {
      setDownloadError(errorMessage(error, errorCopy.profile.downloadFailed));
    } finally {
      setIsDownloading(false);
    }
  };

  const handleResume = () => {
    if (!canResume) return;
    router.push(`/ocr?resumeJobId=${entry.id}`);
  };

  const handleResumeCheck = () => {
    if (!canResumeCheck) return;
    router.push(`/check-text?resumeClaimId=${entry.id}`);
  };

  const handleConfirmDelete = async () => {
    if (isDeleting) return;
    setIsDeleting(true);
    setDeleteError("");
    try {
      await deleteSubmission({ kind: type, id: entry.id, accessToken });
      // The row disappears once the refreshed feed lands - this component
      // unmounts, so no further state updates on the success path.
      await reloadSubmissions();
    } catch (error) {
      setDeleteError(errorMessage(error, errorCopy.profile.deleteFailed));
      setIsDeleting(false);
      setConfirmingDelete(false);
    }
  };

  return (
    <>
    <div className="flex flex-col gap-3 rounded-lg bg-secondary/50 px-4 py-3 sm:flex-row sm:items-center">
      {member && (
        <Link
          href={`/u/${encodeURIComponent(member.username)}`}
          className="flex min-w-0 items-center gap-1.5 hover:underline sm:w-[140px] sm:shrink-0"
        >
          <span className="flex h-6 w-6 shrink-0 items-center justify-center overflow-hidden rounded-full bg-secondary">
            {member.avatar_url ? (
              // eslint-disable-next-line @next/next/no-img-element -- same-origin /media avatar
              <img src={member.avatar_url} alt={member.username} className="h-full w-full object-cover" />
            ) : (
              <User size={12} className="text-muted-foreground" />
            )}
          </span>
          <span className="truncate text-xs font-medium text-foreground">{member.username}</span>
        </Link>
      )}
      <div className="flex items-center justify-center text-muted-foreground">
        <Icon size={16} />
      </div>
      <div className="hidden h-6 w-px bg-border shrink-0 sm:block" />
      <div className="w-full min-w-0 sm:flex-1">
        <p lang={titleLang} className="text-sm font-medium text-foreground truncate max-w-[500px]">{title}</p>
        <span className="text-xs text-muted-foreground">{subtitle}</span>
        {isOcr && (
          <p className={`mt-1 text-xs ${isExpired || isEditExpired ? "text-destructive" : "text-muted-foreground"}`}>
            {canResume
              ? submissionItemCopy.ocrHints.resume
              : isEditExpired
              ? submissionItemCopy.ocrHints.editExpired
              : isExpired
              ? submissionItemCopy.ocrHints.expired
              : isCompleted
              ? submissionItemCopy.ocrHints.completed
              : submissionItemCopy.ocrHints.unavailable}
          </p>
        )}
        {downloadError && <p className="mt-1 text-xs text-destructive">{downloadError}</p>}
        {deleteError && <p className="mt-1 text-xs text-destructive">{deleteError}</p>}
      </div>
      <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:justify-end">
        {onOpenDetails && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onOpenDetails}
            className="gap-1.5 flex-1 sm:flex-none"
          >
            <Info size={14} />
            {submissionItemCopy.more}
          </Button>
        )}
        {!readOnly && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setConfirmingDelete(true)}
            disabled={isDeleting}
            aria-label={submissionItemCopy.delete}
            title={submissionItemCopy.delete}
            className="flex-1 sm:flex-none text-destructive hover:text-destructive"
          >
            <Trash2 size={14} />
          </Button>
        )}
        {!readOnly && canResume && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleResume}
            className="flex-1 sm:flex-none"
          >
            {submissionItemCopy.resume}
          </Button>
        )}
        {!readOnly && canResumeCheck && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleResumeCheck}
            className="flex-1 sm:flex-none"
          >
            {submissionItemCopy.resume}
          </Button>
        )}
        {!readOnly && isOcr && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleDownload}
            disabled={!canDownload}
            className="gap-1.5 flex-1 sm:flex-none"
          >
            <Download size={14} />
            {isDownloading ? submissionItemCopy.downloading : submissionItemCopy.download}
          </Button>
        )}
        {isOcr && isExpired && (
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full whitespace-nowrap bg-destructive/10 text-destructive">
            {submissionItemCopy.expiredBadge}
          </span>
        )}
        <span className={`text-xs font-semibold px-2.5 py-1 rounded-full whitespace-nowrap ${cls}`}>
          {label}
        </span>
      </div>
    </div>
    {confirmingDelete && (
      <DeleteSubmissionDialog
        onConfirm={handleConfirmDelete}
        onClose={() => setConfirmingDelete(false)}
        isDeleting={isDeleting}
      />
    )}
    </>
  );
}
