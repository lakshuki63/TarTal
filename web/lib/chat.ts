import type { SongParams } from "./api";

export type ChatMessage = {
  id: number;
  said: string;
  reply?: string;
  failed?: boolean;
  /** Set when the settings changed: what they were, what they became. */
  change?: { before: SongParams; after: SongParams };
};

const TEXTURES: Record<string, string> = {
  auto: "usual style",
  melody: "tune only",
  melody_open_bass: "open bass",
  melody_bass_13: "bass on beats 1 and 3",
  arpeggio: "picked chords",
  fingerstyle_alt_bass: "alternating bass",
  fingerstyle_full: "full fingerstyle",
};

export function partName(section: string): string {
  return `Part ${section.replace(/^P/, "")}`;
}

/** "Part 3: level 2, tune only" for every part with settings of its own. */
export function partNotes(p: SongParams): string[] {
  return Object.entries(p.parts).map(([id, own]) => {
    const what = [own.level && `level ${own.level}`, own.texture && TEXTURES[own.texture]];
    return `${partName(id)}: ${what.filter(Boolean).join(", ")}`;
  });
}

/** What the settings became, in a few words each. */
export function changes({ before, after }: { before: SongParams; after: SongParams }): string[] {
  const out: string[] = [];
  if (before.level !== after.level) out.push(`Level ${after.level}`);
  if (before.texture !== after.texture) out.push(`Style: ${TEXTURES[after.texture]}`);
  if (before.capo !== after.capo) out.push(after.capo === 0 ? "No capo" : `Capo ${after.capo}`);
  if (before.span !== after.span) out.push(`Hand span ${after.span} mm`);
  const had = new Set(partNotes(before));
  out.push(...partNotes(after).filter((n) => !had.has(n)));
  for (const id of Object.keys(before.parts)) {
    if (!(id in after.parts)) out.push(`${partName(id)}: like the rest`);
  }
  return out;
}

/** Earlier messages for the model, so that "even easier" makes sense. */
export function historyOf(messages: ChatMessage[]): { message: string; reply: string }[] {
  return messages
    .filter((m) => m.reply !== undefined && !m.failed)
    .slice(-6)
    .map((m) => ({ message: m.said, reply: m.reply ?? "" }));
}

/** A level for the whole song replaces the level of every part. */
export function withoutPartLevels(parts: SongParams["parts"]): SongParams["parts"] {
  return Object.fromEntries(
    Object.entries(parts)
      .filter(([, own]) => own.texture)
      .map(([id, own]) => [id, { level: null, texture: own.texture }]),
  );
}
