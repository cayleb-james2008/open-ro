// sandbox.mjs: one isolated, first-run OpenRO per persona. Own ports (18975-18999, never the live 18960),
// own data and HOME, no Studio command, no plugin, no model keys. Stops only the PIDs it started.
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import net from 'node:net'
import path from 'node:path'
import { E2E, ROOT, OUT } from '../fixture.mjs'

const BIN = path.join(process.env.CARGO_TARGET_DIR || path.join(ROOT, 'target'), 'debug/openro-rs')
const free = port => new Promise(res => { const s = net.createServer(); s.once('error', () => res(false)); s.listen(port, '127.0.0.1', () => s.close(() => res(true))) })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function pick(taken) { for (let p = 18975; p < 19000; p++) if (!taken.includes(p) && await free(p)) return p; throw new Error('no free sandbox port') }

export async function sandbox(name, { modelDelayMs = 0, requireKey = '', appEnv = {}, replies, seed } = {}) {
  const dir = path.join(OUT, 'sim', name)
  fs.rmSync(dir, { recursive: true, force: true })
  for (const d of ['home', 'tmp', 'data']) fs.mkdirSync(path.join(dir, d), { recursive: true })
  seed?.(path.join(dir, 'data'))   // lets a persona arrive with an existing history
  const app = await pick([]), stub = await pick([app])
  // A real user's machine has no AI command-line tools. Mirror /usr/bin minus the ones this computer has installed.
  const bin = path.join(dir, 'bin'); fs.mkdirSync(bin)
  for (const f of fs.readdirSync('/usr/bin')) if (!/^(agy|antigravity|opencode|claude|codex|gemini|omarchy-.*agy.*)$/.test(f)) try { fs.symlinkSync('/usr/bin/' + f, path.join(bin, f)) } catch {}
  const env = { PATH: bin, HOME: path.join(dir, 'home'), TMPDIR: path.join(dir, 'tmp'), TZ: 'UTC', LANG: 'C.UTF-8' }
  const pids = []
  const run = (cmd, args, extra, log) => {
    const fd = fs.openSync(path.join(dir, log), 'w')
    const c = spawn(cmd, args, { cwd: ROOT, env: { ...env, ...extra }, detached: true, stdio: ['ignore', fd, fd] })
    fs.closeSync(fd); c.unref(); pids.push(c.pid)
  }
  fs.writeFileSync(path.join(dir, 'replies.json'), JSON.stringify(replies || ['{"done":true,"summary":"Stub reply: done."}']))
  run(process.execPath, [path.join(E2E, 'fixtures/stub-model.mjs'), String(stub), path.join(dir, 'replies.json')], { STUB_DELAY_MS: String(modelDelayMs), STUB_REQUIRE_KEY: requireKey }, 'stub.log')
  run(BIN, [], { OPENRO_PORT: String(app), OPENRO_DATA_DIR: path.join(dir, 'data'), OPENRO_NO_AUTO_MODEL: '1', OPENRO_UPDATE_MODE: 'off', ...(typeof appEnv === 'function' ? appEnv({ stub, dir }) : appEnv) }, 'app.log')
  const base = `http://127.0.0.1:${app}/`
  for (let i = 0; i < 60 && !await fetch(base + 'api/status').then(r => r.ok, () => false); i++) await sleep(250)
  const stop = async () => { for (const pid of pids) try { process.kill(-pid, 'SIGTERM') } catch {} ; await sleep(300) }
  return { base, stubUrl: `http://127.0.0.1:${stub}/v1`, dir, stop }
}
