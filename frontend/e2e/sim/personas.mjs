// personas.mjs: who is using OpenRO, on what, and what they try. Each run() drives the real UI through Human.
// No persona touches Studio, Sober, Blender or the plugin: sandboxes have none and Human blocks those controls.
const PHONE = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 }
const LAPTOP = { viewport: { width: 1366, height: 768 } }
const SLOW = { latency: 400, down: 200 * 1024, up: 100 * 1024 } // about a poor 4G link, bytes per second

const ready = async h => { await h.page.waitForSelector('#composer-input', { timeout: 20000 }); await h.think(1200) }
const dialog = h => h.page.getByRole('dialog')

// The first-run card, the way a person with or without an AI account handles it.
async function firstRun(h, sb, { haveAI }) {
  await h.look('first screen')
  await h.shot('1-first-screen')
  const d = dialog(h)
  await h.until(() => d.count().then(n => n > 0), 'setup card shows', 6000)
  if (!await d.count()) return
  if (haveAI) {
    await h.click(d.getByText('Another AI'), 'pick Another AI')
    await h.type(d.locator('input').first(), sb.stubUrl, { typoRate: 0, replace: true })
    await h.click(d.getByRole('button', { name: 'Next' }), 'Next')
    await h.look('setup step 2'); await h.shot('2-setup-step-2')
    await h.click(d.getByRole('button', { name: /Start Building/ }), 'Start Building')
  } else {
    await h.click(d.getByRole('button', { name: 'Skip', exact: true }), 'Skip setup')
  }
}
// "Playable" = the Playtest control turns on after a build.
// "Built" = the thread says the game was built and the check passed. Then the person must be able to find Play without hunting.
const playable = h => h.page.locator('#thread').innerText().then(x => /Playtest passed/.test(x)).catch(() => false)
async function findPlay(h) {
  const play = h.page.locator('button, a, [role=button]').filter({ hasText: /^\s*(Play|Play game|Try it)\s*$/ })
  const seen = await play.evaluateAll(els => els.some(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.bottom > 0 && r.top < innerHeight }))
  if (!seen) h.hit('findability:no-play-button-after-build', 4, 'built a game, no Play button on screen')
}
const starter = h => h.page.locator('button[aria-label^="Build "]').first()
const send = async (h, text) => {
  await h.type('#composer-input', text)
  h.ev('send', text.slice(0, 40)); h.sentAt ??= h.t()
  await h.click('button[aria-label="Send"]', 'Send')
}

