import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "AutoPost – Schedule once, publish everywhere", template: "%s · AutoPost" },
  description:
    "Upload a video or image once, pick your platforms, set a time. AutoPost publishes to TikTok, Instagram, YouTube, Facebook, X, LinkedIn and more.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
