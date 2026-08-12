"use client";

import dynamic from "next/dynamic";
import { ToastProvider } from "@/components/ui/toast";

// OCRPage needs the browser (pdfjs, blob URLs) - keep ssr: false. The
// dynamic() call must live in a client component, which is why this
// thin wrapper exists; the server page.js owns the metadata export.
const OCRPage = dynamic(() => import("@/components/OCR/OCRPage"), { ssr: false });

export default function OcrPageClient() {
  return (
    <ToastProvider>
      <OCRPage />
    </ToastProvider>
  );
}
