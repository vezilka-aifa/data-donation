"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import AudioRecorderClient from "@/components/AudioRecorder/audio-recorder-client";
import ReadingTextCard from "@/components/RenderText/RenderText";
import { DonationProvider } from "@/context/TextContext";
import LoadDialogs from "@/components/LoadDialogs/LoadDialogs";
import ProvideTextGate from "@/components/DonateText/ProvideTextGate";
import { ToastProvider } from "@/components/ui/toast";
import DialogVideoTutorial from "@/components/LoadDialogs/DialogVideoTutorial/DialogVideoTutorial";
import DonationPageHeader from "@/components/ui/donation-page-header";

export default function DonateAudioContent() {
  const { TUTORIALS, donationCopy, donationFlowCopy } = useLocalizedCopy();
  const [textSource, setTextSource] = useState("ours");
  const [selfText, setSelfText] = useState("");
  const [sourceTextFile, setSourceTextFile] = useState(null);
  const [selfMode, setSelfMode] = useState(null);
  const [showVideoTutorial, setShowVideoTutorial] = useState(false);

  // Called by the recorder after a successful POST. Snap back to
  // system-text mode so the donor can't accidentally re-submit the
  // same self-text payload.
  const resetSelfText = () => {
    setTextSource("ours");
    setSelfText("");
    setSourceTextFile(null);
    setSelfMode(null);
  };

  return (
    <DonationProvider modality="audio">
      <ToastProvider>
      <LoadDialogs />
      {/* Extra bottom padding on phones so the fixed StickyRecordBar never
          covers the last line of the source text (cleared on lg+ where there
          is no bar). */}
      <section className="pt-10 pb-36 lg:pb-10">
        {/* Container uses Tailwind's responsive defaults (capped at 1280px
            on xl, 1536px on 2xl) so the layout grows with the viewport.
            The text card has its own cap at `lg:max-w-3xl` so it can't
            dwarf the audio recorder's intrinsic `max-w-lg` on widescreen.
            `min-w-0` lets long Cyrillic words wrap inside the flex item. */}
        <div className="container space-y-6">
          <DonationPageHeader
            title={donationCopy.donateAudio.title}
            description={donationCopy.donateAudio.description}
            onShowVideoTutorial={() => setShowVideoTutorial(true)}
          />

          <div className="flex flex-col items-start justify-center gap-6 lg:flex-row">
            {/* Recorder column - holds the toggle + recorder so they
                always line up. max-w-lg mx-auto matches the recorder's
                own intrinsic width on small screens (centered); lg:mx-0
                snaps it flush-left in the side-by-side layout. */}
            <div className="w-full max-w-lg mx-auto lg:mx-0 lg:w-auto space-y-4">
              <div className="flex gap-2 flex-wrap">
                <button
                  className={`flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium transition-colors ${
                    textSource === "ours" ? "bg-primary text-primary-foreground" : "bg-secondary text-muted-foreground hover:bg-secondary/80"
                  }`}
                  onClick={() => setTextSource("ours")}
                >
                  {donationFlowCopy.useOurText}
                </button>
                <button
                  className={`flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium transition-colors ${
                    textSource === "self" ? "bg-primary text-primary-foreground" : "bg-secondary text-muted-foreground hover:bg-secondary/80"
                  }`}
                  onClick={() => setTextSource("self")}
                >
                  {donationFlowCopy.useOwnText}
                </button>
              </div>
              <AudioRecorderClient
                textSource={textSource}
                selfText={selfText}
                selfTextFile={sourceTextFile}
                selfMode={selfMode}
                onSubmitReset={resetSelfText}
              />
            </div>
            <div className="w-full min-w-0 lg:flex-1 lg:max-w-3xl space-y-4">
              {/* Invisible mirror of the toggle row on lg+ - reserves
                  the same vertical space so the text card aligns with
                  the recorder's top edge, not with the toggle. Hidden
                  on mobile where the layout is already stacked. */}
              <div
                aria-hidden="true"
                className="hidden lg:flex gap-2 flex-wrap invisible"
              >
                <span className="flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium">
                  {donationFlowCopy.useOurText}
                </span>
                <span className="flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium">
                  {donationFlowCopy.useOwnText}
                </span>
              </div>
              {textSource === "ours" && <ReadingTextCard />}
              {textSource === "self" && (
                <ProvideTextGate
                  text={selfText}
                  setText={setSelfText}
                  sourceTextFile={sourceTextFile}
                  setSourceTextFile={setSourceTextFile}
                  mode={selfMode}
                  setMode={setSelfMode}
                />
              )}
            </div>
          </div>
        </div>
      </section>
      {showVideoTutorial && (
        <DialogVideoTutorial
          videoEmbed={TUTORIALS.audio?.videoEmbed}
          title={donationFlowCopy.videoTutorialTitles.donateAudio}
          onClose={() => setShowVideoTutorial(false)}
        />
      )}
      </ToastProvider>
    </DonationProvider>
  );
}
