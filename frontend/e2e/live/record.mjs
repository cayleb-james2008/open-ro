// record.mjs <label>: a person types a game idea and watches the build. Saves a frame every 3 s (named by
// seconds since "Start Building"), a video, and words-on-screen per frame, in .out/live/<label>/.
import fs from 'node:fs'
import { execFileSync } from 'node:child_process'
import path from 'node:path'
import { launch, OUT } from '../fixture.mjs'
import { sandbox } from '../sim/sandbox.mjs'
import { GOAL, replies } from './script.mjs'

const label = process.argv[2] || 'run', seconds = Number(process.argv[3] || 120)
const stopAt = Number(process.argv.find((a) => a.startsWith('--stop='))?.slice(7))
const phone = process.argv.includes('--phone'), dark = process.argv.includes('--dark')
const dir = path.join(OUT, 'live', label)
fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true })
// The sandbox has its own HOME, which hides the Python image libraries the art tools use.
const PYTHONPATH = execFileSync('python3', ['-c', 'import site; print(site.getusersitepackages())']).toString().trim()
const bin = path.join(process.env.CARGO_TARGET_DIR || path.resolve(OUT, '../../../target'), 'debug')
const sb = await sandbox('live-' + label, { replies: replies(), appEnv: ({ stub }) => ({ OPENRO_MODEL_BASE_URL: `http://127.0.0.1:${stub}`, OPENRO_MODEL_API_KEY: 'stub', OPENRO_MCP_COMMAND: path.join(bin, 'mock_studio'), OPENRO_GAME_NAME: 'Lava Obby', PYTHONPATH }) })
// The sandbox sits under a git-ignored folder of this repo; give it its own so made files count as real.
execFileSync('git', ['init', '-q', sb.dir])
const browser = await launch()
const viewport = phone ? { width: 390, height: 844 } : { width: 1440, height: 900 }
const ctx = await browser.newContext({ viewport, colorScheme: dark ? 'dark' : 'light', ...(phone ? { isMobile: true, hasTouch: true } : { recordVideo: { dir, size: viewport } }) })
const page = await ctx.newPage(), errors = []
page.on('pageerror', e => errors.push(String(e)))
page.on('console', m => m.type() === 'error' && errors.push(m.text()))
const sleep = ms => new Promise(r => setTimeout(r, ms))
try {
  await page.goto(sb.base)
  await page.waitForSelector('#composer-input', { timeout: 20000 }); await sleep(1500)
  await page.keyboard.press('Escape'); await sleep(800)
  await page.click('#composer-input'); await page.keyboard.type(GOAL, { delay: 40 })
  await page.click('button[aria-label="Send"]')
  const go = page.getByRole('button', { name: 'Start Building' })
  await go.first().waitFor({ timeout: 15000 }); await sleep(1500); await go.first().click()
  if (dark) await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'))
  const t0 = Date.now(), words = []
  for (let s = 3; s <= seconds; s += 3) {
    await sleep(Math.max(0, t0 + s * 1000 - Date.now()))
    const name = String(s).padStart(3, '0')
    if (s === stopAt) await page.getByRole('button', { name: 'Stop the team' }).click()
    await page.screenshot({ path: `${dir}/t${name}.png` })
    words.push({ s, text: await page.locator('#thread').innerText().catch(() => '') })
  }
  fs.writeFileSync(`${dir}/thread.json`, JSON.stringify(words, null, 1))
} finally {
  await ctx.close(); await browser.close(); await sb.stop()
  console.log(dir, 'errors:', [...new Set(errors)].slice(0, 5))
}
