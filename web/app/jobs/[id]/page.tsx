import type { Metadata } from "next";
import { SongPage } from "@/components/SongPage";

export const metadata: Metadata = { title: "Your tab", robots: { index: false } };

export default async function JobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SongPage key={id} id={id} />;
}
