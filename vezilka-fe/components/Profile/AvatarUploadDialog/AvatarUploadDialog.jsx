"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useCallback, useEffect, useState } from "react";
import Cropper from "react-easy-crop";
import { Camera, X } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { uploadAvatar, removeAvatar } from "@/lib/uploadAvatar";
import { validateAvatarFile } from "@/lib/uploadLimits";
import { useScrollLock } from "@/lib/useScrollLock";

// Square the cropped region down to this edge before upload; the backend
// re-encodes/downscales again (to 256px) defensively.
const OUTPUT_PX = 512;

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.addEventListener("load", () => resolve(img));
    img.addEventListener("error", reject);
    img.src = src;
  });
}

// Render the selected crop region to a square canvas and return a JPEG blob.
async function getCroppedBlob(imageSrc, pixelCrop) {
  const image = await loadImage(imageSrc);
  const canvas = document.createElement("canvas");
  canvas.width = OUTPUT_PX;
  canvas.height = OUTPUT_PX;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(
    image,
    pixelCrop.x,
    pixelCrop.y,
    pixelCrop.width,
    pixelCrop.height,
    0,
    0,
    OUTPUT_PX,
    OUTPUT_PX,
  );
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("toBlob failed"))),
      "image/jpeg",
      0.9,
    );
  });
}

// By default this manages the logged-in user's avatar. Pass `onUploadBlob` /
// `onRemove` / `onUploaded` to reuse the same cropper for another target (e.g.
// a group avatar) - then the user-avatar defaults are bypassed.
export default function AvatarUploadDialog({
  onClose,
  currentAvatarUrl,
  onUploadBlob,
  onRemove: onRemoveProp,
  onUploaded,
}) {
  const { accountDialogsCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const copy = accountDialogsCopy.uploadAvatar;
  useScrollLock();
  const { accessToken, updateUser } = useAuth();
  const [imageSrc, setImageSrc] = useState(null);
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [croppedAreaPixels, setCroppedAreaPixels] = useState(null);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [isBusy, setIsBusy] = useState(false);

  // Revoke the object URL when it's replaced or the dialog unmounts.
  useEffect(() => {
    if (!imageSrc) return undefined;
    return () => URL.revokeObjectURL(imageSrc);
  }, [imageSrc]);

  const onSelectFile = (e) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow re-picking the same file
    if (!file) return;
    const validationError = validateAvatarFile(file, errorCopy);
    if (validationError) {
      setError(validationError);
      return;
    }
    setError(null);
    setCrop({ x: 0, y: 0 });
    setZoom(1);
    setImageSrc(URL.createObjectURL(file));
  };

  const onCropComplete = useCallback((_area, areaPixels) => {
    setCroppedAreaPixels(areaPixels);
  }, []);

  const handleSave = async () => {
    if (!imageSrc || !croppedAreaPixels) return;
    setError(null);
    setIsBusy(true);
    try {
      const blob = await getCroppedBlob(imageSrc, croppedAreaPixels);
      if (onUploadBlob) {
        const data = await onUploadBlob(blob);
        onUploaded?.(data?.avatar_url ?? null);
      } else {
        const data = await uploadAvatar({ blob, accessToken });
        updateUser({ avatar_url: data.avatar_url });
      }
      setSuccess(copy.success);
      setTimeout(() => onClose?.(), 1200);
    } catch (err) {
      console.warn("[avatar] upload failed:", err);
      setError(errorMessage(err, errorCopy.upload.avatarFailed));
    } finally {
      setIsBusy(false);
    }
  };

  const handleRemove = async () => {
    setError(null);
    setIsBusy(true);
    try {
      if (onRemoveProp) {
        await onRemoveProp();
        onUploaded?.(null);
      } else {
        await removeAvatar({ accessToken });
        updateUser({ avatar_url: null });
      }
      setSuccess(copy.removed);
      setTimeout(() => onClose?.(), 1200);
    } catch (err) {
      console.warn("[avatar] remove failed:", err);
      setError(errorMessage(err, errorCopy.upload.avatarFailed));
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="w-full max-w-md rounded-xl bg-card p-6 shadow-lg space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Camera size={16} className="text-muted-foreground" />
            <h2 className="font-display text-base font-bold text-foreground">{copy.title}</h2>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg bg-secondary p-1.5 text-muted-foreground hover:bg-secondary/80"
          >
            <X size={16} />
          </button>
        </div>

        {success ? (
          <p className="rounded-lg bg-green-50 p-3 text-center text-sm text-green-700">{success}</p>
        ) : (
          <div className="space-y-4">
            {error && (
              <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>
            )}

            <p className="text-sm text-muted-foreground">{copy.intro}</p>

            {imageSrc ? (
              <>
                <div className="relative h-64 w-full overflow-hidden rounded-lg bg-foreground/5">
                  <Cropper
                    image={imageSrc}
                    crop={crop}
                    zoom={zoom}
                    aspect={1}
                    cropShape="round"
                    showGrid={false}
                    onCropChange={setCrop}
                    onZoomChange={setZoom}
                    onCropComplete={onCropComplete}
                  />
                </div>
                <p className="text-xs text-muted-foreground">{copy.cropHint}</p>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-foreground">{copy.zoomLabel}</label>
                  <input
                    type="range"
                    min={1}
                    max={3}
                    step={0.1}
                    value={zoom}
                    onChange={(e) => setZoom(Number(e.target.value))}
                    className="w-full accent-primary"
                  />
                </div>
              </>
            ) : (
              <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-input bg-background px-4 py-8 text-sm text-muted-foreground hover:bg-secondary/40">
                <Camera size={16} />
                {copy.choose}
                <input
                  type="file"
                  accept="image/jpeg,image/png"
                  onChange={onSelectFile}
                  className="sr-only"
                />
              </label>
            )}

            <div className="flex items-center justify-between gap-2">
              {currentAvatarUrl ? (
                <Button
                  variant="ghost"
                  size="sm"
                  type="button"
                  onClick={handleRemove}
                  disabled={isBusy}
                  className="text-destructive hover:text-destructive"
                >
                  {copy.remove}
                </Button>
              ) : (
                <span />
              )}
              <div className="flex justify-end gap-2">
                <Button variant="outline" size="sm" type="button" onClick={onClose} disabled={isBusy}>
                  {accountDialogsCopy.cancel}
                </Button>
                {imageSrc && (
                  <Button
                    variant="default"
                    size="sm"
                    type="button"
                    onClick={handleSave}
                    disabled={isBusy || !croppedAreaPixels}
                  >
                    {isBusy ? copy.uploading : accountDialogsCopy.save}
                  </Button>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
