import type * as AlphaTab from "@coderline/alphatab";

declare global {
  interface Window {
    alphaTab?: typeof AlphaTab;
  }
}

/** Address of a file copied by scripts/copy-alphatab.mjs. Absolute, because workers have no base URL. */
export function asset(path: string): string {
  return new URL(`/alphatab/${path}`, window.location.origin).href;
}

let loading: Promise<typeof AlphaTab> | null = null;

/** alphaTab as a plain script: it starts its workers from its own URL, so it must not be bundled. */
export function loadAlphaTab(): Promise<typeof AlphaTab> {
  loading ??= new Promise<typeof AlphaTab>((resolve, reject) => {
    const script = document.createElement("script");
    const fail = () => {
      loading = null; // the next call tries again
      script.remove();
      reject(new Error("The tab player could not be loaded. Reload the page to try again."));
    };
    script.src = asset("alphaTab.min.js");
    script.onload = () => (window.alphaTab ? resolve(window.alphaTab) : fail());
    script.onerror = fail;
    document.head.append(script);
  });
  return loading;
}

export type Part = { label: string; startTick: number; endTick: number };

/** The song's eight-bar parts, numbered as in the printed music (a rest bar may come first). */
export function partsOf(score: AlphaTab.model.Score): Part[] {
  const bars = score.masterBars;
  const starts = bars.filter((b) => b.section);
  return starts.map((b, i) => {
    const last = i + 1 < starts.length ? starts[i + 1].index - 1 : bars.length - 1;
    const end = bars[last];
    return {
      label: `Part ${i + 1}, bars ${b.index + 1} to ${last + 1}`,
      startTick: b.start,
      endTick: end.start + end.calculateDuration(),
    };
  });
}