export const PERSONAS = [
  {
    id: 'beginner-12', who: '12-year-old, first time, no AI account, vague idea with typos', ...LAPTOP, typoRate: 0.06, msPerKey: 140, patienceMs: 45000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await h.look('home after skipping'); await h.shot('3-home')
      await send(h, 'i wnat a game wher u jump on lava and dont die')
      await h.think(2500); await h.look('after first message'); await h.shot('4-after-message')
      if (await h.until(() => h.page.locator('[data-clarify-card]').count().then(n => n > 0), 'questions appear', 8000)) h.ev('approval', 'design questions')
      const go = h.page.getByRole('button', { name: 'Start Building' })
      const hadGo = await go.count()
      if (hadGo) await h.click(go.first(), 'Start Building (accepts the defaults)')
      let ok = hadGo ? await h.until(() => playable(h), 'something playable', 15000) : false
      if (!ok && hadGo) h.hit('stall:build-never-starts', 5, 'pressed Start Building, the team stayed queued and nothing said why')
      if (!ok) {                                   // nothing happened: a kid pokes around for another way in
        h.ev('fallback', 'looks for another way: Starters')
        await h.click(h.page.getByRole('button', { name: 'Starters' }).first(), 'Starters')
        await h.until(() => starter(h).count().then(n => n > 0), 'starters load', 8000)
        if (await starter(h).count()) { await h.click(starter(h), 'starter'); ok = await h.until(() => playable(h), 'starter playable') }
      }
      h.goalReached = ok
      await h.shot('5-end')
    },
  },
  {
    id: 'teen-anime', who: 'teen with an AI account, wants a trending "X for Anime" game', ...LAPTOP, typoRate: 0.02, msPerKey: 70, patienceMs: 30000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await send(h, 'make crush a rock for anime')
      h.goalReached = await h.until(() => h.page.locator('#thread').innerText().then(x => /OpenRO\s/.test(x)), 'first reply', 20000)
      await h.look('first reply'); await h.shot('4-reply')
      if (await h.page.locator('[data-clarify-card]').count()) h.ev('approval', 'design questions')
    },
  },
  {
    id: 'parent', who: 'parent on a laptop helping a kid, picks a ready-made game and wants to share it', ...LAPTOP, msPerKey: 90, patienceMs: 30000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await h.think(3000)
      await h.click(starter(h), 'starter'); h.sentAt ??= h.t()
      h.goalReached = await h.until(() => playable(h), 'starter playable')
      await h.look('after starter'); await findPlay(h); await h.shot('4-built')
      const ship = h.page.getByRole('tab', { name: 'Ship' }).or(h.page.getByRole('button', { name: 'Ship' })).first()
      if (await ship.count()) { await h.click(ship, 'Ship tab'); await h.think(1500); await h.look('Ship tab'); await h.shot('5-ship') }
      else h.hit('findability:no-share-path', 3, 'no Ship control visible')
    },
  },
  {
    id: 'returning', who: 'came back the next day to fix something in yesterday\'s game', ...LAPTOP, msPerKey: 60, patienceMs: 25000, sessions: 2,
    async run(h, sb, { reopen }) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await h.click(starter(h), 'starter (day 1)'); await h.until(() => playable(h), 'day-1 playable')
      const page2 = await reopen()          // new browser context, same server: tomorrow
      h.adopt(page2); h.ev('return', 'next day, new browser')
      await h.page.waitForSelector('#composer-input', { timeout: 20000 })
      await h.look('return screen'); await h.shot('6-return')
      const t = h.t(); h.sentAt = null
      const sees = await h.until(() => h.page.locator('#thread, [data-chat-list], nav').first().innerText().then(x => /obby|lava|coin|round|chat/i.test(x)), 'yesterday visible', 6000)
      if (!sees) h.hit('returning:yesterday-not-visible', 4, 'previous game/chat not on the first screen')
      await send(h, 'the jump is too low, make it higher')
      h.ev('time-to-resume', String(h.t() - t))
      h.goalReached = await h.until(() => h.page.locator('#thread').innerText().then(x => /OpenRO\s/.test(x)), 'reply appears', 20000)
      await h.shot('7-after-fix')
    },
  },
  {
    id: 'impatient', who: 'impatient user: double-sends, reloads mid-build, closes the tab and comes back', ...LAPTOP, msPerKey: 25, patienceMs: 12000,
    async run(h, sb, { reopen }) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await h.type('#composer-input', 'build me a boss fight arena', { msPerKey: 20 })
      h.sentAt ??= h.t()
      await h.page.keyboard.press('Enter'); await h.page.keyboard.press('Enter') // double-send
      await h.think(700)
      const dup = await h.page.locator('#thread').innerText().then(x => (x.match(/boss fight arena/g) || []).length)
      if (dup > 2) h.hit('impatient:double-send-duplicates', 3, `message appears ${dup} times`)
      await h.page.reload(); await ready(h)                  // reload mid-build
      const kept = await h.page.locator('#thread').innerText().then(x => /boss fight arena/.test(x)).catch(() => false)
      if (!kept) h.hit('impatient:reload-loses-work', 4, 'message gone after reload')
      await h.page.close(); h.adopt(await reopen()); h.ev('return', 'closed tab, reopened')   // closes the tab, comes back
      await h.page.waitForSelector('#composer-input', { timeout: 20000 })
      const back = await h.page.locator('body').innerText().then(x => /boss fight arena/i.test(x))
      if (!back) h.hit('impatient:reopen-loses-work', 4, 'the build is not visible after reopening')
      await h.look('after reopen'); await h.shot('5-reopen')
      h.goalReached = kept && back
    },
  },
  {
    id: 'phone-only', who: 'phone-only user on a slow connection, no AI account', ...PHONE, touch: true, network: SLOW, typoRate: 0.04, msPerKey: 110, patienceMs: 40000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await h.look('phone home'); await h.shot('3-home')
      const s = starter(h)
      if (!await s.count()) h.hit('phone:no-starters-in-view', 3, 'no ready-made game to tap on a phone')
      else { await s.scrollIntoViewIfNeeded().catch(() => {}); await h.click(s, 'starter'); h.sentAt ??= h.t() }
      h.goalReached = await h.until(() => playable(h), 'starter playable')
      await h.look('phone after build'); await findPlay(h); await h.shot('4-built')
    },
  },
]
