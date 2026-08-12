'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { useState, useRef, useEffect, useEffectEvent } from 'react';
import dynamic from 'next/dynamic';
import { useSearchParams } from 'next/navigation';
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { Upload, Trash2, Loader2, LayoutGrid } from 'lucide-react';
import { Button } from '@/components/ui/button';
import DialogVideoTutorial from '@/components/LoadDialogs/DialogVideoTutorial/DialogVideoTutorial';
import DialogOCRViewPicker from '@/components/LoadDialogs/DialogOCRViewPicker/DialogOCRViewPicker';
import OCRTextView from './OCRTextView/OCRTextView';
import DonationPageHeader from '@/components/ui/donation-page-header';

import { uploadOCR, getOCRStatus, getOCRResumeSnapshot, getOCRPreviewDocument, updateOCR, submitOCR, cancelOCR } from '@/lib/ocr';
import { calcOcrPoints } from '@/utils/reading-text-utils';
import { validateOCRUpload } from '@/lib/uploadLimits';

// react-pdf + pdfjs (~800 KB) + the AnnotationLayer/TextLayer CSS all
// live inside OCRViewer. Dynamic-import it so the chunk only loads
// when a job is actually being worked on - fresh /ocr landings (no
// jobId) don't pay for pdfjs at all. ssr: false because pdfjs needs
// the browser.
const OCRViewer = dynamic(() => import('./OCRViewer/OCRViewer'), {
  ssr: false,
  loading: () => (
    <div className="card-heritage-static flex items-center justify-center min-h-[400px] text-muted-foreground">
      <Loader2 size={28} className="animate-spin text-primary" />
    </div>
  ),
});

const getInitialOcrProgress = () => ({
  pageCount: null,
  processedPageCount: 0,
  totalBatchCount: 1,
  completedBatchCount: 0,
});

const getFriendlyOcrError = (err, fallback, copy, errorMessage) => {
  if (err?.status === 429) {
    const detail = errorMessage(err, null);
    return detail ? copy.rateLimited(detail) : copy.rateLimitedGeneric;
  }
  return errorMessage(err, fallback);
};

