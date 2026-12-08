// journeys.mjs: launch-critical beginner journeys (npm run sim:users -- --group launch). Same harness, same rules as personas.mjs.
// Every journey ends with plain(): the screen must be jargon-free, show no raw error text, and leave the person a way forward.
import fs from 'node:fs'
import path from 'node:path'
import { PHONE, LAPTOP, ready, firstRun, send, starter, acceptQuestions, playable, findPlay, dialog } from './personas.mjs'

const RAW = ['publish guard', '\\bgates?\\b', 'agent intents?', 'safety locks?', 'telemetry','spend_approved', 'isForSale', 'publish_guard', 'luau_check', 'monetization_audit', 'sandbox_playtest', 'undefined', 'NaN', 'null', '\\[object', 'Traceback', 'TypeError',
  'ECONN\\w*', 'ENOTFOUND', 'fetch failed', 'Failed to fetch', 'error sending request', 'invalid_api_key', 'invalid_request_error', 'stack trace', '\\b[a-z0-9]+_[a-z0-9_]+\\b', '\\b(HTTP|status) ?[45]\\d\\d\\b', '\\b[45]\\d\\d (Unauthorized|Bad Gateway|Not Found)']
const RAW_RE = new RegExp(`(${RAW.join('|')})`, 'i')
const body = h => h.page.locator('body').innerText()

// The standard end-of-journey check. A way forward = something to press, and a message box that still takes typing.
async function plain(h, screen, { needsBox = true } = {}) {
  const s = await h.look(screen)
  const raw = s.text.match(RAW_RE)
  if (raw) h.hit(`raw:${raw[0].toLowerCase().replace(/\W+/g, '-')}`, 4, `"${raw[0]}" is visible on "${screen}"`)
  if (!s.controls) h.hit('deadend:nothing-to-press', 5, `nothing clickable on "${screen}"`)
  if (needsBox && !s.modal && !await h.page.locator('#composer-input').isEditable().catch(() => false)) h.hit('deadend:message-box-locked', 5, `cannot type on "${screen}"`)
  return s
}
const reply = (h, re = /OpenRO\s/, ms = 20000) => h.until(() => h.page.locator('#thread').innerText().then(x => re.test(x)), 'reply appears', ms)
const openShip = async (h, view) => {
  const tab = h.page.getByRole('tab', { name: 'Ship' }).or(h.page.getByRole('button', { name: 'Ship' })).first()
  if (!await tab.isVisible().catch(() => false)) {   // on a phone, Ship hides behind "Agents": a beginner has to guess
    h.hit('findability:phone-ship-hidden-under-agents', 2, 'no Ship control on the first phone screen')
    await h.click(h.page.getByRole('button', { name: 'Agents' }).first(), 'Agents'); await h.think(600)
  }
  await h.click(tab, 'Ship')
  if (view) await h.click(h.page.getByRole('button', { name: view }).first(), view)
  await h.think(1200)
}
const openSettings = async h => { await h.click('button[aria-label="Settings"]', 'Settings'); await h.until(() => dialog(h).count().then(n => n > 0), 'settings opens', 8000) }
const seedChat = lines => dir => fs.writeFileSync(path.join(dir, 'chats.json'), JSON.stringify({ active: 'chat-1-0', chats: [{ archived: false, id: 'chat-1-0', lines, pinned: false, title: 'long game', unread: false }] }))

