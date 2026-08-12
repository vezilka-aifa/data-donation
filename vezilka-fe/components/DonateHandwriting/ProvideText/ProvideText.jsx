"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useMemo, useState } from "react";

import { Trash2, ZoomOut, ZoomIn } from "lucide-react";
import { countWords, calcPoints } from "@/utils/reading-text-utils";
import { Button } from "@/components/ui/button";

export default function ProvideText({ heading, text, setText }) {
  const { provideTextCopy, readingTextCopy } = useLocalizedCopy();
  const [fontSize, setFontSize] = useState(20);
  const wordCount = useMemo(() => countWords(text), [text]);
  const points = calcPoints(wordCount);

  return (
    <div className="card-heritage-static space-y-4">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h2 className="font-display text-base font-semibold text-foreground">{heading ?? provideTextCopy.heading}</h2>
          <p className="text-xs text-muted-foreground mt-1">{provideTextCopy.writeHint}</p>
        </div>
        <div className="flex gap-1.5 flex-wrap">
          <Button variant="outline" size="sm" onClick={() => setFontSize((s) => Math.max(14, s - 2))} aria-label={readingTextCopy.decreaseFont} title={readingTextCopy.decreaseFont}><ZoomOut size={16} /></Button>
          <Button variant="outline" size="sm" onClick={() => setFontSize((s) => Math.min(36, s + 2))} aria-label={readingTextCopy.increaseFont} title={readingTextCopy.increaseFont}><ZoomIn size={16} /></Button>
          <Button variant="default" size="sm" onClick={() => setText("")}><Trash2 size={14} /></Button>
        </div>
      </div>

      <textarea
        lang="mk"
        className="w-full min-h-[120px] rounded-lg border border-input bg-secondary/50 p-4 text-foreground leading-relaxed resize-y focus:outline-none focus:ring-2 focus:ring-ring"
        style={{ fontSize: `${fontSize}px` }}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={provideTextCopy.textareaPlaceholder}
      />

      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span className="font-semibold text-green-600">{readingTextCopy.pointsNote(points)}</span>
        <span>{readingTextCopy.wordCount(wordCount)}</span>
      </div>
    </div>
  );
}
