import type { Metadata } from "next";
import { Geist, JetBrains_Mono } from "next/font/google";
import { Providers } from "@/components/providers";
import "./globals.css";

const sans = Geist({
  variable: "--font-sans",
  subsets: ["latin"],
});

const mono = JetBrains_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
  weight: ["400", "500"],
});

export const metadata: Metadata = {
  title: { default: "SentinelOps", template: "%s · SentinelOps" },
  description: "Incident command desk. Simulated telemetry, real tool calls, and human approval before any remediation.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={`${sans.variable} ${mono.variable} h-full`}>
      <body className="min-h-full antialiased">
        <div className="atmosphere" aria-hidden>
          <div className="atmosphere-aurora" />
          <div className="atmosphere-grid" />
          <div className="atmosphere-noise" />
        </div>
        <a
          href="#content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-xl focus:bg-card focus:px-3 focus:py-2"
        >
          Skip to content
        </a>
        <Providers>
          <div id="content" className="relative z-10">
            {children}
          </div>
        </Providers>
      </body>
    </html>
  );
}
