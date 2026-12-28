"use client";

import { useEffect, useState } from "react";
import { exportUrl, getTab, tabQuery, type TabParams, type TabResponse } from "@/lib/api";
import { playerNotes } from "@/lib/copy";
import { GUITARS, saveProfile, useProfile } from "@/lib/profile";
import { HandFields } from "./HandFields";
import { LevelPicker } from "./LevelPicker";
import { TabViewer } from "./TabViewer";

const DEBOUNCE_MS = 250; // the server cannot cancel a tab it has started, so wait for the slider

/** The finished song: the tab, and the controls that rearrange it. */
export function SongView({ id }: { id: string }) {
  const profile = useProfile();
  // Trying every capo takes seconds on a long song and one capo well under a second or two. So the
  // first tab searches, and its capo is then kept while the level and hand change.
  const [capo, setCapo] = useState<"auto" | number>("auto");
  const [shown, setShown] = useState<{ query: string; data: TabResponse } | null>(null);
  const [failed, setFailed] = useState<{ query: string; message: string } | null>(null);

  const { level, span, guitar } = profile;
  const scale = GUITARS[guitar].scale;
  const params: TabParams = { level, span, scale, capo };
  const query = tabQuery(params);
  const busy = shown?.query !== query && failed?.query !== query;

  useEffect(() => {
    if (!busy) return;
    const stop = new AbortController();
    const timer = setTimeout(async () => {
      const asked: TabParams = { level, span, scale, capo };
      try {
        const data = await getTab(id, asked, stop.signal);
        if (stop.signal.aborted) return;
        setShown({ query: tabQuery({ ...asked, capo: data.tab.capo }), data });
        setCapo(data.tab.capo);
        setFailed(null);
      } catch (e) {
        if (stop.signal.aborted) return;
        setFailed({ query, message: e instanceof Error ? e.message : "Something went wrong." });
      }
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [id, level, span, scale, capo, query, busy]);

  const tab = shown?.data.tab;
  const notes = playerNotes(tab?.warnings ?? []);
  const stretch = Math.round(tab?.summary.max_span_mm ?? 0);
  const status =
    capo === "auto" ? "Trying every capo position. Long songs take a while." : "Rearranging";
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
      {/* On a phone the tab comes between the two boxes; on a wide screen they share a column. */}
      <div className="contents lg:sticky lg:top-4 lg:order-2 lg:block lg:space-y-4">
        <section aria-label="Settings" className="space-y-5 rounded-lg bg-sheet p-5">
          <LevelPicker level={level} onChange={(n) => saveProfile({ level: n })} />
          <details className="group border-t border-line pt-4">
            <summary className="cursor-pointer font-semibold">
              Hand, guitar and capo
              <span className="block pt-1 text-sm font-normal text-muted group-open:hidden">
                {span} mm, {GUITARS[guitar].label.toLowerCase()}
                {capo !== "auto" && (capo === 0 ? ", no capo" : `, capo ${capo}`)}
              </span>
            </summary>
            <div className="space-y-5 pt-4">
              <HandFields span={span} guitar={guitar} onChange={saveProfile} />
              <div>
                <label htmlFor="capo" className="block pb-2 font-semibold">
                  Capo
                </label>
                <select
                  id="capo"
                  className="field"
                  value={capo}
                  onChange={(e) =>
                    setCapo(e.target.value === "auto" ? "auto" : Number(e.target.value))
                  }
                >
                  <option value="auto">Find the easiest</option>
                  <option value={0}>No capo</option>
                  {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                    <option key={n} value={n}>
                      Fret {n}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </details>
        </section>
        {tab && (
          <section
            aria-label="About this tab"
            className="order-3 space-y-5 rounded-lg bg-sheet p-5"
          >
            <div className="space-y-3">
              <h2 className="font-semibold">Before you play</h2>
              <ul className="list-disc space-y-1 pl-5 text-sm">
                <li>{tab.capo === 0 ? "No capo." : `Put your capo on fret ${tab.capo}.`}</li>
                <li>
                  {stretch === 0
                    ? "No stretches: you never hold two frets at once."
                    : `The widest stretch is ${stretch} mm.`}
                </li>
                {notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </div>
            {shown && !busy && (
              <div className="border-t border-line pt-4">
                <h2 className="pb-2 font-semibold">Download</h2>
                <div className="flex flex-wrap gap-2">
                  <a className="btn" href={exportUrl(id, params, "midi")} download>
                    MIDI
                  </a>
                  <a className="btn" href={exportUrl(id, params, "alphatex")} download>
                    alphaTex
                  </a>
                </div>
              </div>
            )}
          </section>
        )}
      </div>

      <div className="order-2 min-w-0 lg:order-1">
        {failed?.query === query && (
          <p role="alert" className="mb-4 rounded-md bg-alert-soft px-4 py-3 text-alert">
            {failed.message}{" "}
            <button type="button" className="link cursor-pointer" onClick={() => setFailed(null)}>
              Try again
            </button>
          </p>
        )}
        <p role="status" className="min-h-7 text-muted">
          {busy ? status : ""}
        </p>
        {shown && <TabViewer alphatex={shown.data.alphatex} stale={busy} />}
      </div>
    </div>
  );
}
