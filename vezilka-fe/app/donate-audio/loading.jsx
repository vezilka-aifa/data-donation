// Streamed by Next while DonationProvider fetches the source text
// and the lazy AudioRecorder chunk loads.
export default function DonateAudioLoading() {
  return (
    <div className="container mx-auto max-w-3xl p-6">
      <div className="mb-4 h-7 w-48 animate-pulse rounded bg-muted" />
      <div className="rounded-lg border border-border p-6">
        <div className="space-y-3">
          <div className="h-4 w-full animate-pulse rounded bg-muted/70" />
          <div className="h-4 w-11/12 animate-pulse rounded bg-muted/70" />
          <div className="h-4 w-10/12 animate-pulse rounded bg-muted/70" />
          <div className="h-4 w-9/12 animate-pulse rounded bg-muted/70" />
        </div>
        <div className="mt-6 flex justify-center">
          <div className="h-16 w-16 animate-pulse rounded-full bg-muted" />
        </div>
      </div>
    </div>
  );
}
