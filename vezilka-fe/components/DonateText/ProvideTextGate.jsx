"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { PenLine, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";

import ProvideText from "@/components/DonateHandwriting/ProvideText/ProvideText";
import ProvideTextFile from "./ProvideTextFile/ProvideTextFile";

/**
 * Gate that lets the donor choose between typing their own text or
 * uploading a file containing it. Used by both audio and handwriting
 * flows in self-text mode.
 *
 * Until `mode` is set, the gate shows a blurred placeholder card with
 * "Write" / "Upload" buttons. After the donor picks, it renders the
 * appropriate child (the existing ProvideText textarea, or a new
 * ProvideTextFile picker) with a "change mode" escape hatch.
 */
export default function ProvideTextGate({
  text,
  setText,
  sourceTextFile,
  setSourceTextFile,
  mode,
  setMode,
}) {
  const { provideTextCopy } = useLocalizedCopy();
  if (!mode) {
    return (
      <div className="relative">
        <div
          className="card-heritage-static space-y-4 select-none pointer-events-none opacity-40 blur-sm"
          aria-hidden="true"
        >
          <div>
            <h2 className="font-display text-base font-semibold text-foreground">
              {provideTextCopy.heading}
            </h2>
            <p className="text-xs text-muted-foreground mt-1">
              {provideTextCopy.subheading}
            </p>
          </div>
          <div className="w-full min-h-[120px] rounded-lg border border-input bg-secondary/50" />
        </div>
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-4 text-center">
          <p className="text-sm font-medium text-foreground">
            {provideTextCopy.modeQuestion}
          </p>
          <div className="flex gap-3 flex-wrap justify-center">
            <Button
              variant="default"
              onClick={() => setMode("write")}
              className="gap-1.5"
            >
              <PenLine size={16} /> {provideTextCopy.writeMode}
            </Button>
            <Button
              variant="outline"
              onClick={() => setMode("upload")}
              className="gap-1.5"
            >
              <Upload size={16} /> {provideTextCopy.uploadMode}
            </Button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setMode(null);
            setText("");
            setSourceTextFile(null);
          }}
        >
          {provideTextCopy.changeMode}
        </Button>
      </div>
      {mode === "write" && (
        <ProvideText
          heading={provideTextCopy.writeHeading}
          text={text}
          setText={setText}
        />
      )}
      {mode === "upload" && (
        <ProvideTextFile file={sourceTextFile} setFile={setSourceTextFile} />
      )}
    </div>
  );
}