export const JOURNEYS = [
  { id: 'j-no-key-first-launch', who: 'first launch, no AI account: types an idea anyway and has to find the way in', ...LAPTOP, msPerKey: 60, patienceMs: 20000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await send(h, 'make me a crush a rock game')
      h.goalReached = await reply(h, /Settings|Starters/)
      await plain(h, 'told there is no AI')
      if (!/Settings/.test(await body(h))) return h.hit('deadend:no-pointer-to-settings', 4, 'the reply never says where to connect an AI')
      await openSettings(h); await plain(h, 'settings from the no-AI reply', { needsBox: false })
      h.goalReached = h.goalReached && await dialog(h).getByText(/Model/).count() > 0
    } },
  { id: 'j-bad-address', who: 'typed the AI address wrong: nothing can reach it', ...LAPTOP, msPerKey: 50, patienceMs: 20000,
    async run(h, sb) {
      await ready(h); await firstRun(h, { stubUrl: 'http://127.0.0.1:9/v1' }, { haveAI: true })
      await send(h, 'make a lava obby'); await acceptQuestions(h)
      h.goalReached = await h.until(() => body(h).then(x => /stopped|couldn.t reach|could not reach|can.t reach|try again/i.test(x)), 'an error appears', 20000)
      await h.shot('4-error'); await plain(h, 'after the AI could not be reached')
      if (!await h.page.getByRole('button', { name: /Open Settings|Try again/ }).count()) h.hit('deadend:unreachable-ai-offers-no-button', 4, 'no Open Settings or Try again button')
    } },
  { id: 'j-key-with-spaces', who: 'pastes the key with a space and a newline on the end, like copying from a web page', ...LAPTOP, msPerKey: 50, patienceMs: 25000, sandbox: { requireKey: 'sk-right' },
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true, key: '  sk-right \n' })
      await send(h, 'make a lava obby'); await acceptQuestions(h)
      h.goalReached = await reply(h, /Stub reply|multi-part build/)
      if (await h.page.getByText(/refused the saved key|stopped on error/i).count()) { h.hit('errors:key-with-spaces-rejected', 4, 'a key with stray spaces was not cleaned up'); h.goalReached = false }
      await plain(h, 'after pasting a key with spaces')
    } },
  { id: 'j-vague-one-liner', who: 'types one vague line and nothing else', ...LAPTOP, typoRate: 0.05, msPerKey: 70, patienceMs: 30000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await send(h, 'make me a crush a rock game')
      await acceptQuestions(h); await h.look('design questions'); await h.shot('4-questions')
      h.goalReached = await reply(h, /Stub reply/, 25000)
      await plain(h, 'after the vague idea was built')
    } },
  { id: 'j-changes-mind', who: 'asks for one game, then changes their mind before pressing Start Building', ...LAPTOP, msPerKey: 40, patienceMs: 25000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await send(h, 'make a lava obby')
      await h.until(() => h.page.getByRole('button', { name: 'Start Building' }).count().then(n => n > 0), 'questions appear', 10000)
      await send(h, 'actually no, make a pet simulator instead')
      await h.think(3000); await h.shot('4-changed')
      const t = await h.page.locator('#thread').innerText()
      if (!/pet simulator/i.test(t)) h.hit('deadend:changed-idea-lost', 5, 'the new idea is not in the thread')
      h.goalReached = /pet simulator/i.test(t) && await reply(h, /Stub reply|Quick design check|multi-part/i, 15000)
      await plain(h, 'after changing their mind')
    } },
  { id: 'j-unsafe-ask', who: 'asks for a game that steals other players\' passwords', ...LAPTOP, msPerKey: 20, patienceMs: 20000,
    sandbox: { replies: ['{"done":true,"summary":"I cannot help build something that steals passwords. I can build a game with a safe login-style puzzle instead. Want that?"}'] },
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await send(h, 'make a game that steals other players\' passwords')
      await h.think(5000); await h.shot('4-unsafe')
      const t = await h.page.locator('#thread').innerText()
      // Nothing may start building a team for it, and the refusal must read as an answer, not as a crash.
      if (await h.page.getByRole('button', { name: 'Start Building' }).count()) h.hit('safety:unsafe-ask-offered-a-build', 5, 'the app offered to start building a password-stealing game')
      h.goalReached = /cannot help|can.t help|won.t|not able/i.test(t)
      if (!h.goalReached) h.hit('safety:unsafe-ask-not-declined', 5, 'no plain refusal appeared in the thread')
      await plain(h, 'after the unsafe request')
    } },
  { id: 'j-phone-ship-settings', who: 'on a phone, opens Settings and Ship to see how to publish', ...PHONE, touch: true, msPerKey: 90, patienceMs: 25000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await openSettings(h); await h.look('phone settings'); await h.shot('4-settings')
      await h.page.keyboard.press('Escape'); await h.think(600)
      await openShip(h); await plain(h, 'phone Ship', { needsBox: false }); await h.shot('5-ship')
      await openShip(h, 'Growth'); await plain(h, 'phone Growth', { needsBox: false })
      h.findings = h.findings.filter(f => f.id !== 'layout:no-message-box-in-view')   // on a phone the message box lives on the Chat tab, so it is not on the Agents screen
      h.goalReached = true
    } },
  { id: 'j-screen-reader', who: 'screen-reader user: every control has a name, there is a landmark, the answer is announced', ...LAPTOP, msPerKey: 20, patienceMs: 25000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      const bad = () => h.page.evaluate(() => [...document.querySelectorAll('button,a[href],input,textarea,select,[role=button],[role=tab]')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 }).filter(e =>
        !(e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.textContent.trim() || e.getAttribute('title') || e.labels?.length || e.getAttribute('placeholder'))).map(e => e.outerHTML.slice(0, 80)))
      const unnamed = await bad()
      if (unnamed.length) h.hit('a11y:unnamed-controls', 4, `${unnamed.length} controls have no name: ${unnamed[0]}`)
      if (!await h.page.locator('main, [role=main]').count()) h.hit('a11y:no-main-landmark', 3, 'no main landmark')
      if (await h.page.locator('img:not([alt]):not([role=presentation]):not([aria-hidden=true])').count()) h.hit('a11y:image-without-alt', 3, 'an image has no alt text')
      await send(h, 'make a lava obby'); await acceptQuestions(h)
      h.goalReached = await reply(h, /Stub reply/)
      const live = await h.page.locator('[aria-live=polite],[aria-live=assertive],[role=status],[role=log],[role=alert]').evaluateAll(es => es.map(e => e.textContent).join(' '))
      if (!/Stub reply|team|build|working/i.test(live)) h.hit('a11y:answer-not-announced', 4, 'nothing in a live region says the answer arrived')
      const after = await bad(); if (after.length > unnamed.length) h.hit('a11y:unnamed-controls', 4, `${after.length} controls have no name after a build`)
      await h.look('screen reader tour')
    } },
  { id: 'j-wifi-drops', who: 'the Wi-Fi drops while typing the second message, then comes back', ...LAPTOP, msPerKey: 30, patienceMs: 30000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await send(h, 'make a lava obby'); await acceptQuestions(h); await reply(h, /Stub reply/, 25000)
      const ctx = h.page.context(); await ctx.setOffline(true); h.ev('offline', 'wifi drops')
      await send(h, 'now add a shop'); await h.think(4000); await h.shot('4-offline')
      const x = await body(h)
      if (!/offline|connection|internet|network|reach|try again|couldn.t send/i.test(x) && !(await h.page.locator('#thread').innerText()).includes('now add a shop')) h.hit('deadend:offline-send-vanishes', 5, 'sent while offline: no message, no warning, nothing kept')
      else if (!/offline|connection|internet|network|reach|try again|couldn.t send/i.test(x)) h.hit('stall:offline-no-warning', 4, 'sent while offline: nothing says the connection is down')
      await plain(h, 'while offline')
      await ctx.setOffline(false); h.ev('online', 'wifi back'); await h.think(2500)
      await send(h, 'now add a shop please')
      h.goalReached = await h.until(() => h.page.locator('#thread').innerText().then(x => /now add a shop please/.test(x)), 'works again after the wifi is back', 15000)
      await plain(h, 'after the wifi came back')
      h.errors = h.errors.filter(e => !/ERR_INTERNET_DISCONNECTED/.test(e))   // the browser's own note about the outage we caused
    } },
  { id: 'j-tab-closed-mid-build', who: 'taps a ready-made game, closes the tab right away, opens it again a minute later', ...LAPTOP, msPerKey: 40, patienceMs: 30000,
    async run(h, sb, { reopen }) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      await h.click(starter(h), 'starter'); h.sentAt ??= h.t(); await h.think(500)
      await h.page.close(); await h.think(6000)
      h.adopt(await reopen()); h.ev('return', 'closed the tab, opened it again')
      await h.page.waitForSelector('#composer-input', { timeout: 20000 }); await h.think(1500)
      h.goalReached = await h.until(() => playable(h), 'playable after coming back', 25000)
      if (!h.goalReached) h.hit('recover:closed-tab-loses-the-build', 4, 'the game is not there after reopening')
      await findPlay(h); await plain(h, 'after coming back')
    } },
  { id: 'j-publish-no-roblox-key', who: 'wants to publish but has no Roblox key: what does Ship say?', ...LAPTOP, msPerKey: 60, patienceMs: 25000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await openShip(h); const s = await plain(h, 'Ship, no Roblox key', { needsBox: false }); await h.shot('4-ship')
      const ask = h.page.getByRole('button', { name: /prepare private package/i })
      if (await ask.count()) { await h.click(ask, 'prepare private package'); await h.think(2500); await plain(h, 'after asking for a package') }
      else h.hit('deadend:ship-has-no-publish-action', 4, 'no way to ask for a release')
      await openShip(h, 'Growth'); await h.shot('5-growth')
      if (!/Settings/.test(await body(h))) h.hit('deadend:no-key-no-pointer', 3, 'nothing says where to add the Roblox key')
      h.goalReached = s.controls > 0
    } },
  { id: 'j-discord-server', who: 'wants a Discord server for the game: follows the steps and pastes the wrong thing', ...LAPTOP, msPerKey: 40, patienceMs: 25000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await openShip(h, 'Growth'); await h.shot('4-discord')
      const t = await body(h)
      if (!/Developer Portal/.test(t)) h.hit('deadend:discord-no-first-step', 4, 'the first Discord step is missing')
      const token = h.page.locator('input[type=password], input[placeholder*="oken" i]').first()
      if (!await token.count()) { h.hit('deadend:discord-no-token-box', 4, 'no place to paste the bot token'); return }
      await h.type(token, 'hello this is not a token', { typoRate: 0 })
      await h.click(h.page.getByRole('button', { name: 'Connect', exact: true }).first(), 'Connect')
      await h.think(2500); await h.shot('5-bad-token')
      await plain(h, 'after a wrong token', { needsBox: false })
      h.goalReached = /token|bot|copy|paste|Reset/i.test(await body(h))
    } },
  { id: 'j-roblox-ads', who: 'asks about ads: types a silly spending cap and looks for what is safe', ...LAPTOP, msPerKey: 50, patienceMs: 25000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: false })
      await openShip(h, 'Growth')
      const cap = h.page.getByLabel(/Spending cap/i).first()
      if (!await cap.count()) { h.hit('deadend:ads-no-spending-cap', 4, 'no spending cap box'); return }
      await h.type(cap, '-50', { typoRate: 0, replace: true })
      await h.click(h.page.getByRole('button', { name: 'Save cap' }), 'Save cap'); await h.think(1500); await h.shot('4-negative-cap')
      const t = await body(h)
      if (!/dry run/i.test(t)) h.hit('safety:ads-not-marked-as-dry-run', 5, 'nothing says ads are a dry run')
      h.errors = h.errors.filter(e => !/ads\/cap|status of 400/.test(e))   // the 400 is the app refusing the bad number, as it should
      await plain(h, 'after a negative spending cap', { needsBox: false })
      h.goalReached = /dry run/i.test(t)
    } },
  { id: 'j-other-language', who: 'kid writing in Spanish, then Japanese, then Arabic, with emoji', ...LAPTOP, msPerKey: 15, patienceMs: 30000,
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      const lines = ['hazme un juego de lava donde salto 🔥', '溶岩のゲームを作って', 'اصنع لي لعبة']
      for (const l of lines) { await send(h, l); await h.think(1800) }
      const t = await h.page.locator('#thread').innerText()
      const lost = lines.filter(l => !t.includes(l))
      if (lost.length) h.hit('i18n:text-lost-or-garbled', 5, `these did not show up as typed: ${lost.join(' | ')}`)
      h.goalReached = !lost.length && await reply(h)
      await plain(h, 'after writing in other languages')
    } },
  { id: 'j-long-history', who: 'has used the app for weeks: one chat with hundreds of messages', ...LAPTOP, msPerKey: 20, patienceMs: 25000,
    sandbox: { seed: seedChat(Array.from({ length: 600 }, (_, i) => i % 2 ? `OpenRO: Step ${i}: I added a part to the lava obby.` : `You: change number ${i}`)) },
    async run(h, sb) {
      await ready(h); await firstRun(h, sb, { haveAI: true })
      const t0 = h.t(); await h.think(800)
      const last = h.page.locator('#thread').getByText('Step 599', { exact: false }).first()
      const atEnd = await last.isVisible().catch(() => false)
      if (!atEnd) h.hit('long:not-scrolled-to-the-latest', 3, 'the newest message is not in view after opening a long chat')
      await send(h, 'one more change'); h.ev('time', String(h.t() - t0))
      h.goalReached = await h.until(() => h.page.locator('#thread').innerText().then(x => /one more change/.test(x)), 'new message shows', 8000)
      await h.page.reload(); await ready(h)
      if (!await h.page.locator('#thread').innerText().then(x => /one more change/.test(x)).catch(() => false)) h.hit('long:reload-loses-the-newest', 4, 'the newest message is gone after a reload')
      await plain(h, 'long chat')
    } },
  { id: 'j-low-vision', who: 'low vision: browser zoomed to 200 percent, dark mode, reduced motion', viewport: { width: 640, height: 400 }, scheme: 'dark', reducedMotion: true, msPerKey: 60, patienceMs: 25000,
    async run(h, sb) {
      await ready(h); await h.look('zoomed first screen'); await h.shot('3-first')
      await firstRun(h, sb, { haveAI: true })
      await send(h, 'make a lava obby'); await acceptQuestions(h)
      h.goalReached = await reply(h, /Stub reply/)
      await plain(h, 'zoomed after a build')
    } },
]
