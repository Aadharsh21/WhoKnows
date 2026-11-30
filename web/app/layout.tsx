import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";

const geist = localFont({ src: "./fonts/Geist-Variable.woff2", variable: "--font-geist", weight: "300 700", display: "swap" });
const geistMono = localFont({
  src: "./fonts/GeistMono-Variable.woff2",
  variable: "--font-geist-mono",
  weight: "300 600",
  display: "swap",
  preload: false,
});
// The display face for headlines (Aadharsh's pick, 2026-11-29): Bebas Neue, OFL, Latin, self-hosted.
// Preloaded, so the first screen paints in it.
const bebas = localFont({
  src: "./fonts/BebasNeue-Regular.woff2",
  variable: "--font-bebas",
  weight: "400",
  display: "swap",
  preload: true,
});
const serif = localFont({
  src: [
    { path: "./fonts/InstrumentSerif-Regular.woff2", style: "normal", weight: "400" },
  ],
  variable: "--font-serif",
  display: "swap",
  // only people's messages use it, further down the page
  preload: false,
});
const departure = localFont({
  src: "./fonts/DepartureMono-Regular.woff2",
  variable: "--font-departure",
  display: "swap",
  preload: false,
});

const site = `https://swadlabs.github.io${process.env.NEXT_PUBLIC_BASE_PATH ?? "/WhoKnows"}/`;

export const metadata: Metadata = {
  metadataBase: new URL(site),
  title: "WhoKnows: who wrote this? Ask your team's agents.",
  description:
    "Every engineer gets an agent that answers from what they've already written, asks before sharing, and waits when they're busy. Play the demo in your browser.",
  authors: [{ name: "Aadharsh Arunn" }, { name: "Swayam Vinod Sugandhi" }],
  creator: "Aadharsh Arunn",
  openGraph: {
    title: "WhoKnows",
    description: "Every engineer gets an agent that answers with the source and waits when they're busy. Play the demo: the real engine runs in your browser.",
    type: "website",
    url: site,
  },
  twitter: { card: "summary_large_image", title: "WhoKnows", description: "Who wrote this? Ask your team's agents." },
};

export const viewport: Viewport = {
  themeColor: "#f2f1ed",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en"
            className={`${geist.variable} ${geistMono.variable} ${bebas.variable} ${serif.variable} ${departure.variable}`}
      suppressHydrationWarning
    >
      <head>
        <script
          // Before paint: mark scripts as on, and run the opening once per session (not on deep links or reduced motion).
          dangerouslySetInnerHTML={{
            __html:
              "document.documentElement.classList.add('js');try{if(!sessionStorage.getItem('wk-seen')&&!location.hash&&!matchMedia('(prefers-reduced-motion: reduce)').matches)document.documentElement.classList.add('preloading')}catch(e){}",
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
