// Headless capture for the voxel viewer: renders one model.vox.json with
// three.js in headless Chromium (system chromium via puppeteer-core, no
// download) and writes the same grading set the forge render+sheet commands
// produce: front_ortho/side_ortho/back_ortho, turntable_00..07 +
// turntable_sheet, compare_front/compare_views (via composite.py), plus
// game.png (20 studs), scope.png (60 studs), sheet.png and phone_game.png
// (844x390). Also prints/writes timings.json: model load -> PNG written.
//
// Usage: node capture.mjs <model.vox.json> <outDir> [--views <cut-views-dir>]
//                                [--chromium /usr/bin/chromium] [--size 480]
// --size is the square render size (the forge's run --size; default 480).
// phone_game.png is always 844x390.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import puppeteer from 'puppeteer-core';
import { createServer } from './serve.mjs';
import { fileURLToPath } from 'node:url';

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 ? process.argv[i + 1] : fallback;
}
const modelPath = process.argv[2];
const outDir = process.argv[3];
const viewsDir = arg('--views', null);
const size = Math.max(64, parseInt(arg('--size', '480'), 10) || 480);
if (!modelPath || !outDir) { console.error('usage: node capture.mjs <model.vox.json> <outDir> [--views dir]'); process.exit(2); }
const chromium = arg('--chromium', process.env.CHROMIUM || ['/usr/bin/chromium', '/usr/bin/google-chrome-stable', '/usr/bin/google-chrome'].find((p) => fs.existsSync(p)) || 'chromium');
const absModel = path.resolve(modelPath);
const absOut = path.resolve(outDir);
fs.mkdirSync(absOut, { recursive: true });

const server = createServer({ defaultModel: absModel });
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const port = server.address().port;
const url = 'http://127.0.0.1:' + port + '/?view=front&still=1&size=' + size;

let browser = null;
const timings = { model: absModel, out: absOut, chromium: chromium, size: size };
try {
  const t0 = Date.now();
  const tLaunch0 = Date.now();
  browser = await puppeteer.launch({
    executablePath: chromium, headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--force-device-scale-factor=1', '--hide-scrollbars', '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--disable-gpu-sandbox'],
  });
  timings.launchMs = Date.now() - tLaunch0;
  const page = await browser.newPage();
  page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text()); });
  page.on('pageerror', (e) => console.error('[pageerror]', e.message));
  await page.setViewport({ width: size, height: size, deviceScaleFactor: 1 });
  const tNav = Date.now();
  await page.goto(url, { waitUntil: 'load', timeout: 30000 });
  await page.waitForFunction(() => window.__voxReadyAt !== null, { timeout: 30000 });
  timings.pageLoadMs = await page.evaluate(() => window.__voxLoadMs);
  timings.info = await page.evaluate(() => window.__voxInfo);
  const tReady = Date.now();

  async function shot(file, view, opts) {
    await page.evaluate((v, o) => window.__vox.setView(v, o), view, opts || {});
    const dataUrl = await page.evaluate(() => window.__vox.canvasPNG());
    const b64 = dataUrl.split(',')[1];
    fs.writeFileSync(path.join(absOut, file), Buffer.from(b64, 'base64'));
    timings['t_' + file] = Date.now() - t0;
  }

  await shot('front_ortho.png', 'front');
  timings.firstPngMs = Date.now() - t0;
  timings.navToFirstPngMs = Date.now() - tNav;
  await shot('side_ortho.png', 'side');
  await shot('back_ortho.png', 'back');
  for (let i = 0; i < 8; i++) await shot('turntable_' + String(i).padStart(2, '0') + '.png', 'turntable', { angle: i * 45, pitch: 12 });
  await shot('game.png', 'game');
  await shot('scope.png', 'scope');
  await shot('sheet.png', 'sheet');
  await page.setViewport({ width: 844, height: 390, deviceScaleFactor: 1 });
  await new Promise((r) => setTimeout(r, 150));
  await shot('phone_game.png', 'phone');
  await page.setViewport({ width: size, height: size, deviceScaleFactor: 1 });
  timings.threeSetMs = Date.now() - t0;
  timings.navToThreeSetMs = Date.now() - tNav;
  timings.readyMs = tReady - t0;
  timings.navToReadyMs = tReady - tNav;

  const compArgs = [path.join(path.dirname(fileURLToPath(import.meta.url)), 'composite.py'), '--renders', absOut, '--out', absOut];
  if (viewsDir) compArgs.push('--views', path.resolve(viewsDir));
  const tc = Date.now();
  const comp = spawnSync('python3', compArgs, { encoding: 'utf8', timeout: 120000 });
  timings.compositeMs = Date.now() - tc;
  if (comp.stdout) process.stdout.write(comp.stdout);
  if (comp.stderr) process.stderr.write(String(comp.stderr));
  if (comp.status !== 0) timings.compositeError = 'exit ' + comp.status;
  timings.totalMs = Date.now() - t0;
} catch (e) {
  timings.error = String(e && e.stack || e);
  console.error(e);
} finally {
  if (browser) await browser.close().catch(() => {});
  server.close();
}
fs.writeFileSync(path.join(absOut, 'timings.json'), JSON.stringify(timings, null, 1));
console.log(JSON.stringify(timings, null, 1));
process.exit(timings.error ? 1 : 0);