'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { Pencil, Trash2, Loader2, CheckCircle2, LayoutGrid } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/components/ui/toast';
import { Button } from '@/components/ui/button';
import DonationPageHeader from '@/components/ui/donation-page-header';

import SVGOverlay from '@/components/OCR/SVGOverlay/SVGOverlay';
import OCRTextView from '@/components/OCR/OCRTextView/OCRTextView';
import DialogOCRViewPicker from '@/components/LoadDialogs/DialogOCRViewPicker/DialogOCRViewPicker';
import {
  claimScannedPages,
  getScannedClaimStatus,
  updateScannedCheck,
  submitScannedCheck,
  cancelScannedCheck,
  fetchScannedPageImageBlob,
} from '@/lib/checkScanned';

// 2480x3508 letterboxed PNG from `prepare_scanned_text_document`.
// Mirrors `IMAGE_WIDTH` / `IMAGE_HEIGHT` in OCRViewer.
const IMAGE_WIDTH = 2480;
const IMAGE_HEIGHT = 3508;
const BASE_DISPLAY_WIDTH = 760;
// Every session hands the user a fixed batch of pages - no user-chosen
// count. Mirrors the server-side cap (SCANNED_TEXT_PAGES_PER_CLAIM).
const FIXED_PAGE_COUNT = 5;

