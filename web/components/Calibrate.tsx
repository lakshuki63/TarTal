"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { fretPosMm, spanMm } from "@/lib/geometry";
import { clampSpan, GUITARS, saveProfile, useProfile, type GuitarId } from "@/lib/profile";

/** From the easiest stretch to the widest. Which is widest depends on millimetres, not on frets:
 * 2 to 6 spans as many frets as 1 to 5 but is the shorter reach. */
const STRETCHES: [number, number][] = [
  [1, 3],
  [1, 4],
  [2, 6],
  [1, 5],
];

const FRETS = 7;
const NECK = { x: 30, y: 24, w: 900, h: 150 };

function Neck({ frets: [low, high], scale }: { frets: [number, number]; scale: number }) {
  // Rounded: the last digits of 2 ** x differ between Node and browsers, which breaks hydration.
  const x = (n: number) =>
    Math.round(NECK.x + (fretPosMm(n, scale) / fretPosMm(FRETS, scale)) * NECK.w);
  const stringY = (s: number) => NECK.y + 14 + ((s - 1) * (NECK.h - 28)) / 5;
  const finger = (n: number) => x(n) - 16; // just behind the fret, where you press
  const y = NECK.y + NECK.h + 44;
  return (
    <svg
      viewBox="0 0 960 250"
      role="img"
      aria-label={`Fingers on frets ${low} and ${high} of the thickest string, ${Math.round(spanMm([low, high], scale))} millimetres apart`}
      className="w-full"
    >
      <rect x={NECK.x} y={NECK.y} width={NECK.w} height={NECK.h} rx="4" className="fill-rosewood" />
      <rect x={NECK.x - 6} y={NECK.y} width="8" height={NECK.h} className="fill-ink" />
      {[3, 5, 7].map((n) => (
        <circle
          key={n}
          cx={(x(n - 1) + x(n)) / 2}
          cy={NECK.y + NECK.h / 2}
          r="8"
          className="fill-white/25"
        />
      ))}
      {Array.from({ length: FRETS }, (_, i) => i + 1).map((n) => (
        <g key={n}>
          <line
            x1={x(n)}
            x2={x(n)}
            y1={NECK.y}
            y2={NECK.y + NECK.h}
            className="stroke-brass"
            strokeWidth="4"
          />
          <text
            x={(x(n - 1) + x(n)) / 2}
            y="16"
            textAnchor="middle"
            className="fill-muted text-[18px]"
          >
            {n}
          </text>
        </g>
      ))}
      {[1, 2, 3, 4, 5, 6].map((s) => (
        <line
          key={s}
          x1={NECK.x}
          x2={NECK.x + NECK.w}
          y1={stringY(s)}
          y2={stringY(s)}
          stroke="white"
          strokeOpacity={s === 6 ? 1 : 0.45}
          strokeWidth={0.8 + s * 0.45}
        />
      ))}
      {[low, high].map((n) => (
        <circle
          key={n}
          cx={finger(n)}
          cy={stringY(6)}
          r="13"
          className="fill-brass stroke-white"
          strokeWidth="2"
        />
      ))}
      <path
        d={`M${finger(low)} ${y - 10}v20M${finger(high)} ${y - 10}v20M${finger(low)} ${y}H${finger(high)}`}
        className="stroke-pine"
        strokeWidth="3"
        fill="none"
      />
      <text
        x={(finger(low) + finger(high)) / 2}
        y={y + 28}
        textAnchor="middle"
        className="fill-pine text-[24px] font-bold"
      >
        {Math.round(spanMm([low, high], scale))} mm
      </text>
    </svg>
  );
}

export function Calibrate() {
  const router = useRouter();
  const profile = useProfile();
  const [picked, setPicked] = useState(1);
  const scale = GUITARS[profile.guitar].scale;
  const span = clampSpan(spanMm(STRETCHES[picked], scale));

  function save() {
    saveProfile({ span });
    if (window.history.length > 1) router.back();
    else router.push("/");
  }

  return (
    <div className="max-w-4xl">
      <h1 className="pt-6 pb-3 text-4xl font-bold tracking-tight">Measure my hand</h1>
      <p className="max-w-prose pb-6 text-lg text-muted">
        On the thickest string, put your index finger on the first fret shown and your little finger
        on the second. Pick the widest stretch you can hold without strain.
      </p>
      <div className="max-w-sm pb-6">
        <label htmlFor="guitar" className="block pb-2 font-semibold">
          Guitar you are measuring on
        </label>
        <select
          id="guitar"
          className="field"
          value={profile.guitar}
          onChange={(e) => saveProfile({ guitar: e.target.value as GuitarId })}
        >
          {Object.entries(GUITARS).map(([id, g]) => (
            <option key={id} value={id}>
              {g.label} ({g.scale} mm)
            </option>
          ))}
        </select>
      </div>
      <Neck frets={STRETCHES[picked]} scale={scale} />
      <fieldset className="pt-4 pb-6">
        <legend className="pb-3 font-semibold">Widest comfortable stretch</legend>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {STRETCHES.map((frets, i) => (
            <label
              key={frets.join()}
              className="relative cursor-pointer rounded-md border border-line bg-sheet p-3 hover:border-ink has-checked:border-pine has-checked:bg-pine-soft has-focus-visible:outline-3 has-focus-visible:outline-pine"
            >
              <input
                type="radio"
                name="stretch"
                className="absolute inset-0 size-full cursor-pointer opacity-0"
                checked={picked === i}
                onChange={() => setPicked(i)}
              />
              <span className="block font-semibold">
                Frets {frets[0]} and {frets[1]}
              </span>
              <span className="text-muted">{Math.round(spanMm(frets, scale))} mm</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button type="button" className="btn btn-primary min-h-12 px-8 text-lg" onClick={save}>
        Use {span} mm
      </button>
    </div>
  );
}
