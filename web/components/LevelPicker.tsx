"use client";

import { useId } from "react";
import { LEVELS } from "@/lib/copy";

const STRINGS = [1, 2, 3, 4, 5, 6];
// Real frets get closer together up the neck; the five cells shrink by the same ratio.
const COLUMNS = [0, 1, 2, 3, 4].map((n) => `${(2 ** (-n / 12)).toFixed(3)}fr`).join(" ");

/** Levels 1 to 5 as the first five frets of a neck. Radio buttons underneath, so arrow keys work. */
export function LevelPicker({
  level,
  onChange,
}: {
  level: number;
  onChange: (level: number) => void;
}) {
  const name = useId();
  return (
    <fieldset>
      <legend className="pb-2 font-semibold">Level</legend>
      <div
        className="relative grid h-20 overflow-hidden rounded-md bg-rosewood"
        style={{ gridTemplateColumns: COLUMNS }}
      >
        <div aria-hidden className="absolute inset-0 flex flex-col justify-evenly">
          {STRINGS.map((s) => (
            <span key={s} className="bg-white/35" style={{ height: 0.5 + s * 0.25 }} />
          ))}
        </div>
        {Object.entries(LEVELS).map(([n, { name: label }]) => (
          <label
            key={n}
            className="relative flex cursor-pointer items-center justify-center border-r-2 border-brass last:border-r-0 has-focus-visible:bg-white/20"
          >
            <input
              type="radio"
              name={name}
              value={n}
              checked={level === Number(n)}
              onChange={() => onChange(Number(n))}
              className="peer absolute inset-0 size-full cursor-pointer opacity-0"
              aria-label={`Level ${n}: ${label}`}
            />
            <span className="pointer-events-none flex size-11 items-center justify-center rounded-full border-2 border-transparent bg-rosewood text-lg font-semibold text-white peer-checked:bg-brass peer-checked:text-ink peer-focus-visible:border-white">
              {n}
            </span>
          </label>
        ))}
      </div>
      <p className="pt-2 text-sm text-muted" aria-live="polite">
        <strong className="text-ink">{LEVELS[level].name}.</strong> {LEVELS[level].about}
      </p>
    </fieldset>
  );
}
