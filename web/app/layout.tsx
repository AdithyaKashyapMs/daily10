import type { Metadata, Viewport } from "next";
import Navbar from "@/components/Navbar";
import { RegisterServiceWorker } from "@/components/RegisterServiceWorker";
import "./globals.css";

import DoubtsPanel from "@/components/DoubtsPanel";
import { THEME_SCRIPT } from "@/lib/theme";

// Type is the device's own UI font (San Francisco, Segoe UI, Roboto): crisp, familiar and no download.

export const metadata: Metadata = {
  title: "Daily 10 - Ten minutes a day, no exam panic",
  description: "Your syllabus in ten-minute daily sessions, built from your teacher's own notes and past papers.",
  manifest: "/manifest.webmanifest",
  appleWebApp: { capable: true, title: "Daily 10", statusBarStyle: "default" },
  icons: { icon: "/icons/icon-192.png", apple: "/icons/apple-touch-icon.png" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#0e1014" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-dvh bg-paper text-ink">
        <Navbar />
        <main>{children}</main>
        <DoubtsPanel />
        <RegisterServiceWorker />
      </body>
    </html>
  );
}
