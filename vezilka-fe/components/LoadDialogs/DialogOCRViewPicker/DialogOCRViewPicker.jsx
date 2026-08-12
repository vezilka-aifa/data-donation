'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { X, Check } from 'lucide-react';
import { Button } from '@/components/ui/button';

import { useScrollLock } from '@/lib/useScrollLock';

// Order of the 2x2 grid. Each key maps to a screenshot under /public/images
// (placeholders for now - swap in real captures once the views are built).
const VIEWS = [
  { key: 'document', image: '/images/ocr-view-document.png' },
  { key: 'boxes', image: '/images/ocr-view-boxes.png' },
  { key: 'text', image: '/images/ocr-view-text.png' },
  { key: 'split', image: '/images/ocr-view-split.png' },
];

/**
 * Modal that lets the user pick one of the four editor views. Picking a view
 * sets it and closes. Mirrors DialogVideoTutorial's overlay shell.
 *
 * Props: selected (current view key), onSelect(key), onClose().
 */
export default function DialogOCRViewPicker({ selected, onSelect, onClose }) {
  const { editorCopy } = useLocalizedCopy();
  useScrollLock();
  const copy = editorCopy.viewPicker;

  const pick = (key) => {
    onSelect(key);
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-xl bg-card p-6 shadow-lg space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="font-display text-lg font-bold text-foreground">{copy.heading}</h2>
            <p className="mt-1 text-sm text-muted-foreground">{copy.description}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={copy.close}
            className="shrink-0 rounded-full p-1 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
          >
            <X size={20} />
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {VIEWS.map(({ key, image }) => {
            const view = copy.views[key];
            const isActive = selected === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => pick(key)}
                aria-pressed={isActive}
                className={`flex flex-col rounded-lg border-2 p-3 text-left transition-colors ${
                  isActive
                    ? 'border-primary bg-primary/5'
                    : 'border-input hover:border-primary/60 hover:bg-secondary/40'
                }`}
              >
                <div className="relative mb-3 overflow-hidden rounded-md border border-border bg-secondary/40">
                  {/* eslint-disable-next-line @next/next/no-img-element -- static placeholder, swapped post-build */}
                  <img
                    src={image}
                    alt={view.title}
                    className="block aspect-[3/2] w-full object-cover"
                  />
                  {isActive && (
                    <span className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center rounded-full bg-primary text-primary-foreground">
                      <Check size={14} />
                    </span>
                  )}
                </div>
                <span className="text-sm font-semibold text-foreground">{view.title}</span>
                <span className="mt-1 text-xs text-muted-foreground">{view.description}</span>
              </button>
            );
          })}
        </div>

        <div className="flex justify-end">
          <Button variant="outline" size="sm" onClick={onClose}>
            {copy.close}
          </Button>
        </div>
      </div>
    </div>
  );
}
