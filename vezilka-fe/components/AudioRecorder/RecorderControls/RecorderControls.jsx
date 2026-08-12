"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Mic, Trash2, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function RecorderControls({ isRecording, isSubmitting, encoderReady = true, mediaBlobUrl, onStart, onStop, onDiscard, onSubmit }) {
  const { audioRecorderCopy } = useLocalizedCopy();
  return (
    <>
      <div className="flex justify-center gap-3 flex-wrap">
        <Button variant="default" onClick={onStart} disabled={isRecording || isSubmitting || !encoderReady} className="gap-1.5">
          <Mic size={16} /> {audioRecorderCopy.start}
        </Button>
        <Button variant="destructive" onClick={onStop} disabled={!isRecording}>
          ⏹ {audioRecorderCopy.stop}
        </Button>
        <Button variant="outline" onClick={onDiscard} disabled={isRecording || !mediaBlobUrl || isSubmitting} className="gap-1.5">
          <Trash2 size={14} /> {audioRecorderCopy.reset}
        </Button>
      </div>

      <div className="rounded-lg bg-secondary/50 p-4 text-center mt-4">
        {mediaBlobUrl
          ? <audio controls src={mediaBlobUrl} className="w-full" />
          : <p className="text-sm text-muted-foreground">{audioRecorderCopy.playbackPlaceholder}</p>
        }
      </div>

      <Button variant="default" onClick={onSubmit} disabled={!mediaBlobUrl || isSubmitting} className="w-full mt-3 gap-2">
        {isSubmitting ? (
          <>
            <Loader2 size={16} className="animate-spin" /> {audioRecorderCopy.submitting}
          </>
        ) : (
          audioRecorderCopy.submit
        )}
      </Button>
    </>
  );
}
