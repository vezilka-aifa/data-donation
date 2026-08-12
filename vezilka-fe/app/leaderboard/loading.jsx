// Streamed by Next while LeaderboardPage initializes + fetches.
// Matches the live page's chrome (heading + 10 row strip) so the
// transition is a content swap, not a layout shift.
export default function LeaderboardLoading() {
  return (
    <div className="container mx-auto max-w-3xl p-6">
      <div className="mb-6 h-8 w-48 animate-pulse rounded bg-muted" />
      <div className="mb-4 flex flex-wrap gap-2">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-9 w-28 animate-pulse rounded-md bg-muted/70" />
        ))}
      </div>
      <div className="space-y-3">
        {Array.from({ length: 10 }).map((_, i) => (
          <div key={i} className="h-14 animate-pulse rounded-md bg-muted/60" />
        ))}
      </div>
    </div>
  );
}
