// Small muted requirements list rendered under a password / username input so
// users know the rules up-front (and after a rejection). Static content from
// lib/copy/validation.js. Presentational only - safe in server or client trees.
export default function FieldRules({ rules, className = "" }) {
  if (!rules?.length) return null;
  return (
    <ul className={`mt-1.5 space-y-0.5 text-xs text-muted-foreground ${className}`}>
      {rules.map((rule) => (
        <li key={rule} className="flex items-start gap-1.5">
          <span
            aria-hidden="true"
            className="mt-1.5 inline-block h-1 w-1 shrink-0 rounded-full bg-muted-foreground/60"
          />
          <span>{rule}</span>
        </li>
      ))}
    </ul>
  );
}
