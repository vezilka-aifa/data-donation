import { useState, useEffect } from "react";

// True when the primary input is a coarse pointer (touch). Used by the OCR
// editor to branch into a touch-only "add box" flow without touching the
// desktop mouse drag-to-draw path. SSR-safe: starts false on the server and
// the first client paint, then settles after mount; subscribes to changes so
// a hybrid device (e.g. tablet that gains/loses a mouse) updates live.
export function useCoarsePointer() {
  const [isCoarse, setIsCoarse] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mql = window.matchMedia("(pointer: coarse)");
    const update = () => setIsCoarse(mql.matches);
    update();
    mql.addEventListener("change", update);
    return () => mql.removeEventListener("change", update);
  }, []);

  return isCoarse;
}
