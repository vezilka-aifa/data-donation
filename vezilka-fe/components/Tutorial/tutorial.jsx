"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";

import { isFeatureKeyHidden } from "@/lib/featureFlags";
import Dropdown from "@/components/ui/dropdown";
import { TutorialVideo } from "./TutorialVideo/TutorialVideo";

// Donation-type options for the dropdown; ids match the TUTORIALS keys.
export default function TutorialComponent() {
  const { TUTORIALS, tutorialCopy } = useLocalizedCopy();
  const [type, setType] = useState("audio");
  const current = TUTORIALS[type];
  const typeOptions = [
    { value: "audio", label: tutorialCopy.types.audio },
    { value: "handwriting", label: tutorialCopy.types.handwriting },
    { value: "ocr", label: tutorialCopy.types.ocr },
    { value: "donateText", label: tutorialCopy.types.donateText },
    { value: "checkText", label: tutorialCopy.types.checkText },
  ].filter((option) => !isFeatureKeyHidden(option.value));

  // Video-only for now: the textual (step-by-step) tutorials aren't refactored
  // yet, so the video/text mode toggle is hidden and we always show the video.
  return (
    <section className="py-16">
      <div className="container max-w-4xl">
        <div className="mb-8">
          <h1 className="font-display text-3xl font-bold text-foreground text-center">{tutorialCopy.title}</h1>
          <div className="section-divider mt-4 mb-6" />
          <p className="mx-auto max-w-2xl text-center text-muted-foreground leading-relaxed">
            {tutorialCopy.intro}
          </p>
        </div>

        <div className="mb-8 flex flex-col items-center">
          <p className="mb-2 text-sm text-muted-foreground">{tutorialCopy.pickType}</p>
          <div className="w-full max-w-xs">
            <Dropdown value={type} onChange={setType} options={typeOptions} />
          </div>
        </div>

        <div className="mb-12">
          <TutorialVideo videoEmbed={current.videoEmbed} videoUrl={current.videoUrl} title={current.title} />
        </div>
      </div>
    </section>
  );
}
