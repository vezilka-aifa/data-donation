import { getLocalizedPageMetadata } from "@/i18n/localizedMetadata";
import { Suspense } from "react";
import ConnectExtensionClient from "./ConnectExtensionClient";

export function generateMetadata() {
  return getLocalizedPageMetadata("/connect-extension");
}

// useSearchParams (in the client child) needs a Suspense boundary.
export default function ConnectExtensionPage() {
  return (
    <Suspense>
      <ConnectExtensionClient />
    </Suspense>
  );
}
