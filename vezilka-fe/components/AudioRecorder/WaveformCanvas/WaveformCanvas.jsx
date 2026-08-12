"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useRef, useEffect } from "react";
import { createAnalyser, drawWave } from "@/utils/waveform-utils";

export default function WaveformCanvas({ stream, active, height = 110, compact = false }) {
  const { audioRecorderCopy } = useLocalizedCopy();
  const canvasRef = useRef(null);
  const rafRef = useRef(null);
  const audioCtxRef = useRef(null);
  const sourceRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    // #160: cleanup MUST be synchronous. React ignores a Promise
    // returned from an effect cleanup, so the prior `async cleanup` +
    // `await audioCtx.close()` was racing the next effect-fire on rapid
    // stream/active changes - leaking AudioContext instances (browser
    // limit ~6/origin → waveform stops drawing) and clobbering
    // audioCtxRef in between the close and the null-out.
    // Snapshot pattern: read the refs into locals, null them immediately,
    // then fire-and-forget close(). The next effect's `start` is guaranteed
    // to see clean refs because the synchronous null happens before the
    // await ever resolves.
    const cleanup = () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      const ctxToClose = audioCtxRef.current;
      const srcToDisconnect = sourceRef.current;
      rafRef.current = null;
      audioCtxRef.current = null;
      sourceRef.current = null;
      try { srcToDisconnect?.disconnect(); } catch { /* node already removed */ }
      ctxToClose?.close().catch(() => { /* already closed / browser-cleaned */ });
      ctx.clearRect(0, 0, canvas.width, canvas.height);
    };

    const start = async () => {
      if (!stream) return;
      const { audioCtx, analyser, source } = createAnalyser(stream);
      audioCtxRef.current = audioCtx;
      sourceRef.current = source;
      if (audioCtx.state === "suspended") { try { await audioCtx.resume(); } catch { /* ignore */ } }
      rafRef.current = drawWave(ctx, analyser, canvas);
    };

    if (active && stream) start();
    else cleanup();

    return cleanup;
  }, [stream, active]);

  return (
    <div className={compact ? "" : "mt-3"}>
      <canvas
        ref={canvasRef}
        className="w-full rounded-lg bg-secondary/50 border border-border"
        style={{ height }}
        width={560}
        height={height}
      />
      {!compact && !active && <p className="mt-2 text-xs text-muted-foreground">{audioRecorderCopy.waveformIdle}</p>}
      {!compact && active && !stream && <p className="mt-2 text-xs text-muted-foreground">{audioRecorderCopy.waveformWaiting}</p>}
    </div>
  );
}
