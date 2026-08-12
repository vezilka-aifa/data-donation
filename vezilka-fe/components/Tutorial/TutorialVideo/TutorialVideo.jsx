"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

export function TutorialVideo({ videoEmbed, videoUrl, title }) {
  const { tutorialCopy } = useLocalizedCopy();
  return (
    <div className="flex flex-col items-center gap-3">
      <div className="w-full max-w-3xl aspect-video rounded-xl overflow-hidden border border-border shadow-lg">
        <iframe
          src={videoEmbed}
          title={title}
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
          allowFullScreen
          className="w-full h-full border-none"
        />
      </div>
      <p className="text-sm text-muted-foreground">
        {tutorialCopy.videoFallback}{" "}
        <a href={videoUrl} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
          {tutorialCopy.videoFallbackLink}
        </a>
        .
      </p>
    </div>
  );
}
