import { useEffect } from "react";

// Reference-counted body scroll lock for modal/dialog overlays. While any
// dialog is open the page behind it must not scroll. The FIRST open dialog
// hides body overflow AND pads the body by the scrollbar's width, so
// removing the scrollbar doesn't reflow the page behind the overlay (the
// "background jumps / changes shape" bug). The body only restores when the
// LAST open dialog unmounts, so stacked dialogs never unlock early.
//
// Usage: call `useScrollLock()` from any overlay that's mounted only while
// open, or `useScrollLock(isOpen)` from one that stays mounted and toggles.
let lockCount = 0;
let savedOverflow = "";
let savedPaddingRight = "";

export function useScrollLock(active = true) {
  useEffect(() => {
    if (!active) return undefined;
    if (lockCount === 0) {
      const scrollbarWidth =
        window.innerWidth - document.documentElement.clientWidth;
      savedOverflow = document.body.style.overflow;
      savedPaddingRight = document.body.style.paddingRight;
      document.body.style.overflow = "hidden";
      if (scrollbarWidth > 0) {
        document.body.style.paddingRight = `${scrollbarWidth}px`;
      }
    }
    lockCount += 1;
    return () => {
      lockCount -= 1;
      if (lockCount === 0) {
        document.body.style.overflow = savedOverflow;
        document.body.style.paddingRight = savedPaddingRight;
      }
    };
  }, [active]);
}
