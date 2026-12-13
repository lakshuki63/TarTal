// Parse alphaTex files with alphaTab's own importer and report diagnostics (round-trip check).
//
// Usage: node scripts/check_alphatex.mjs <path/to/alphaTab.mjs> file.alphatex [more files...]
// Get alphaTab 1.9.0 (pinned in src/tartal/render/alphatex.py) without a Node project:
//   curl -sSfLO https://registry.npmjs.org/@coderline/alphatab/-/alphatab-1.9.0.tgz && tar -xzf alphatab-1.9.0.tgz
//   node scripts/check_alphatex.mjs package/dist/alphaTab.mjs tests/golden/golden.level3.alphatex
// Prints one JSON line per file (bars, notes, tempo, capo, tuning, diagnostics, and bar_start_ms: each
// bar's playback start in ms from alphaTab's own tempo automations); exits 1 on any error or warning.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

const [modPath, ...files] = process.argv.slice(2);
if (!modPath || files.length === 0) {
  console.error("usage: node scripts/check_alphatex.mjs <alphaTab.mjs> <file.alphatex>...");
  process.exit(2);
}
const alphaTab = await import(pathToFileURL(resolve(modPath)).href);
alphaTab.Logger.logLevel = alphaTab.LogLevel.None;

let failed = false;
for (const file of files) {
  const tex = readFileSync(file, "utf8");
  const importer = new alphaTab.importer.AlphaTexImporter();
  importer.logErrors = false;
  const diagnostics = [];
  let score = null;
  try {
    importer.initFromString(tex, new alphaTab.Settings());
    score = importer.readScore();
  } catch (e) {
    diagnostics.push({ severity: "exception", message: String(e?.message ?? e) });
  }
  for (const bag of [importer.lexerDiagnostics, importer.parserDiagnostics, importer.semanticDiagnostics]) {
    for (const d of bag?.items ?? []) {
      diagnostics.push({
        severity: alphaTab.importer.AlphaTexDiagnosticsSeverity?.[d.severity] ?? d.severity,
        code: d.code,
        line: d.start?.line,
        col: d.start?.col,
        message: d.message,
      });
    }
  }
  let bars = 0, beats = 0, notes = 0, ties = 0, rests = 0, sections = 0;
  const staff = score?.tracks?.[0]?.staves?.[0];
  for (const bar of staff?.bars ?? []) {
    bars += 1;
    if (bar.masterBar?.section) sections += 1;
    for (const voice of bar.voices) {
      for (const beat of voice.beats) {
        beats += 1;
        if (beat.isRest) rests += 1;
        for (const n of beat.notes) {
          notes += 1;
          if (n.isTieDestination) ties += 1;
        }
      }
    }
  }
  // playback start of every bar from alphaTab's model: tempo automations (bpm, quarter = beat) and the
  // time signature of each master bar
  const barStartMs = [];
  let tempo = score?.tempo ?? 120;
  let t = 0;
  for (const mb of score?.masterBars ?? []) {
    barStartMs.push(Math.round(t * 10) / 10);
    let pos = 0; // ratio position within the bar
    const quarters = (mb.timeSignatureNumerator * 4) / mb.timeSignatureDenominator;
    const autos = [...(mb.tempoAutomations ?? [])].sort((a, b) => a.ratioPosition - b.ratioPosition);
    for (const a of autos) {
      t += (a.ratioPosition - pos) * quarters * 60000 / tempo;
      pos = a.ratioPosition;
      tempo = a.value;
    }
    t += (1 - pos) * quarters * 60000 / tempo;
  }
  const report = {
    file,
    ok: diagnostics.length === 0,
    tracks: score?.tracks?.length ?? 0,
    bars,
    beats,
    notes,
    rests,
    ties,
    sections,
    tempo: score?.tempo,
    capo: staff?.capo,
    tuning: staff?.tuning,
    bar_start_ms: barStartMs,
    diagnostics,
  };
  if (!report.ok) failed = true;
  console.log(JSON.stringify(report));
}
process.exit(failed ? 1 : 0);
