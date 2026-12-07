// Regression guard: the first page load (index.html + the eagerly imported shared chunk,
// gzipped) must stay under a budget. Run after `npm run build`: `npm run check:bundle`.
// Measured after splitting @xyflow out of `shared`: ~160 KB (index) + ~215 KB (shared) gz.
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";

const assets = path.resolve(import.meta.dirname, "../../assets");
const BUDGET_KB = 400;
const index = fs.readFileSync(path.join(assets, "index.html"));
const eager = new Set([...index.toString("utf8").matchAll(/chunks\/(shared-[\w-]+\.js)/g)].map((m) => m[1]));
let total = zlib.gzipSync(index, { level: 9 }).length;
for (const f of eager) total += fs.statSync(path.join(assets, "chunks", `${f}.gz`)).size;
const kb = total / 1024;
console.log(`first load gzipped: ${kb.toFixed(0)} KB (budget ${BUDGET_KB} KB; index.html + ${[...eager].join(", ")})`);
if (kb > BUDGET_KB) {
  console.error(`first load grew past ${BUDGET_KB} KB gzipped: lazy-load the new weight or raise the budget on purpose.`);
  process.exit(1);
}
