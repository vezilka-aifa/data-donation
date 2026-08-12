"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import FileUpload from "./FileUpload/FileUpload";
import ReadingTextCard from "@/components/RenderText/RenderText";
import LoadDialogs from "@/components/LoadDialogs/LoadDialogs";
import ProvideTextGate from "@/components/DonateText/ProvideTextGate";
import DialogVideoTutorial from "@/components/LoadDialogs/DialogVideoTutorial/DialogVideoTutorial";
import DonationPageHeader from "@/components/ui/donation-page-header";

export default function DonateHandwritingComponent() {
  const { TUTORIALS, donationCopy, donationFlowCopy, readingTextCopy } = useLocalizedCopy();
  const [textSource, setTextSource] = useState("ours");
  const [text, setText] = useState("");
  const [sourceTextFile, setSourceTextFile] = useState(null);
  const [selfMode, setSelfMode] = useState(null);
  const [showVideoTutorial, setShowVideoTutorial] = useState(false);

  // Called by FileUpload after a successful POST. Snap the page back to
  // the system-text default so the donor can't accidentally re-submit
  // the same self-text payload.
  const resetSelfText = () => {
    setTextSource("ours");
    setText("");
    setSourceTextFile(null);
    setSelfMode(null);
  };

  return (
    <>
      <LoadDialogs />
      <section className="py-10">
        <div className="container max-w-4xl space-y-6">
          <DonationPageHeader
            title={donationCopy.donateHandwriting.title}
            description={donationCopy.donateHandwriting.description}
            onShowVideoTutorial={() => setShowVideoTutorial(true)}
          />

          <FileUpload
            textSource={textSource}
            selfText={text}
            sourceTextFile={sourceTextFile}
            selfMode={selfMode}
            onSubmitReset={resetSelfText}
          />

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

          {textSource === "ours" && <ReadingTextCard heading={readingTextCopy.handwritingHeading} />}
          {textSource === "self" && (
            <ProvideTextGate
              text={text}
              setText={setText}
              sourceTextFile={sourceTextFile}
              setSourceTextFile={setSourceTextFile}
              mode={selfMode}
              setMode={setSelfMode}
            />
          )}
        </div>
      </section>
      {showVideoTutorial && (
        <DialogVideoTutorial
          videoEmbed={TUTORIALS.handwriting?.videoEmbed}
          title={donationFlowCopy.videoTutorialTitles.donateHandwriting}
          onClose={() => setShowVideoTutorial(false)}
        />
      )}
    </>
  );
}
