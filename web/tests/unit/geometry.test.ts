import { expect, test } from "vitest";
import { fretPosMm, spanMm } from "@/lib/geometry";

// The same reference values as tests/unit/hand/test_geometry.py.
test.each([
  [[1, 5], 650, 126.57],
  [[12, 16], 650, 67.05],
  [[1, 5], 600, 116.83],
])("span of frets %j at %d mm", (frets, scale, mm) => {
  expect(spanMm(frets, scale)).toBeCloseTo(mm, 1);
});

test("the 12th fret is halfway, and open strings do not count", () => {
  expect(fretPosMm(12, 650)).toBeCloseTo(325, 9);
  expect(spanMm([0, 0, 5], 650)).toBe(0);
  expect(spanMm([0, 1, 5], 650)).toBe(spanMm([5, 1], 650));
});
