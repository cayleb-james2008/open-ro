// run.mjs: node e2e/sim/run.mjs [--round N] [--only id,id]. Drives every persona in its own first-run sandbox,
// then writes .out/sim/round-N.json and a ranked friction report (also printed). Needs a built debug binary.
import fs from 'node:fs'
import path from 'node:path'
import { launch, OUT } from '../fixture.mjs'
import { sandbox } from './sandbox.mjs'
import { Human } from './human.mjs'
import { PERSONAS } from './personas.mjs'
import { JOURNEYS } from './journeys.mjs'

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d }
const round = Number(arg('--round', 1)), only = arg('--only', '')?.split(',').filter(Boolean)
const group = arg('--group', 'core')   // core = the original twelve; launch = launch-journey sims (own CI job)
const ALL = group === 'launch' ? JOURNEYS : PERSONAS
const root = path.join(OUT, 'sim'); fs.mkdirSync(root, { recursive: true })
const browser = await launch()
const out = []

for (const p of ALL.filter(x => !only.length || only.includes(x.id))) {
  const sb = await sandbox(p.id, p.sandbox), shots = path.join(root, `round-${round}`, p.id)
  fs.mkdirSync(shots, { recursive: true })
  const opts = { viewport: p.viewport, hasTouch: p.hasTouch, isMobile: p.isMobile, deviceScaleFactor: p.deviceScaleFactor || 1, colorScheme: p.scheme || 'light', reducedMotion: p.reducedMotion ? 'reduce' : 'no-preference' }
  const contexts = []
  const open = async () => {
    const ctx = await browser.newContext(opts); contexts.push(ctx)
    const page = await ctx.newPage()
    if (p.network) { const c = await ctx.newCDPSession(page); await c.send('Network.emulateNetworkConditions', { offline: false, latency: p.network.latency, downloadThroughput: p.network.down, uploadThroughput: p.network.up }) }
    return page
  }
  const h = new Human(await open(), p, shots)
  let crashed = null
  try {
    await h.page.goto(sb.base, { waitUntil: 'domcontentloaded' })
    await p.run(h, sb, { reopen: async () => { const pg = await open(); await pg.goto(sb.base, { waitUntil: 'domcontentloaded' }); return pg } })
  } catch (e) { crashed = String(e.message || e).split('\n')[0] }
  if (!h.goalReached) h.hit(`deadend:${p.id}`, 5, crashed ? `stopped: ${crashed}` : 'never reached their goal')
  if (h.errors.length) h.hit('errors:in-console-or-network', 2, [...new Set(h.errors)].slice(0, 3).join(' ; '))
  const playableEv = h.log.find(e => e.kind === 'ok' && /playable/.test(e.detail))
  out.push({ id: p.id, who: p.who, goalReached: !!h.goalReached, ms: { total: h.t(), firstSend: h.sentAt ?? null, playable: playableEv?.t ?? null },
    clicks: h.clicks, keys: h.keys, approvals: h.log.filter(e => e.kind === 'approval').length, errors: [...new Set(h.errors)], blockedControls: h.blocked, findings: h.findings, log: h.log })
  console.log(`${h.goalReached ? 'ok  ' : 'FAIL'} ${p.id}  ${(h.t() / 1000).toFixed(1)}s  clicks ${h.clicks}  findings ${h.findings.length}${crashed ? '  (' + crashed + ')' : ''}`)
  for (const c of contexts) await c.close().catch(() => {})
  await sb.stop()
}
await browser.close()

// Rank: severity summed over every persona it hit. A thing three people trip on outranks one person's bad day.
const byId = {}
for (const r of out) for (const f of r.findings) (byId[f.id] ??= { id: f.id, severity: f.severity, who: [], detail: f.detail }).who.push(r.id)
const ranked = Object.values(byId).map(f => ({ ...f, score: f.severity * f.who.length })).sort((a, b) => b.score - a.score)
const summary = { round, at: new Date().toISOString(), personas: out.map(({ log, ...r }) => r), ranked,
  totals: { reachedGoal: out.filter(r => r.goalReached).length, personas: out.length, findings: ranked.length, score: ranked.reduce((a, f) => a + f.score, 0) } }
fs.writeFileSync(path.join(root, `round-${round}.json`), JSON.stringify({ ...summary, personas: out }, null, 1))
console.log(`\nRound ${round}: ${summary.totals.reachedGoal}/${summary.totals.personas} reached their goal, ${summary.totals.findings} frictions, score ${summary.totals.score}\n`)
ranked.slice(0, 25).forEach((f, i) => console.log(`${String(i + 1).padStart(2)}. [${f.score}] ${f.id}  (${f.who.join(', ')})  ${f.detail}`))

// The committed record: one small file per round, compared with the round before it.
const prevFile = path.join(root, `round-${round - 1}.json`)
const prev = fs.existsSync(prevFile) ? JSON.parse(fs.readFileSync(prevFile, 'utf8')) : null
const sec = v => v == null ? '-' : (v / 1000).toFixed(1) + 's'
const md = [`# Round ${round}`, '', `${summary.totals.reachedGoal}/${summary.totals.personas} personas reached their goal. ${summary.totals.findings} frictions, score ${summary.totals.score}` +
  (prev ? ` (round ${round - 1}: ${prev.totals.reachedGoal}/${prev.totals.personas}, ${prev.totals.findings} frictions, score ${prev.totals.score}).` : '.'), '',
  '| Persona | Goal | Total | First send | Built | Clicks | Frictions |', '|---|---|---|---|---|---|---|',
  ...out.map(r => `| ${r.id} | ${r.goalReached ? 'yes' : 'NO'} | ${sec(r.ms.total)} | ${sec(r.ms.firstSend)} | ${sec(r.ms.playable)} | ${r.clicks} | ${r.findings.length} |`), '',
  '## Ranked friction', '', ...ranked.map((f, i) => `${i + 1}. **${f.id}** (score ${f.score}; ${f.who.join(', ')}) ${f.detail}`)]
const rounds = path.join(path.dirname(new URL(import.meta.url).pathname), 'rounds'); fs.mkdirSync(rounds, { recursive: true })
if (round > 0) fs.writeFileSync(path.join(rounds, `round-${round}.md`), md.join('\n') + '\n')

// --gate: a ratchet for CI. Every persona must reach its goal and the friction score may not rise above budget.json.
if (process.argv.includes('--gate')) {
  const budget = JSON.parse(fs.readFileSync(path.join(path.dirname(new URL(import.meta.url).pathname), 'budget.json'), 'utf8'))
  const bad = summary.totals.reachedGoal < summary.totals.personas || summary.totals.score > (budget[group] ?? budget.score)
  console.log(`\nsim gate: score ${summary.totals.score} (budget ${budget[group] ?? budget.score}), goals ${summary.totals.reachedGoal}/${summary.totals.personas} -> ${bad ? 'FAIL' : 'ok'}`)
  process.exit(bad ? 1 : 0)
}
