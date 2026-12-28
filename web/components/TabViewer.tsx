"use client";

import type * as AlphaTab from "@coderline/alphatab";
import { useEffect, useRef, useState } from "react";
import { asset, loadAlphaTab, partsOf, type Part } from "@/lib/alphatab";

const SPEEDS = [0.5, 0.6, 0.7, 0.8, 0.9, 1];
const WHOLE = "whole";
const DRAGGED = "dragged";

/** alphaTab with a small player. A new `alphatex` keeps the place, the part and the speed. */
export function TabViewer({ alphatex, stale }: { alphatex: string; stale: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const player = useRef<AlphaTab.AlphaTabApi | null>(null);
  const place = useRef<{ tick: number; range: AlphaTab.synth.PlaybackRange | null } | null>(null);
  const [made, setMade] = useState(false); // player.current is set
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [parts, setParts] = useState<Part[]>([]);
  const [part, setPart] = useState(WHOLE);
  const [loop, setLoop] = useState(false);
  const [click, setClick] = useState(false);
  const [speed, setSpeed] = useState(1);

  useEffect(() => {
    let gone = false;
    loadAlphaTab().then(
      (at) => {
        if (gone || !host.current) return;
        const api = new at.AlphaTabApi(host.current, {
          core: { scriptFile: asset("alphaTab.min.js"), fontDirectory: asset("font/") },
          display: { layoutMode: at.LayoutMode.Page, scale: window.innerWidth < 640 ? 0.8 : 1 },
          player: {
            playerMode: at.PlayerMode.EnabledSynthesizer,
            enableCursor: true,
            enableUserInteraction: true,
            soundFont: asset("soundfont/sonivox.sf2"),
            scrollElement: document.scrollingElement as HTMLElement,
            scrollOffsetY: -24,
            scrollMode: at.ScrollMode.Off, // only while playing, or opening the page would jump
          },
        });
        api.error.on((e) => setError(`The tab could not be shown: ${e.message}`));
        api.scoreLoaded.on((score) => setParts(partsOf(score)));
        api.midiLoaded.on(() => {
          const was = place.current;
          place.current = null;
          if (was?.range) api.playbackRange = was.range;
          if (was?.tick) api.tickPosition = was.tick;
        });
        api.playerReady.on(() => setReady(true));
        api.playerStateChanged.on((e) => {
          const on = e.state === at.synth.PlayerState.Playing;
          setPlaying(on);
          api.settings.player.scrollMode = on ? at.ScrollMode.Continuous : at.ScrollMode.Off;
          api.updateSettings();
        });
        player.current = api;
        setMade(true);
      },
      (e: Error) => !gone && setError(e.message),
    );
    return () => {
      gone = true;
      player.current?.destroy();
      player.current = null;
      setMade(false);
    };
  }, []);

  useEffect(() => {
    const api = player.current;
    if (!made || !api) return;
    place.current = { tick: api.tickPosition, range: api.playbackRange };
    api.tex(alphatex);
  }, [made, alphatex]);

  useEffect(() => {
    const api = player.current;
    if (!made || !api) return;
    // Fired for the part menu too, so compare before calling it a dragged selection.
    return api.playbackRangeChanged.on(({ playbackRange: r }) => {
      const same = parts.findIndex((p) => p.startTick === r?.startTick && p.endTick === r.endTick);
      setPart(!r ? WHOLE : same >= 0 ? String(same) : DRAGGED);
    });
  }, [made, parts]);

  function choosePart(value: string) {
    const api = player.current;
    if (!api) return;
    const p = parts[Number(value)];
    if (value === WHOLE || !p) {
      api.playbackRange = null;
      return;
    }
    api.playbackRange = { startTick: p.startTick, endTick: p.endTick };
    api.tickPosition = p.startTick;
    api.isLooping = true;
    setLoop(true);
  }

  if (error) {
    return (
      <p role="alert" className="rounded-md bg-alert-soft px-4 py-3 text-alert">
        {error}
      </p>
    );
  }
  return (
    <>
      <div
        className={`rounded-lg bg-sheet p-2 transition-opacity sm:p-4 ${stale ? "opacity-50" : ""}`}
        aria-busy={stale}
      >
        <div ref={host} data-testid="tab" />
      </div>
      <div
        role="group"
        aria-label="Player"
        className="sticky bottom-0 z-1001 mt-3 flex flex-wrap items-center gap-x-3 sm:gap-x-4 gap-y-2 rounded-t-lg border border-b-0 border-line bg-sheet px-4 py-3"
      >
        <button
          type="button"
          className="btn btn-primary min-w-28"
          disabled={!ready}
          onClick={() => player.current?.playPause()}
        >
          {!ready ? "Loading" : playing ? "Pause" : "Play"}
        </button>
        <label className="flex items-center gap-2">
          <span className="max-sm:sr-only">Speed</span>
          <select
            className="field w-auto"
            value={speed}
            onChange={(e) => {
              const v = Number(e.target.value);
              setSpeed(v);
              if (player.current) player.current.playbackSpeed = v;
            }}
          >
            {SPEEDS.map((s) => (
              <option key={s} value={s}>
                {Math.round(s * 100)}%
              </option>
            ))}
          </select>
        </label>
        <label className="flex min-w-0 items-center gap-2">
          <span className="max-sm:sr-only">Practise</span>
          <select
            className="field w-44 min-w-0"
            value={part}
            onChange={(e) => choosePart(e.target.value)}
          >
            <option value={WHOLE}>Whole song</option>
            {part === DRAGGED && <option value={DRAGGED}>Your selection</option>}
            {parts.map((p, i) => (
              <option key={p.label} value={i}>
                {p.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex min-h-11 items-center gap-2">
          <input
            type="checkbox"
            className="size-5"
            checked={loop}
            onChange={(e) => {
              setLoop(e.target.checked);
              if (player.current) player.current.isLooping = e.target.checked;
            }}
          />
          Loop
        </label>
        <label className="flex min-h-11 items-center gap-2">
          <input
            type="checkbox"
            className="size-5"
            checked={click}
            onChange={(e) => {
              setClick(e.target.checked);
              if (player.current) player.current.metronomeVolume = e.target.checked ? 1 : 0;
            }}
          />
          Metronome
        </label>
      </div>
      <p className="pt-3 text-sm text-muted">
        Click a note to start there, or drag across the tab to choose what to play.
      </p>
    </>
  );
}
