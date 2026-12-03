// sync-used.mjs: copies UI primitives imported by this app from a configured starter into ../rune/used,
// follows their imports, and writes rune/used/MANIFEST.md (part, library, licence, importers).
// Run after adding or removing a part import:  npm run sync-used
import fs from "node:fs";
import path from "node:path";
const root = path.resolve(import.meta.dirname, "..");
const used = path.resolve(root, "../rune/used");
const UI_STARTER = process.env.UI_STARTER_SRC || "";
const exts = ["", ".tsx", ".ts", "/index.tsx", "/index.ts"];
const LIB = [
  [/components\/ui\/(texture-button|expandable)/, "Cult UI (cult-ui.com)", "MIT"],
  [/components\/kibo-ui\//, "Kibo UI (kibo-ui.com)", "MIT"],
  [/components\/(SparkChart|Tracker|ProgressCircle|BarList|CategoryBar|Tooltip)\//, "Tremor Raw (tremor.so)", "Apache-2.0"],
  [/components\/ui\/(morphing-dialog|animated-background|animated-group|sliding-number|text-morph|text-shimmer|border-trail|spotlight|magnetic|in-view|scroll-progress|transition-panel|dock|dynamic-island)/, "Motion Primitives (motion-primitives.com)", "MIT"],
  [/components\/ui\/(button|spinner|input-group|input|textarea|kbd|tabs|segmented-control|badge|avatar|table|tooltip)/, "COSS UI (coss.com/ui)", "MIT"],
  [/components\/ui\//, "shadcn/ui on Radix UI primitives", "MIT"],
  [/(lib|motion|hooks)/, "UI presets (shared starter)", "MIT"],
];
const lib = (rel) => LIB.find(([re]) => re.test(rel)) || [null, "Shared UI starter", "MIT"];
const find = (base, id) => { for (const e of exts) { const p = path.join(base, id + e); if (fs.existsSync(p) && fs.statSync(p).isFile()) return p; } return null; };
// Parts edited in rune/used (see rune/used/LOCAL-EDITS.md): the copy must not overwrite them.
const LOCAL = new Set(fs.existsSync(path.join(used, "LOCAL-EDITS.md")) ? [...fs.readFileSync(path.join(used, "LOCAL-EDITS.md"), "utf8").matchAll(/`(components\/[^`]+|[^`]+\.tsx?)`/g)].map((m) => m[1]) : []);
const seen = new Map(); // rel path in rune/used -> importers
const queue = [];
const walkSrc = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walkSrc(path.join(d, e.name)) : /\.(tsx?|css)$/.test(e.name) ? [path.join(d, e.name)] : []));
const importsOf = (file) => [...fs.readFileSync(file, "utf8").matchAll(/(?:from|import)\s+["']@\/([^"']+)["']/g)].map((m) => m[1]);
for (const f of walkSrc(path.join(root, "src"))) for (const id of importsOf(f)) if (!find(path.join(root, "src"), id)) queue.push([id, path.relative(root, f)]);
// Copied parts may also import their own neighbours by relative path (e.g. ../../utils/cx); those are followed too.
const relImportsOf = (file) => [...fs.readFileSync(file, "utf8").matchAll(/(?:from|import)\s+["'](\.{1,2}\/[^"']+)["']/g)].map((m) => m[1]);
if (!UI_STARTER) {
  console.error("Set UI_STARTER_SRC to the local UI component starter src directory.");
  process.exit(1);
}
while (queue.length) {
  const [id, by] = queue.shift();
  const src = id.startsWith("/") ? find(path.dirname(id), path.basename(id)) : find(UI_STARTER, id);
  if (!src) { console.error(`NOT FOUND in UI_STARTER_SRC: ${id.startsWith("/") ? id : "@/" + id} (imported by ${by})`); process.exitCode = 1; continue; }
  const rel = path.relative(UI_STARTER, src);
  if (seen.has(rel)) { seen.get(rel).add(by); continue; }
  seen.set(rel, new Set([by]));
  const dest = path.join(used, rel);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  if (!LOCAL.has(rel)) fs.copyFileSync(src, dest);
  else console.log("kept local edit", rel);
  for (const sub of importsOf(src)) queue.push([sub, "rune/used/" + rel]);
  for (const sub of relImportsOf(src)) queue.push([path.resolve(path.dirname(src), sub), "rune/used/" + rel]);
}
// drop parts that are no longer imported
const have = (d) => (fs.existsSync(d) ? walkSrc(d) : []);
for (const f of have(used)) { const rel = path.relative(used, f); if (!seen.has(rel)) { fs.rmSync(f); console.log("removed unused part", rel); } }
const rows = [...seen.keys()].sort().map((rel) => { const [, l, lic] = lib(rel); return `| \`${rel}\` | ${l} | ${lic} | ${[...seen.get(rel)].sort().join(", ")} |`; });
fs.mkdirSync(used, { recursive: true });
fs.writeFileSync(path.join(used, "MANIFEST.md"), `# rune/used: UI primitives used by this app

Synchronized by \`frontend/scripts/sync-used.mjs\` from a configured component library starter. Only parts imported by \`frontend/src/\` are stored here. npm packages used by these parts are declared in \`frontend/package.json\`.

| Part | Library | Licence | Imported by |
| --- | --- | --- | --- |
${rows.join("\n")}
`);
console.log(`rune/used: ${seen.size} parts`);
