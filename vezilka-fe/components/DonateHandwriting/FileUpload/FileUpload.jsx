"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { Trash2, Send, X, Loader2 } from "lucide-react";
import { submitHandwriting } from "@/lib/submitHandwriting";
import { validateHandwritingUpload } from "@/lib/uploadLimits";
import { useAuth } from "@/context/AuthContext";
import { useDonation } from "@/context/TextContext";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import DialogDonationMeta from "@/components/LoadDialogs/DialogDonationMeta/DialogDonationMeta";
import DialogAnonLimit from "@/components/LoadDialogs/DialogAnonLimit/DialogAnonLimit";
import { throttleMessage, isAnonDailyLimit } from "@/lib/throttleMessage";

export default function FileUpload({
  textSource,
  selfText,
  sourceTextFile = null,
  selfMode = null,
  onSubmitReset,
}) {
  const { donationFlowCopy, errorCopy, handwritingUploadCopy } = useLocalizedCopy();
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [anonLimited, setAnonLimited] = useState(false);
  const [showMetaDialog, setShowMetaDialog] = useState(false);
  const { accessToken } = useAuth();
  const { currentText, onSubmitSuccess } = useDonation();
  const toast = useToast();

  const handleFileChange = (e) => {
    const incomingFiles = Array.from(e.target.files || []);
    // Reset the input synchronously so re-picking the same file works after a
    // validation failure.
    e.target.value = "";
    if (incomingFiles.length === 0) return;

    setSelectedFiles((prev) => {
      const deduped = incomingFiles.filter(
        (incoming) =>
          !prev.some(
            (existing) =>
              existing.name === incoming.name &&
              existing.size === incoming.size &&
              existing.lastModified === incoming.lastModified
          )
      );
      const merged = [...prev, ...deduped];
      const validationError = validateHandwritingUpload(merged, errorCopy);
      setSubmitError(validationError ?? "");
      return validationError ? prev : merged;
    });
  };

  const handleClear = () => {
    setSelectedFiles([]);
    setSubmitError("");
    const fileInput = document.getElementById("handwriting-upload");
    if (fileInput) fileInput.value = "";
  };

  const handleRemoveFile = (indexToRemove) => {
    setSelectedFiles((prev) => prev.filter((_, index) => index !== indexToRemove));
    setSubmitError("");
  };

  const doSubmit = async (metadata) => {
    setIsSubmitting(true);
    setSubmitError("");
    const isSelf = textSource === "self";
    try {
      await submitHandwriting({
        images: selectedFiles,
        consentAccepted: true,
        digitalText: isSelf ? selfText : currentText.text,
        accessToken,
        typeOfText: isSelf ? "user" : "system",
        sourceDigitalText: isSelf ? null : currentText.textId,
        sourceTextFile: isSelf && selfMode === "upload" ? sourceTextFile : null,
        dialect: metadata?.dialect ?? null,
        isDigital: metadata?.isDigital ?? null,
      });
      onSubmitSuccess();
      handleClear();
      if (typeof onSubmitReset === "function") onSubmitReset();
      toast?.(donationFlowCopy.submitSuccess, "success");
    } catch (error) {
      if (isAnonDailyLimit(error)) {
        // Prominent, persistent register notice (not a toast).
        setAnonLimited(true);
      } else {
        const message = throttleMessage(error, errorCopy) || donationFlowCopy.submitFailed;
        setSubmitError(message);
        toast?.(message, "error");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async () => {
    if (isSubmitting) return;
    if (selectedFiles.length === 0) {
      alert(handwritingUploadCopy.noImagesAlert);
      return;
    }
    const validationError = validateHandwritingUpload(selectedFiles, errorCopy);
    if (validationError) {
      setSubmitError(validationError);
      return;
    }
    if (textSource === "self") {
      // Self-text submissions need dialect + (optionally) is_digital
      // captured first.
      setShowMetaDialog(true);
      return;
    }
    await doSubmit(null);
  };

  const handleMetaConfirm = async (metadata) => {
    setShowMetaDialog(false);
    await doSubmit(metadata);
  };

  return (
    <>
      <DialogAnonLimit open={anonLimited} onClose={() => setAnonLimited(false)} />
      <div className="card-heritage-static space-y-3">
      <label htmlFor="handwriting-upload" className="text-sm font-medium text-foreground">
        {handwritingUploadCopy.heading}
      </label>
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
        {/* Custom picker: the native file input renders a browser-locale
            "Choose files / No file chosen" we can't translate, so hide it
            (sr-only, still focusable + clickable via the label) and show
            Macedonian labels. */}
        <label
          htmlFor="handwriting-upload"
          className="flex w-full min-w-0 cursor-pointer items-center gap-3 rounded-lg border border-dashed border-input bg-background px-4 py-2.5 text-sm text-foreground sm:flex-1"
        >
          <span className="shrink-0 rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90">
            {handwritingUploadCopy.chooseFile}
          </span>
          <span className="min-w-0 truncate text-muted-foreground">
            {selectedFiles.length === 0
              ? handwritingUploadCopy.noFileChosen
              : selectedFiles.length === 1
                ? selectedFiles[0].name
                : handwritingUploadCopy.filesSelected(selectedFiles.length)}
          </span>
        </label>
        <input
          id="handwriting-upload"
          type="file"
          multiple
          accept=".jpg,.jpeg,.png"
          className="sr-only"
          onChange={handleFileChange}
        />
        <Button
          variant="outline"
          size="sm"
          onClick={handleClear}
          disabled={selectedFiles.length === 0 || isSubmitting}
          className="w-full gap-1.5 sm:w-auto"
        >
          <Trash2 size={14} /> {handwritingUploadCopy.remove}
        </Button>
        <Button
          variant="default"
          size="sm"
          onClick={handleSubmit}
          disabled={selectedFiles.length === 0 || isSubmitting}
          className="w-full gap-1.5 sm:w-auto"
        >
          {isSubmitting ? (
            <>
              <Loader2 size={14} className="animate-spin" /> {handwritingUploadCopy.sending}
            </>
          ) : (
            <>
              <Send size={14} /> {handwritingUploadCopy.send}
            </>
          )}
        </Button>
      </div>
      {selectedFiles.length > 0 && (
        <div className="space-y-2 rounded-lg border border-border bg-background/50 p-3">
          <p className="text-xs font-medium text-foreground">
            {handwritingUploadCopy.selectedImages} {selectedFiles.length}
          </p>
          <ul className="space-y-1">
            {selectedFiles.map((file, index) => (
              <li
                key={`${file.name}-${file.lastModified}-${index}`}
                className="flex items-center justify-between gap-3 rounded-md bg-secondary/40 px-2 py-1.5"
              >
                <span className="min-w-0 truncate text-xs text-foreground">
                  {index + 1}. {file.name}
                </span>
                <button
                  type="button"
                  onClick={() => handleRemoveFile(index)}
                  disabled={isSubmitting}
                  className="shrink-0 rounded p-1 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground disabled:opacity-50"
                  aria-label={handwritingUploadCopy.removeFile(file.name)}
                >
                  <X size={14} />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {submitError && <p className="text-xs text-destructive">{submitError}</p>}
      <p className="text-xs text-muted-foreground">{handwritingUploadCopy.formats}</p>

      {showMetaDialog && (
        <DialogDonationMeta
          mode={selfMode === "upload" ? "upload" : "write"}
          onCancel={() => setShowMetaDialog(false)}
          onConfirm={handleMetaConfirm}
        />
      )}
      </div>
    </>
  );
}
