"use client";

import { useSyncExternalStore } from "react";

/** The player's hand and guitar. Kept in this browser only. */
export type Profile = { span: number; guitar: GuitarId; level: number };

export const SPAN_RANGE = { min: 60, max: 150 };

// Same values as configs/guitars.yaml.
export const GUITARS = {
  classical: { scale: 650, label: "Classical / nylon" },
  acoustic: { scale: 645, label: "Steel-string acoustic" },
  electric_fender: { scale: 648, label: "Electric, Fender-style" },
  electric_gibson: { scale: 628, label: "Electric, Gibson-style" },
  three_quarter: { scale: 580, label: "3/4 size" },
} as const;
export type GuitarId = keyof typeof GUITARS;

export const DEFAULT_PROFILE: Profile = { span: 100, guitar: "acoustic", level: 1 };

const KEY = "tartal:profile";
const listeners = new Set<() => void>();
let cache: { raw: string | null; value: Profile } = { raw: null, value: DEFAULT_PROFILE };

export function clampSpan(mm: number): number {
  return Math.round(Math.min(SPAN_RANGE.max, Math.max(SPAN_RANGE.min, mm)));
}

/** Anything can be in storage (an old version, a hand edit), so check every field. */
export function parseProfile(raw: string | null): Profile {
  let v: Partial<Record<keyof Profile, unknown>> = {};
  try {
    const parsed: unknown = JSON.parse(raw ?? "{}");
    if (parsed && typeof parsed === "object") v = parsed;
  } catch {
    // unreadable: use the defaults
  }
  const { span, guitar, level } = v;
  return {
    span: typeof span === "number" && isFinite(span) ? clampSpan(span) : DEFAULT_PROFILE.span,
    guitar:
      typeof guitar === "string" && Object.hasOwn(GUITARS, guitar)
        ? (guitar as GuitarId)
        : DEFAULT_PROFILE.guitar,
    level: [1, 2, 3, 4, 5].includes(level as number) ? (level as number) : DEFAULT_PROFILE.level,
  };
}

function read(): Profile {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(KEY);
  } catch {
    return cache.value; // storage blocked: keep it for this page only
  }
  if (raw !== cache.raw) cache = { raw, value: parseProfile(raw) };
  return cache.value;
}

export function saveProfile(patch: Partial<Profile>): void {
  const value = { ...read(), ...patch };
  const raw = JSON.stringify(value);
  try {
    localStorage.setItem(KEY, raw);
    cache = { raw, value };
  } catch {
    cache = { raw: null, value };
  }
  listeners.forEach((l) => l());
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  window.addEventListener("storage", l);
  return () => {
    listeners.delete(l);
    window.removeEventListener("storage", l);
  };
}

export function useProfile(): Profile {
  return useSyncExternalStore(subscribe, read, () => DEFAULT_PROFILE);
}
