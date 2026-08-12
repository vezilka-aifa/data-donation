"use client";

import DialogAuth from "./DialogAuth/DialogAuth";
import DialogConsent from "./DialogConsent/DialogConsent";
import { useAuth } from "@/context/AuthContext";
import { useState } from "react";

export default function LoadDialogs() {
  const { isAuthenticated, isLoading } = useAuth();
  const [step, setStep] = useState("auth-prompt");

  if (isLoading) return null;
  if (isAuthenticated) return null;

  const consented = typeof window !== "undefined" && localStorage.getItem("user-consent");
  if (consented) return null;

  if (step === "auth-prompt") return <DialogAuth step={step} setStep={setStep} />;
  return <DialogConsent step={step} setStep={setStep} />;
}
