"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState, useRef } from 'react';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import 'react-pdf/dist/Page/TextLayer.css';
import { Pencil, Trash2, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import SVGOverlay from '../SVGOverlay/SVGOverlay';

// Worker setup colocated with the only Document/Page render site, so
// pdfjs + its CSS only land in the bundle once this module is fetched.
// OCRPage dynamic-imports this whole file via next/dynamic({ ssr:
// false }), which means the user pays for pdfjs only when they
// actually have an OCR job in flight - not on every /ocr landing.
pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url,
).toString();

const IMAGE_WIDTH = 2480;
const IMAGE_HEIGHT = 3508;
const BASE_DISPLAY_WIDTH = 760;

export default function OCRViewer({ file, pageNumber = 1, onPageChange, zoom = 1, onZoomChange, viewMode = 'boxes', ocrData, onWordsChange, isPreparingPreview = false }) {
  const { editorCopy } = useLocalizedCopy();
  const [numPages, setNumPages] = useState(null);
  const [svgMode, setSvgMode] = useState('edit');

  // Only the box-editor view overlays the SVG; the document view (also used as
  // the left pane of the split layout) renders the raw page alone.
  const showOverlay = viewMode === 'boxes';

  // Page render width (drives zoom / full-size). displayHeight uses the
  // EXACT preview-page aspect (the preview PDF is built from the letterboxed
  // 2480x3508 PNG, so 3508/2480 is precise). The overlay is pinned to these
  // explicit px so the SVG can't resolve to a different height than the
  // canvas (an `h-full`/`inset-0` percentage against an auto-height wrapper
  // is unreliable on mobile Safari).
  const displayWidth = BASE_DISPLAY_WIDTH * zoom;
  const displayHeight = displayWidth * (IMAGE_HEIGHT / IMAGE_WIDTH);

  const handleLoadSuccess = ({ numPages }) => setNumPages(numPages);
  const handlePageInput = (e) => { const val = Number(e.target.value); if (val >= 1 && val <= numPages) onPageChange(val); };
  const goToPrev = () => onPageChange(Math.max(pageNumber - 1, 1));
  const goToNext = () => onPageChange(Math.min(pageNumber + 1, numPages));
  const handleZoomIn = () => onZoomChange(Math.min(zoom + 0.25, 3));
  const handleZoomOut = () => onZoomChange(Math.max(zoom - 0.25, 0.5));

  return (
    <div className="card-heritage-static flex flex-col gap-4">

      {/* Toolbar. The view is chosen from the „Избери преглед" picker in the
          page toolbar; this header just labels the current view and, in the
          box view, exposes the edit/delete/add controls. */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          {showOverlay ? editorCopy.ocrEditor : editorCopy.originalDocument}
        </p>

        {/* SVG mode buttons - only in the box view, pinned top-right */}
        {showOverlay && (
          <div className="flex items-center gap-1 flex-wrap">
            {/* edit / delete / add */}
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

      {/* Document canvas. overflow-auto on the scroll container; the inner
          `w-fit min-w-full` row centers the page when it fits and, when the
          page is wider than the viewport (phones, full-size + scroll), is
          exactly the content width so it starts at scrollLeft 0 and every
          pixel is reachable. A bare `justify-center` clips the left edge of
          overflowing content. */}
      <div className="overflow-auto rounded-lg bg-secondary/50 min-h-[400px]">
        <div className="flex w-fit min-w-full justify-center items-start min-h-[400px]">
        {file ? (
          // Definite-size box (= the rendered canvas). The SVG overlay is
          // pinned to the same explicit px, so pdf and overlay can't diverge.
          <div className="relative" style={{ width: displayWidth, height: displayHeight }}>
            <Document file={file} onLoadSuccess={handleLoadSuccess}>
              <Page
                pageNumber={pageNumber}
                width={displayWidth}
                renderAnnotationLayer={false}
                renderTextLayer={false}
              />
            </Document>
            {showOverlay && ocrData && (
              <SVGOverlay
                words={ocrData.words}
                setWords={onWordsChange}
                mode={svgMode}
                imageWidth={IMAGE_WIDTH}
                imageHeight={IMAGE_HEIGHT}
                displayWidth={displayWidth}
                displayHeight={displayHeight}
              />
            )}
          </div>
        ) : isPreparingPreview ? (
          // Post-upload, pre-first-preview window - the BE
          // `prepare_ocr_uploads` Celery task is rasterising the PDF /
          // building the preview. ~1-5 s typical; longer for large
          // PDFs. Without this loader the viewer rendered "PDF failed"
          // for the first poll cycle.
          <div className="self-center flex flex-col items-center gap-3 p-8 text-muted-foreground">
            <Loader2 size={36} className="animate-spin text-primary" />
            <p className="text-sm">{editorCopy.preparingPreview}</p>
          </div>
        ) : (
          <p className="self-center text-sm text-muted-foreground p-8">{editorCopy.noFile}</p>
        )}
        </div>
      </div>

      {/* Pagination + zoom controls */}
      {file && numPages && (
        <div className="flex items-center justify-center gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={goToPrev} disabled={pageNumber <= 1} aria-label={editorCopy.prev}>←<span className="hidden sm:inline ml-1">{editorCopy.prev}</span></Button>
            <span className="text-sm text-muted-foreground">
              {editorCopy.pageLabel}{' '}
              <input
                type="number"
                value={pageNumber}
                min={1}
                max={numPages}
                onChange={handlePageInput}
                className="w-12 text-center rounded border border-input bg-background px-1 py-0.5 text-sm"
              />
              {' '}{editorCopy.ofTotal(numPages)}
            </span>
            <Button variant="outline" size="sm" onClick={goToNext} disabled={pageNumber >= numPages} aria-label={editorCopy.next}><span className="hidden sm:inline mr-1">{editorCopy.next}</span>→</Button>
          </div>
          <div className="h-4 w-px bg-border mx-1" />
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={handleZoomOut} disabled={zoom <= 0.5}>−</Button>
            <span className="text-xs text-muted-foreground min-w-[38px] text-center">{Math.round(zoom * 100)}%</span>
            <Button variant="outline" size="sm" onClick={handleZoomIn} disabled={zoom >= 3}>+</Button>
          </div>
        </div>
      )}
    </div>
  );
}
