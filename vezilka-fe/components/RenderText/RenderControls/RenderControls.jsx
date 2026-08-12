"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { ZoomOut, ZoomIn } from "lucide-react";
import { Button } from "@/components/ui/button";

export function RenderControls({ onDecrease, onIncrease, onCopy, onChange }) {
  const { readingTextCopy } = useLocalizedCopy();
  return (
    <div className="grid w-full grid-cols-3 gap-1.5">
      <Button variant="outline" size="sm" onClick={onDecrease} aria-label={readingTextCopy.decreaseFont} title={readingTextCopy.decreaseFont} className="w-full"><ZoomOut size={16} /></Button>
      <Button variant="outline" size="sm" onClick={onIncrease} aria-label={readingTextCopy.increaseFont} title={readingTextCopy.increaseFont} className="w-full"><ZoomIn size={16} /></Button>
      <Button variant="outline" size="sm" onClick={onCopy} className="w-full">{readingTextCopy.copy}</Button>
      <Button variant="default" size="sm" onClick={onChange} className="col-span-3 w-full">{readingTextCopy.changeText}</Button>
    </div>
  );
}
