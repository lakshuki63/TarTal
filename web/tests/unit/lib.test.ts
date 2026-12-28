import { expect, test } from "vitest";
import { tabQuery, toApiError } from "@/lib/api";
import { changes, historyOf, partNotes, withoutPartLevels } from "@/lib/chat";
import { playerNotes, STAGES, stageIndex } from "@/lib/copy";
import { DEFAULT_PROFILE, parseProfile } from "@/lib/profile";
import { parseSongs } from "@/lib/recent";

test("a stored profile is checked field by field", () => {
  expect(parseProfile(null)).toEqual(DEFAULT_PROFILE);
  expect(parseProfile("not json")).toEqual(DEFAULT_PROFILE);
  expect(parseProfile("null")).toEqual(DEFAULT_PROFILE);
  expect(parseProfile('{"span": 500, "guitar": "toString", "level": 9}')).toEqual({
    ...DEFAULT_PROFILE,
    span: 150,
  });
});

test("songs older than a day are dropped, because the server has forgotten them", () => {
  const now = 10 * 24 * 3600 * 1000;
  const fresh = { id: "a", name: "New", at: now - 1000 };
  const old = { id: "b", name: "Old", at: now - 25 * 3600 * 1000 };
  expect(parseSongs(JSON.stringify([fresh, old, 3, null]), now)).toEqual([fresh]);
  expect(parseSongs("{", now)).toEqual([]);
});

test("backend errors keep their message; a proxy error page does not leak", () => {
  const e = toApiError('{"error": {"code": "NOT_AUDIO", "message": "Try an MP3."}}');
  expect([e.code, e.message]).toEqual(["NOT_AUDIO", "Try an MP3."]);
  expect(toApiError("Internal Server Error").code).toBe("UNREACHABLE");
});

test("every Listen step has a place in the progress list", () => {
  // the steps of src/tartal/listen/pipeline.py
  const steps = ["audio", "separate", "beats", "melody", "chroma", "chords", "bass", "assemble"];
  const seen = steps.map(stageIndex);
  expect(seen).toEqual([...seen].sort((a, b) => a - b));
  expect(seen.at(-1)).toBe(STAGES.length - 1);
  expect(stageIndex(null)).toBe(0);
});

test("warnings become plain sentences, once each", () => {
  expect(
    playerNotes([
      "vocal stem near-silent: melody from Basic Pitch on the 'other' stem",
      "3 of 9 melody phrases moved by whole octaves",
      "12 melody notes moved by a further octave to fit the level",
      "1 melody notes left out (no playable position)",
      "melody played an octave lower to fit the level",
      "capo 2: Sa (F#) on the open E string",
      "two registers: notes under MIDI 58 kept out of the melody",
    ]),
  ).toEqual([
    "No singing was found, so the melody comes from the instruments.",
    "Some of the melody is moved by an octave to fit this level.",
    "1 melody note is left out at this level.",
    "The melody is an octave lower to fit this level.",
    "Capo 2 puts Sa on an open string, so it can ring like a drone.",
  ]);
});

test("tab query uses the backend's names", () => {
  const p = { level: 3, span: 90, scale: 648, capo: "auto" as const, texture: "auto", parts: {} };
  expect(tabQuery(p)).toBe("level=3&span=90&scale=648&capo=auto");
  const parts = { P3: { level: 2, texture: null }, P4: { level: null, texture: "melody" } };
  expect(new URLSearchParams(tabQuery({ ...p, texture: "arpeggio", parts })).get("parts")).toBe(
    "P3:2:,P4::melody",
  );
});

test("chat changes in words", () => {
  const before = { level: 3, span: 90, scale: 648, capo: 2, texture: "auto", parts: {} };
  const parts = { P3: { level: 2, texture: "melody" }, P4: { level: 1, texture: null } };
  const after = { ...before, capo: 0, parts };
  expect(changes({ before, after })).toEqual([
    "No capo",
    "Part 3: level 2, tune only",
    "Part 4: level 1",
  ]);
  expect(changes({ before: after, after: before })).toEqual([
    "Capo 2",
    "Part 3: like the rest",
    "Part 4: like the rest",
  ]);
  expect(partNotes(before)).toEqual([]);
  expect(withoutPartLevels(parts)).toEqual({ P3: { level: null, texture: "melody" } });
});

test("only answered messages are sent along, the last six", () => {
  const messages = Array.from({ length: 9 }, (_, id) => ({ id, said: `q${id}`, reply: `a${id}` }));
  const all = [...messages, { id: 9, said: "x", reply: "no answer", failed: true }];
  expect(historyOf([...all, { id: 10, said: "now" }]).map((h) => h.message)).toEqual([
    "q3",
    "q4",
    "q5",
    "q6",
    "q7",
    "q8",
  ]);
});
