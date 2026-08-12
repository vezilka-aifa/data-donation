"use client";

import dynamic from "next/dynamic";

const AudioRecorder = dynamic(
  () => import("./audio-recorder"),
  { ssr: false }
);

export default function AudioRecorderClient(props) {
  return <AudioRecorder {...props} />;
}
