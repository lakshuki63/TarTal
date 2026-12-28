"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { createJob, getHealth, MAX_UPLOAD_MB, type Tala } from "@/lib/api";
import { TALAS } from "@/lib/copy";
import { GUITARS, saveProfile, useProfile } from "@/lib/profile";
import { rememberSong, useRecentSongs } from "@/lib/recent";
import { HandFields } from "./HandFields";
import { LevelPicker } from "./LevelPicker";

const AUDIO_NAME = /\.(mp3|wav|flac|m4a|aac|ogg|opus|mp4|wma|aiff?)$/i;

function fileProblem(file: File): string | null {
  if (file.size > MAX_UPLOAD_MB * 2 ** 20) {
    return `This file is ${Math.ceil(file.size / 2 ** 20)} MB. The limit is ${MAX_UPLOAD_MB} MB; an MP3 of the song will fit.`;
  }
  if (!file.type.startsWith("audio/") && !AUDIO_NAME.test(file.name)) {
    return "This doesn't look like a song. Choose an MP3, WAV, FLAC or M4A file.";
  }
  return null;
}

export function UploadForm() {
  const router = useRouter();
  const profile = useProfile();
  const recent = useRecentSongs();
  const [file, setFile] = useState<File | null>(null);
  const [indian, setIndian] = useState(false);
  const [tala, setTala] = useState<Tala | "">("");
  const [over, setOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<number | null>(null); // share uploaded, null = not uploading
  const [down, setDown] = useState(false);

  useEffect(() => {
    const stop = new AbortController();
    getHealth(stop.signal)
      .then((h) => setDown(!h.ok || !h.models_loaded))
      .catch(() => stop.signal.aborted || setDown(true));
    return () => stop.abort();
  }, []);

  function choose(f: File | undefined) {
    if (!f) return;
    const problem = fileProblem(f);
    setError(problem);
    setFile(problem ? null : f);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Choose a song first.");
      return;
    }
    setError(null);
    setSent(0);
    try {
      const id = await createJob(
        {
          file,
          span: profile.span,
          scale: GUITARS[profile.guitar].scale,
          level: profile.level,
          indian,
          tala: tala || null,
        },
        setSent,
      );
      rememberSong(id, file.name);
      router.push(`/jobs/${id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The upload failed. Please try again.");
      setSent(null);
    }
  }

  const busy = sent !== null;
  return (
    <form onSubmit={submit} className="grid items-start gap-8 lg:grid-cols-[3fr_2fr]">
      <div className="space-y-6">
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            if (!busy) choose(e.dataTransfer.files[0]);
          }}
          className={`flex min-h-56 cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed p-6 text-center has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-pine ${
            over ? "border-pine bg-pine-soft" : "border-muted bg-sheet hover:border-pine"
          }`}
        >
          <input
            type="file"
            accept="audio/*,.mp3,.wav,.flac,.m4a,.ogg"
            className="sr-only"
            disabled={busy}
            aria-describedby="file-help"
            onChange={(e) => {
              choose(e.target.files?.[0]);
              e.target.value = ""; // choosing the same file again must fire a change
            }}
          />
          <span className="max-w-full text-xl font-semibold break-words">
            {file ? file.name : "Choose a song or drop it here"}
          </span>
          <span id="file-help" className="text-muted">
            {file
              ? "Click to choose a different one"
              : `MP3, WAV, FLAC or M4A, up to ${MAX_UPLOAD_MB} MB and 6 minutes`}
          </span>
        </label>

        <div className="space-y-3">
          <label className="flex min-h-11 items-center gap-3">
            <input
              type="checkbox"
              className="size-5"
              checked={indian}
              onChange={(e) => setIndian(e.target.checked)}
            />
            <span>
              <strong>Indian film, classical or devotional song</strong>
              <span className="block text-sm text-muted">
                Finds Sa and keeps the slides and ornaments of the voice.
              </span>
            </span>
          </label>
          {indian && (
            <div className="max-w-xs">
              <label htmlFor="tala" className="block pb-2 font-semibold">
                Tala
              </label>
              <select
                id="tala"
                className="field"
                value={tala}
                onChange={(e) => setTala(e.target.value as Tala | "")}
              >
                <option value="">I don&apos;t know</option>
                {TALAS.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {error && (
          <p role="alert" className="rounded-md bg-alert-soft px-4 py-3 text-alert">
            {error}
          </p>
        )}
        {down && !error && (
          <p role="status" className="rounded-md bg-alert-soft px-4 py-3 text-alert">
            The song analyser isn&apos;t running right now, so a new song may have to wait.
          </p>
        )}
        <button
          type="submit"
          className="btn btn-primary min-h-12 w-full px-8 text-lg sm:w-auto"
          disabled={busy}
        >
          {sent === null
            ? "Make my tab"
            : sent < 1
              ? `Uploading ${Math.round(sent * 100)}%`
              : "Checking the file"}
        </button>

        {recent.length > 0 && (
          <section className="pt-4">
            <h2 className="pb-1 font-semibold">Your songs from the last 24 hours</h2>
            <ul>
              {recent.map((s) => (
                <li key={s.id}>
                  <Link href={`/jobs/${s.id}`} className="link inline-block py-2 break-words">
                    {s.name}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>

      <section aria-label="You and your guitar" className="space-y-6 rounded-lg bg-sheet p-5">
        <LevelPicker level={profile.level} onChange={(level) => saveProfile({ level })} />
        <HandFields span={profile.span} guitar={profile.guitar} onChange={saveProfile} />
        <p className="text-sm text-muted">You can change all of this on the tab, too.</p>
      </section>
    </form>
  );
}
