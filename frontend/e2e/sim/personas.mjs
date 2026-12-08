// personas.mjs: who is using OpenRO, on what, and what they try. Each run() drives the real UI through Human.
// No persona touches Studio, Sober, Blender or the plugin: sandboxes have none and Human blocks those controls.
const PHONE = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 }
const LAPTOP = { viewport: { width: 1366, height: 768 } }
const TABLET = { viewport: { width: 768, height: 1024 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 }
const TINY = { viewport: { width: 320, height: 640 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 }
const SLOW = { latency: 400, down: 200 * 1024, up: 100 * 1024 } // about a poor 4G link, bytes per second

const ready = async h => { await h.page.waitForSelector('#composer-input', { timeout: 20000 }); await h.think(1200) }
const dialog = h => h.page.getByRole('dialog')

// The first-run card, the way a person with or without an AI account handles it.
async function firstRun(h, sb, { haveAI, key }) {
  await h.look('first screen')
  await h.shot('1-first-screen')
  const d = dialog(h)
  await h.until(() => d.count().then(n => n > 0), 'setup card shows', 6000)
  if (!await d.count()) return
  if (haveAI) {
    await h.click(d.getByText('Another AI'), 'pick Another AI')
    if (!await d.locator('input').first().isVisible()) await h.click(d.getByText('Using a different AI?'), 'enter an address')
    await h.type(d.locator('input').first(), sb.stubUrl, { typoRate: 0, replace: true })
    if (key) await h.type(d.locator('input[type=password]').first(), key, { typoRate: 0 })
    await h.click(d.getByRole('button', { name: 'Next' }), 'Next')
    await h.look('setup step 2'); await h.shot('2-setup-step-2')
    await h.click(d.getByRole('button', { name: /Start Building/ }), 'Start Building')
  } else {
    await h.click(d.getByRole('button', { name: 'Skip', exact: true }), 'Skip setup'); await h.think(900)   // the card fades out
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
// The design questions come first; a person who does not care just takes the suggestions.
const acceptQuestions = async h => {
  await h.until(() => h.page.getByRole('button', { name: 'Start Building' }).count().then(n => n > 0), 'questions appear', 10000)
  if (await h.page.getByRole('button', { name: 'Start Building' }).count()) { h.ev('approval', 'design questions'); await h.click(h.page.getByRole('button', { name: 'Start Building' }).first(), 'Start Building') }
}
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
  {
    id: 'wrong-key', who: 'has an AI account, pastes the wrong key, has to work out what went wrong and fix it', ...LAPTOP, msPerKey: 60, patienceMs: 20000, sandbox: { requireKey: 'sk-right' },
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true, key: 'sk-wrong' })
      await send(h, 'make a lava obby')
      await acceptQuestions(h)
      await h.until(() => h.page.locator('body').innerText().then(x => /refused the saved key|stopped on error/i.test(x)), 'an error appears', 20000)
      await h.look('after the wrong key'); await h.shot('4-error')
      const thread = await h.page.locator('body').innerText()
      if (/Incorrect API key|invalid_api_key|invalid_request_error|\b401\b/.test(thread)) h.hit('errors:raw-provider-error-shown', 4, 'the thread shows the provider\'s own error text')
      if (!/key/i.test(thread)) h.hit('errors:does-not-say-the-key-is-the-problem', 4, 'nothing in the thread points at the key')
      // recovery: a person looks for Settings, retypes the key, tries again
      // the error itself offers a way in; a person takes it if it is there, else hunts for Settings
      const fix = h.page.getByRole('button', { name: 'Open Settings' })
      if (await fix.count()) await h.click(fix.first(), 'Open Settings (from the error)')
      else { h.hit('findability:error-offers-no-way-to-fix', 3, 'the error says to check Settings but has no button'); await h.click('button[aria-label="Settings"]', 'Settings') }
      await h.until(() => h.page.getByRole('dialog').count().then(n => n > 0), 'settings opens', 8000)
      const keyBox = h.page.getByLabel(/API Key|Your key/).first()
      await h.look('settings'); await h.shot('5-settings')
      if (!await keyBox.count()) { h.hit('findability:no-key-box-in-settings', 4, 'cannot find where to fix the key'); return }
      await h.type(keyBox, 'sk-right', { typoRate: 0, replace: true })
      await h.click(h.page.getByRole('button', { name: /Save/ }), 'Save & Apply')
      await h.think(1500)
      await h.page.keyboard.press('Escape')
      const again = h.page.getByRole('button', { name: 'Try again' })
      if (await again.count()) await h.click(again.first(), 'Try again')
      else { h.hit('findability:no-retry-after-fixing-the-key', 4, 'the key is fixed but nothing lets the team try again'); await send(h, 'make a lava obby') }
      await h.think(3000)
      h.goalReached = await h.until(() => h.page.locator('body').innerText().then(x => !/The team stopped/.test(x)), 'the team is going again', 15000)
      await h.shot('6-recovered')
    },
  },
  {
    id: 'slow-ai', who: 'AI takes 12 seconds to answer: does the screen show anything is happening?', ...LAPTOP, msPerKey: 50, patienceMs: 30000, sandbox: { modelDelayMs: 12000 },
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await send(h, 'make a lava obby')
      await acceptQuestions(h)
      // Feedback = something moving (a spinner, a progress bar, a "working" word) or the text itself changing.
      const sample = () => h.page.evaluate(() => ({ len: document.body.innerText.length, moving: document.querySelectorAll('[aria-busy=true],[role=progressbar],[role=status],.animate-spin,.animate-pulse,[class*=spin]').length + (/Working|Thinking|Building/.test(document.body.innerText) ? 1 : 0) }))
      await h.think(1500); const a = await sample(); await h.shot('4-waiting')
      await h.think(4000); const b2 = await sample()
      if (a.len === b2.len && !b2.moving) h.hit('stall:silent-wait-for-the-ai', 4, 'for 5 seconds after Send nothing on screen changed')
      h.goalReached = await h.until(() => h.page.locator('#thread').innerText().then(x => /Stub reply/.test(x)), 'answer arrives', 25000)
      h.ev('ok', 'answer arrives after the wait')
    },
  },
  {
    id: 'keyboard-only', who: 'uses only the keyboard (and a screen reader): can they get to the message box and hear what each thing is?', ...LAPTOP, patienceMs: 15000,
    async run(h, sb) {
      await ready(h); await h.page.keyboard.press('Escape'); await h.think(500)   // closes the setup card like anyone would
      let reached = 0
      const names = []
      // The first Tab should offer a skip link that drops the person in the message box.
      await h.page.keyboard.press('Tab')
      const skip = await h.page.evaluate(() => document.activeElement?.textContent?.trim() || '')
      if (/skip/i.test(skip)) { await h.page.keyboard.press('Enter'); await h.think(300)
        if (await h.page.evaluate(() => document.activeElement?.id === 'composer-input')) reached = 1
        else h.hit('a11y:skip-link-does-not-reach-message-box', 4, `"${skip}" did not move focus to the message box`) }
      else h.hit('a11y:no-skip-link', 3, 'first Tab does not offer a skip link')
      await h.page.keyboard.press('Shift+Tab')
      for (let i = 1; i <= 30; i++) {
        await h.page.keyboard.press('Tab')
        const f = await h.page.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null
          const r = e.getBoundingClientRect(); const cs = getComputedStyle(e)
          const name = (e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') && document.getElementById(e.getAttribute('aria-labelledby'))?.textContent || e.textContent || e.getAttribute('placeholder') || e.getAttribute('title') || '').trim()
          return { id: e.id, tag: e.tagName, name: name.slice(0, 40), ring: cs.outlineStyle !== 'none' || cs.boxShadow !== 'none', visible: r.width > 0 && r.bottom > 0 && r.top < innerHeight } })
        if (!f) continue
        names.push(f.name)
        if (!f.name) h.hit('a11y:focus-lands-on-unnamed-control', 4, `Tab ${i}: <${f.tag.toLowerCase()}> has no name for a screen reader`)
        if (!f.visible) h.hit('a11y:focus-goes-off-screen', 3, `Tab ${i}: focus is not on screen`)
        if (!f.ring) h.hit('a11y:no-visible-focus-ring', 3, `Tab ${i}: "${f.name}" shows no focus ring`)
        if (f.id === 'composer-input' && !reached) reached = i
      }
      if (!reached) h.hit('a11y:message-box-not-reachable-by-keyboard', 5, 'Tab 30 times and never landed in the message box')
      else if (reached > 12) h.hit('a11y:message-box-far-by-keyboard', 2, `${reached} Tab presses to reach the message box`)
      h.ev('ok', `message box reached at Tab ${reached}`)
      h.goalReached = !!reached
      await h.look('keyboard tour')
    },
  },
  {
    id: 'tablet-parent', who: 'parent on a tablet: connects an AI, builds a starter, checks it plays', ...TABLET, touch: true, msPerKey: 90, patienceMs: 30000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await h.think(1500); await h.look('tablet home'); await h.shot('3-home')
      await h.click(starter(h), 'starter'); h.sentAt ??= h.t()
      h.goalReached = await h.until(() => playable(h), 'starter playable')
      await h.look('tablet after build'); await findPlay(h); await h.shot('4-built')
    },
  },
  {
    id: 'tiny-phone', who: 'old small phone (320 px wide), no AI account, picks a ready-made game', ...TINY, touch: true, network: SLOW, msPerKey: 120, patienceMs: 45000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await h.look('tiny home'); await h.shot('3-home')
      const s = starter(h)
      if (!await s.count()) h.hit('phone:no-starters-in-view', 3, 'no ready-made game to tap')
      else { await s.scrollIntoViewIfNeeded().catch(() => {}); await h.click(s, 'starter'); h.sentAt ??= h.t() }
      h.goalReached = await h.until(() => playable(h), 'starter playable')
      await h.look('tiny after build'); await findPlay(h); await h.shot('4-built')
    },
  },
  {
    id: 'reload-mid-build', who: 'taps a ready-made game, then reloads the page a moment later', ...LAPTOP, msPerKey: 40, patienceMs: 30000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await h.click(starter(h), 'starter'); h.sentAt ??= h.t()
      await h.think(400); await h.page.reload(); await ready(h); h.ev('reload', 'mid-build')
      h.goalReached = await h.until(() => playable(h), 'playable after the reload', 25000)
      if (!h.goalReached) {
        const body = await h.page.locator('body').innerText()
        h.hit(/error|failed|could not/i.test(body) ? 'recover:reload-mid-build-shows-error' : 'recover:reload-mid-build-leaves-nothing', 4, 'the game did not show up after a reload during the build')
      }
      await h.look('after reload'); await h.shot('4-after-reload')
    },
  },
]

export { PHONE, LAPTOP, TINY, SLOW, ready, firstRun, send, starter, acceptQuestions, playable, findPlay, dialog }
