"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState, useRef } from 'react';
import { Move, Check } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';

import { useCoarsePointer } from '@/lib/useCoarsePointer';

// Default size (in on-screen px at the current zoom) of a box dropped by a
// tap on touch; converted to image space against the live rect.
const DEFAULT_BOX_DISPLAY_W = 140;
const DEFAULT_BOX_DISPLAY_H = 44;
// Minimum box size in on-screen px (draw threshold + resize floor).
const MIN_BOX_DISPLAY = 12;

// Unique-enough id for a hand-added box. crypto.randomUUID in an event
// handler (never reachable from render) keeps us clear of the
// react-compiler / react-hooks purity rules that ban Date.now()/random in
// render. Falls back to Math.random on the rare browser without it.
const newWordId = () =>
  `word_added_${globalThis.crypto?.randomUUID?.() ?? Math.random().toString(36).slice(2)}`;

export default function SVGOverlay({ words, setWords, mode, imageWidth, imageHeight, displayWidth, displayHeight }) {
  const { editorCopy } = useLocalizedCopy();
  const [editTarget, setEditTarget] = useState(null);
  const [editText, setEditText] = useState('');
  // Desktop drag-to-draw rubber-band, stored in image space.
  const [drawing, setDrawing] = useState(null);
  // Touch: id of the box currently showing the move/resize/confirm controls.
  const [activeId, setActiveId] = useState(null);
  const svgRef = useRef(null);
  // In-flight touch move/resize drag; a ref so per-pointer-move updates
  // don't churn render and we never read it during render.
  const dragRef = useRef(null);
  const toast = useToast();
  const isCoarse = useCoarsePointer();

  const safeWords = Array.isArray(words) ? words : [];

  // Note: the active box's controls only render when `mode === 'add'` (see
  // `activeWord` below), so a stale `activeId` left over after a mode switch
  // is harmless - no effect needed to clear it.

  // The SVG uses a viewBox in original image space, so a pointer's
  // image-space coordinate is its fractional position within the rendered
  // box × the image dimension. One rect read per call keeps it correct
  // under any zoom / scroll / pinch - no assumed display size.
  const rectOf = () => svgRef.current?.getBoundingClientRect();
  const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
  const toImage = (clientX, clientY, rect = rectOf()) => {
    if (!rect || rect.width === 0 || rect.height === 0) return { x: 0, y: 0 };
    return {
      x: ((clientX - rect.left) / rect.width) * imageWidth,
      y: ((clientY - rect.top) / rect.height) * imageHeight,
    };
  };

  const handleWordClick = (e, word) => {
    e.stopPropagation();
    if (mode === 'edit') { setEditTarget(word); setEditText(word.text); }
    else if (mode === 'delete') setWords(prev => prev.filter(w => w.id !== word.id));
    // On touch in add mode, tapping an existing box selects it so it can be
    // moved / resized / re-confirmed with the same controls as a new one.
    else if (mode === 'add' && isCoarse) setActiveId(word.id);
  };

  const handleEditSave = () => {
    // #167: if a polling update removed the word while the dialog was
    // open, a bare `prev.map(...)` would no-op silently. Check the
    // closure's `safeWords` (= state as of the most recent render) and
    // toast if the word is gone.
    const stillExists = safeWords.some(w => w.id === editTarget.id);
    if (!stillExists) {
      toast?.(editorCopy.wordGone, 'error');
      setEditTarget(null);
      setEditText('');
      return;
    }
    setWords(prev => prev.map(w => w.id === editTarget.id ? { ...w, text: editText } : w));
    setEditTarget(null);
    setEditText('');
  };

  // ---- Desktop drag-to-draw (fine pointers only) -------------------------
  // Gated on !isCoarse so touch's synthesized mouse events never run this
  // path; touch uses tap-to-create + the control layer below instead.
  const handleMouseDown = (e) => {
    if (mode !== 'add' || isCoarse) return;
    const { x, y } = toImage(e.clientX, e.clientY);
    setDrawing({ startX: x, startY: y, x, y, w: 0, h: 0 });
  };

  const handleMouseMove = (e) => {
    if (!drawing) return;
    const { x, y } = toImage(e.clientX, e.clientY);
    setDrawing(prev => ({
      ...prev,
      x: Math.min(prev.startX, x),
      y: Math.min(prev.startY, y),
      w: Math.abs(x - prev.startX),
      h: Math.abs(y - prev.startY),
    }));
  };

  const handleMouseUp = () => {
    if (!drawing) return;
    const rect = rectOf();
    const minW = rect ? (MIN_BOX_DISPLAY * imageWidth) / rect.width : MIN_BOX_DISPLAY;
    const minH = rect ? (MIN_BOX_DISPLAY * imageHeight) / rect.height : MIN_BOX_DISPLAY;
    if (drawing.w < minW || drawing.h < minH) { setDrawing(null); return; }
    const bbox = {
      x: Math.round(drawing.x),
      y: Math.round(drawing.y),
      w: Math.round(drawing.w),
      h: Math.round(drawing.h),
    };
    const newWord = { id: newWordId(), text: '', bbox, confidence: 100 };
    setWords(prev => [...prev, newWord]);
    setEditTarget(newWord);
    setEditText('');
    setDrawing(null);
  };

  // ---- Touch tap-to-create (coarse pointers, add mode) -------------------
  // A tap (no movement) fires click and drops a box; a drag scrolls/pinches
  // the page normally because we leave the SVG's touch-action default.
  const handleSvgClick = (e) => {
    if (mode !== 'add' || !isCoarse) return;
    const rect = rectOf();
    const { x: cx, y: cy } = toImage(e.clientX, e.clientY, rect);
    const w = rect
      ? clamp((DEFAULT_BOX_DISPLAY_W * imageWidth) / rect.width, 1, imageWidth)
      : imageWidth * 0.18;
    const h = rect
      ? clamp((DEFAULT_BOX_DISPLAY_H * imageHeight) / rect.height, 1, imageHeight)
      : imageHeight * 0.03;
    const bbox = {
      x: Math.round(clamp(cx - w / 2, 0, imageWidth - w)),
      y: Math.round(clamp(cy - h / 2, 0, imageHeight - h)),
      w: Math.round(w),
      h: Math.round(h),
    };
    const newWord = { id: newWordId(), text: '', bbox, confidence: 100 };
    setWords(prev => [...prev, newWord]);
    setActiveId(newWord.id);
  };

  // ---- Touch move / resize drag (Pointer Events on the controls) ---------
  const beginDrag = (type) => (e) => {
    e.stopPropagation();
    e.preventDefault();
    const word = safeWords.find(w => w.id === activeId);
    if (!word) return;
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* not captured */ }
    dragRef.current = {
      type,
      id: activeId,
      pointerId: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      startBbox: { ...word.bbox },
    };
  };

  const onDragMove = (e) => {
    const drag = dragRef.current;
    if (!drag || e.pointerId !== drag.pointerId) return;
    const rect = rectOf();
    if (!rect) return;
    const dx = ((e.clientX - drag.startX) / rect.width) * imageWidth;
    const dy = ((e.clientY - drag.startY) / rect.height) * imageHeight;
    const minW = (MIN_BOX_DISPLAY * imageWidth) / rect.width;
    const minH = (MIN_BOX_DISPLAY * imageHeight) / rect.height;
    setWords(prev => prev.map(w => {
      if (w.id !== drag.id) return w;
      const b = drag.startBbox;
      if (drag.type === 'move') {
        return { ...w, bbox: {
          ...b,
          x: Math.round(clamp(b.x + dx, 0, imageWidth - b.w)),
          y: Math.round(clamp(b.y + dy, 0, imageHeight - b.h)),
        } };
      }
      // resize from the bottom-right corner
      return { ...w, bbox: {
        ...b,
        w: Math.round(clamp(b.w + dx, minW, imageWidth - b.x)),
        h: Math.round(clamp(b.h + dy, minH, imageHeight - b.y)),
      } };
    }));
  };

  const endDrag = (e) => {
    const drag = dragRef.current;
    if (!drag || e.pointerId !== drag.pointerId) return;
    try { e.currentTarget.releasePointerCapture(e.pointerId); } catch { /* already released */ }
    dragRef.current = null;
  };

  const highlightColor = (word) => {
    if (mode === 'delete') return '#ef4444';
    if (mode === 'add') return '#22c55e';
    if (word.confidence < 50) return '#f97316';
    return '#3b82f6';
  };

  const activeWord = isCoarse && mode === 'add' && activeId
    ? safeWords.find(w => w.id === activeId)
    : null;
  // Flip the move/confirm cluster below boxes near the top edge so the
  // overflow-auto scroll container doesn't clip it.
  const clusterBelow = activeWord ? activeWord.bbox.y < imageHeight * 0.15 : false;

  return (
    <>
      <svg
        ref={svgRef}
        className="absolute top-0 left-0 pointer-events-auto"
        width={displayWidth}
        height={displayHeight}
        viewBox={`0 0 ${imageWidth} ${imageHeight}`}
        preserveAspectRatio="none"
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onClick={handleSvgClick}
        style={{ cursor: mode === 'add' ? 'crosshair' : mode === 'delete' ? 'pointer' : 'default' }}
      >
        {safeWords.map(word => {
          const b = word.bbox;
          const color = highlightColor(word);
          const isActive = word.id === activeId;
          return (
            <g key={word.id} onClick={(e) => handleWordClick(e, word)} className="cursor-pointer group">
              <rect
                x={b.x} y={b.y}
                width={b.w} height={b.h}
                fill={color}
                fillOpacity={isActive ? 0.4 : 0.25}
                stroke={color}
                strokeWidth={isActive ? 2 : 1}
                strokeOpacity={0.6}
                vectorEffect="non-scaling-stroke"
                rx={2}
                className="transition-[fill-opacity] duration-150 group-hover:fill-opacity-[0.45]"
              />
              <text
                lang="mk"
                x={b.x}
                y={b.y - imageHeight * 0.004}
                fontSize={Math.round(imageWidth * 0.013)}
                fill={color}
                className="pointer-events-none font-sans opacity-0 transition-opacity duration-150 group-hover:opacity-100"
              >
                {word.text}
              </text>
            </g>
          );
        })}

        {drawing && (
          <rect
            x={drawing.x} y={drawing.y}
            width={drawing.w} height={drawing.h}
            fill="rgba(34,197,94,0.1)"
            stroke="#22c55e"
            strokeWidth={1.5}
            vectorEffect="non-scaling-stroke"
            strokeDasharray="4 2"
          />
        )}
      </svg>

      {/* Touch-only control layer for the active box. Positioned in % of the
          image space so it tracks the SVG rect exactly at any zoom; the
          wrapper is pointer-events-none so only the buttons are hit. */}
      {activeWord && (
        <div
          className="absolute pointer-events-none"
          style={{
            left: `${(activeWord.bbox.x / imageWidth) * 100}%`,
            top: `${(activeWord.bbox.y / imageHeight) * 100}%`,
            width: `${(activeWord.bbox.w / imageWidth) * 100}%`,
            height: `${(activeWord.bbox.h / imageHeight) * 100}%`,
          }}
        >
          <div className="absolute inset-0 rounded-[2px] border-2 border-primary" />

          {/* resize handle (bottom-right corner) */}
          <button
            type="button"
            aria-label={editorCopy.resizeBox}
            onPointerDown={beginDrag('resize')}
            onPointerMove={onDragMove}
            onPointerUp={endDrag}
            onPointerCancel={endDrag}
            className="pointer-events-auto absolute -bottom-3 -right-3 h-6 w-6 rounded-full border-2 border-primary bg-background shadow-md"
            style={{ touchAction: 'none' }}
          >
            <span className="absolute inset-1 rounded-full bg-primary" />
          </button>

          {/* move (hold-drag) + confirm (open text dialog) cluster */}
          <div
            className={`absolute left-0 flex gap-2 ${clusterBelow ? 'top-full mt-2' : 'bottom-full mb-2'}`}
          >
            <button
              type="button"
              aria-label={editorCopy.moveBox}
              onPointerDown={beginDrag('move')}
              onPointerMove={onDragMove}
              onPointerUp={endDrag}
              onPointerCancel={endDrag}
              className="pointer-events-auto flex h-9 w-9 items-center justify-center rounded-full border border-border bg-background text-foreground shadow-md"
              style={{ touchAction: 'none' }}
            >
              <Move size={18} />
            </button>
            <button
              type="button"
              aria-label={editorCopy.confirmBox}
              onClick={(e) => { e.stopPropagation(); setEditTarget(activeWord); setEditText(activeWord.text || ''); }}
              className="pointer-events-auto flex h-9 w-9 items-center justify-center rounded-full border border-primary bg-primary text-primary-foreground shadow-md"
            >
              <Check size={18} />
            </button>
          </div>
        </div>
      )}

      {editTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/30"
          onClick={() => setEditTarget(null)}
        >
          <div
            className="card-heritage-static flex flex-col gap-4 min-w-[300px] shadow-2xl"
            onClick={e => e.stopPropagation()}
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              {editorCopy.editText}
            </p>
            <input
              className="w-full rounded border border-input bg-background px-3 py-2 text-sm text-foreground outline-none transition-colors focus:border-primary"
              value={editText}
              onChange={e => setEditText(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleEditSave()}
              autoFocus
            />
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setEditTarget(null)}>
                {editorCopy.cancel}
              </Button>
              <Button variant="default" size="sm" onClick={handleEditSave}>
                {editorCopy.save}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
