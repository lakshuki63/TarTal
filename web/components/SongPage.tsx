"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, getJob, type JobStatus } from "@/lib/api";
import { STAGES, stageIndex } from "@/lib/copy";
import { forgetSong, useRecentSongs } from "@/lib/recent";
import { SongView } from "./SongView";

const POLL_MS = 2000;
const GONE = ["JOB_NOT_FOUND", "FORBIDDEN"];

function Progress({ job }: { job: JobStatus }) {
  const now = stageIndex(job.stage);
  const waiting = job.status === "queued";
  return (
    <div className="max-w-xl">
      <p className="pb-4 text-lg text-muted" role="status">
        {waiting
          ? "Your song is in the queue. Songs are analysed one at a time."
          : "Listening to your song. This can take a few minutes."}
      </p>
      <progress
        className="h-3 w-full overflow-hidden rounded-full [&::-moz-progress-bar]:bg-pine [&::-webkit-progress-bar]:bg-line [&::-webkit-progress-value]:bg-pine [&::-webkit-progress-value]:transition-all"
        max={1}
        value={job.progress}
        aria-label="Analysis progress"
      />
      <ol className="space-y-2 py-6">
        {STAGES.map((s, i) => {
          const state = waiting || i > now ? "next" : i < now ? "done" : "now";
          return (
            <li
              key={s.label}
              aria-current={state === "now" ? "step" : undefined}
              className={state === "now" ? "font-semibold" : "text-muted"}
            >
              <span aria-hidden className="inline-block w-7">
                {state === "done" ? "✓" : state === "now" ? "●" : "○"}
              </span>
              {s.label}
              {state === "done" && <span className="sr-only"> (done)</span>}
            </li>
          );
        })}
      </ol>
      <p className="text-muted">You can close this page and come back within 24 hours.</p>
    </div>
  );
}

export function SongPage({ id }: { id: string }) {
  const [job, setJob] = useState<JobStatus | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const name = useRecentSongs().find((s) => s.id === id)?.name ?? "Your song";

  useEffect(() => {
    const stop = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next = await getJob(id, stop.signal);
        setJob(next);
        setError(null);
        if (next.status === "done" || next.status === "failed") return;
      } catch (e) {
        if (stop.signal.aborted) return;
        const err = e instanceof ApiError ? e : new ApiError("INTERNAL", String(e));
        setError(err);
        if (GONE.includes(err.code)) {
          forgetSong(id);
          return;
        }
      }
      timer = setTimeout(poll, POLL_MS); // also after a lost connection: it may come back
    }
    void poll();
    return () => {
      stop.abort();
      clearTimeout(timer);
    };
  }, [id]);

  const gone = error && GONE.includes(error.code);
  const problem = gone ? error.message : job?.status === "failed" ? job.error?.message : null;
  return (
    <>
      <h1 className="pt-4 pb-5 text-3xl font-bold tracking-tight break-words">{name}</h1>
      {problem || gone || job?.status === "failed" ? (
        <div role="alert" className="max-w-xl space-y-5">
          <p className="rounded-md bg-alert-soft px-4 py-3 text-lg text-alert">
            {problem ?? "Something went wrong. Please try again."}
          </p>
          <Link href="/" className="btn btn-primary">
            Upload a song
          </Link>
        </div>
      ) : (
        <>
          {error && (
            <p role="alert" className="mb-5 rounded-md bg-alert-soft px-4 py-3 text-alert">
              {error.message}
            </p>
          )}
          {job?.status === "done" ? (
            <SongView id={id} />
          ) : job ? (
            <Progress job={job} />
          ) : (
            !error && <p className="text-muted">Opening your song</p>
          )}
        </>
      )}
    </>
  );
}
