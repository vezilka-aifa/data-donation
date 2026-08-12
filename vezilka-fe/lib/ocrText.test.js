import { describe, it, expect } from 'vitest';
import {
  medianHeight,
  medianCharWidth,
  wordsToLines,
  wordsToText,
  wordsToLayoutText,
  orderedWordIds,
  applyTextEdits,
} from './ocrText.js';

// Helper: a word on a given line (y), at x, with default size.
let seq = 0;
const w = (text, x, y, { width = 40, height = 20, id, confidence = 90 } = {}) => ({
  id: id ?? `w${seq++}`,
  text,
  bbox: { x, y, w: width, h: height },
  confidence,
});

// A two-line page: "Ова е" / "долг текст" - given out of reading order on
// purpose to exercise the geometric reconstruction.
const twoLinePage = () => [
  w('текст', 200, 100, { id: 'a' }), // line 2, 2nd word
  w('Ова', 10, 50, { id: 'b' }), // line 1, 1st word
  w('долг', 100, 100, { id: 'c' }), // line 2, 1st word
  w('е', 80, 50, { id: 'd' }), // line 1, 2nd word
];

describe('medianHeight', () => {
  it('returns 0 for no positive heights', () => {
    expect(medianHeight([])).toBe(0);
    expect(medianHeight([w('x', 0, 0, { height: 0 })])).toBe(0);
  });
  it('computes the median of positive heights', () => {
    expect(medianHeight([w('a', 0, 0, { height: 10 }), w('b', 0, 0, { height: 30 })])).toBe(20);
  });
});

describe('wordsToLines / wordsToText', () => {
  it('reconstructs reading order from geometry', () => {
    expect(wordsToText(twoLinePage())).toBe('Ова е\nдолг текст');
  });
  it('returns "" for an empty page', () => {
    expect(wordsToText([])).toBe('');
    expect(wordsToLines([])).toEqual([]);
  });
  it('keeps junk (zero-size) boxes as a trailing line so they round-trip', () => {
    const words = [w('real', 10, 50, { id: 'r' }), w('junk', 0, 0, { id: 'j', width: 0, height: 0 })];
    const ids = orderedWordIds(words);
    expect(ids).toContain('j');
    expect(ids).toContain('r');
  });
});

describe('applyTextEdits', () => {
  it('applies an in-place typo fix, preserving id/bbox/confidence', () => {
    const prev = twoLinePage();
    const result = applyTextEdits('Ова е\nдолг текстот', prev);
    expect(result).not.toBeNull();
    const edited = result.find((x) => x.id === 'a');
    expect(edited.text).toBe('текстот');
    expect(edited.bbox).toEqual({ x: 200, y: 100, w: 40, h: 20 });
    expect(edited.confidence).toBe(90);
  });

  it('is a no-op (same reference) when text is unchanged', () => {
    const prev = twoLinePage();
    expect(applyTextEdits('Ова е\nдолг текст', prev)).toBe(prev);
  });

  it('treats a paragraph split/join as a no-op (newlines are whitespace)', () => {
    const prev = twoLinePage();
    // collapse both lines into one - token count unchanged
    expect(applyTextEdits('Ова е долг текст', prev)).toBe(prev);
    // extra blank lines, still same tokens
    expect(applyTextEdits('Ова\nе\n\nдолг\nтекст', prev)).toBe(prev);
  });

  it('collapses leading/trailing/multiple spaces without rejecting', () => {
    const prev = twoLinePage();
    expect(applyTextEdits('  Ова   е \n долг  текст  ', prev)).toBe(prev);
  });

  it('rejects adding a word (token count up)', () => {
    expect(applyTextEdits('Ова е нов\nдолг текст', twoLinePage())).toBeNull();
  });

  it('rejects removing a word (token count down)', () => {
    expect(applyTextEdits('Ова\nдолг текст', twoLinePage())).toBeNull();
  });

  it('rejects splitting a word with a space', () => {
    expect(applyTextEdits('Ова е\nдо лг текст', twoLinePage())).toBeNull();
  });

  it('rejects joining two words by deleting a space', () => {
    expect(applyTextEdits('Овае\nдолг текст', twoLinePage())).toBeNull();
  });

  it('rejects clearing a word (empty token dropped)', () => {
    expect(applyTextEdits('Ова \nдолг текст', twoLinePage())).toBeNull();
  });

  it('empty page: "" maps to [], any token is rejected', () => {
    expect(applyTextEdits('', [])).toEqual([]);
    expect(applyTextEdits('нешто', [])).toBeNull();
  });

  it('round-trips: wordsToText(applyTextEdits(t)) === t for an equal-count edit', () => {
    const prev = twoLinePage();
    const next = applyTextEdits('Нова е\nдолг текст', prev);
    expect(wordsToText(next)).toBe('Нова е\nдолг текст');
  });
});

describe('wordsToLayoutText', () => {
  it('indents a word more when its bbox.x is larger', () => {
    const near = [w('a', 0, 50, { id: 'n' })];
    const far = [w('a', 1000, 50, { id: 'f' })];
    const leading = (s) => s.length - s.trimStart().length;
    expect(leading(wordsToLayoutText(far))).toBeGreaterThan(leading(wordsToLayoutText(near)));
  });

  it('inserts a blank line for a large vertical gap', () => {
    const words = [
      w('top', 10, 50, { id: 't' }),
      w('far', 10, 600, { id: 'b' }), // ~27 line-heights below
    ];
    expect(wordsToLayoutText(words).split('\n').length).toBeGreaterThan(2);
  });

  it('empty page → ""', () => {
    expect(wordsToLayoutText([])).toBe('');
  });

  it('adds leading blank rows for a top margin (line placed by bbox.y)', () => {
    const words = [w('low', 10, 500, { id: 'm' })]; // sits well down the page
    const out = wordsToLayoutText(words, { rowPitch: 50 });
    const leadingBlankRows = out.split('\n').findIndex((r) => r.trim().length > 0);
    expect(leadingBlankRows).toBe(Math.round(500 / 50)); // 10 blank rows before the text
  });

  it('round-trips through applyTextEdits with no churn (same ref)', () => {
    const prev = twoLinePage();
    expect(applyTextEdits(wordsToLayoutText(prev), prev)).toBe(prev);
  });

  it('an in-place edit on layout text maps to the right box, bbox preserved', () => {
    const prev = twoLinePage();
    const layout = wordsToLayoutText(prev);
    const edited = layout.replace('текстот'.slice(0, 0) + 'текст', 'текстот'); // 'текст' -> 'текстот'
    const result = applyTextEdits(edited, prev);
    expect(result).not.toBeNull();
    const box = result.find((x) => x.id === 'a');
    expect(box.text).toBe('текстот');
    expect(box.bbox).toEqual({ x: 200, y: 100, w: 40, h: 20 });
  });

  it('structural add is still rejected through the layout text', () => {
    const prev = twoLinePage();
    const withExtra = wordsToLayoutText(prev) + ' нов';
    expect(applyTextEdits(withExtra, prev)).toBeNull();
  });

  it('medianCharWidth is 0 with no measurable words', () => {
    expect(medianCharWidth([])).toBe(0);
  });
});
