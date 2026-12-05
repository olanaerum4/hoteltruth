import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AutoPost – planlegg og publiser overalt",
  description: "Last opp én gang, publiser til TikTok, Instagram, YouTube, Discord og mer.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="nb" className="h-full antialiased">
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
