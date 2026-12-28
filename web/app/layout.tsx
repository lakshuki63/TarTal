import "@fontsource-variable/figtree";
import "./globals.css";
import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: { default: "TarTal: guitar tabs that fit your hand", template: "%s · TarTal" },
  description:
    "Upload a song and get a guitar tab made for your hand span, your guitar and your level.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-dvh flex-col font-sans antialiased">
        <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-4">
          <Link href="/" className="text-xl font-bold tracking-tight">
            TarTal
          </Link>
          <Link href="/calibrate" className="link">
            Measure my hand
          </Link>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-12">{children}</main>
        <footer className="mx-auto w-full max-w-6xl border-t border-line px-4 py-6 text-sm text-muted">
          <p className="max-w-prose">
            Only upload music you have the right to use. Your recording is deleted as soon as it has
            been analysed, and only this browser can open your tabs.
          </p>
        </footer>
      </body>
    </html>
  );
}
