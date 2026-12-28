"use client";

import Link from "next/link";
import { GUITARS, SPAN_RANGE, type GuitarId } from "@/lib/profile";

/** Hand span and guitar, shared by the upload form and the tab page. */
export function HandFields({
  span,
  guitar,
  onChange,
}: {
  span: number;
  guitar: GuitarId;
  onChange: (patch: { span?: number; guitar?: GuitarId }) => void;
}) {
  return (
    <div className="space-y-5">
      <div>
        <div className="flex items-baseline justify-between">
          <label htmlFor="span" className="font-semibold">
            Hand span
          </label>
          <output htmlFor="span" className="tabular-nums">
            {span} mm
          </output>
        </div>
        <input
          id="span"
          type="range"
          min={SPAN_RANGE.min}
          max={SPAN_RANGE.max}
          value={span}
          aria-valuetext={`${span} millimetres`}
          onChange={(e) => onChange({ span: Number(e.target.value) })}
          className="h-11 w-full"
        />
        <p className="text-sm text-muted">
          The widest stretch your fretting hand holds comfortably.{" "}
          <Link href="/calibrate" className="link">
            Measure it
          </Link>
        </p>
      </div>
      <div>
        <label htmlFor="guitar" className="block pb-2 font-semibold">
          Guitar
        </label>
        <select
          id="guitar"
          className="field"
          value={guitar}
          onChange={(e) => onChange({ guitar: e.target.value as GuitarId })}
        >
          {Object.entries(GUITARS).map(([id, g]) => (
            <option key={id} value={id}>
              {g.label} ({g.scale} mm)
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
