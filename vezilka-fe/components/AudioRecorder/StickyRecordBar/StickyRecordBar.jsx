"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Mic, Square, Trash2, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import WaveformCanvas from "../WaveformCanvas/WaveformCanvas";
import { formatTime } from "@/utils/audio-recorder-utils";

/**
 * Phone-only recording control, fixed to the bottom of the viewport so a donor
 * can read the source text and start/stop at the same time. One surface, three
 * phases: idle / recording (mini waveform + counter + start/stop), then "done"
 * morphs into a review bar (player + submit/reset). Rendered only on the mobile
 * branch of RecorderEngine, so its single WaveformCanvas is the only AudioContext.
 */
export default function StickyRecordBar({
  isRecording,
  isStarting,
  encoderReady = true,
  elapsedMs,
  mediaBlobUrl,
  isSubmitting,
  previewAudioStream,
  onStart,
  onStop,
  onSubmit,
  onDiscard,
}) {
  const { audioRecorderCopy } = useLocalizedCopy();
  const done = Boolean(mediaBlobUrl) && !isRecording;

  return (
    <div
      className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80 lg:hidden"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      <div className="container py-3">
        <div className="flex items-center gap-3">
        {done ? (
          <>
            <audio controls src={mediaBlobUrl} className="h-9 min-w-0 flex-1" />
            <Button
              variant="outline"
              size="sm"
              onClick={onDiscard}
              disabled={isSubmitting}
              aria-label={audioRecorderCopy.reset}
              className="shrink-0"
            >
              <Trash2 size={16} />
            </Button>
            <Button
              variant="default"
              size="sm"
              onClick={onSubmit}
              disabled={isSubmitting}
              className="shrink-0 gap-1.5"
            >
              {isSubmitting ? <Loader2 size={16} className="animate-spin" /> : null}
              {isSubmitting ? audioRecorderCopy.submitting : audioRecorderCopy.submit}
            </Button>
          </>
        ) : (
          <>
            <div className="min-w-0 flex-1">
              <WaveformCanvas stream={previewAudioStream} active={isRecording} height={40} compact />
            </div>
            <span className="shrink-0 font-display text-xl font-bold tabular-nums text-foreground">
              {formatTime(elapsedMs)}
            </span>
            {isRecording ? (
              <Button
                variant="destructive"
                onClick={onStop}
                aria-label={audioRecorderCopy.stop}
                className="shrink-0 gap-1.5 rounded-full"
              >
                <Square size={16} fill="currentColor" /> {audioRecorderCopy.stop}
              </Button>
            ) : (
              <Button
                variant="default"
                onClick={onStart}
                disabled={isStarting || !encoderReady}
                aria-label={audioRecorderCopy.start}
                className="shrink-0 gap-1.5 rounded-full"
              >
                {isStarting ? <Loader2 size={16} className="animate-spin" /> : <Mic size={16} />}{" "}
                {audioRecorderCopy.start}
              </Button>
            )}
          </>
        )}
        </div>
        {!done && (
          <div className="mt-1.5 space-y-0.5 text-center text-[11px] text-muted-foreground">
            {!isRecording && <p>{audioRecorderCopy.startHint}</p>}
            <p>{audioRecorderCopy.speakClearly}</p>
          </div>
        )}
      </div>
    </div>
  );
}
