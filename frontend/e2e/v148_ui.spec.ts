// v1.48.0 shell components — Playwright smoke checks (playwright-core, no network).
// Existing convention lives in frontend/e2e (there is no frontend/tests directory and no
// @playwright/test dependency), so this spec uses node:test + playwright-core.
//
// Integration hooks expected from the lead: mount the four components in the shell with
// redacted fixture props (Zengo status.connected = true) and keep these data-testid values:
//   v148-zengo-model-picker, v148-place-id-analyzer, v148-roblox-ads, v148-live-ops
// Run against an already-running loopback instance: V148_BASE_URL=http://127.0.0.1:PORT/ ...
// No credentials, keys, tokens or external requests are used.
import { after, before, describe, test } from "node:test";
import assert from "node:assert/strict";
import { BASE, launch } from "./fixture.mjs";

const base = process.env.V148_BASE_URL || BASE;
let browser: any;
const consoleErrors: string[] = [];

before(async () => {
  if (!base) throw new Error("Set V148_BASE_URL to a running loopback instance before running this spec.");
  browser = await launch();
});

after(async () => {
  await browser?.close();
});

async function openPage(viewport = { width: 1280, height: 900 }) {
  const page = await browser.newPage({ viewport });
  consoleErrors.length = 0;
  page.on("console", (message: any) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("pageerror", (error: Error) => consoleErrors.push(error.message));
  await page.goto(base, { waitUntil: "domcontentloaded" });
  return page;
}

async function panel(page: any, testid: string, tabNames: readonly string[]) {
  const target = page.getByTestId(testid);
  if (await target.count()) return target;
  for (const name of tabNames) {
    const button = page.getByRole("button", { name, exact: true }).first();
    if (await button.count()) await button.click();
  }
  await target.waitFor({ state: "visible", timeout: 15000 });
  return target;
}

describe("v1.48 sidebar-friendly shell components", () => {
  test("model picker renders connected badge and defaults reasoning effort to high", async () => {
    const page = await openPage();
    try {
      const picker = await panel(page, "v148-zengo-model-picker", ["Model and reasoning effort"]);
      const badge = picker.getByTestId("v148-connection-badge");
      await badge.waitFor({ state: "visible" });
      assert.match(await badge.innerText(), /Connected/);
      const high = picker.getByRole("radio", { name: "High" });
      assert.equal(await high.isChecked(), true, "High effort must be the default");
      assert.equal(await picker.getByText("hy4-flash-free").count() > 0, true);
      assert.deepEqual(consoleErrors, []);
    } finally {
      await page.close();
    }
  });

  test("assets gallery renders visual review surface without console errors", async () => {
    const page = await openPage();
    try {
      await page.getByRole("button", { name: "Assets", exact: true }).first().click();
      const gallery = page.locator("[data-assets-gallery]").first();
      await gallery.waitFor({ state: "visible", timeout: 15000 });
      await gallery.getByRole("button", { name: "Generate missing assets" }).waitFor({ state: "visible" });
      assert.deepEqual(consoleErrors, []);
    } finally {
      await page.close();
    }
  });

  test("ship readiness keeps public promotion & spend fail-closed and provides one-click swarm intents", async () => {
    const page = await openPage();
    try {
      await page.getByRole("button", { name: "Ship", exact: true }).first().click();
      const readiness = page.locator("[data-ship-readiness]").first();
      await readiness.waitFor({ state: "visible", timeout: 15000 });
      assert.match(await readiness.innerText(), /Private: only you can see it/);
      assert.match(await readiness.innerText(), /No money spent without your OK/);
      assert.match(await readiness.innerText(), /Not shared publicly/);
      await readiness.getByRole("button", { name: "Ask the team to run QA" }).waitFor({ state: "visible" });
      assert.deepEqual(consoleErrors, []);
    } finally {
      await page.close();
    }
  });
});
