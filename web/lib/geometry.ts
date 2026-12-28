// Port of src/tartal/hand/geometry.py. tests/unit/geometry.test.ts holds the shared values.

/** Distance (mm) from the nut to fret `n` on a scale of length `scale` mm. */
export function fretPosMm(n: number, scale: number): number {
  return scale * (1 - 2 ** (-n / 12));
}

/** Hand stretch (mm) between the lowest and highest fretted absolute fret; open strings don't count. */
export function spanMm(absFrets: number[], scale: number): number {
  const fretted = absFrets.filter((f) => f > 0);
  if (fretted.length < 2) return 0;
  return fretPosMm(Math.max(...fretted), scale) - fretPosMm(Math.min(...fretted), scale);
}
