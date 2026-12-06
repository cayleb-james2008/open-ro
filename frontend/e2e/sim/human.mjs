// human.mjs: acts on the real page like a person (types slowly, makes typos, reads before clicking,
// gives up when bored) and records what a person would run into. Findings are named, so rounds compare.
const sleep = ms => new Promise(r => setTimeout(r, ms))

// Words a 12-year-old would not know. Roblox's own vocabulary (Explorer, Luau, Studio) is allowed: players meet it everywhere else.
export const JARGON = ['Rojo', 'DataModel', 'MCP', 'Sober', 'Local Place', 'rbxlx', 'Antigravity', 'OPENRO_[A-Z_]+', 'endpoint', 'gateway',
  'headless', 'sandbox', 'checkpoint', 'swarm', 'API key', 'Base URL', 'localhost', '127\\.0\\.0\\.1', 'remote hosts', 'Embed', 'ProcessReceipt', 'monitor']
const JARGON_RE = new RegExp(`\\b(${JARGON.join('|')})\\b`, 'gi')

// Runs in the page: text a person can actually see right now, plus layout facts.
const SNAPSHOT = () => {
  // Painted, not just present: inside the window, and not hidden under a clipped or collapsed parent.
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el)
    if (!(r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth)) return false
    const x = Math.min(innerWidth - 1, Math.max(0, r.left + Math.min(r.width, 40) / 2)), y = Math.min(innerHeight - 1, Math.max(0, r.top + Math.min(r.height, 12) / 2))
    const top = document.elementFromPoint(x, y); return !!top && el.contains(top) }
  const texts = [], chrome = []
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  for (let n; (n = w.nextNode());) { const t = n.textContent.trim(); if (t && n.parentElement && !/^(SCRIPT|STYLE)$/.test(n.parentElement.tagName) && vis(n.parentElement)) { texts.push(t); if (!n.parentElement.closest('#thread')) chrome.push(t) } }
  const ctl = [...document.querySelectorAll('button,a[href],[role=button],input,textarea,select')].filter(vis)
  const small = ctl.map(e => ({ r: e.getBoundingClientRect(), l: (e.getAttribute('aria-label') || e.textContent || e.placeholder || '').trim().slice(0, 40) })).filter(x => x.r.width < 44 || x.r.height < 44)
  const composer = document.querySelector('#composer-input')
  const cr = composer?.getBoundingClientRect()
  const modal = document.querySelector('[role=dialog][open], [role=dialog]')
  return {
    text: texts.join(' \n'), chromeWords: chrome.join(' ').split(/\s+/).length, controls: ctl.length, small: small.length, smallSample: small.slice(0, 4).map(x => x.l),
    overflowX: document.scrollingElement.scrollWidth > innerWidth + 1,
    composerInFold: !!cr && cr.top >= 0 && cr.bottom <= innerHeight,
    modal: !!modal && vis(modal),
    alerts: [...document.querySelectorAll('.banner,[data-banner],[data-status-banner]')].filter(vis).map(e => e.textContent.trim().slice(0, 120)),
  }
}

export class Human {
  constructor(page, persona, outDir) {
    Object.assign(this, { persona, outDir, t0: Date.now(), log: [], findings: [], clicks: 0, keys: 0, errors: [], blocked: [] })
    this.adopt(page)
  }
  adopt(page) {
    this.page = page
    page.on('pageerror', e => this.errors.push('page: ' + String(e).slice(0, 160)))
    page.on('console', m => { if (m.type() === 'error') this.errors.push('console: ' + m.text().slice(0, 160)) })
    page.on('response', r => { if (r.status() >= 400 && !/favicon/.test(r.url())) this.errors.push(`http ${r.status()} ${new URL(r.url()).pathname}`) })
    // Never reach Studio, a Roblox window or the plugin from a sandbox: these controls start or stop real programs.
    page.route(/\/api\/(studio\/(embed|plugin|launch-and-continue|mcp|input)|projects\/[^/]+\/playtest\/sober)/, route => {
      if (route.request().method() === 'GET') return route.continue()
      this.blocked.push(new URL(route.request().url()).pathname); route.abort()
    })
  }
  t() { return Date.now() - this.t0 }
  ev(kind, detail = '') { this.log.push({ t: this.t(), kind, detail }); return this.t() }
  // A finding is one named thing that hurt this person. Same id across personas and rounds.
  hit(id, severity, detail = '') { if (!this.findings.some(f => f.id === id)) this.findings.push({ id, severity, detail, t: this.t() }) }

  async look(screen) {
    const s = await this.page.evaluate(SNAPSHOT)
    const jargon = [...new Set((s.text.match(JARGON_RE) || []).map(x => x.toLowerCase()))]
    for (const j of jargon) this.hit(`jargon:${j}`, 1, `on "${screen}"`)
    if (s.overflowX) this.hit('layout:sideways-scroll', 3, screen)
    if (this.persona.touch && s.small > 3) this.hit('touch:small-targets', 2, `${s.small} on "${screen}": ${s.smallSample.join(' | ')}`)
    if (!s.composerInFold && !s.modal) this.hit('layout:no-message-box-in-view', 3, screen)
    // The screen must agree with the server: a "chat is off" bar while chat works is a lie the person has to work around.
    if (/Chat is off/i.test(s.text) && !s.modal && await this.page.evaluate(() => fetch('/api/status').then(r => r.json()).then(j => j.model_configured).catch(() => false)))
      this.hit('stale:chat-off-bar-after-setup', 4, `on "${screen}": bar says chat is off but the app has an AI`)
    const wc = s.text.split(/\s+/).length
    // What a beginner sees: every word on screen, chat included. A screen past 220 words is a wall.
    if (wc > 220 && !s.modal) this.hit('clutter:wall-of-text', 2, `${wc} words on "${screen}"`)
    this.ev('look', `${screen} (${wc} words, ${s.controls} controls)`)
    return s
  }
  async shot(name) { await this.page.screenshot({ path: `${this.outDir}/${name}.png` }).catch(() => {}) }
  async type(sel, text, { typoRate = this.persona.typoRate ?? 0, msPerKey = this.persona.msPerKey ?? 60, replace = false } = {}) {
    const loc = typeof sel === 'string' ? this.page.locator(sel) : sel
    await loc.click(); this.clicks++
    if (replace) await this.page.keyboard.press('Control+A')   // people select what is already in a box before typing over it
    for (const ch of text) {
      if (typoRate && Math.random() < typoRate && /[a-z]/.test(ch)) { await this.page.keyboard.type('qwertyuiop'[Math.floor(Math.random() * 10)]); await this.page.keyboard.press('Backspace') }
      await this.page.keyboard.type(ch); this.keys++
      await sleep(msPerKey * (0.5 + Math.random()))
    }
  }
  async click(target, label) {
    const loc = typeof target === 'string' ? this.page.locator(target).first() : target
    await loc.click({ timeout: 8000 }); this.clicks++; this.ev('click', label || String(target).slice(0, 50))
  }
  // Waits like a person: gives up after the persona's patience and says so.
  async until(fn, label, patienceMs = this.persona.patienceMs ?? 20000) {
    const start = Date.now()
    while (Date.now() - start < patienceMs) { if (await fn().catch(() => false)) { this.ev('ok', label); return true }; await sleep(250) }
    this.ev('gave-up', label); return false
  }
  async think(ms) { await sleep(ms) }
}
