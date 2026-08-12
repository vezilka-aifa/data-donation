"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";

import { useScrollLock } from "@/lib/useScrollLock";

const DEFAULT_DIALECT = "unknown";

// Shared styled dropdown: a trigger button + a grouped option panel, with its
// own open/click-outside state. `groups` is [{label, options:[{value,label}]}].
function Dropdown({ groups, value, onChange, fallback }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (ref.current && !ref.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const selectedLabel =
    groups.flatMap((g) => g.options).find((o) => o.value === value)?.label ??
    fallback;

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between gap-2 rounded-lg border border-input bg-background px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-accent hover:text-accent-foreground"
      >
        <span>{selectedLabel}</span>
        <ChevronDown
          size={16}
          className={`transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div className="absolute top-full mt-2 w-full max-h-72 overflow-y-auto rounded-lg border border-input bg-background shadow-lg z-10">
          {groups.map((group, groupIndex) => (
            <div key={group.label ?? `group-${groupIndex}`}>
              {group.label && (
                <div className="px-4 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground bg-secondary/60">
                  {group.label}
                </div>
              )}
              {group.options.map((option) => (
                <button
                  key={String(option.value)}
                  type="button"
                  onClick={() => {
                    onChange(option.value);
                    setOpen(false);
                  }}
                  className={`w-full px-4 py-2.5 text-left text-sm transition-colors ${
                    value === option.value
                      ? "bg-primary text-primary-foreground"
                      : "hover:bg-accent hover:text-accent-foreground"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * Submit-time overlay that collects dialect + (optionally) the
 * is_digital flag for self-text donations. Mirrors the styling of
 * DialogConsent verbatim.
 *
 * Props:
 *   mode      - "write" | "upload". Drives whether the is_digital
 *               checkbox is shown.
 *   onCancel  - called when donor backs out.
 *   onConfirm - called with {dialect, isDigital} when donor confirms.
 *               isDigital is null when mode === "write".
 */
export default function DialogDonationMeta({ mode, onCancel, onConfirm }) {
  const { DIALECT_GROUPS, dialogDonationMetaCopy } = useLocalizedCopy();
  useScrollLock();
  // Standard Macedonian is the common case: ask yes/no first, only reveal the
  // regional-dialect dropdown when the donor says it's NOT standard.
  const [isStandard, setIsStandard] = useState(true);
  const [dialect, setDialect] = useState(DEFAULT_DIALECT);
  const [isDigital, setIsDigital] = useState(false);

  const standardGroups = [
    {
      label: null,
      options: [
        { value: true, label: dialogDonationMetaCopy.standardYes },
        { value: false, label: dialogDonationMetaCopy.standardNo },
      ],
    },
  ];

  const handleConfirm = () => {
    onConfirm({
      dialect: isStandard ? "standard" : dialect,
      isDigital: mode === "upload" ? isDigital : null,
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4">
      <div className="w-full max-w-md rounded-xl bg-card p-6 shadow-lg space-y-5">
        <div className="space-y-3">
          <h2 className="font-display text-lg font-bold text-foreground">
            {dialogDonationMetaCopy.heading}
          </h2>
          <p className="text-sm text-muted-foreground leading-relaxed">
            {dialogDonationMetaCopy.subheading}
          </p>
        </div>

        <div className="space-y-2">
          <label className="text-sm font-medium text-foreground">
            {dialogDonationMetaCopy.standardQuestion}
          </label>
          <Dropdown
            groups={standardGroups}
            value={isStandard}
            onChange={setIsStandard}
          />
        </div>

        {!isStandard && (
          <div className="space-y-2">
            <label className="text-sm font-medium text-foreground">
              {dialogDonationMetaCopy.dialectLabel}
            </label>
            <Dropdown
              groups={DIALECT_GROUPS}
              value={dialect}
              onChange={setDialect}
              fallback={dialogDonationMetaCopy.dialectFallback}
            />
          </div>
        )}

        {mode === "upload" && (
          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={isDigital}
              onChange={(e) => setIsDigital(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-input"
            />
            <span className="text-sm text-foreground leading-relaxed">
              {dialogDonationMetaCopy.digitalSourceNote}
            </span>
          </label>
        )}

        <div className="flex justify-end gap-3">
          <Button variant="outline" size="sm" onClick={onCancel}>
            {dialogDonationMetaCopy.cancel}
          </Button>
          <Button variant="default" size="sm" onClick={handleConfirm}>
            {dialogDonationMetaCopy.confirm}
          </Button>
        </div>
      </div>
    </div>
  );
}
