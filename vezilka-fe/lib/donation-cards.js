import {
  Upload,
  Mic,
  FileSearch,
  ScanSearch,
  PenTool,
  Lightbulb,
  ClipboardCheck,
} from "lucide-react";
import { isFeatureKeyHidden } from "@/lib/featureFlags";

// Single source of truth for the donation cards rendered on both the
// home page and /contribute (previously duplicated in each). Order is
// the user-facing grid: the first entry renders full-width as a hero,
// the remaining six lay out as 2 rows of 3 (`grid-cols-1 md:grid-cols-3`).
//
// Copy (title/description/cta) comes from lib/copy/donations.js - the
// donation pages render the same entries in their headers, so card and
// page text stay strictly identical.
//
// Several `image:` values are intentionally reused across cards while
// the user provides dedicated artwork. TODO: swap once final assets
// arrive - see issue tracker.
// Cards for features hidden this release (OCR, check-text) are filtered out
// via isFeatureKeyHidden so they vanish from both `/` and `/contribute`. The
// grid in DonationBento stays gapless at the resulting 5 cards (hero spans 2).
const CARD_DATA = [
  {
    key: "donateText",
    icon: Upload,
    image: "/images/raw-donations.png",
    path: "/donate-text",
    copyKey: "donateText",
  },
  {
    key: "donateAudio",
    icon: Mic,
    image: "/images/audio-recording.jpg",
    path: "/donate-audio",
    copyKey: "donateAudio",
  },
  {
    key: "checkText",
    icon: FileSearch,
    image: "/images/check-scanned.png",
    path: "/check-text",
    copyKey: "checkText",
  },
  {
    key: "ocr",
    icon: ScanSearch,
    // Placeholder asset; same manuscripts image as the home hero -
    // replace when dedicated artwork is ready.
    image: "/images/hero-manuscripts.png",
    path: "/ocr",
    copyKey: "ocr",
  },
  {
    key: "donateHandwriting",
    icon: PenTool,
    image: "/images/handwriting.jpg",
    path: "/donate-handwriting",
    copyKey: "donateHandwriting",
  },
  {
    key: "contactIdea",
    icon: Lightbulb,
    image: "/images/contact-ideas.png",
    path: "/contact",
    copyKey: "contactIdea",
  },
  {
    key: "checkDonations",
    icon: ClipboardCheck,
    image: "/images/review-content.png",
    path: "/check-donations",
    copyKey: "checkDonations",
  },
];

export function getDonationCards(copy) {
  return CARD_DATA
    .filter((card) => !isFeatureKeyHidden(card.key))
    .map(({ copyKey, ...card }) => ({ ...card, ...copy[copyKey] }));
}
