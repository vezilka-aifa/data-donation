export function TutorialSteps({ steps }) {
  return (
    <div className="space-y-4">
      {steps.map((s) => (
        <div key={s.step} className="card-heritage-static flex items-start gap-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary/10 border border-primary/30 font-display text-lg font-bold text-primary">
            {s.step}
          </div>
          <div className="pt-1 space-y-1">
            <h3 className="font-display text-base font-semibold text-foreground">{s.title}</h3>
            <p className="text-sm text-muted-foreground leading-relaxed">{s.description}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
