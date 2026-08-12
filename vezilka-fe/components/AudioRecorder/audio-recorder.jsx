"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useCallback, useState } from "react";
import RecorderEngine from "./RecorderEngine/RecorderEngine";
import { submitAudioDonation } from "@/lib/submitAudio";
import { useAuth } from "@/context/AuthContext";
import { useDonation } from "@/context/TextContext";
import { useToast } from "@/components/ui/toast";
import { useMediaQuery } from "@/lib/useMediaQuery";
import DialogDonationMeta from "@/components/LoadDialogs/DialogDonationMeta/DialogDonationMeta";
import DialogAnonLimit from "@/components/LoadDialogs/DialogAnonLimit/DialogAnonLimit";
import { throttleMessage, isAnonDailyLimit } from "@/lib/throttleMessage";

// Map react-media-recorder's error codes to user-facing Macedonian copy.
// "" / "media_aborted" are normal (no error / user-stopped) - show nothing.
function recorderErrorMessage(code, copy) {
  if (!code || code === "media_aborted") return null;
  if (code === "permission_denied") return copy.errors.micDenied;
  if (code === "no_specified_media_found") return copy.errors.noMic;
  return copy.errors.recordUnsupported;
}

/**
 * Audio recorder. Defaults to system-text mode where it submits the
 * AvailableText pulled from DonationContext. When `textSource="self"`,
 * the donor supplies their own text (typed or uploaded) and the
 * dialect / is_digital overlay runs before the actual POST.
 */
export default function AudioRecorder({
  textSource = "ours",
  selfText = "",
  selfTextFile = null,
  selfMode = null,
  onSubmitReset,
}) {
  const { audioRecorderCopy, donationFlowCopy, errorCopy } = useLocalizedCopy();
  const [recorderKey, setRecorderKey] = useState(0);
  const [pendingBlobUrl, setPendingBlobUrl] = useState(null);
  const [showMetaDialog, setShowMetaDialog] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // Mirror of the engine's real status/error (reported up via onStateChange),
  // so the UI never claims "recording" when the recorder didn't actually start.
  const [recorderStatus, setRecorderStatus] = useState("idle");
  const [recorderError, setRecorderError] = useState("");
  const [anonLimited, setAnonLimited] = useState(false);
  const isRecording = recorderStatus === "recording";
  const isStarting = recorderStatus === "acquiring_media";
  const isDesktop = useMediaQuery("(min-width: 1024px)");
  const { accessToken } = useAuth();
  const { currentText, onSubmitSuccess } = useDonation();
  const toast = useToast();

  const handleStateChange = useCallback(({ status, error }) => {
    setRecorderStatus(status);
    setRecorderError(error);
  }, []);

  const handleDiscard = (clearBlobUrl) => {
    // Bump recorderKey to remount the engine - the only reliable way to
    // release the captured MediaStream tracks (and turn off the mic
    // indicator). The remount also resets the timer (now owned by the
    // engine). clearBlobUrl only frees the blob URL. See #157.
    if (typeof clearBlobUrl === "function") clearBlobUrl();
    setRecorderKey((k) => k + 1);
  };

  const doSubmit = async (mediaBlobUrl, metadata) => {
    const isSelf = textSource === "self";
    setIsSubmitting(true);
    try {
      await submitAudioDonation({
        audioFile: mediaBlobUrl,
        consentAccepted: true,
        digitalText: isSelf ? selfText : currentText?.text,
        accessToken,
        typeOfText: isSelf ? "user" : "system",
        sourceDigitalText: isSelf ? null : currentText?.textId,
        sourceTextFile: isSelf && selfMode === "upload" ? selfTextFile : null,
        dialect: metadata?.dialect ?? null,
        isDigital: metadata?.isDigital ?? null,
        errorCopy,
      });
      handleDiscard();
      onSubmitSuccess();
      if (typeof onSubmitReset === "function") onSubmitReset();
      toast?.(donationFlowCopy.submitSuccess, "success");
    } catch (err) {
      // Submission failed - keep the recording so the user can retry.
      console.error("Audio submission error:", err);
      if (isAnonDailyLimit(err)) {
        // Prominent, persistent register notice (not a toast).
        setAnonLimited(true);
      } else {
        toast?.(throttleMessage(err, errorCopy) || donationFlowCopy.submitFailed, "error");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async (mediaBlobUrl) => {
    if (textSource === "self") {
      // Self-text submissions need dialect + (optionally) is_digital
      // captured first. Stash the blob URL and open the overlay.
      setPendingBlobUrl(mediaBlobUrl);
      setShowMetaDialog(true);
      return;
    }
    await doSubmit(mediaBlobUrl, null);
  };

  const handleMetaConfirm = async (metadata) => {
    setShowMetaDialog(false);
    const blob = pendingBlobUrl;
    setPendingBlobUrl(null);
    if (blob) await doSubmit(blob, metadata);
  };
  const handleMetaCancel = () => {
    setShowMetaDialog(false);
    setPendingBlobUrl(null);
  };

  const micError = isRecording ? null : recorderErrorMessage(recorderError, audioRecorderCopy);

  const engine = (
    <RecorderEngine
      key={recorderKey}
      isDesktop={isDesktop}
      isSubmitting={isSubmitting}
      onStateChange={handleStateChange}
      onDiscard={handleDiscard}
      onSubmit={handleSubmit}
    />
  );

  return (
    <>
      <DialogAnonLimit open={anonLimited} onClose={() => setAnonLimited(false)} />
      {isDesktop ? (
        <div className="card-heritage-static max-w-lg mx-auto space-y-4">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h2 className="font-display text-lg font-bold text-foreground">{audioRecorderCopy.heading}</h2>
              <p className="text-xs text-muted-foreground mt-1">{audioRecorderCopy.speakClearly}</p>
            </div>
            <div className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold ${
              isRecording ? "bg-destructive/10 text-destructive" : "bg-secondary text-muted-foreground"
            }`}>
              <span className={`h-2 w-2 rounded-full ${
                isRecording ? "bg-destructive animate-pulse" : isStarting ? "bg-muted-foreground animate-pulse" : "bg-muted-foreground"
              }`} />
              {isRecording ? audioRecorderCopy.recording : isStarting ? audioRecorderCopy.preparing : audioRecorderCopy.ready}
            </div>
          </div>

          {micError && (
            <p className="text-center text-sm text-destructive">{micError}</p>
          )}

          {engine}
        </div>
      ) : (
        // Phone: no card - the recorder (controls + hints) lives entirely in
        // the fixed StickyRecordBar (returned by `engine`).
        <>
          {micError && (
            <p className="text-center text-sm text-destructive">{micError}</p>
          )}
          {engine}
        </>
      )}

      {showMetaDialog && (
        <DialogDonationMeta
          mode={selfMode === "upload" ? "upload" : "write"}
          onCancel={handleMetaCancel}
          onConfirm={handleMetaConfirm}
        />
      )}
    </>
  );
}
