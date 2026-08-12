"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Loader2, CheckCircle2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import ReviewCard from "./ReviewCard";
import ReviewQuestionnaire from "./ReviewQuestionnaire";
import { getNextReview, submitReview } from "@/lib/review";

const TYPES = ["audio", "handwritten", "raw_text"];

export default function ReviewDonations() {
  const { errorCopy, reviewCopy, errorMessage } = useLocalizedCopy();
  const { isAuthenticated, isLoading, refreshUser } = useAuth();
  const [type, setType] = useState("audio");
  const [donation, setDonation] = useState(null);
  const [loadingNext, setLoadingNext] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [thanks, setThanks] = useState("");

  const loadNext = useCallback(async (forType) => {
    setLoadingNext(true);
    setError("");
    try {
      const res = await getNextReview(forType);
      setDonation(res?.donation ?? null);
    } catch (e) {
      setError(errorMessage(e, errorCopy.review.loadFailed));
      setDonation(null);
    } finally {
      setLoadingNext(false);
    }
  }, [errorCopy.review.loadFailed, errorMessage]);

  useEffect(() => {
    if (!isAuthenticated) return;
    loadNext(type);
  }, [isAuthenticated, type, loadNext]);

  const handleSubmit = async (answers) => {
    if (!donation || submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const res = await submitReview({
        donation_type: type,
        donation_id: donation.donation_id,
        file_id: donation.file_id,
        answers,
      });
      // The donation may have been decided by others before this landed - the
      // points still count, so reassure rather than error (no reservations).
      setThanks(res?.already_decided ? reviewCopy.thanksAlreadyDecided : reviewCopy.thanks);
      setTimeout(() => setThanks(""), 2500);
      // Reviewer points changed - refresh the cached user in the background.
      refreshUser?.();
      await loadNext(type);
    } catch (e) {
      // "duplicate" just means we already reviewed this unit - advance to the
      // next one instead of dead-ending the reviewer on a stale card.
      if (e?.code === "duplicate") {
        await loadNext(type);
      } else if (e?.status === 429) {
        // Reviewing too fast - localized "take a break" message (already
        // registered, so no register CTA). Shown in the always-rendered
        // inline error area.
        setError(reviewCopy.rateLimited);
      } else {
        setError(errorMessage(e, errorCopy.review.submitFailed));
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="py-12">
      <div className="container max-w-4xl">
        <h1 className="font-display text-3xl font-bold text-foreground text-center">
          {reviewCopy.title}
        </h1>
        <div className="section-divider mt-4 mb-6" />
        <p className="mx-auto mb-8 max-w-2xl text-center text-sm text-muted-foreground">
          {reviewCopy.intro}
        </p>

        {isLoading ? null : !isAuthenticated ? (
          <div className="card-heritage-static mx-auto max-w-md py-10 text-center">
            <p className="mb-5 text-sm text-muted-foreground">{reviewCopy.authRequired}</p>
            <div className="flex justify-center gap-2">
              <Link href="/login">
                <Button variant="outline">{reviewCopy.login}</Button>
              </Link>
              <Link href="/register">
                <Button variant="default">{reviewCopy.register}</Button>
              </Link>
            </div>
          </div>
        ) : (
          <>
            <div className="mb-6 flex justify-center gap-2">
              {TYPES.map((key) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setType(key)}
                  className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
                    type === key
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-secondary hover:text-foreground"
                  }`}
                >
                  {reviewCopy.types[key]}
                </button>
              ))}
            </div>

            {thanks && (
              <div className="mb-4 flex items-center justify-center gap-2 rounded-lg bg-green-600/10 px-4 py-2 text-sm text-green-600">
                <CheckCircle2 size={16} /> {thanks}
              </div>
            )}
            {error && (
              <p className="mb-4 rounded-lg bg-destructive/10 p-3 text-center text-sm text-destructive">
                {error}
              </p>
            )}

            {loadingNext ? (
              <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
                <Loader2 size={18} className="animate-spin" /> {reviewCopy.loading}
              </div>
            ) : !donation ? (
              <p className="py-16 text-center text-sm text-muted-foreground">
                {reviewCopy.noMore}
              </p>
            ) : (
              <div className="space-y-5">
                <ReviewCard type={type} donation={donation} />
                <ReviewQuestionnaire
                  key={donation.file_id ?? donation.donation_id}
                  type={type}
                  prospectivePoints={donation.prospective_points}
                  collectPii={donation.collect_pii_question ?? false}
                  onSubmit={handleSubmit}
                  submitting={submitting}
                />
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}
