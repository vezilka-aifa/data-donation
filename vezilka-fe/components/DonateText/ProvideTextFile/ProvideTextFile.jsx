"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { FileText, X } from "lucide-react";
import { validateSourceTextFile, formatBytes } from "@/lib/uploadLimits";

export default function ProvideTextFile({ file, setFile }) {
  const { errorCopy, provideTextCopy } = useLocalizedCopy();
  const [error, setError] = useState("");

  const handleFileChange = (e) => {
    const incoming = (e.target.files || [])[0];
    e.target.value = "";
    if (!incoming) return;
    const validationError = validateSourceTextFile(incoming, errorCopy);
    if (validationError) {
      setError(validationError);
      return;
    }
    setError("");
    setFile(incoming);
  };

  const handleRemove = () => {
    setFile(null);
    setError("");
  };

  return (
    <div className="card-heritage-static space-y-3">
      <div>
        <h2 className="font-display text-base font-semibold text-foreground">
          {provideTextCopy.fileHeading}
        </h2>
        <p className="text-xs text-muted-foreground mt-1">
          {provideTextCopy.fileHint}
        </p>
      </div>
      <input
        id="source-text-file"
        type="file"
        accept=".pdf,.png,.jpg,.jpeg"
        className="w-full rounded-lg border border-dashed border-input bg-background px-4 py-2.5 text-sm text-foreground file:mr-3 file:rounded-md file:border-0 file:bg-primary file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-primary-foreground hover:file:bg-primary/90 cursor-pointer"
        onChange={handleFileChange}
      />
      {file && (
        <div className="flex items-center justify-between gap-3 rounded-md bg-secondary/40 px-3 py-2">
          <div className="flex items-center gap-2 min-w-0">
            <FileText size={14} className="shrink-0 text-muted-foreground" />
            <div className="min-w-0">
              <p className="truncate text-xs text-foreground">{file.name}</p>
              <p className="text-[10px] text-muted-foreground">{formatBytes(file.size)}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleRemove}
            className="shrink-0 rounded p-1 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
            aria-label={provideTextCopy.remove}
          >
            <X size={14} />
          </button>
        </div>
      )}
      {error && <p className="text-xs text-destructive">{error}</p>}
      <p className="text-xs text-muted-foreground">
        {provideTextCopy.formats}
      </p>
    </div>
  );
}
