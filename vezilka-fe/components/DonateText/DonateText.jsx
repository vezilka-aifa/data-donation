'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { useRef, useState } from 'react';
import { Upload, Trash2, Loader2, CheckCircle2, FileText } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/components/ui/toast';
import { Button } from '@/components/ui/button';
import DonationPageHeader from '@/components/ui/donation-page-header';
import DialogVideoTutorial from '@/components/LoadDialogs/DialogVideoTutorial/DialogVideoTutorial';
import LoadDialogs from '@/components/LoadDialogs/LoadDialogs';
import DialogAnonLimit from '@/components/LoadDialogs/DialogAnonLimit/DialogAnonLimit';

import { throttleMessage, isAnonDailyLimit } from '@/lib/throttleMessage';
import { submitRawTextDonation } from '@/lib/submitRawText';

const ACCEPTED_EXTS = ['.pdf', '.png', '.jpg', '.jpeg', '.tiff', '.tif', '.doc', '.docx'];
const MAX_FILE_COUNT = 25;
const MAX_TOTAL_BYTES = 600 * 1024 * 1024;

function formatBytes(bytes) {
  const mb = bytes / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(1)} MB`;
  const kb = bytes / 1024;
  if (kb >= 1) return `${kb.toFixed(0)} KB`;
  return `${bytes} B`;
}

function hasAcceptedExt(name) {
  const lower = (name || '').toLowerCase();
  return ACCEPTED_EXTS.some((ext) => lower.endsWith(ext));
}

export default function DonateText() {
  const { TUTORIALS, donateTextCopy, donationCopy, donationFlowCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const [files, setFiles] = useState([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [lastDonation, setLastDonation] = useState(null);
  const [anonLimited, setAnonLimited] = useState(false);
  const [showVideoTutorial, setShowVideoTutorial] = useState(false);
  const fileInputRef = useRef(null);
  const { accessToken } = useAuth();
  const toast = useToast();

  const totalBytes = files.reduce((sum, f) => sum + (f.size || 0), 0);

  const addFiles = (incoming) => {
    if (!incoming || incoming.length === 0) return;
    const rejected = [];
    const accepted = [];
    for (const f of incoming) {
      if (!hasAcceptedExt(f.name)) {
        rejected.push(f.name);
      } else {
        accepted.push(f);
      }
    }
    if (rejected.length > 0) {
      toast(donateTextCopy.unsupportedFormat(rejected.join(', ')), 'error');
    }
    if (accepted.length === 0) return;

    setFiles((prev) => {
      const next = [...prev, ...accepted];
      if (next.length > MAX_FILE_COUNT) {
        toast(donateTextCopy.tooManyFiles(MAX_FILE_COUNT), 'error');
        return next.slice(0, MAX_FILE_COUNT);
      }
      const newTotal = next.reduce((sum, f) => sum + (f.size || 0), 0);
      if (newTotal > MAX_TOTAL_BYTES) {
        toast(
          donateTextCopy.totalTooBig(formatBytes(MAX_TOTAL_BYTES)),
          'error',
        );
        return prev;
      }
      return next;
    });
  };

  const removeFile = (index) => {
    setFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSubmit = async () => {
    if (files.length === 0 || isSubmitting) return;
    setIsSubmitting(true);
    try {
      const result = await submitRawTextDonation({ files, accessToken });
      setLastDonation(result);
      setFiles([]);
      toast(donateTextCopy.received);
    } catch (err) {
      if (isAnonDailyLimit(err)) {
        // Prominent, persistent register notice (not a toast).
        setAnonLimited(true);
      } else {
        toast(
          throttleMessage(err, errorCopy) || errorMessage(err, errorCopy.rawText.uploadFailed),
          'error',
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const onDrop = (event) => {
    event.preventDefault();
    setIsDragOver(false);
    if (isSubmitting) return;
    const dropped = Array.from(event.dataTransfer?.files || []);
    addFiles(dropped);
  };

  const onDragOver = (event) => {
    event.preventDefault();
    if (!isSubmitting) setIsDragOver(true);
  };

  const onDragLeave = () => setIsDragOver(false);

  const startNew = () => {
    setLastDonation(null);
    setFiles([]);
  };

  return (
    <>
    <LoadDialogs />
    <DialogAnonLimit open={anonLimited} onClose={() => setAnonLimited(false)} />
    <section className="py-10">
      <div className="container max-w-3xl space-y-6">
        <DonationPageHeader
          title={donationCopy.donateText.title}
          description={donationCopy.donateText.description}
          onShowVideoTutorial={() => setShowVideoTutorial(true)}
        />

        {lastDonation ? (
          <div className="card-heritage flex flex-col items-center py-16 text-center">
            <CheckCircle2 className="mb-4 text-primary" size={48} />
            <p className="font-medium text-foreground">{donateTextCopy.sent}</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {donateTextCopy.sentSummary(
                lastDonation.fileCount,
                donationFlowCopy.fileWord(lastDonation.fileCount),
              )}
            </p>
            {lastDonation.awardedPoints > 0 && (
              <p className="mt-2 text-sm font-semibold text-primary">
                {donateTextCopy.earnedPoints(lastDonation.awardedPoints)}
              </p>
            )}
            <Button variant="default" className="mt-6" onClick={startNew}>
              {donateTextCopy.donateMore}
            </Button>
          </div>
        ) : (
          <>
            <div
              className={`card-heritage flex flex-col items-center justify-center py-16 ${
                isSubmitting ? 'cursor-default' : 'cursor-pointer'
              } border-2 border-dashed transition-colors ${
                isDragOver
                  ? 'border-primary/60 bg-primary/5'
                  : 'border-primary/30 hover:border-primary/60'
              }`}
              onClick={isSubmitting ? undefined : () => fileInputRef.current?.click()}
              onDrop={onDrop}
              onDragOver={onDragOver}
              onDragLeave={onDragLeave}
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="mb-4 animate-spin text-primary" size={48} />
                  <p className="font-medium text-foreground">{donateTextCopy.uploading}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {donateTextCopy.slowUploadNote}
                  </p>
                </>
              ) : (
                <>
                  <Upload className="mb-4 text-primary" size={48} />
                  <p className="font-medium text-foreground">
                    {donateTextCopy.dropHint}
                  </p>
                  <p className="mt-3 text-xs text-muted-foreground">
                    {donateTextCopy.formats(donateTextCopy.acceptedFormats)}
                  </p>
                  <p className="mt-1 text-[11px] text-muted-foreground/80">
                    {donateTextCopy.limits(MAX_FILE_COUNT, formatBytes(MAX_TOTAL_BYTES))}
                  </p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    {donateTextCopy.pointsNote}
                  </p>
                </>
              )}
              <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPTED_EXTS.join(',')}
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files && e.target.files.length > 0) {
                    addFiles(Array.from(e.target.files));
                    e.target.value = '';
                  }
                }}
                disabled={isSubmitting}
              />
            </div>

            {files.length > 0 && (
              <div className="card-heritage-static space-y-3">
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <p className="text-sm font-medium text-foreground">
                    {files.length}{' '}
                    {donationFlowCopy.fileWord(files.length)} ·{' '}
                    {formatBytes(totalBytes)}
                  </p>
                  <Button
                    variant="default"
                    onClick={handleSubmit}
                    disabled={isSubmitting}
                  >
                    {isSubmitting ? donateTextCopy.submitting : donateTextCopy.submit}
                  </Button>
                </div>
                <ul className="divide-y divide-border">
                  {files.map((f, idx) => (
                    <li
                      key={`${f.name}-${idx}`}
                      className="flex items-center justify-between gap-3 py-2"
                    >
                      <div className="flex min-w-0 items-center gap-2">
                        <FileText
                          className="shrink-0 text-muted-foreground"
                          size={16}
                        />
                        <span className="truncate text-sm text-foreground">
                          {f.name}
                        </span>
                        <span className="shrink-0 text-xs text-muted-foreground">
                          {formatBytes(f.size || 0)}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeFile(idx)}
                        disabled={isSubmitting}
                        className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground disabled:opacity-50"
                        aria-label={donateTextCopy.removeFile(f.name)}
                      >
                        <Trash2 size={16} />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </div>
    </section>
    {showVideoTutorial && (
      <DialogVideoTutorial
        videoEmbed={TUTORIALS.donateText?.videoEmbed}
        title={donationFlowCopy.videoTutorialTitles.donateText}
        onClose={() => setShowVideoTutorial(false)}
      />
    )}
    </>
  );
}
