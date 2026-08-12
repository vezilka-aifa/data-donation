"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useMemo, useState } from "react";
import { countWords, calcPoints, copyToClipboard } from "@/utils/reading-text-utils";
import { RenderControls } from "./RenderControls/RenderControls";
import { useDonation } from "@/context/TextContext";

export default function ReadingTextCard({ heading }) {
  const { readingTextCopy } = useLocalizedCopy();
  const { currentText, loadNewText, isLoading } = useDonation();
  const [fontSize, setFontSize] = useState(20);

  // #159: initial load moved into DonationProvider's modality-keyed
  // useEffect - RenderText no longer drives the first fetch. The
  // "Промени" button below still calls loadNewText({ force: true }).

  const wordCount = useMemo(() => countWords(currentText?.text), [currentText]);
  const points = calcPoints(wordCount);

  return (
    <div className="card-heritage-static space-y-4">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h2 className="font-display text-base font-semibold text-foreground">{heading ?? readingTextCopy.heading}</h2>
          <p className="text-xs text-muted-foreground mt-1">{readingTextCopy.thanks}</p>
        </div>
        <RenderControls
          onDecrease={() => setFontSize((s) => Math.max(14, s - 2))}
          onIncrease={() => setFontSize((s) => Math.min(36, s + 2))}
          onCopy={() => copyToClipboard(currentText?.text)}
          onChange={() => loadNewText({ force: true })}
        />
      </div>

      <div
        className="rounded-lg bg-secondary/50 p-4 min-h-[120px] leading-relaxed text-foreground font-medium"
        style={{ fontSize: `${fontSize}px` }}
      >
        {isLoading ? readingTextCopy.loading : <span lang="mk">{currentText?.text || readingTextCopy.empty}</span>}
      </div>

      <div className="space-y-1">
        {currentText?.book && (
          <p className="text-xs text-muted-foreground">
            {readingTextCopy.bookExcerpt(currentText.book)}
          </p>
        )}
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span className="font-semibold text-green-600">{readingTextCopy.pointsNote(points)}</span>
          <span>{readingTextCopy.wordCount(wordCount)}</span>
        </div>
      </div>
    </div>
  );
}
