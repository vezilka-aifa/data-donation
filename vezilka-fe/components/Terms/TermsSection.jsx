export function TermsSection({ title, children }) {
  return (
    <div className="space-y-3">
      <h2 className="font-display text-lg font-semibold text-foreground">{title}</h2>
      {children}
    </div>
  );
}
