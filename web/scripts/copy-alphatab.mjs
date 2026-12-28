// Copy alphaTab's browser build, music font and soundfont into public/alphatab. They are loaded at
// run time by URL: alphaTab starts its own workers from its script file, which bundlers break.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const web = dirname(dirname(fileURLToPath(import.meta.url)));
const dist = join(web, "node_modules/@coderline/alphatab/dist");
const out = join(web, "public/alphatab");

rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, "font"), { recursive: true });
mkdirSync(join(out, "soundfont"), { recursive: true });
for (const file of [
  "alphaTab.min.js",
  "font/Bravura.woff2",
  "font/Bravura.woff",
  "font/Bravura.otf",
  "font/Bravura-OFL.txt",
  "soundfont/sonivox.sf2",
  "soundfont/LICENSE",
]) {
  cpSync(join(dist, file), join(out, file));
}
