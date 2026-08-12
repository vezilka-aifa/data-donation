"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";

// Simple prev/next pager for client-side paginated lists. Renders nothing for
// a single page. `page` is 1-based.
export default function Pagination({ page, totalPages, onChange }) {
  const { paginationCopy } = useLocalizedCopy();
  if (!totalPages || totalPages <= 1) return null;
  return (
    <div className="flex items-center justify-center gap-4 pt-2">
      <Button
        variant="outline"
        size="sm"
        type="button"
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
        aria-label={paginationCopy.prev}
        className="gap-1.5"
      >
        <ChevronLeft size={16} /> {paginationCopy.prev}
      </Button>
      <span className="text-sm tabular-nums text-muted-foreground">
        {paginationCopy.pageOf(page, totalPages)}
      </span>
      <Button
        variant="outline"
        size="sm"
        type="button"
        disabled={page >= totalPages}
        onClick={() => onChange(page + 1)}
        aria-label={paginationCopy.next}
        className="gap-1.5"
      >
        {paginationCopy.next} <ChevronRight size={16} />
      </Button>
    </div>
  );
}