export default function OCRPage() {
  const { TUTORIALS, donationCopy, donationFlowCopy, editorCopy, errorCopy, ocrPageCopy, errorMessage } = useLocalizedCopy();
  const [files, setFiles] = useState([]); 
  const [fileUrl, setFileUrl] = useState(null);
  const [pageNumber, setPageNumber] = useState(1);
  const [zoom, setZoom] = useState(1);
  // Editor view: 'document' | 'boxes' | 'text' | 'split'. Chosen from the
  // „Избери преглед" picker; replaces the old edit/preview toggle.
  const [viewMode, setViewMode] = useState('document');
  const [showViewPicker, setShowViewPicker] = useState(false);
  const [showVideoTutorial, setShowVideoTutorial] = useState(false);
  const toast = useToast();
  
  // OCR-specific state
  const [jobId, setJobId] = useState(null);
  // Anonymous-uploader ownership token. Lives in memory only - never
  // localStorage - so closing the tab abandons the draft (matches the
  // 10-day server-side TTL).
  const [ownerToken, setOwnerToken] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [allPagesData, setAllPagesData] = useState(null);
  const [error, setError] = useState(null);
  // Original uploaded filename, surfaced by the status/resume payload so the
  // toolbar shows the document name instead of the raw job UUID on resume.
  const [documentName, setDocumentName] = useState(null);
  const [ocrProgress, setOcrProgress] = useState(getInitialOcrProgress);
  
  const [isDragOver, setIsDragOver] = useState(false);
  // #156: blob URL of the most-recently submitted searchable PDF, kept
  // around so the user can re-download if the browser cancelled the
  // first save dialog. Cleared (and the URL revoked) when the user
  // clicks "Започни нов скенирање" or starts another job.
  const [submittedPdfUrl, setSubmittedPdfUrl] = useState(null);
  // Points credited for the just-finalized job - shown on the end screen.
  const [submittedPoints, setSubmittedPoints] = useState(0);
  // Debounced-autosave status indicator: 'idle' | 'saving' | 'saved'.
  const [autosaveState, setAutosaveState] = useState("idle");
  // True while POST /api/ocr/submit/ is in flight. The BE generates the
  // searchable PDF synchronously (ReportLab + python-bidi per page, then
  // PyMuPDF merge) - for a 30-page submission this is 5-15 s of CPU on
  // the gunicorn worker. Without an in-flight indicator the Заврши
  // button stays enabled with no feedback and the user thinks the click
  // didn't register (they may re-click, queuing another POST that 409s).
  const [isSubmitting, setIsSubmitting] = useState(false);
  const fileInputRef = useRef(null);
  const pollingIntervalRef = useRef(null);
  const lastPreviewBatchCountRef = useRef(0);
  const attemptedResumeJobRef = useRef(null);
  // Live mirror of `allPagesData` used by the polling closure to
  // compute the delta-poll `since` cursor without dragging the (often
  // stale) closure scope. Kept in sync via an effect below.
  const allPagesDataRef = useRef(null);
  // OCR autosave: debounce timer + snapshot of the last-persisted editor state
  // (so we save only genuine edits, never the initial load).
  const autosaveTimerRef = useRef(null);
  const lastAutosaveSnapshotRef = useRef(null);
  // #164: in-flight upload abort handle. handleFile creates a fresh
  // controller; the unmount effect aborts it so a tab-close / nav-away
  // mid-upload doesn't leave the multipart stream half-finished.
  const uploadAbortRef = useRef(null);
  // #155: snapshot of (jobId, accessToken, ownerToken) - kept in sync
  // via the effect below - so the unmount cleanup can fire a best-effort
  // cancel without needing those state values in its dep list (a
  // re-fired cleanup on every change would cancel mid-job).
  const cancelSnapshotRef = useRef(null);

  const { accessToken, sessionExpired } = useAuth();
  const searchParams = useSearchParams();
  const resumeJobId = searchParams.get('resumeJobId');

  // Get current page's OCR data
  const currentPageOcrData = allPagesData?.pages?.[pageNumber - 1] || null;
  const totalPages = Number(ocrProgress.pageCount) > 0 ? Number(ocrProgress.pageCount) : null;
  const processedPages = Math.max(
    0,
    totalPages ? Math.min(ocrProgress.processedPageCount, totalPages) : ocrProgress.processedPageCount
  );
  const progressPercent = totalPages
    ? Math.round((processedPages / totalPages) * 100)
    : 0;

  // Delta-aware merge: the BE returns ONLY new pages (page > since)
  // when we send `?since=<count>`. We unconditionally append every
  // incoming page onto our local state. The legacy "incoming longer
  // than existing or reject" guard was correct when payloads were
  // cumulative; under delta semantics incoming is by construction
  // <= existing's tail and the old guard would always (wrongly)
  // reject. First poll: existing is null/empty, incoming carries
  // everything (since=0). Refresh: same path.
  const mergePartialPages = (previousData, partialData) => {
    if (!partialData || !Array.isArray(partialData.pages)) {
      return previousData;
    }

    if (!previousData || !Array.isArray(previousData.pages)) {
      return partialData;
    }

    const incomingPages = partialData.pages;
    if (incomingPages.length === 0) {
      return previousData;
    }

    return {
      ...partialData,
      pages: [...previousData.pages, ...incomingPages],
    };
  };

  /**
   * Poll for OCR status every 2 seconds
   */
  const stopPolling = () => {
    if (pollingIntervalRef.current) {
      clearInterval(pollingIntervalRef.current);
      pollingIntervalRef.current = null;
    }
  };

  const applyStatusSnapshot = (jId, statusData, { fromPolling = false, token = null } = {}) => {
    const effectiveToken = token ?? ownerToken;
    if (statusData.documentName) setDocumentName(statusData.documentName);
    setOcrProgress((prev) => ({
      pageCount: statusData.pageCount ?? prev.pageCount,
      // #161: monotonic guard. The BE counters should only grow but a
      // retry path could send a smaller `processedPageCount`/
      // `completedBatchCount` - Math.max keeps the progress bar from
      // visibly walking backward in front of the user. `null/undefined`
      // from the BE (`?? 0`) still defers to whatever `prev` already had.
      processedPageCount: Math.max(
        prev.processedPageCount ?? 0,
        statusData.processedPageCount ?? 0
      ),
      totalBatchCount: statusData.totalBatchCount ?? prev.totalBatchCount,
      completedBatchCount: Math.max(
        prev.completedBatchCount ?? 0,
        statusData.completedBatchCount ?? 0
      ),
    }));

    if (statusData.partialJson) {
      setAllPagesData((prev) => mergePartialPages(prev, statusData.partialJson));
    }

    const completedBatchCount = statusData.completedBatchCount ?? 0;
    if (completedBatchCount > lastPreviewBatchCountRef.current) {
      lastPreviewBatchCountRef.current = completedBatchCount;
      setFileUrl(getOCRPreviewDocument(jId, { accessToken, ownerToken: effectiveToken, cacheBuster: completedBatchCount }));
    }

    if (statusData.status === 'done') {
      // Newer BE drops the unbounded `json` field from the done payload
      // and routes the final snapshot through `partialJson` (already
      // applied above, line 185). Only fall back to `statusData.json`
      // if an older BE still sends it - handles the rollout window /
      // back-compat. allPagesData stays whatever was accumulated via
      // deltas during processing.
      if (statusData.json) {
        setAllPagesData((prev) => mergePartialPages(prev, statusData.json) ?? statusData.json);
      }
      setFileUrl(getOCRPreviewDocument(jId, { accessToken, ownerToken: effectiveToken, cacheBuster: 'done' }));
      setIsProcessing(false);
      stopPolling();
      return;
    }

    if (statusData.status === 'processing') {
      // #109 follow-up: only set fileUrl once the BE confirms the
      // preview file actually exists. Older BE responses without the
      // `previewAvailable` field are treated as "available" so the
      // resume / progress-tick paths keep their behaviour; the only
      // path this gates is the fresh-upload-pre-prep window.
      if (statusData.previewAvailable !== false) {
        setFileUrl((prev) => prev || getOCRPreviewDocument(jId, { accessToken, ownerToken: effectiveToken }));
      }
      setIsProcessing(true);
      return;
    }

    if (statusData.status === 'failed') {
      setIsProcessing(false);
      stopPolling();
      if (fromPolling) {
        setError(ocrPageCopy.scanFailed);
      }
      return;
    }

    if (statusData.status === 'cancelled') {
      setIsProcessing(false);
      stopPolling();
    }
  };

  const startPolling = (jId, token = null) => {
    stopPolling();
    const effectiveToken = token ?? ownerToken;
    pollingIntervalRef.current = setInterval(async () => {
      try {
        // Delta cursor: how many pages we've already accumulated
        // locally. Read from a ref (not closure state) so each tick
        // sees the latest value, not the snapshot from when this
        // setInterval was scheduled.
        const since = allPagesDataRef.current?.pages?.length ?? 0;
        const statusData = await getOCRStatus(jId, {
          includePartialJson: true,
          ownerToken: effectiveToken,
          since,
        });
        applyStatusSnapshot(jId, statusData, { fromPolling: true, token: effectiveToken });
      } catch (err) {
        console.error('Polling error:', err);
        setError(errorMessage(err, ocrPageCopy.sessionLoadFailed));
        setIsProcessing(false);
        stopPolling();
      }
    }, 2000);
  };

  /**
   * Handle file upload
   */
  const handleFile = async (fileList) => {
  if (!fileList || fileList.length === 0) return;

  const sizeError = validateOCRUpload(fileList, errorCopy);
  if (sizeError) {
    setError(sizeError);
    toast(sizeError, 'error');
    return;
  }

  // #156: a fresh upload supersedes any previous submitted-PDF panel.
  // Revoke the old blob URL so we don't leak it.
  if (submittedPdfUrl) {
    URL.revokeObjectURL(submittedPdfUrl);
    setSubmittedPdfUrl(null);
  }

  setIsUploading(true);
  setError(null);
  setFiles(fileList);
  setPageNumber(1);
  setZoom(1);
  setViewMode('document');
  setAllPagesData(null);
  setJobId(null);
  setOwnerToken(null);
  setDocumentName(null);
  setOcrProgress(getInitialOcrProgress());
  lastPreviewBatchCountRef.current = 0;
  stopPolling();

  // #164: tie the in-flight POST to an AbortController so the upload
  // phase becomes user-cancellable (the new button below) and the
  // unmount cleanup can abort it cleanly.
  const controller = new AbortController();
  uploadAbortRef.current = controller;

  try {
    const response = await uploadOCR(
      fileList,
      { signal: controller.signal }
    );
    const { jobId: jId, ownerToken: token } = response;

    setJobId(jId);
    setOwnerToken(token);
    // #109 follow-up: don't set fileUrl yet. The BE `prepare_ocr_uploads`
    // Celery task writes the preview PDF asynchronously (~1-5 s after
    // 201). Setting fileUrl immediately makes react-pdf 404 on the
    // first poll cycle and flash "PDF failed" before the prep task
    // finishes. The status poll below sets fileUrl once
    // `previewAvailable === true` arrives; the render shows a
    // "preparing preview" loader in the meantime.
    setFileUrl(null);
    lastPreviewBatchCountRef.current = 0;
    setIsProcessing(true);
    setIsUploading(false);
    uploadAbortRef.current = null;

    startPolling(jId, token);

  } catch (err) {
    uploadAbortRef.current = null;
    setIsUploading(false);
    // AbortError fires when the user clicks the new cancel button or
    // the unmount cleanup aborts. Treat as silent - the user already
    // knows what they did, no error toast.
    if (err?.name === 'AbortError') {
      setFiles([]);
      return;
    }
    console.error('Upload error:', err);
    const message = getFriendlyOcrError(err, ocrPageCopy.uploadFailed, ocrPageCopy, errorMessage);
    setError(message);
    toast(message, 'error');
    setFiles([]);
  }
};

  // #164: explicit user-initiated cancel of the upload phase. Bound to
  // a new "Откажи прикачување" button rendered while isUploading.
  const handleCancelUpload = () => {
    if (uploadAbortRef.current) {
      uploadAbortRef.current.abort();
      uploadAbortRef.current = null;
    }
  };

  const handleFileChange = (f) => {
    if (!f) {
      void handleClear();
      return;
    }
    handleFile(f);
  };

const resetOcrState = ({ keepSubmittedPdfUrl = false } = {}) => {
  setFiles([]);
  setFileUrl(null);
  setAllPagesData(null);
  setJobId(null);
  setOwnerToken(null);
  setDocumentName(null);
  setIsProcessing(false);
  setError(null);
  setOcrProgress(getInitialOcrProgress());
  lastPreviewBatchCountRef.current = 0;
  stopPolling();
  if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
  lastAutosaveSnapshotRef.current = null;
  setAutosaveState("idle");
  // #156: optionally revoke + clear any leftover submitted-PDF blob
  // URL. The post-submit reset path (handleSubmitOCR) keeps it so the
  // post-submit panel can re-offer the download; the trash-button +
  // start-fresh paths wipe it (this is the default).
  if (!keepSubmittedPdfUrl && submittedPdfUrl) {
    URL.revokeObjectURL(submittedPdfUrl);
    setSubmittedPdfUrl(null);
    setSubmittedPoints(0);
  }
  if (fileInputRef.current) fileInputRef.current.value = '';
};

const handleClear = async ({ skipBackendCancel = false } = {}) => {
  if (!skipBackendCancel && isProcessing && jobId) {
    try {
      await cancelOCR(jobId, ownerToken);
    } catch (err) {
      setError(errorMessage(err, ocrPageCopy.cancelNotPossible));
      return;
    }
  }

  resetOcrState();
};

  const resumeJob = useEffectEvent(async (jId) => {
    setError(null);
    setFiles([]);
    setPageNumber(1);
    setZoom(1);
    setViewMode('document');
    setAllPagesData(null);
    setJobId(jId);
    setDocumentName(null);
    // Resume is a `?resumeJobId=…` deep-link flow used only by
    // authenticated users (the ownership token doesn't survive a page
    // reload). No token to thread here.
    setOwnerToken(null);
    setOcrProgress(getInitialOcrProgress());
    lastPreviewBatchCountRef.current = 0;
    stopPolling();
    // Resume flow is JWT-only (the anon token doesn't survive a reload),
    // so only the access token needs to ride along on the preview fetch.
    setFileUrl(getOCRPreviewDocument(jId, { accessToken }));

    try {
      const statusData = await getOCRResumeSnapshot(jId);
      applyStatusSnapshot(jId, statusData);
      if (statusData.status === 'processing') {
        startPolling(jId);
      }
    } catch (err) {
      console.error('Resume OCR error:', err);
      if (err.status === 410) {
        setError(ocrPageCopy.sessionExpired);
      } else {
        setError(errorMessage(err, ocrPageCopy.sessionLoadFailed));
      }
      resetOcrState();
    }
  });

  const handleDrop = (e) => {
  e.preventDefault();
  setIsDragOver(false);
  const droppedFiles = Array.from(e.dataTransfer.files);
  if (droppedFiles.length > 0) {
    handleFile(droppedFiles);  
  }
};

  const handleDragOver = (e) => { e.preventDefault(); setIsDragOver(true); };
  const handleDragLeave = () => setIsDragOver(false);

  /**
   * Update words for current page only
   */
  const handleWordsChange = (updatedWords) => {
    setAllPagesData(prev => {
      if (!prev) return prev;
      
      const newPages = [...prev.pages];
      newPages[pageNumber - 1] = {
        ...newPages[pageNumber - 1],
        words: typeof updatedWords === 'function'
          ? updatedWords(newPages[pageNumber - 1]?.words ?? [])
          : updatedWords,
      };
      
      return {
        ...prev,
        pages: newPages,
      };
    });
  };

  /**
   * Update OCR data on backend (save edits)
   */
  const handleUpdateOCR = async () => {
    if (!jobId || !allPagesData) {
      console.warn('No job ID or OCR data to update');
      return;
    }

    try {
      await updateOCR(jobId, allPagesData, ownerToken);
      toast(ocrPageCopy.changesSaved);
    } catch (err) {
      console.error('Update error:', err);
      const message = getFriendlyOcrError(err, ocrPageCopy.saveFailed, ocrPageCopy, errorMessage);
      setError(message);
      toast(message, 'error');
    }
  };

  /**
   * Submit final OCR and download searchable PDF
   */
  const handleSubmitOCR = async () => {
    if (!jobId || !allPagesData) {
      console.warn('No job ID or OCR data to submit');
      return;
    }
    // Guard against the second click while the first POST is still in
    // flight - without this, a 5-15 s BE PDF-generation window lets
    // the user fire multiple POSTs that race on the same submission.
    if (isSubmitting) return;
    setIsSubmitting(true);

    try {
      const { blob: pdfBlob, awardedPoints } = await submitOCR(
        jobId,
        allPagesData,
        ownerToken,
      );

      // #156: keep the blob URL around in state so the user can
      // re-download from the post-submit panel if the browser cancelled
      // the first save dialog. We still trigger the download click here
      // so the common path (browser accepts) feels instant. Don't revoke
      // the URL until the user explicitly clears or starts a new job -
      // the revoke pattern that nuked state before download confirmation
      // was the bug this finding closes.
      const url = URL.createObjectURL(pdfBlob);
      setSubmittedPdfUrl(url);
      // Prefer the BE-sent value; fall back to the FE mirror of the per-page
      // rate when X-Awarded-Points is unavailable (nginx X-Accel can strip
      // custom headers). 0 for anonymous donors (they earn nothing).
      const pageCount = totalPages || allPagesData?.pages?.length || 0;
      setSubmittedPoints(
        awardedPoints || (accessToken ? calcOcrPoints(pageCount) : 0),
      );
      const a = document.createElement('a');
      a.href = url;
      a.download = 'skeniran-dokument.pdf';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);

      // Submit took the BE job past the editable window - tear down the
      // entire editor surface (including `files`, which the original
      // hand-rolled reset block forgot, leaving hasActiveSession=true
      // and the post-submit panel never visible). Route through
      // resetOcrState with keepSubmittedPdfUrl=true so the blob URL
      // survives for the post-submit re-download panel.
      resetOcrState({ keepSubmittedPdfUrl: true });

      toast(ocrPageCopy.fileProcessed);
    } catch (err) {
      console.error('Submit error:', err);
      const message = getFriendlyOcrError(err, ocrPageCopy.finalizeFailed, ocrPageCopy, errorMessage);
      setError(message);
      toast(message, 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  useEffect(() => {
    if (!resumeJobId) {
      attemptedResumeJobRef.current = null;
      return;
    }
  }, [resumeJobId]);

  // Keep allPagesDataRef synced with state so the polling closure's
  // delta cursor (`since`) always sees the most recent local page count.
  useEffect(() => {
    allPagesDataRef.current = allPagesData;
  }, [allPagesData]);

  // Debounced OCR autosave: persist editor changes ~2.5s after the last edit
  // so a long correction survives a closed tab / dead session. updateOCR runs
  // through authFetch, so a save past the 30-min mark transparently refreshes
  // the token and retries. Logged-in only (so is manual save); anon owner
  // tokens don't expire, so there's no token-loss case for them.
  useEffect(() => {
    if (!accessToken || !jobId || isProcessing || !allPagesData) return;
    // Baseline on first load / resume so unedited data isn't saved.
    if (lastAutosaveSnapshotRef.current === null) {
      lastAutosaveSnapshotRef.current = allPagesData;
      return;
    }
    if (allPagesData === lastAutosaveSnapshotRef.current) return;
    // Debounce ~5s of quiet before saving. The indicator flips to "saving"
    // only when the PATCH actually fires (inside the timer) - not on every
    // keystroke - so it no longer flashes on each change, re-renders far less,
    // and saves once per pause instead of after every edit.
    if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
    autosaveTimerRef.current = setTimeout(async () => {
      const snapshot = allPagesDataRef.current;
      if (snapshot === lastAutosaveSnapshotRef.current) return;
      setAutosaveState("saving");
      try {
        await updateOCR(jobId, snapshot, ownerToken);
        lastAutosaveSnapshotRef.current = snapshot;
        setAutosaveState("saved");
      } catch {
        // authFetch already attempted a refresh; if it still failed the
        // session is gone (sessionExpired flips) - keep the in-browser edits.
        setAutosaveState("idle");
      }
    }, 5000);
    return () => {
      if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
    };
  }, [allPagesData, accessToken, jobId, isProcessing, ownerToken]);

  useEffect(() => {
    if (!resumeJobId || !accessToken) return;
    if (
      attemptedResumeJobRef.current === resumeJobId ||
      resumeJobId === jobId
    ) {
      return;
    }
    attemptedResumeJobRef.current = resumeJobId;
    void resumeJob(resumeJobId);
  }, [resumeJobId, accessToken, jobId]);

  // #155: keep a snapshot of the data the unmount cleanup needs so it
  // can fire a cancel request without re-running on every state change
  // (that would cancel mid-job). Updated synchronously on every change
  // of the input state; nulled when there's nothing to cancel.
  useEffect(() => {
    if (isProcessing && jobId) {
      cancelSnapshotRef.current = { jobId, accessToken, ownerToken };
    } else {
      cancelSnapshotRef.current = null;
    }
  }, [isProcessing, jobId, accessToken, ownerToken]);

  // Cleanup on unmount: stop polling, abort any in-flight upload, and
  // best-effort cancel a running OCR job so the BE doesn't keep chewing
  // Celery workers for a result no one will read (#155, #164).
  useEffect(() => {
    return () => {
      stopPolling();
      if (uploadAbortRef.current) {
        uploadAbortRef.current.abort();
        uploadAbortRef.current = null;
      }
      const snap = cancelSnapshotRef.current;
      if (snap) {
        // keepalive: true lets the cancel survive a tab-close path.
        cancelOCR(snap.jobId, snap.ownerToken, { keepalive: true })
          .catch(() => { /* best-effort fire-and-forget */ });
      }
    };
  }, []);

  // #156: revoke the submitted-PDF blob URL on unmount so we don't leak
  // it after the user navigates away from a completed job. submittedPdfUrl
  // is in deps so a stale closure can't revoke the wrong URL after
  // state changes.
  useEffect(() => {
    return () => {
      if (submittedPdfUrl) URL.revokeObjectURL(submittedPdfUrl);
    };
  }, [submittedPdfUrl]);

  const hasActiveSession = Boolean(jobId || fileUrl || files.length > 0);
  const fileSummary = files.length === 1
    ? files[0].name
    : files.length > 1
      ? ocrPageCopy.filesSummary(files.length)
      : documentName
        ? documentName
        : jobId
          ? ocrPageCopy.scanJob(jobId)
          : ocrPageCopy.scan;
  const uploadSummary = files.length > 0
    ? `${(files.reduce((sum, f) => sum + f.size, 0) / 1024).toFixed(0)} KB`
    : ocrPageCopy.resumedSession;

  return (
    <section className="py-10">
      <div className="container max-w-7xl space-y-6">
        <DonationPageHeader
          title={donationCopy.ocr.title}
          description={donationCopy.ocr.description}
          onShowVideoTutorial={() => setShowVideoTutorial(true)}
        />

        {/* Error message */}
        {error && (
          <div className="card-heritage-static bg-destructive/10 border-destructive/30">
            <p className="text-sm text-destructive">{error}</p>
          </div>
        )}

        {/* #156: post-submit confirmation panel. The previous flow nuked
            allPagesData / jobId / ownerToken / fileUrl as soon as the
            download click fired - if the browser cancelled the save
            dialog (popup block, "Save As..." rejected, mid-stream blip)
            the donor lost a half-hour of proofreading with no retry path.
            Now we keep the blob URL until the user explicitly clears. */}
        {!hasActiveSession && submittedPdfUrl && !isUploading ? (
          <div className="card-heritage-static space-y-4 text-center py-10">
            <p className="font-display text-lg font-semibold text-foreground">
              {ocrPageCopy.documentProcessed}
            </p>
            {submittedPoints > 0 && (
              <p className="text-sm font-semibold text-primary">
                {ocrPageCopy.earnedPoints(submittedPoints)}
              </p>
            )}
            <p className="text-sm text-muted-foreground">
              {ocrPageCopy.downloadStarted}
            </p>
            <div className="flex justify-center gap-3 flex-wrap">
              <a href={submittedPdfUrl} download="skeniran-dokument.pdf">
                <Button variant="default" size="sm">{ocrPageCopy.downloadAgain}</Button>
              </a>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void handleClear({ skipBackendCancel: true })}
              >
                {ocrPageCopy.startNewScan}
              </Button>
            </div>
          </div>
        ) : !hasActiveSession ? (
          <div
            className={`card-heritage flex flex-col items-center justify-center py-20 text-center ${
              isUploading ? 'cursor-default' : 'cursor-pointer'
            } border-2 border-dashed transition-colors ${
              isDragOver
                ? 'border-primary/60 bg-primary/5'
                : 'border-primary/30 hover:border-primary/60'
            }`}
            // #164: while uploading, don't open the file picker if the
            // user clicks the area - they need to either wait or click
            // the cancel button below.
            onClick={isUploading ? undefined : () => fileInputRef.current?.click()}
            onDrop={isUploading ? undefined : handleDrop}
            onDragOver={isUploading ? undefined : handleDragOver}
            onDragLeave={isUploading ? undefined : handleDragLeave}
          >
            {isUploading ? (
              <>
                <Loader2 className="mb-4 text-primary animate-spin" size={48} />
                <p className="font-medium text-foreground">{ocrPageCopy.uploading}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {ocrPageCopy.slowUploadNote}
                </p>
                {/* #164: explicit cancel for the upload phase. Before this
                    the user had no path to cancel while the multipart body
                    was streaming - tab-close left an orphaned BE job. */}
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-4"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleCancelUpload();
                  }}
                >
                  {ocrPageCopy.cancelUpload}
                </Button>
              </>
            ) : (
              <>
                <Upload className="mb-4 text-primary" size={48} />
                <p className="font-medium text-foreground">
                  {ocrPageCopy.uploadHeading}
                </p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {ocrPageCopy.dropHint}
                </p>

                <Button
                  variant="default"
                  className="mt-6"
                  onClick={(e) => {
                    e.stopPropagation();
                    fileInputRef.current?.click();
                  }}
                >
                  {ocrPageCopy.chooseFile}
                </Button>
                <p className="mt-3 text-xs text-muted-foreground">
                  {ocrPageCopy.formats}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  {ocrPageCopy.pointsNote}
                </p>
                <p className="mt-2 text-[11px] text-muted-foreground/80">
                  {ocrPageCopy.emailNote}
                </p>
              </>
            )}
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              multiple
              className="hidden"
              onChange={(e) => {
                if (e.target.files && e.target.files.length > 0) {
                  handleFileChange(Array.from(e.target.files)); 
                }
              }}
              disabled={isUploading}
            />
          </div>
        ) : (
          <>
            {/* Toolbar row */}
            <div className="card-heritage-static flex items-center justify-between gap-4 flex-wrap">
              <div className="flex min-w-0 flex-1 items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10">
                  {isProcessing ? (
                    <Loader2 className="text-primary animate-spin" size={18} />
                  ) : (
                    <Upload className="text-primary" size={18} />
                  )}
                </div>
               <div className="min-w-0">
                  <p className="text-sm font-medium text-foreground truncate">
                    {fileSummary}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {isProcessing
                      ? ocrPageCopy.scanning
                      : uploadSummary}
                  </p>
                  {isProcessing && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {/* #171: until the first poll lands `pageCount`,
                          progressPercent is 0 and the UI looks idle -
                          show an indeterminate copy line instead. */}
                      {totalPages
                        ? ocrPageCopy.scannedPercent(progressPercent)
                        : ocrPageCopy.processing}
                    </p>
                  )}
                </div>
              </div>

              {sessionExpired && (
                <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">
                  {ocrPageCopy.sessionExpiredRelogin}
                </p>
              )}
              <div className="flex items-center gap-3 flex-wrap">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowViewPicker(true)}
                >
                  <LayoutGrid className="mr-1" size={14} /> {editorCopy.viewPicker.button}
                </Button>
                <div className="relative group">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleUpdateOCR}
                    disabled={isProcessing || !allPagesData || !accessToken}
                  >
                    {ocrPageCopy.update}
                  </Button>
                  {!accessToken && (
                    <span
                      role="tooltip"
                      className="pointer-events-none absolute left-1/2 top-full z-10 mt-2 -translate-x-1/2 whitespace-nowrap rounded-md bg-foreground px-2 py-1 text-xs text-background opacity-0 shadow-md transition-opacity duration-150 group-hover:opacity-100"
                    >
                      {ocrPageCopy.updateLoginOnly}
                    </span>
                  )}
                </div>
                {autosaveState !== "idle" && (
                  <span className="text-xs text-muted-foreground" role="status">
                    {autosaveState === "saving" ? ocrPageCopy.autosaving : ocrPageCopy.autosaved}
                  </span>
                )}
                <Button
                  variant="default"
                  size="sm"
                  onClick={handleSubmitOCR}
                  disabled={isProcessing || isSubmitting || !allPagesData}
                >
                  {isSubmitting ? ocrPageCopy.generating : ocrPageCopy.finish}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => void handleClear()}
                  disabled={isSubmitting}
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            </div>

            {/* Viewer - one of four views chosen from the picker. The
                "preparing preview" loader shows during the post-upload
                pre-first-preview window (fileUrl unset until the status poll
                sees `previewAvailable`). */}
            {viewMode === 'text' ? (
              <OCRTextView
                key={pageNumber}
                words={currentPageOcrData?.words}
                onWordsChange={handleWordsChange}
                pageNumber={pageNumber}
                pageCount={allPagesData?.pages?.length ?? 0}
                onPageChange={setPageNumber}
                showPager
              />
            ) : viewMode === 'split' ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <OCRViewer
                  file={fileUrl}
                  pageNumber={pageNumber}
                  onPageChange={setPageNumber}
                  zoom={zoom}
                  onZoomChange={setZoom}
                  viewMode="document"
                  ocrData={currentPageOcrData}
                  onWordsChange={handleWordsChange}
                  isPreparingPreview={!fileUrl && isProcessing}
                />
                <OCRTextView
                  key={pageNumber}
                  words={currentPageOcrData?.words}
                  onWordsChange={handleWordsChange}
                  pageNumber={pageNumber}
                  pageCount={allPagesData?.pages?.length ?? 0}
                  onPageChange={setPageNumber}
                />
              </div>
            ) : (
              <OCRViewer
                file={fileUrl}
                pageNumber={pageNumber}
                onPageChange={setPageNumber}
                zoom={zoom}
                onZoomChange={setZoom}
                viewMode={viewMode}
                ocrData={currentPageOcrData}
                onWordsChange={handleWordsChange}
                isPreparingPreview={!fileUrl && isProcessing}
              />
            )}
          </>
        )}
      </div>
      {showViewPicker && (
        <DialogOCRViewPicker
          selected={viewMode}
          onSelect={setViewMode}
          onClose={() => setShowViewPicker(false)}
        />
      )}
      {showVideoTutorial && (
        <DialogVideoTutorial
          videoEmbed={TUTORIALS.ocr?.videoEmbed}
          title={donationFlowCopy.videoTutorialTitles.ocr}
          onClose={() => setShowVideoTutorial(false)}
        />
      )}
    </section>
  );
}
