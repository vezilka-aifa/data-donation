import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs) {
  return twMerge(clsx(inputs));
}

// Group thousands with NARROW NO-BREAK SPACE (U+202F): 12929 → "12 929".
// Non-breaking so strings like "12 929+" never wrap between groups.
// Deliberately not Intl.NumberFormat: the mk-MK grouping separator is
// "." in most runtimes, and the product wants a space.
export function formatNumber(value) {
  return String(Math.trunc(value)).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}
