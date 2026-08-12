"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { Construction } from "lucide-react";

// Placeholder for categories not built yet (Организации, Групи).
export default function UnderConstruction({ title }) {
  const { profileCopy } = useLocalizedCopy();
  return (
    <div className="card-heritage-static flex flex-col items-center justify-center gap-3 py-16 text-center">
      <Construction className="text-muted-foreground" size={40} />
      {title && (
        <h2 className="font-display text-lg font-semibold text-foreground">{title}</h2>
      )}
      <p className="text-sm text-muted-foreground">{profileCopy.underConstruction}</p>
    </div>
  );
}
