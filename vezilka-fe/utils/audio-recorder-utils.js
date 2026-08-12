import { useEffect, useRef, useState } from "react";

export function formatTime(ms) {
  const s = Math.floor(ms / 1000);
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function useRecordingTimer(isRecording) {
  const [elapsedMs, setElapsedMs] = useState(0);
  const timerRef = useRef(null);

  useEffect(() => {
    if (isRecording) {
      const start = Date.now();
      timerRef.current = setInterval(() => setElapsedMs(Date.now() - start), 200);
    } else {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    return () => clearInterval(timerRef.current);
  }, [isRecording]);

  return { elapsedMs, resetTimer: () => setElapsedMs(0) };
}