export default function CheckScanned() {
  const { checkScannedCopy, donationCopy, donationFlowCopy, editorCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const { accessToken, sessionExpired } = useAuth();
  const toast = useToast();
  const searchParams = useSearchParams();
  // Resume deep-link from /profile (e.g. ?resumeClaimId=<uuid>). Only an
  // authenticated owner can rehydrate their own ACTIVE claim - see the
  // resume effect below.
  const resumeClaimId = searchParams.get('resumeClaimId');
  const attemptedResumeRef = useRef(null);

  // Entry state.
  const [isClaiming, setIsClaiming] = useState(false);

  // Active-claim state.
  const [claim, setClaim] = useState(null);
  const [claimToken, setClaimToken] = useState(null);
  const [pages, setPages] = useState([]); // [{ pageIndex, pageNumber, imageUrl, ocrJson }]
  const [activeIdx, setActiveIdx] = useState(0);
  // Editor view: 'document' | 'boxes' | 'text' | 'split'. Chosen from the
  // „Избери преглед" picker; replaces the old edit/preview toggle. Opens in
  // the box editor (the verify-by-correcting default).
  const [viewMode, setViewMode] = useState('boxes');
  const [showViewPicker, setShowViewPicker] = useState(false);
  const [svgMode, setSvgMode] = useState('edit');
  const [zoom, setZoom] = useState(1);
  const [isSaving, setIsSaving] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);
  const [didSubmit, setDidSubmit] = useState(false);
  // Debounced-autosave indicator: 'idle' | 'saving' | 'saved'.
  const [autosaveState, setAutosaveState] = useState("idle");

  // Per-page blob URLs for the document images. Fetched via authed
  // call so the X-Scanned-Text-Claim-Token / Bearer header reaches
  // the gated endpoint (an `<img src>` can't carry headers).
  const blobUrlsRef = useRef(new Map());
  // Autosave: debounce timer + last-persisted pages snapshot (save genuine
  // edits only, never the initial load).
  const autosaveTimerRef = useRef(null);
  const lastAutosaveSnapshotRef = useRef(null);
  const [pageBlobUrls, setPageBlobUrls] = useState({});

  const displayWidth = BASE_DISPLAY_WIDTH * zoom;
  const displayHeight = displayWidth * (IMAGE_HEIGHT / IMAGE_WIDTH);

  const activePage = pages[activeIdx] || null;
  const activeWords = activePage?.ocrJson?.words || [];
  const activeImageUrl = activePage ? pageBlobUrls[activePage.pageIndex] : null;

  // Fetch the blob URL for the active page on demand.
  useEffect(() => {
    if (!claim || !activePage) return;
    const pageIndex = activePage.pageIndex;
    if (blobUrlsRef.current.has(pageIndex)) return;

    let cancelled = false;
    (async () => {
      try {
        const blob = await fetchScannedPageImageBlob({
          claimId: claim.claimId,
          pageIndex,
          accessToken,
          claimToken,
        });
        if (cancelled) return;
        const url = URL.createObjectURL(blob);
        blobUrlsRef.current.set(pageIndex, url);
        setPageBlobUrls((prev) => ({ ...prev, [pageIndex]: url }));
      } catch (err) {
        if (cancelled) return;
        toast(errorMessage(err, checkScannedCopy.pageLoadFailed), 'error');
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [claim, activePage, accessToken, claimToken, toast, checkScannedCopy.pageLoadFailed, errorMessage]);

  // Revoke blob URLs on unmount. Snapshot the ref into a local at
  // mount time so the cleanup runs against the same Map instance.
  useEffect(() => {
    const urlMap = blobUrlsRef.current;
    return () => {
      for (const url of urlMap.values()) {
        try {
          URL.revokeObjectURL(url);
        } catch {
          // ignore
        }
      }
      urlMap.clear();
    };
  }, []);

  const handleStart = async () => {
    if (isClaiming) return;
    setIsClaiming(true);
    try {
      const result = await claimScannedPages({ pageCount: FIXED_PAGE_COUNT, accessToken });
      setClaim(result);
      setClaimToken(result.claimToken);
      setPages(result.pages || []);
      setActiveIdx(0);
      setDidSubmit(false);
    } catch (err) {
      toast(errorMessage(err, errorCopy.checkScanned.claimFailed), 'error');
    } finally {
      setIsClaiming(false);
    }
  };

  // Resume an in-progress correction deep-linked from /profile. One-shot
  // (ref-guarded), JWT-only - the owner re-fetches their own claim by id;
  // the status payload has the same shape as a fresh claim, so the editor
  // rehydrates with no extra plumbing. Only ACTIVE claims are editable;
  // anything else (submitted/expired/cancelled) drops back to the entry
  // screen with a notice.
  useEffect(() => {
    if (!resumeClaimId || !accessToken) return;
    if (attemptedResumeRef.current === resumeClaimId) return;
    if (claim) return;
    attemptedResumeRef.current = resumeClaimId;

    let cancelled = false;
    (async () => {
      setIsClaiming(true);
      try {
        const result = await getScannedClaimStatus({
          claimId: resumeClaimId,
          accessToken,
        });
        if (cancelled) return;
        if (result.status !== 'active') {
          toast(checkScannedCopy.claimGone, 'error');
          return;
        }
        setClaim(result);
        setClaimToken(null); // JWT-authenticated resume - no anon token.
        setPages(result.pages || []);
        setActiveIdx(0);
        setDidSubmit(false);
      } catch (err) {
        if (cancelled) return;
        toast(errorMessage(err, checkScannedCopy.claimLoadFailed), 'error');
      } finally {
        if (!cancelled) setIsClaiming(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [resumeClaimId, accessToken, claim, toast, checkScannedCopy.claimGone, checkScannedCopy.claimLoadFailed, errorMessage]);

  const updateActivePage = (mutator) => {
    setPages((prev) =>
      prev.map((page, idx) =>
        idx === activeIdx
          ? {
              ...page,
              ocrJson: {
                ...(page.ocrJson || { page: page.pageNumber, words: [] }),
                ...mutator(page.ocrJson || { words: [] }),
              },
            }
          : page,
      ),
    );
  };

  const handleWordsChange = (updater) => {
    updateActivePage((ocrJson) => {
      const currentWords = ocrJson.words || [];
      const nextWords =
        typeof updater === 'function' ? updater(currentWords) : updater;
      return { words: Array.isArray(nextWords) ? nextWords : currentWords };
    });
  };

  const buildLatestPayload = () => ({
    pageCount: pages.length,
    pages: pages.map((p) => p.ocrJson),
  });

  // Debounced autosave of corrections (~2.5s after the last edit) so a long
  // verification session survives a closed tab / expired session.
  // updateScannedCheck runs through authFetch (JWT refresh-retry); anon
  // sessions carry the non-expiring claim token. Mirrors the OCR editor.
  useEffect(() => {
    if (!claim || isSubmitting || isCancelling || didSubmit || pages.length === 0) {
      return;
    }
    if (lastAutosaveSnapshotRef.current === null) {
      lastAutosaveSnapshotRef.current = pages; // baseline; don't save the load
      return;
    }
    if (pages === lastAutosaveSnapshotRef.current) return;
    const snapshot = pages;
    // Debounce ~5s of quiet; flip the indicator only when the PATCH fires
    // (not on every edit) so it no longer flashes and saves once per pause.
    if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
    autosaveTimerRef.current = setTimeout(async () => {
      setAutosaveState("saving");
      try {
        await updateScannedCheck({
          claimId: claim.claimId,
          latestOcrJson: {
            pageCount: snapshot.length,
            pages: snapshot.map((p) => p.ocrJson),
          },
          claimToken,
        });
        lastAutosaveSnapshotRef.current = snapshot;
        setAutosaveState("saved");
      } catch {
        // authFetch already attempted a refresh; keep the in-browser edits.
        setAutosaveState("idle");
      }
    }, 5000);
    return () => {
      if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
    };
  }, [pages, claim, claimToken, isSubmitting, isCancelling, didSubmit]);

  const handleSave = async () => {
    if (!claim || isSaving) return;
    setIsSaving(true);
    try {
      await updateScannedCheck({
        claimId: claim.claimId,
        latestOcrJson: buildLatestPayload(),
        accessToken,
        claimToken,
      });
      toast(checkScannedCopy.changesSaved);
    } catch (err) {
      toast(errorMessage(err, errorCopy.checkScanned.saveFailed), 'error');
    } finally {
      setIsSaving(false);
    }
  };

  const handleSubmit = async () => {
    if (!claim || isSubmitting) return;
    setIsSubmitting(true);
    try {
      const result = await submitScannedCheck({
        claimId: claim.claimId,
        latestOcrJson: buildLatestPayload(),
        accessToken,
        claimToken,
      });
      setClaim((prev) => ({ ...prev, awardedPoints: result.awardedPoints }));
      setDidSubmit(true);
      toast(checkScannedCopy.submitted);
    } catch (err) {
      toast(errorMessage(err, errorCopy.checkScanned.submitFailed), 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancel = async () => {
    if (!claim || isCancelling) return;
    if (
      !window.confirm(checkScannedCopy.cancelConfirm)
    ) {
      return;
    }
    setIsCancelling(true);
    try {
      await cancelScannedCheck({
        claimId: claim.claimId,
        accessToken,
        claimToken,
      });
      resetToEntry();
    } catch (err) {
      toast(errorMessage(err, errorCopy.checkScanned.cancelFailed), 'error');
    } finally {
      setIsCancelling(false);
    }
  };

  const resetToEntry = () => {
    if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
    lastAutosaveSnapshotRef.current = null;
    setAutosaveState("idle");
    for (const url of blobUrlsRef.current.values()) {
      try {
        URL.revokeObjectURL(url);
      } catch {
        // ignore
      }
    }
    blobUrlsRef.current.clear();
    setPageBlobUrls({});
    setClaim(null);
    setClaimToken(null);
    setPages([]);
    setActiveIdx(0);
    setDidSubmit(false);
  };

  const renderEntry = () => (
    <section className="py-10">
      <div className="container max-w-3xl space-y-6">
        <DonationPageHeader
          title={donationCopy.checkText.title}
          description={donationCopy.checkText.description}
        />

        <div className="card-heritage space-y-5">
          <div className="rounded-lg bg-secondary/50 p-4 text-sm text-muted-foreground">
            <p>
              {checkScannedCopy.taskNote(FIXED_PAGE_COUNT)}
            </p>
          </div>

          <div className="flex justify-end">
            <Button
              variant="default"
              onClick={handleStart}
              disabled={isClaiming}
            >
              {isClaiming ? checkScannedCopy.loading : checkScannedCopy.startCheck}
            </Button>
          </div>
        </div>
      </div>
    </section>
  );

  const renderSuccess = () => (
    <section className="py-10">
      <div className="container max-w-3xl">
        <div className="card-heritage flex flex-col items-center py-16 text-center">
          <CheckCircle2 className="mb-4 text-primary" size={48} />
          <p className="font-medium text-foreground">
            {checkScannedCopy.submittedTitle}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            {checkScannedCopy.pointsSummary(
              claim?.awardedPoints ?? 0,
              pages.length,
              donationFlowCopy.pageWord(pages.length),
            )}
          </p>
          <Button variant="default" className="mt-6" onClick={resetToEntry}>
            {checkScannedCopy.startNewCheck}
          </Button>
        </div>
      </div>
    </section>
  );

  const renderEditor = () => {
    const showOverlay = viewMode === 'boxes';
    const pageCount = pages.length;

    const documentPane = (
      // overflow-auto scroll container + inner `w-fit min-w-full` row so the
      // page is centered when it fits and fully reachable (left edge included)
      // when it overflows on a phone - mirrors OCRViewer.
      <div className="overflow-auto rounded-lg bg-secondary/50 min-h-[400px]">
        <div className="flex w-fit min-w-full justify-center items-start min-h-[400px]">
          {activeImageUrl ? (
            <div
              className="relative"
              style={{ width: displayWidth, height: displayHeight }}
            >
              {/* `max-w-none` + explicit px size: defeat Tailwind Preflight's
                  `img { max-width:100%; height:auto }`, which otherwise lets
                  the flex container collapse the wrapper and shrink the image
                  on mobile while the SVG overlay (immune to that rule) stays
                  full-size - the page/overlay then diverge. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={activeImageUrl}
                alt={checkScannedCopy.pageAlt(activePage?.pageNumber)}
                className="select-none block max-w-none"
                style={{ width: displayWidth, height: displayHeight }}
                draggable={false}
              />
              {showOverlay && (
                <SVGOverlay
                  words={activeWords}
                  setWords={handleWordsChange}
                  mode={svgMode}
                  imageWidth={IMAGE_WIDTH}
                  imageHeight={IMAGE_HEIGHT}
                  displayWidth={displayWidth}
                  displayHeight={displayHeight}
                />
              )}
            </div>
          ) : (
            <div className="self-center flex flex-col items-center gap-3 p-8 text-muted-foreground">
              <Loader2 size={36} className="animate-spin text-primary" />
              <p className="text-sm">{editorCopy.loadingPage}</p>
            </div>
          )}
        </div>
      </div>
    );

    const paginationZoom = (
      <div className="flex items-center justify-center gap-2 flex-wrap">
        <Button
          variant="outline"
          size="sm"
          onClick={() => setActiveIdx((idx) => Math.max(idx - 1, 0))}
          disabled={activeIdx <= 0}
          aria-label={editorCopy.prev}
        >
          ←<span className="hidden sm:inline ml-1">{editorCopy.prev}</span>
        </Button>
        <span className="text-sm text-muted-foreground">
          {editorCopy.pageOf(activeIdx + 1, pages.length)}
        </span>
        <Button
          variant="outline"
          size="sm"
          onClick={() =>
            setActiveIdx((idx) => Math.min(idx + 1, pages.length - 1))
          }
          disabled={activeIdx >= pages.length - 1}
          aria-label={editorCopy.next}
        >
          <span className="hidden sm:inline mr-1">{editorCopy.next}</span>→
        </Button>
        <div className="h-4 w-px bg-border mx-1" />
        <Button
          variant="outline"
          size="sm"
          onClick={() => setZoom((z) => Math.max(z - 0.25, 0.5))}
          disabled={zoom <= 0.5}
        >
          −
        </Button>
        <span className="text-xs text-muted-foreground min-w-[38px] text-center">
          {Math.round(zoom * 100)}%
        </span>
        <Button
          variant="outline"
          size="sm"
          onClick={() => setZoom((z) => Math.min(z + 0.25, 3))}
          disabled={zoom >= 3}
        >
          +
        </Button>
      </div>
    );

    const textPane = (
      <OCRTextView
        key={activeIdx}
        words={activeWords}
        onWordsChange={handleWordsChange}
        pageNumber={activeIdx + 1}
        pageCount={pageCount}
        onPageChange={(p) => setActiveIdx(p - 1)}
        showPager={viewMode === 'text'}
      />
    );

    return (
      <>
        <section className="py-10">
          <div className="container max-w-7xl space-y-6">
            {sessionExpired && (
              <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">
                {checkScannedCopy.sessionExpiredRelogin}
              </p>
            )}
            <div className="card-heritage-static flex items-center justify-between gap-4 flex-wrap">
              <div className="min-w-0 flex-1 space-y-1">
                <p className="truncate font-display text-lg font-semibold text-foreground">
                  {claim?.documentTitle || checkScannedCopy.documentFallback}
                </p>
                <p className="text-xs text-muted-foreground">
                  {checkScannedCopy.pageOfWithNumber(activeIdx + 1, pages.length, activePage?.pageNumber)}
                </p>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowViewPicker(true)}
                >
                  <LayoutGrid className="mr-1" size={14} /> {editorCopy.viewPicker.button}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleCancel}
                  disabled={isCancelling || isSubmitting}
                >
                  {isCancelling ? checkScannedCopy.cancelling : checkScannedCopy.cancel}
                </Button>
                {autosaveState !== "idle" && (
                  <span className="text-xs text-muted-foreground" role="status">
                    {autosaveState === "saving" ? checkScannedCopy.autosaving : checkScannedCopy.autosaved}
                  </span>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleSave}
                  disabled={isSaving || isSubmitting}
                >
                  {isSaving ? checkScannedCopy.saving : checkScannedCopy.save}
                </Button>
                <Button
                  variant="default"
                  size="sm"
                  onClick={handleSubmit}
                  disabled={isSubmitting}
                >
                  {isSubmitting ? checkScannedCopy.submitting : checkScannedCopy.finish}
                </Button>
              </div>
            </div>

            {viewMode === 'text' ? (
              textPane
            ) : viewMode === 'split' ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <div className="card-heritage-static flex flex-col gap-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {editorCopy.preview}
                  </p>
                  {documentPane}
                  {paginationZoom}
                </div>
                {textPane}
              </div>
            ) : (
              <div className="card-heritage-static flex flex-col gap-4">
                <div className="flex items-center justify-between flex-wrap gap-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {showOverlay ? editorCopy.ocrEditor : editorCopy.preview}
                  </p>
                  {showOverlay && (
                    <div className="flex items-center gap-1">
                      <Button
                        variant={svgMode === 'edit' ? 'default' : 'outline'}
                        size="sm"
                        onClick={() => setSvgMode('edit')}
                      >
                        <Pencil className="mr-1" size={14} /> {editorCopy.edit}
                      </Button>
                      <Button
                        variant={svgMode === 'delete' ? 'destructive' : 'outline'}
                        size="sm"
                        onClick={() => setSvgMode('delete')}
                      >
                        <Trash2 className="mr-1" size={14} /> {editorCopy.remove}
                      </Button>
                      <Button
                        variant={svgMode === 'add' ? 'default' : 'outline'}
                        size="sm"
                        onClick={() => setSvgMode('add')}
                      >
                        {editorCopy.add}
                      </Button>
                    </div>
                  )}
                </div>
                {documentPane}
                {paginationZoom}
              </div>
            )}
          </div>
        </section>
        {showViewPicker && (
          <DialogOCRViewPicker
            selected={viewMode}
            onSelect={setViewMode}
            onClose={() => setShowViewPicker(false)}
          />
        )}
      </>
    );
  };

  if (didSubmit) return renderSuccess();
  if (claim) return renderEditor();
  return renderEntry();
}
