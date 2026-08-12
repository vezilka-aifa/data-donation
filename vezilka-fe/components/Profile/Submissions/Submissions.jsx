"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import SubmissionItem from "./SubmissionItem";
import SubmissionDetailsDialog from "./SubmissionDetailsDialog/SubmissionDetailsDialog";
import Dropdown from "@/components/ui/dropdown";
import Pagination from "@/components/ui/pagination";
import { useAuth } from "@/context/AuthContext";

import { isFeatureKeyHidden } from "@/lib/featureFlags";

const PAGE_SIZE = 10;

// Consider cached submissions fresh enough to skip a background
// refresh on mount if they were last fetched within this window.
// AuthContext loads /api/users/me/ once at app boot for the silent
// refresh; if the user arrives at /profile within 60s of that, we
// reuse the cached data and save a full round-trip.
const FRESH_MS = 60_000;

const Submissions = () => {
  const { submissionsCopy } = useLocalizedCopy();
  const tabs = Object.entries(submissionsCopy.tabs)
    .filter(([value]) => !isFeatureKeyHidden(value))
    .map(([value, label]) => ({ value, label }));
  const {
    accessToken,
    submissions,
    submissionsFetchedAt,
    submissionsError,
    reloadSubmissions,
  } = useAuth();
  const [activeTab, setActiveTab] = useState("all");
  const [page, setPage] = useState(1);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [detailsOpenFor, setDetailsOpenFor] = useState(null); // { type, entry }
  const refreshOnMountFired = useRef(false);

  useEffect(() => {
    if (!accessToken) return;
    if (refreshOnMountFired.current) return;
    const fresh = submissionsFetchedAt && Date.now() - submissionsFetchedAt < FRESH_MS;
    if (submissions && fresh) {
      refreshOnMountFired.current = true;
      return;
    }
    refreshOnMountFired.current = true;
    let cancelled = false;
    (async () => {
      setIsRefreshing(true);
      try {
        await reloadSubmissions();
      } finally {
        if (!cancelled) setIsRefreshing(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [accessToken, submissions, submissionsFetchedAt, reloadSubmissions]);

  const handleRetry = async () => {
    setIsRefreshing(true);
    try {
      await reloadSubmissions();
    } finally {
      setIsRefreshing(false);
    }
  };

  const audioSubmissions = submissions?.audio ?? [];
  const handwrittenSubmissions = submissions?.handwritten ?? [];
  const ocrSubmissions = submissions?.ocr ?? [];
  const rawTextSubmissions = submissions?.raw_text ?? [];
  const scannedCheckSubmissions = submissions?.scanned_checks ?? [];

  const activeByTab = {
    audio: audioSubmissions,
    handwritten: handwrittenSubmissions,
    ocr: ocrSubmissions,
    raw_text: rawTextSubmissions,
    scanned_checks: scannedCheckSubmissions,
  };

  // „Сите": merge every type into one list, tag each with its type so
  // SubmissionItem / details keep working, newest first. Hidden-feature
  // types (e.g. ocr / scanned_checks this release) are dropped here too so
  // they don't leak into the „Сите" view even though their tab is removed.
  const allSubmissions = Object.entries(activeByTab)
    .filter(([type]) => !isFeatureKeyHidden(type))
    .flatMap(([type, list]) => list.map((s) => ({ ...s, _type: type })))
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));

  const activeSubmissions = activeTab === "all" ? allSubmissions : (activeByTab[activeTab] ?? []);

  // Client-side pagination (10/page). `safePage` clamps in case the list
  // shrank (e.g. after a delete) below the current page - no setState in
  // render (react-compiler purity); navigation updates `page` directly.
  const totalPages = Math.max(1, Math.ceil(activeSubmissions.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageStart = (safePage - 1) * PAGE_SIZE;
  const pageSubmissions = activeSubmissions.slice(pageStart, pageStart + PAGE_SIZE);

  // Show the loading state only when we have no data to render at all.
  // If submissions is already populated from the AuthContext cache, we
  // render the cached list immediately even while a background refresh
  // is in flight - no spinner flash on a re-mount.
  const showLoadingSpinner = submissions === null && isRefreshing;
  const showError = submissionsError && submissions === null;

  return (
    <div>
      <h2 className="font-display text-xl font-semibold text-foreground">
        {submissionsCopy.heading}
      </h2>
      <p className="mt-1 mb-2 text-sm text-muted-foreground">
        {submissionsCopy.pickType}
      </p>
      <div className="mb-4 max-w-xs">
        <Dropdown
          value={activeTab}
          onChange={(v) => { setActiveTab(v); setPage(1); }}
          options={tabs}
        />
      </div>

      <div className="space-y-2">
        {showLoadingSpinner ? (
          <p className="text-center text-sm text-muted-foreground py-8">{submissionsCopy.loading}</p>
        ) : showError ? (
          <div className="flex flex-col items-center gap-3 py-8">
            <p className="text-center text-sm text-destructive">{submissionsError}</p>
            <button
              type="button"
              onClick={handleRetry}
              disabled={isRefreshing}
              className="rounded-full bg-secondary px-4 py-2 text-sm font-medium text-muted-foreground hover:bg-secondary/80 disabled:opacity-60"
            >
              {submissionsCopy.retry}
            </button>
          </div>
        ) : activeSubmissions.length === 0 ? (
          <p className="text-center text-sm text-muted-foreground py-8">{submissionsCopy.empty}</p>
        ) : (
          pageSubmissions.map((s, index) => {
            const itemType = activeTab === "all" ? s._type : activeTab;
            return (
              <SubmissionItem
                key={`${itemType}-${s.id}`}
                entry={s}
                type={itemType}
                displayIndex={pageStart + index + 1}
                onOpenDetails={() => setDetailsOpenFor({ type: itemType, entry: s })}
              />
            );
          })
        )}
      </div>

      {!showLoadingSpinner && !showError && (
        <Pagination page={safePage} totalPages={totalPages} onChange={setPage} />
      )}

      {detailsOpenFor && (
        <SubmissionDetailsDialog
          type={detailsOpenFor.type}
          entry={detailsOpenFor.entry}
          onClose={() => setDetailsOpenFor(null)}
        />
      )}
    </div>
  );
};

export default Submissions;
