import { useEffect, useState } from "react";
import { useReactMediaRecorder } from "react-media-recorder";
import { MediaRecorder as ExtendableMediaRecorder } from "extendable-media-recorder";
import WaveformCanvas from "../WaveformCanvas/WaveformCanvas";
import RecorderControls from "../RecorderControls/RecorderControls";
import StickyRecordBar from "../StickyRecordBar/StickyRecordBar";
import { formatTime, useRecordingTimer } from "@/utils/audio-recorder-utils";

// react-media-recorder records through extendable-media-recorder's
// MediaRecorder (which supports `audio/wav` once its WAV AudioWorklet encoder
// is registered - the lib does that on mount), but its pre-flight guard calls
// `MediaRecorder.isTypeSupported("audio/wav")` on the GLOBAL recorder. On
// Chrome the native MediaRecorder doesn't know `audio/wav`, so that guard
// logs "The specified MIME type you supplied for MediaRecorder doesn't support
// this browser" even though recording then succeeds. Point the global at the
// extendable class so the guard checks the recorder actually used. SSR-guarded
// and idempotent; runs once on client import, before the hook ever records.
if (
  typeof window !== "undefined" &&
  window.MediaRecorder !== ExtendableMediaRecorder
) {
  window.MediaRecorder = ExtendableMediaRecorder;
}

// `audio/wav` only becomes "supported" once react-media-recorder's on-mount
// register(connect()) for the WAV AudioWorklet encoder has resolved. Poll
// until it has, so a fast tap doesn't construct a MediaRecorder against an
// unregistered mimeType (which throws and leaves the UI stuck). Cap the wait
// so a browser without AudioWorklet support still lets the user try and get a
// surfaced error rather than a permanently-disabled button.
function useWavEncoderReady() {
  const [ready, setReady] = useState(() =>
    ExtendableMediaRecorder.isTypeSupported("audio/wav")
  );
  useEffect(() => {
    if (ready) return undefined;
    let waited = 0;
    const id = setInterval(() => {
      waited += 150;
      if (ExtendableMediaRecorder.isTypeSupported("audio/wav") || waited >= 3000) {
        setReady(true);
        clearInterval(id);
      }
    }, 150);
    return () => clearInterval(id);
  }, [ready]);
  return ready;
}

/**
 * Owns the single react-media-recorder hook + the recording timer, and renders
 * the right control surface for the viewport so only ONE WaveformCanvas (one
 * AudioContext) ever mounts:
 *   - desktop (lg+): the in-card timer + waveform + RecorderControls (unchanged);
 *   - phone:         a fixed bottom StickyRecordBar (read text + record at once).
 * Forces the bundled WAV encoder so every browser emits real `audio/wav`. The
 * parent keys this component (recorderKey) to remount it on discard, which
 * releases the mic tracks and resets the timer.
 */
export default function RecorderEngine({
  isDesktop,
  isSubmitting,
  onStateChange,
  onDiscard,
  onSubmit,
}) {
  const encoderReady = useWavEncoderReady();
  const {
    status,
    error,
    startRecording,
    stopRecording,
    mediaBlobUrl,
    previewAudioStream,
    clearBlobUrl,
  } = useReactMediaRecorder({
    // Mono keeps the (uncompressed) WAV small - speech is mono anyway.
    audio: { channelCount: 1 },
    mediaRecorderOptions: { mimeType: "audio/wav" },
    blobPropertyBag: { type: "audio/wav" },
  });

  const isRecording = status === "recording";
  const isStarting = status === "acquiring_media";
  const { elapsedMs, resetTimer } = useRecordingTimer(isRecording);

  // Surface the real recorder status/error to the parent so the card's badge
  // and error message reflect what actually happened (no optimistic UI).
  useEffect(() => {
    onStateChange?.({ status, error });
  }, [status, error, onStateChange]);

  const handleStart = () => {
    resetTimer();
    startRecording();
  };
  const handleStop = () => stopRecording();
  // Discard goes through the parent (it owns recorderKey → remounting this
  // component is the only reliable way to release the MediaStream, #157).
  const handleDiscard = () => onDiscard(clearBlobUrl);
  const handleSubmit = () => onSubmit(mediaBlobUrl);

  if (!isDesktop) {
    return (
      <StickyRecordBar
        isRecording={isRecording}
        isStarting={isStarting}
        encoderReady={encoderReady}
        elapsedMs={elapsedMs}
        mediaBlobUrl={mediaBlobUrl}
        isSubmitting={isSubmitting}
        previewAudioStream={previewAudioStream}
        onStart={handleStart}
        onStop={handleStop}
        onSubmit={handleSubmit}
        onDiscard={handleDiscard}
      />
    );
  }

  return (
    <>
      <div className="text-center font-display text-4xl font-bold text-foreground tabular-nums py-2">
        {formatTime(elapsedMs)}
      </div>
      <WaveformCanvas stream={previewAudioStream} active={isRecording} />
      <RecorderControls
        isRecording={isRecording}
        isSubmitting={isSubmitting}
        encoderReady={encoderReady}
        mediaBlobUrl={mediaBlobUrl}
        onStart={handleStart}
        onStop={handleStop}
        onDiscard={handleDiscard}
        onSubmit={handleSubmit}
      />
    </>
  );
}
