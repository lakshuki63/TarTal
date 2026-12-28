import { UploadForm } from "@/components/UploadForm";

export default function Home() {
  return (
    <>
      <h1 className="max-w-3xl pt-6 pb-3 text-4xl font-bold tracking-tight text-balance sm:text-5xl">
        Guitar tabs that fit your hand
      </h1>
      <p className="max-w-prose pb-8 text-lg text-muted">
        Upload a song. TarTal finds the tune, the chords and the bass, then writes a tab you can
        reach on your guitar, at your level.
      </p>
      <UploadForm />
    </>
  );
}
