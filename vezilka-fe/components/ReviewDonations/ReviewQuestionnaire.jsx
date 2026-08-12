"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { Check, X } from "lucide-react";
import { Button } from "@/components/ui/button";

function YesNo({ value, onChange }) {
  const { reviewCopy } = useLocalizedCopy();
  return (
    <div className="flex shrink-0 gap-2">
      <button
        type="button"
        onClick={() => onChange(true)}
        className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
          value === true
            ? "bg-primary text-primary-foreground"
            : "border border-input text-muted-foreground hover:bg-secondary"
        }`}
      >
        <Check size={14} /> {reviewCopy.yes}
      </button>
      <button
        type="button"
        onClick={() => onChange(false)}
        className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
          value === false
            ? "bg-destructive text-destructive-foreground"
            : "border border-input text-muted-foreground hover:bg-secondary"
        }`}
      >
        <X size={14} /> {reviewCopy.no}
      </button>
    </div>
  );
}

export default function ReviewQuestionnaire({
  type,
  prospectivePoints,
  collectPii = false,
  onSubmit,
  submitting,
}) {
  const { reviewCopy, reviewQuestionsFor } = useLocalizedCopy();
  const questions = reviewQuestionsFor(type, { includePii: collectPii });
  const [answers, setAnswers] = useState({});

  const allAnswered = questions.every((q) => typeof answers[q.id] === "boolean");

  const setAnswer = (id, val) => setAnswers((a) => ({ ...a, [id]: val }));

  return (
    <div className="card-heritage-static space-y-5">
      <h3 className="font-display text-base font-bold text-foreground">
        {reviewCopy.questionsHeading}
      </h3>

      <ul className="space-y-3">
        {questions.map((q) => (
          <li key={q.id} className="flex items-center justify-between gap-3">
            <span className="text-sm text-foreground">{q.label}</span>
            <YesNo value={answers[q.id]} onChange={(v) => setAnswer(q.id, v)} />
          </li>
        ))}
      </ul>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-4">
        <span className="text-xs text-muted-foreground">
          {reviewCopy.prospectivePoints(prospectivePoints ?? 0)}
        </span>
        <Button
          variant="default"
          type="button"
          disabled={!allAnswered || submitting}
          onClick={() => onSubmit(answers)}
        >
          {submitting ? reviewCopy.submitting : reviewCopy.submit}
        </Button>
      </div>
      {!allAnswered && (
        <p className="text-xs text-muted-foreground">{reviewCopy.answerAll}</p>
      )}
    </div>
  );
}
