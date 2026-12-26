import type { Metadata } from "next";
import { Schibsted_Grotesk, Source_Serif_4 } from "next/font/google";
import { Suspense } from "react";
import { Overlays } from "@/components/Overlays";
import { Sidebar } from "@/components/Sidebar";
import "./globals.css";

const ui = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-ui", display: "swap" });
const doc = Source_Serif_4({ subsets: ["latin"], variable: "--font-doc", display: "swap" });

export const metadata: Metadata = {
  title: "Grounds: AML investigation desk",
  description: "Risk scores, cited AUSTRAC guidance and agent-drafted grounds for suspicion, for the analyst to decide.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-AU" className={`${ui.variable} ${doc.variable}`}>
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <Overlays>
          <div className="app">
            <Suspense><Sidebar /></Suspense>
            <main id="main">{children}</main>
          </div>
        </Overlays>
      </body>
    </html>
  );
}
