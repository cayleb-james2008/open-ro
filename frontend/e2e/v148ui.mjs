// v148ui.mjs — run e2e/v148_ui.spec.ts against the fresh loopback instance check.mjs
// started, then repeat the four-panel smoke at ~900px sidebar width. Assertions live in
// the spec; this runner only supplies V148_BASE_URL and adds the narrow-width check.
import { E2E, BASE, launch } from './fixture.mjs'
import { execFileSync } from 'node:child_process'
import assert from 'node:assert/strict'

const base = process.env.V148_BASE_URL || BASE
if (!base) throw new Error('Set V148_BASE_URL or start the fixture before running v148ui.mjs')
console.log('\n== v148_ui.spec.ts on ' + base)
execFileSync(process.execPath, ['--test', E2E + '/v148_ui.spec.ts'], {
  stdio: 'inherit',
  env: { ...process.env, V148_BASE_URL: base },
})

const browser = await launch()
try {
  const page = await browser.newPage({ viewport: { width: 900, height: 844 } })
  const errors = []
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()) })
  page.on('pageerror', e => errors.push(e.message))
  await page.goto(base, { waitUntil: 'domcontentloaded' })
  const workbench = page.getByRole('button', { name: 'Agents', exact: true })
  if (await workbench.count()) await workbench.click()

  const visible = async id => {
    const target = page.getByTestId(id).first()
    await target.waitFor({ state: 'visible', timeout: 15000 })
    return target.isVisible()
  }
  const visibleSelector = async sel => {
    const target = page.locator(sel).first()
    await target.waitFor({ state: 'visible', timeout: 15000 })
    return target.isVisible()
  }
  const checks = []
  await page.getByRole('button', { name: 'Ship', exact: true }).first().click()
  checks.push(['ship-readiness @900px', await visibleSelector('[data-ship-readiness]')])
  await page.getByRole('button', { name: 'Assets', exact: true }).first().click()
  checks.push(['assets-gallery @900px', await visibleSelector('[data-assets-gallery]')])
  await page.getByRole('button', { name: 'Chat', exact: true }).first().click()
  await page.getByRole('button', { name: 'Model and reasoning effort' }).first().click()
  checks.push(['v148-zengo-model-picker @900px', await visible('v148-zengo-model-picker')])
  checks.push(['zero console errors @900px', errors.length === 0])

  for (const [name, ok] of checks) {
    console.log((ok ? 'ok   ' : 'FAIL ') + name)
    assert.equal(ok, true, name + (name.startsWith('zero') ? ': ' + JSON.stringify(errors) : ''))
  }
} finally {
  await browser.close()
}
