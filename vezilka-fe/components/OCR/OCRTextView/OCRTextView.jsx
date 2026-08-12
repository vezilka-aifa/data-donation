'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';

import { wordsToLayoutText, applyTextEdits } from '@/lib/ocrText';

const DEBOUNCE_MS = 300;

// Mirror the document viewer geometry (OCRViewer): the letterboxed 2480×3508
// page at the viewer's 760px base width. Locking the textarea to this height +
// fixed line metrics lets us place each line at a row derived from its bbox.y,
// so the text sits at the same vertical position as the page (top margin and
// all) instead of hugging the top.
const IMAGE_WIDTH = 2480;
const IMAGE_HEIGHT = 3508;
const BASE_DISPLAY_WIDTH = 760;
const DOCUMENT_HEIGHT_PX = Math.round((BASE_DISPLAY_WIDTH * IMAGE_HEIGHT) / IMAGE_WIDTH);
const FONT_SIZE_PX = 13;
const LINE_HEIGHT_PX = 20;
// image px per text row so a line at bbox.y lands at the same fraction of the
// document height as it does on the page.
const ROW_PITCH = (LINE_HEIGHT_PX * IMAGE_HEIGHT) / DOCUMENT_HEIGHT_PX;
const LAYOUT_OPTS = { imageWidth: IMAGE_WIDTH, imageHeight: IMAGE_HEIGHT, rowPitch: ROW_PITCH };

const layout = (words) => wordsToLayoutText(words, LAYOUT_OPTS);

/**
 * Plain-text view of a page's OCR words. EDIT-ONLY: each whitespace token maps
 * positionally onto an existing word box (id/bbox preserved). A token-count
 * change is structural and is rejected - the textarea snaps back and a notice
 * points the user at the box view.
 *
 * The parent keys this on the page number, so a page switch remounts and
 * reseeds the buffer. While unfocused, an external word change (e.g. a box-view
 * edit in the split layout) reseeds the buffer too.
 */
export default function OCRTextView({
  words,
  onWordsChange,
  pageNumber = 1,
  pageCount = 1,
  onPageChange,
  showPager = false,
}) {
  const { editorCopy } = useLocalizedCopy();
  const [buffer, setBuffer] = useState(() => layout(words));
  const [rejected, setRejected] = useState(false);
  const [focused, setFocused] = useState(false);

  // Reseed the buffer when the words change externally (e.g. a box-view edit in
  // the split layout) - but not while the user is typing here, or we'd stomp
  // their caret. The prev-prop comparison adjusts state during render (React's
  // endorsed pattern), so there's no setState-in-effect.
  const [seenWords, setSeenWords] = useState(words);
  if (words !== seenWords) {
    setSeenWords(words);
    if (!focused) {
      setBuffer(layout(words));
      setRejected(false);
    }
  }

  // Latest props reachable from the debounce/blur callbacks without putting
  // them in effect deps (which would reset the timer every render).
  const timerRef = useRef(null);
  const wordsRef = useRef(words);
  const onWordsChangeRef = useRef(onWordsChange);
  useEffect(() => {
    wordsRef.current = words;
    onWordsChangeRef.current = onWordsChange;
  });

  // Debounced translate: buffer -> words. A token-count change is structural
  // (add/remove) and is rejected: snap back to the last valid text + notice.
  // setState here runs inside the timer callback (async), not the effect body.
  useEffect(() => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      const current = wordsRef.current;
      const result = applyTextEdits(buffer, current);
      if (result === null) {
        setRejected(true);
        setBuffer(layout(current));
        return;
      }
      setRejected(false);
      if (result !== current) onWordsChangeRef.current(result);
    }, DEBOUNCE_MS);
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [buffer]);

  const handleBlur = () => {
    setFocused(false);
    if (timerRef.current) clearTimeout(timerRef.current);
    const current = wordsRef.current;
    const result = applyTextEdits(buffer, current);
    if (result === null) {
      setRejected(true);
      setBuffer(layout(current));
      return;
    }
    setRejected(false);
    if (result !== current) onWordsChangeRef.current(result);
    // Normalise the buffer to the canonical layout render once the edit has
    // been applied.
    setBuffer(layout(result));
  };

  return (
    <div className="card-heritage-static flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          {editorCopy.viewPicker.views.text.title}
        </p>
        <p className="text-xs text-muted-foreground">{editorCopy.textView.editOnlyHint}</p>
      </div>

      {rejected && (
        <p
          className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive"
          role="status"
        >
          {editorCopy.textView.structureRejected}
        </p>
      )}

      {/* wrap="off" + font-mono + whitespace-pre: keep the bbox-derived column
          indentation and scroll horizontally like the document viewer instead
          of wrapping. */}
      <textarea
        lang="mk"
        value={buffer}
        onChange={(e) => setBuffer(e.target.value)}
        onFocus={() => setFocused(true)}
        onBlur={handleBlur}
        spellCheck={false}
        dir="ltr"
        wrap="off"
        style={{
          height: DOCUMENT_HEIGHT_PX,
          fontSize: `${FONT_SIZE_PX}px`,
          lineHeight: `${LINE_HEIGHT_PX}px`,
        }}
        className="w-full resize-none overflow-auto whitespace-pre rounded-lg border border-input bg-background p-4 font-mono text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      />

      <p className="text-[11px] text-muted-foreground/80">{editorCopy.textView.lineBreaksNote}</p>

      {showPager && pageCount > 1 && (
        <div className="flex items-center justify-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => onPageChange(Math.max(pageNumber - 1, 1))}
            disabled={pageNumber <= 1}
            aria-label={editorCopy.prev}
          >
            ←<span className="hidden sm:inline ml-1">{editorCopy.prev}</span>
          </Button>
          <span className="text-sm text-muted-foreground">
            {editorCopy.pageOf(pageNumber, pageCount)}
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => onPageChange(Math.min(pageNumber + 1, pageCount))}
            disabled={pageNumber >= pageCount}
            aria-label={editorCopy.next}
          >
            <span className="hidden sm:inline mr-1">{editorCopy.next}</span>→
          </Button>
        </div>
      )}
    </div>
  );
}
