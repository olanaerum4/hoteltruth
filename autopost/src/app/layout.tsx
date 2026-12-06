import type { Metadata } from "next";
import "./globals.css";
import { appUrl } from "@/lib/media-url";

export const metadata: Metadata = {
  metadataBase: new URL(appUrl()),
  applicationName: "Postkite",
  openGraph: { type: "website", siteName: "Postkite" },
  twitter: { card: "summary_large_image" },
  title: { default: "Postkite – Schedule once, publish everywhere", template: "%s · Postkite" },
  description:
    "Upload a video or image once, pick your platforms, set a time. Postkite publishes to TikTok, Instagram, YouTube, Facebook, X, LinkedIn and more.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
