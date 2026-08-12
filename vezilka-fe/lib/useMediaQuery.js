import { useState, useEffect } from "react";

// Subscribe to a CSS media query. SSR-safe: starts false on the server and the
// first client paint, then settles after mount and on every change. Used (e.g.)
// to branch the audio recorder between its desktop card and the phone sticky
// bar so exactly one waveform/AudioContext mounts. See [[use-coarse-pointer]].
export function useMediaQuery(query) {
  const [matches, setMatches] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mql = window.matchMedia(query);
    const update = () => setMatches(mql.matches);
    update();
    mql.addEventListener("change", update);
    return () => mql.removeEventListener("change", update);
  }, [query]);

  return matches;
}
