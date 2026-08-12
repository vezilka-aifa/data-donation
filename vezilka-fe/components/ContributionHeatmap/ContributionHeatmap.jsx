"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useMemo, useState } from "react";
import { Flame, ChevronLeft, ChevronRight } from "lucide-react";

// Parse "YYYY-MM-DD" as a LOCAL date (avoids the UTC shift of new Date(str)).
function parseISO(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}
function isoOf(y, m, d) {
  return `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}
function fmtDate(dt, formatLocale) {
  return dt.toLocaleDateString(formatLocale);
}

// 5 GitHub-style intensity buckets via the brand primary at increasing opacity.
function alphaFor(count) {
  if (count <= 0) return 0;
  if (count === 1) return 0.25;
  if (count <= 3) return 0.5;
  if (count <= 6) return 0.72;
  return 1;
}

export function ContributionStreakBadge({ streak }) {
  const { personalDataCopy } = useLocalizedCopy();
  const copy = personalDataCopy.heatmap;
  if (!streak) return null;
  return (
    <span
      title={`${copy.currentStreak}: ${streak} ${copy.daysWord(streak)}`}
      className="inline-flex shrink-0 items-center gap-1 rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary"
    >
      <Flame size={12} /> {streak}
    </span>
  );
}

export default function ContributionHeatmap({ data }) {
  const { formatLocale, personalDataCopy } = useLocalizedCopy();
  const copy = personalDataCopy.heatmap;
  const start = useMemo(() => parseISO(data.start), [data.start]);
  const end = useMemo(() => parseISO(data.end), [data.end]); // today
  const minIdx = start.getFullYear() * 12 + start.getMonth();
  const maxIdx = end.getFullYear() * 12 + end.getMonth();

  // Selected month defaults to the current month (the window end).
  const [monthIdx, setMonthIdx] = useState(maxIdx);
  const year = Math.floor(monthIdx / 12);
  const month = monthIdx % 12;
  const canPrev = monthIdx > minIdx;
  const canNext = monthIdx < maxIdx;

  const { weeks, monthTotal } = useMemo(() => {
    const days = data.days || {};
    const first = new Date(year, month, 1);
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const lead = (first.getDay() + 6) % 7; // Monday-based leading blanks
    const cells = [];
    for (let i = 0; i < lead; i++) cells.push(null);
    let total = 0;
    for (let d = 1; d <= daysInMonth; d++) {
      const iso = isoOf(year, month, d);
      const count = days[iso] || 0;
      total += count;
      cells.push({
        day: d,
        date: new Date(year, month, d),
        count,
        future: new Date(year, month, d) > end,
      });
    }
    while (cells.length % 7 !== 0) cells.push(null);
    const rows = [];
    for (let i = 0; i < cells.length; i += 7) rows.push(cells.slice(i, i + 7));
    return { weeks: rows, monthTotal: total };
  }, [year, month, data.days, end]);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        <span className="inline-flex items-center gap-1 font-medium text-foreground">
          <Flame size={16} className="text-primary" />
          {copy.currentStreak}: {data.current_streak} {copy.daysWord(data.current_streak)}
        </span>
        <span className="text-muted-foreground">{copy.contributions(data.total)}</span>
      </div>

      {/* Month selector */}
      <div className="mb-3 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => canPrev && setMonthIdx((i) => i - 1)}
          disabled={!canPrev}
          aria-label={copy.prevMonth}
          className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-secondary disabled:opacity-30"
        >
          <ChevronLeft size={18} />
        </button>
        <span className="text-sm font-semibold text-foreground">
          {copy.months[month]} {year}
        </span>
        <button
          type="button"
          onClick={() => canNext && setMonthIdx((i) => i + 1)}
          disabled={!canNext}
          aria-label={copy.nextMonth}
          className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-secondary disabled:opacity-30"
        >
          <ChevronRight size={18} />
        </button>
      </div>

      {/* Weekday header */}
      <div className="grid grid-cols-7 gap-1.5">
        {copy.weekdays.map((w) => (
          <div key={w} className="text-center text-[11px] font-medium text-muted-foreground">
            {w}
          </div>
        ))}
      </div>

      {/* Calendar grid */}
      <div className="mt-1.5 grid grid-cols-7 gap-1.5">
        {weeks.flat().map((cell, i) => {
          if (!cell) return <div key={i} className="aspect-square" />;
          const alpha = alphaFor(cell.count);
          const hot = alpha >= 0.7;
          const label = copy.tooltip(fmtDate(cell.date, formatLocale), cell.count);
          return (
            <div
              key={i}
              className={`group relative flex aspect-square items-center justify-center rounded-md text-xs tabular-nums ${
                cell.future ? "opacity-40" : ""
              } ${
                alpha === 0
                  ? "bg-secondary/50 text-muted-foreground"
                  : hot
                    ? "text-primary-foreground"
                    : "text-foreground"
              }`}
              style={alpha === 0 ? undefined : { backgroundColor: `hsl(var(--primary) / ${alpha})` }}
            >
              {cell.day}
              <span
                role="tooltip"
                className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-md bg-foreground px-2 py-1 text-[11px] font-medium text-background opacity-0 shadow-lg transition-opacity duration-100 group-hover:opacity-100"
              >
                {label}
              </span>
            </div>
          );
        })}
      </div>

      <p className="mt-3 text-right text-xs text-muted-foreground">{copy.monthTotal(monthTotal)}</p>
    </div>
  );
}
