// Streamed by Next while DonationProvider fetches the source text.
export default function DonateHandwritingLoading() {
  return (
    <div className="container mx-auto max-w-3xl p-6">
      <div className="mb-4 h-7 w-56 animate-pulse rounded bg-muted" />
      <div className="rounded-lg border border-border p-6">
        <div className="space-y-3">
          <div className="h-4 w-full animate-pulse rounded bg-muted/70" />
          <div className="h-4 w-11/12 animate-pulse rounded bg-muted/70" />
          <div className="h-4 w-10/12 animate-pulse rounded bg-muted/70" />
          <div className="h-4 w-9/12 animate-pulse rounded bg-muted/70" />
        </div>
        <div className="mt-6 rounded-md border border-dashed border-muted-foreground/30 p-8">
          <div className="mx-auto h-10 w-10 animate-pulse rounded bg-muted/70" />
          <div className="mx-auto mt-3 h-4 w-48 animate-pulse rounded bg-muted/60" />
        </div>
      </div>
    </div>
  );
}
