"use client";

import { useSyncExternalStore } from "react";

// Songs uploaded from this browser. The server never learns the file name, and it forgets a song
// after 24 hours, so the list lives here and drops older entries.
export type RecentSong = { id: string; name: string; at: number };

const KEY = "tartal:songs";
const DAY_MS = 24 * 3600 * 1000;
const EMPTY: RecentSong[] = [];
let cache: { raw: string | null; value: RecentSong[] } = { raw: null, value: EMPTY };

function isSong(v: unknown): v is RecentSong {
  const s = v as RecentSong | null;
  return typeof s?.id === "string" && typeof s.name === "string" && typeof s.at === "number";
}

export function parseSongs(raw: string | null, now: number): RecentSong[] {
  try {
    const v: unknown = JSON.parse(raw ?? "[]");
    return Array.isArray(v) ? v.filter(isSong).filter((s) => now - s.at < DAY_MS) : EMPTY;
  } catch {
    return EMPTY;
  }
}

function read(): RecentSong[] {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw !== cache.raw) cache = { raw, value: parseSongs(raw, Date.now()) };
  } catch {
    // storage blocked: no list
  }
  return cache.value;
}

function write(songs: RecentSong[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(songs.slice(0, 10)));
  } catch {
    // storage blocked: the song still opens, it is just not listed
  }
}

export function rememberSong(id: string, fileName: string): void {
  const name = fileName.replace(/\.[a-z0-9]{2,4}$/i, "");
  write([{ id, name, at: Date.now() }, ...read().filter((s) => s.id !== id)]);
}

export function forgetSong(id: string): void {
  write(read().filter((s) => s.id !== id));
}

function subscribe(l: () => void): () => void {
  window.addEventListener("storage", l);
  return () => window.removeEventListener("storage", l);
}

export function useRecentSongs(): RecentSong[] {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}
