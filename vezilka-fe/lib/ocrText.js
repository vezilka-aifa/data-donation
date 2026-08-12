// Pure helpers translating between the flat OCR word array and editable
// plain text for the "text" view of the OCR / check-text editors.
// No React, no DOM, no dependencies - unit-tested in ocrText.test.js.
//
// A Word is { id, text, bbox:{x,y,w,h}, confidence } in 2480x3508 image-pixel
// space (see donations/ocr_scripts/hocr_to_json.py). The `words` array is FLAT
// with no line/paragraph structure, so reading order is reconstructed from
// bbox geometry.
//
// The text view is EDIT-ONLY: it maps each whitespace token onto an existing
// word box positionally. A token-count change (a word added, removed, split,
// or joined) is structural and is rejected upstream - adding/removing boxes is
// done in the box view, where positions are real.

/** Median of the positive bbox heights; 0 when there are none. */
export function medianHeight(words) {
  const heights = (Array.isArray(words) ? words : [])
    .map((w) => w?.bbox?.h)
    .filter((h) => typeof h === 'number' && h > 0)
    .sort((a, b) => a - b);
  if (heights.length === 0) return 0;
  const mid = Math.floor(heights.length / 2);
  return heights.length % 2
    ? heights[mid]
    : (heights[mid - 1] + heights[mid]) / 2;
}

// Vertical overlap of a word with a line's [minY, maxY] band, as a fraction of
// the shorter of the two heights. Rescues tall/short boxes (mixed font sizes,
// skew) that the running-center band alone would wrongly split onto a new line.
function overlapRatio(word, lineMinY, lineMaxY) {
  const top = Math.max(word.bbox.y, lineMinY);
  const bottom = Math.min(word.bbox.y + word.bbox.h, lineMaxY);
  const inter = bottom - top;
  if (inter <= 0) return 0;
  const minH = Math.min(word.bbox.h, lineMaxY - lineMinY);
  return minH > 0 ? inter / minH : 0;
}

/**
 * Reconstruct reading order: group the flat words into lines by vertical
 * banding, sort lines top→bottom and words left→right within a line. Junk
 * boxes (non-positive w/h) keep document order and trail as a final line so
 * they still round-trip. Returns an array of lines, each an array of words.
 */
export function wordsToLines(words) {
  const safe = Array.isArray(words) ? words : [];
  const real = [];
  const junk = [];
  for (const w of safe) {
    if (w?.bbox && w.bbox.w > 0 && w.bbox.h > 0) real.push(w);
    else junk.push(w);
  }

  const tol = 0.6 * medianHeight(real);
  const yCenter = (w) => w.bbox.y + w.bbox.h / 2;
  const sorted = [...real].sort(
    (a, b) => yCenter(a) - yCenter(b) || a.bbox.x - b.bbox.x,
  );

  const lines = []; // { words, sumCenter, count, minY, maxY }
  for (const w of sorted) {
    const c = yCenter(w);
    const line = lines[lines.length - 1];
    const fits =
      line &&
      (Math.abs(c - line.sumCenter / line.count) <= tol ||
        overlapRatio(w, line.minY, line.maxY) >= 0.5);
    if (fits) {
      line.words.push(w);
      line.sumCenter += c;
      line.count += 1;
      line.minY = Math.min(line.minY, w.bbox.y);
      line.maxY = Math.max(line.maxY, w.bbox.y + w.bbox.h);
    } else {
      lines.push({
        words: [w],
        sumCenter: c,
        count: 1,
        minY: w.bbox.y,
        maxY: w.bbox.y + w.bbox.h,
      });
    }
  }

  for (const line of lines) line.words.sort((a, b) => a.bbox.x - b.bbox.x);
  lines.sort((a, b) => a.minY - b.minY);

  const result = lines.map((l) => l.words);
  if (junk.length) result.push(junk);
  return result;
}

/** Words joined by single space within a line, lines by "\n". Empty → "". */
export function wordsToText(words) {
  return wordsToLines(words)
    .map((line) => line.map((w) => w.text ?? '').join(' '))
    .join('\n');
}

