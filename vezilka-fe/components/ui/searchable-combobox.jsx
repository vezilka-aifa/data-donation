"use client";

import { useEffect, useRef, useState } from "react";
import { Search, Plus } from "lucide-react";

/**
 * Async searchable combobox. Type to filter an existing set (via `fetcher`),
 * select a row to act on it, or - when the typed name has no case-insensitive
 * exact match - pick the "create" row to make a new one.
 *
 * react-compiler safe: the debounce timer lives in a ref written only inside
 * effects/handlers (never read during render); no Date.now/random in render.
 *
 * @param {Object} props
 * @param {(query: string) => Promise<Array<{id,name,...}>>} props.fetcher
 * @param {(row: object) => void} props.onSelectExisting
 * @param {(name: string) => void} props.onCreate
 * @param {(name: string) => string} props.createLabel - label for the create row
 * @param {string} [props.placeholder]
 * @param {boolean} [props.disabled]
 * @param {(row: object) => React.ReactNode} [props.renderRow]
 */
export default function SearchableCombobox({
  fetcher,
  onSelectExisting,
  onCreate,
  createLabel,
  placeholder = "",
  disabled = false,
  renderRow,
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const timerRef = useRef(null);

  // Debounced fetch on query change.
  useEffect(() => {
    const trimmed = query.trim();
    if (timerRef.current) clearTimeout(timerRef.current);
    if (!trimmed) {
      setResults([]);
      setLoading(false);
      return undefined;
    }
    setLoading(true);
    let cancelled = false;
    timerRef.current = setTimeout(async () => {
      try {
        const rows = await fetcher(trimmed);
        if (!cancelled) setResults(Array.isArray(rows) ? rows : []);
      } catch {
        if (!cancelled) setResults([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [query, fetcher]);

  // Close on outside click.
  useEffect(() => {
    if (!open) return undefined;
    const onClick = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  const trimmed = query.trim();
  const hasExact = results.some(
    (r) => r.name?.toLowerCase() === trimmed.toLowerCase()
  );
  const showCreate = trimmed.length > 0 && !hasExact && !loading;

  const pickExisting = (row) => {
    onSelectExisting(row);
    setQuery("");
    setResults([]);
    setOpen(false);
  };

  const pickCreate = () => {
    onCreate(trimmed);
    setQuery("");
    setResults([]);
    setOpen(false);
  };

  return (
    <div className="relative" ref={ref}>
      <div className="flex items-center gap-2 rounded-lg border border-input bg-background px-3 py-2 focus-within:ring-2 focus-within:ring-ring">
        <Search size={16} className="shrink-0 text-muted-foreground" />
        <input
          type="text"
          value={query}
          disabled={disabled}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          placeholder={placeholder}
          className="min-w-0 flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none disabled:opacity-50"
        />
      </div>

      {open && trimmed.length > 0 && (
        <div className="absolute top-full z-10 mt-2 max-h-72 w-full overflow-y-auto rounded-lg border border-input bg-background shadow-lg">
          {results.map((row) => (
            <button
              key={row.id}
              type="button"
              onClick={() => pickExisting(row)}
              className="flex w-full items-center justify-between gap-2 px-4 py-2.5 text-left text-sm transition-colors hover:bg-accent hover:text-accent-foreground"
            >
              {renderRow ? renderRow(row) : <span className="truncate">{row.name}</span>}
            </button>
          ))}
          {showCreate && (
            <button
              type="button"
              onClick={pickCreate}
              className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm font-medium text-primary transition-colors hover:bg-accent"
            >
              <Plus size={14} className="shrink-0" />
              <span className="truncate">{createLabel(trimmed)}</span>
            </button>
          )}
          {!showCreate && results.length === 0 && !loading && (
            <p className="px-4 py-2.5 text-sm text-muted-foreground">-</p>
          )}
        </div>
      )}
    </div>
  );
}
