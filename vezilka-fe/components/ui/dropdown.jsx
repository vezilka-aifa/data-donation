"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";

/**
 * Single-select dropdown primitive - adapted from the dialect picker
 * pattern in `DialogDonationMeta`. Renders a chevron button with the
 * selected option's label and a panel of options that closes when the
 * user clicks outside it.
 *
 * @param {Object} props
 * @param {string} props.value - currently-selected option value.
 * @param {(value: string) => void} props.onChange
 * @param {Array<{ value: string, label: string }>} props.options
 * @param {string} [props.className] - applied to the trigger button.
 * @param {string} [props.menuClassName] - applied to the popover panel.
 * @param {string} [props.placeholder] - shown when no value matches.
 */
export default function Dropdown({
  value,
  onChange,
  options,
  className = "",
  menuClassName = "",
  placeholder,
}) {
  const { uiCopy } = useLocalizedCopy();
  const [isOpen, setIsOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!isOpen) return;
    const handleClickOutside = (event) => {
      if (ref.current && !ref.current.contains(event.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [isOpen]);

  const selected = options.find((opt) => opt.value === value);

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className={`flex w-full items-center justify-between gap-2 rounded-lg border border-input bg-background px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-accent hover:text-accent-foreground ${className}`}
      >
        <span lang={selected?.lang}>
          {selected?.label ?? placeholder ?? uiCopy.dropdownPlaceholder}
        </span>
        <ChevronDown
          size={16}
          className={`transition-transform ${isOpen ? "rotate-180" : ""}`}
        />
      </button>
      {isOpen && (
        <div
          className={`absolute top-full mt-2 w-full max-h-72 overflow-y-auto rounded-lg border border-input bg-background shadow-lg z-10 ${menuClassName}`}
        >
          {options.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => {
                onChange(option.value);
                setIsOpen(false);
              }}
              className={`w-full px-4 py-2.5 text-left text-sm transition-colors ${
                value === option.value
                  ? "bg-primary text-primary-foreground"
                  : "hover:bg-accent hover:text-accent-foreground"
              }`}
            >
              <span lang={option.lang}>{option.label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
