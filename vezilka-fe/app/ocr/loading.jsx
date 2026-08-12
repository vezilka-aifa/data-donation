// Streamed by Next while the dynamic OCRPage import + its react-pdf
// chunk resolve. Mirrors the upload-prompt frame so users see structure
// instead of a blank page during the parse-heavy first paint.
export default function OCRLoading() {
  return (
    <div className="container mx-auto max-w-4xl p-6">
      <div className="mb-6 h-8 w-64 animate-pulse rounded bg-muted" />
      <div className="mb-4 h-5 w-full max-w-lg animate-pulse rounded bg-muted/70" />
      <div className="rounded-lg border border-dashed border-muted-foreground/30 p-12">
        <div className="mx-auto h-12 w-12 animate-pulse rounded-full bg-muted/70" />
        <div className="mx-auto mt-4 h-5 w-48 animate-pulse rounded bg-muted/60" />
        <div className="mx-auto mt-2 h-4 w-64 animate-pulse rounded bg-muted/50" />
      </div>
    </div>
  );
}
