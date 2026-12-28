// Backend vocabulary -> words for players.

export const LEVELS: Record<number, { name: string; about: string }> = {
  1: { name: "First songs", about: "The tune on the top three strings, with open bass notes." },
  2: { name: "Beginner", about: "The tune with a bass note on beats 1 and 3." },
  3: { name: "Intermediate", about: "Tune and bass, with picked chord notes in between." },
  4: { name: "Advanced", about: "Alternating bass and full chord shapes, barre chords included." },
  5: { name: "Full fingerstyle", about: "Everything at once: tune, bass, chords and ornaments." },
};

export const TALAS = [
  { id: "dadra", label: "Dadra (6 beats)" },
  { id: "rupak", label: "Rupak (7 beats)" },
  { id: "keherwa", label: "Keherwa (8 beats)" },
  { id: "teentaal", label: "Teentaal (16 beats)" },
] as const;

/** Listen's steps in order, grouped into what a player would recognise. */
export const STAGES: { label: string; steps: string[] }[] = [
  { label: "Separating the instruments", steps: ["audio", "separate"] },
  { label: "Finding the beat", steps: ["beats"] },
  { label: "Following the melody", steps: ["melody"] },
  { label: "Naming the chords", steps: ["chroma", "chords"] },
  { label: "Picking out the bass", steps: ["bass", "fallback_notes"] },
  { label: "Writing it down", steps: ["assemble", "done"] },
];

export function stageIndex(stage: string | null): number {
  return Math.max(
    0,
    STAGES.findIndex((s) => stage !== null && s.steps.includes(stage)),
  );
}

const PC = "[A-G]#?";
const WARNINGS: [RegExp, (m: RegExpMatchArray) => string][] = [
  [
    /^vocal stem near-silent/,
    () => "No singing was found, so the melody comes from the instruments.",
  ],
  [/^melody from Basic Pitch/, () => "Where nobody sings, the melody comes from the instruments."],
  [
    /^(irregular beats|missing beats|fewer than 2 beats)/,
    () => "The beat was hard to follow in places, so some timing may be off.",
  ],
  [/^melody played (.+) to fit the level/, (m) => `The melody is ${m[1]} to fit this level.`],
  [
    /melody phrases moved by whole octaves|moved by a further octave/,
    () => "Some of the melody is moved by an octave to fit this level.",
  ],
  [
    /^(\d+) melody notes left out/,
    (m) => `${m[1]} melody ${m[1] === "1" ? "note is" : "notes are"} left out at this level.`,
  ],
  [new RegExp(`Sa = (${PC})`), (m) => `The home note (Sa) is ${m[1]}.`],
  [
    new RegExp(`^capo (\\d): Sa \\((${PC})\\) on the open`),
    (m) => `Capo ${m[1]} puts Sa on an open string, so it can ring like a drone.`,
  ],
];

/** The notes worth telling a player, once each. Technical ones are left out. */
export function playerNotes(warnings: string[]): string[] {
  const out = new Set<string>();
  for (const w of warnings) {
    for (const [pattern, text] of WARNINGS) {
      const m = w.match(pattern);
      if (m) {
        out.add(text(m));
        break;
      }
    }
  }
  return [...out];
}
