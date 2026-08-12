"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { createContext, useContext, useState, useCallback, useEffect } from "react";
import API_BASE_URL from "@/lib/api";
import { apiErrorFromResponse } from "@/lib/apiErrors";

const DonationContext = createContext(null);

const CACHE_DURATION = 6 * 60 * 60 * 1000; // 6 hours in ms
// Keyed by modality so the audio and handwriting pools never bleed into each
// other if both pages are visited in the same browser session.
const textCacheByModality = new Map();

function getCacheKey(modality) {
  return modality || "_any";
}

async function fetchText({ force = false, modality = null } = {}) {
  const cacheKey = getCacheKey(modality);
  const cached = textCacheByModality.get(cacheKey);
  const now = Date.now();
  if (
    !force &&
    cached?.data &&
    cached?.fetchedAt &&
    now - cached.fetchedAt < CACHE_DURATION
  ) {
    return cached.data;
  }

  const params = new URLSearchParams();
  if (modality) params.set("modality", modality);
  const query = params.toString();
  const endpoint = `${API_BASE_URL}/api/texts/random/${query ? `?${query}` : ""}`;

  const response = await fetch(endpoint);
  if (!response.ok) throw await apiErrorFromResponse(response, "textLoadFailed");

  const data = await response.json();
  const normalized = {
    text: data.digital_text,
    textId: data.id,
    characterLength: data.character_length,
    dialect: data.dialect ?? null,
    book: data.source_book ?? null,
  };

  textCacheByModality.set(cacheKey, { data: normalized, fetchedAt: now });
  return normalized;
}

export function bustTextCache(modality = null) {
  if (modality === null) {
    textCacheByModality.clear();
  } else {
    textCacheByModality.delete(getCacheKey(modality));
  }
}

export function DonationProvider({ children, modality = null }) {
  const { errorCopy } = useLocalizedCopy();
  const [currentText, setCurrentText] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  // Fetch a (cached-or-fresh) source text for the current modality.
  // Accepts either `loadNewText()` (use cache when warm), `loadNewText(true)`,
  // or `loadNewText({ force: true })`. ONLY the `force` flag is honored.
  // Prior to #154 this signature also accepted `replaceTextId` and
  // `reservationToken` from a then-planned reservation-lifecycle that was
  // never re-plugged after the multi-donate refactor - both were silently
  // dropped, which made the call site read like it was doing something
  // meaningful while the BE keeps no reservation state for anonymous
  // donors.
  const loadNewText = useCallback(async (optionsOrForce = false) => {
    const force =
      typeof optionsOrForce === "object" && optionsOrForce !== null
        ? Boolean(optionsOrForce.force)
        : Boolean(optionsOrForce);

    if (force) bustTextCache(modality);
    setIsLoading(true);
    setError(null);

    try {
      const data = await fetchText({ force, modality });
      setCurrentText(data);
    } catch (err) {
      console.error("Failed to load text:", err);
      setError(errorCopy.textLoadFailed);
    } finally {
      setIsLoading(false);
    }
  }, [modality, errorCopy.textLoadFailed]);

  // Canonical post-submit hook for donation flows. Busts the modality-keyed
  // text cache and triggers a fresh fetch so the user can't be served the
  // text they just submitted. Submission components should call this on
  // BE success rather than `loadNewText({ force: true })`; see #36.
  const onSubmitSuccess = useCallback(() => loadNewText({ force: true }), [loadNewText]);

  // #159: load the initial text once per provider mount (keyed on
  // modality so an audio→handwriting page nav re-fetches with the right
  // pool). Previously RenderText drove this with
  // `useEffect(() => loadNewText(), [loadNewText])` - that pattern is
  // brittle under react-compiler's auto-memoization (useCallback identity
  // can shift, re-firing the effect) and forced every consumer of the
  // context to remember to fire the load. Centralised here, consumers
  // just read `currentText` and the provider guarantees it's populated.
  useEffect(() => {
    loadNewText();
    // loadNewText itself is keyed on modality via useCallback; including
    // modality directly (not loadNewText) keeps the dep list small and
    // immune to identity churn.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modality]);

  return (
    <DonationContext.Provider
      value={{ currentText, loadNewText, onSubmitSuccess, isLoading, error, modality }}
    >
      {children}
    </DonationContext.Provider>
  );
}

export function useDonation() {
  return useContext(DonationContext);
}