/** Median image px per monospace column (bbox width / char count). */
export function medianCharWidth(words) {
  const widths = (Array.isArray(words) ? words : [])
    .filter((w) => w?.bbox?.w > 0 && (w.text ?? '').length > 0)
    .map((w) => w.bbox.w / w.text.length)
    .sort((a, b) => a - b);
  if (widths.length === 0) return 0;
  const mid = Math.floor(widths.length / 2);
  return widths.length % 2 ? widths[mid] : (widths[mid - 1] + widths[mid]) / 2;
}

/**
 * Layout-preserving render (à la `pdftotext -layout`): each word is indented to
 * a monospace column derived from its bbox.x, and each line is placed on a text
 * row derived from its bbox.y - including leading blank rows for the page's top
 * margin - so the text occupies the same vertical position as the document
 * (which is letterboxed/centred on a 2480×3508 canvas). Meant for a monospace,
 * no-wrap, horizontally-scrollable textarea locked to the document's height.
 *
 * `rowPitch` is the image-px height of one text row; the caller computes it from
 * the textarea line-height and the document display height so rows line up with
 * the page. Without it, a median-line fallback keeps structure (just not pixel-
 * aligned). The extra whitespace is invisible to applyTextEdits (splits on \s+),
 * so the round-trip is unchanged: applyTextEdits(wordsToLayoutText(w), w) === w.
 */
export function wordsToLayoutText(words, { imageWidth, imageHeight, rowPitch } = {}) {
  const lines = wordsToLines(words);
  if (lines.length === 0) return '';

  const charW = medianCharWidth(words) || (imageWidth ? imageWidth / 80 : 12);
  const medH = medianHeight(words);
  // image px per text row for vertical placement
  const pitch =
    rowPitch && rowPitch > 0
      ? rowPitch
      : medH > 0
        ? medH * 1.6
        : imageHeight
          ? imageHeight / 45
          : 0;

  const renderLine = (line) => {
    let col = 0;
    let s = '';
    for (const w of line) {
      const target = Math.round((w.bbox?.x ?? 0) / charW);
      const pad = col === 0 ? Math.max(target, 0) : Math.max(target - col, 1);
      s += ' '.repeat(pad) + (w.text ?? '');
      col += pad + (w.text ?? '').length;
    }
    return s;
  };

  // No usable vertical scale → one row per line (legacy behaviour).
  if (!(pitch > 0)) return lines.map(renderLine).join('\n');

  const out = [];
  let currentRow = 0;
  for (const line of lines) {
    const minY = Math.min(...line.map((w) => w.bbox?.y ?? 0));
    const targetRow = Math.max(0, Math.round(minY / pitch));
    for (let r = currentRow; r < targetRow; r += 1) out.push('');
    out.push(renderLine(line));
    currentRow = Math.max(targetRow + 1, currentRow + 1);
  }
  return out.join('\n');
}

/** Word ids in reading order - the order wordsToText emits them. */
export function orderedWordIds(words) {
  return wordsToLines(words)
    .flat()
    .map((w) => w.id);
}

/**
 * Map edited plain text back onto the existing word boxes.
 *
 * - Tokenize on whitespace (newlines included - reflowing paragraphs never
 *   changes the token count, so it's a no-op).
 * - Token count unchanged → assign each token's text to the word at that
 *   reading-order position, preserving id/bbox/confidence. Returns the SAME
 *   array reference when nothing actually changed (no autosave churn).
 * - Token count changed (structural add/remove) → returns null so the caller
 *   can reject the edit and point the user at the box view.
 */
export function applyTextEdits(newText, prevWords) {
  const safePrev = Array.isArray(prevWords) ? prevWords : [];
  const tokens = (newText ?? '').split(/\s+/).filter(Boolean);
  const ids = orderedWordIds(safePrev);
  if (tokens.length !== ids.length) return null;

  const idToText = new Map();
  ids.forEach((id, i) => idToText.set(id, tokens[i]));

  let changed = false;
  const next = safePrev.map((w) => {
    const text = idToText.get(w.id);
    if (text !== undefined && text !== w.text) {
      changed = true;
      return { ...w, text };
    }
    return w;
  });
  return changed ? next : safePrev;
}
