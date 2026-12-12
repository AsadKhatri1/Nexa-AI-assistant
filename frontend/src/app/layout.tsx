import type { Metadata } from "next";

import { Providers } from "@/components/providers";
import "./globals.css";

// System font stack is used intentionally: next/font/google downloads fonts at
// build time, which fails in network-restricted environments such as Docker builds.

export const metadata: Metadata = {
  title: "Nexa — AI Personal Productivity Assistant",
  description:
    "Intelligent task management, personal notes, natural-language AI assistant, and reliable reminders.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#fafafa] text-zinc-900 antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
