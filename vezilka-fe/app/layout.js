import localFont from "next/font/local";
import { cookies } from "next/headers";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getMessages } from "next-intl/server";
import "@/app/globals.css";
import Footer from "@/components/Footer/footer";
import NavBar from "@/components/NavBar/navbar";
import BugReportWidget from "@/components/BugReportWidget/BugReportWidget";
import AuthProvider from "@/context/AuthContext";
import RequireUsernameGate from "@/components/RequireUsernameGate/RequireUsernameGate";
import { getLocalizedRootMetadata } from "@/i18n/localizedMetadata";

// Skola Sans Pro - body register. Self-hosted under public/fonts/skola/.
// Licensing + provenance: see public/fonts/skola/LICENSE.txt (free
// distribution by N. Macedonia's Ministry of Information Society).
const skolaSans = localFont({
  variable: "--font-body",
  display: "swap",
  adjustFontFallback: "Arial",
  src: [
    { path: "../public/fonts/skola/SkolaSans-Regular.woff2", weight: "400", style: "normal" },
    { path: "../public/fonts/skola/SkolaSans-Italic.woff2",  weight: "400", style: "italic" },
    { path: "../public/fonts/skola/SkolaSans-Medium.woff2",  weight: "500", style: "normal" },
    { path: "../public/fonts/skola/SkolaSans-Bold.woff2",    weight: "700", style: "normal" },
  ],
});

// Skola Sans Cn Pro - condensed display register for headings.
const skolaSansCn = localFont({
  variable: "--font-display",
  display: "swap",
  adjustFontFallback: "Arial",
  src: [
    { path: "../public/fonts/skola/SkolaSansCn-Bold.woff2",  weight: "700", style: "normal" },
    { path: "../public/fonts/skola/SkolaSansCn-Black.woff2", weight: "900", style: "normal" },
  ],
});

// #174 - root metadata. `metadataBase` resolves every relative
// canonical / OG URL declared by child pages against the public host,
// so a `path: "/about"` lands as `https://doniraj.vezilka.ai/about` in
// the OG meta. The `title.template` formats per-page titles
// consistently ("Page Name - Везилка"); the per-page metadata exports
// pass their own title which Next slots into the template. Default
// `openGraph` + `twitter` keep social-share previews working on pages
// that don't override metadata (auth flows, etc.).
export const generateMetadata = getLocalizedRootMetadata;

// #185: viewport moved to Next's `viewport` export (the legacy
// <meta name="viewport"> in <head> is the older form). Critically,
// `maximum-scale=1` was dropped - it blocked pinch-zoom for low-vision
// users and partially violated WCAG 1.4.4. The original reason for the
// cap was to defeat iOS auto-zoom on focused inputs; the right fix is
// to ensure every input ships with font-size ≥ 16px in CSS.
export const viewport = {
  width: "device-width",
  initialScale: 1,
};

export default async function RootLayout({ children }) {
  // The refresh token is an HttpOnly cookie (invisible to client JS), so we
  // read its presence here on the server and hand AuthProvider a hint. That
  // lets the client skip the mount-time POST /api/token/refresh/ for visitors
  // with no session, which otherwise 400s and spams the console on every page.
  // Reading cookies() opts the app into dynamic rendering (fine: this is an
  // SSR/standalone deploy). Presence != validity - a stale cookie still runs
  // the normal refresh path and is handled there.
  const hasSession = Boolean((await cookies()).get("refresh_token"));
  const locale = await getLocale();
  const messages = await getMessages();
  return (
    <html lang={locale}>
      <body className={`${skolaSans.variable} ${skolaSansCn.variable} font-body`}>
        <NextIntlClientProvider locale={locale} messages={messages}>
          <AuthProvider hasSession={hasSession}>
            <RequireUsernameGate>
              <div className="flex min-h-screen flex-col overflow-x-clip">
                <NavBar />
                <main className="flex-1">
                  {children}
                </main>
                <Footer />
                <BugReportWidget />
              </div>
            </RequireUsernameGate>
          </AuthProvider>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
