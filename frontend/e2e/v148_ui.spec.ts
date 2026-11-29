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
    if (await button.count()) { await button.click(); break; }
  }
  await target.waitFor({ state: "visible", timeout: 15000 });
  return target;
}

describe("v1.48 sidebar-friendly shell components", () => {
  test("model picker renders connected badge and defaults reasoning effort to high", async () => {
    const page = await openPage();
    try {
      const picker = await panel(page, "v148-zengo-model-picker", ["Settings", "Studio"]);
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

  test("place-id analyzer exposes a labeled form and validates local input", async () => {
    const page = await openPage();
    try {
      const analyzer = await panel(page, "v148-place-id-analyzer", ["Assets", "Studio"]);
      const input = analyzer.getByRole("textbox", { name: "Roblox game link or Place ID" });
      await input.waitFor({ state: "visible" });
      assert.equal(await input.getAttribute("aria-invalid"), "false");
      await input.fill("not-a-place");
      await analyzer.getByRole("button", { name: "Resolve place" }).click();
      assert.match(await analyzer.getByRole("alert").innerText(), /numeric Place ID/);
      assert.deepEqual(consoleErrors, []);
    } finally {
      await page.close();
    }
  });

  test("Roblox Ads live submit is disabled and shows the fail-closed notice", async () => {
    const page = await openPage();
    try {
      const ads = await panel(page, "v148-roblox-ads", ["Growth", "Ads"]);
      const submit = ads.getByTestId("v148-ads-live-submit");
      await submit.waitFor({ state: "visible" });
      assert.equal(await submit.isDisabled(), true);
      assert.match(await submit.innerText(), /Submit live campaign/);
      assert.match(
        await ads.getByText("Draft only — spend requires explicit owner approval").innerText(),
        /explicit owner approval/,
      );
      assert.deepEqual(consoleErrors, []);
    } finally {
      await page.close();
    }
  });

  test("LiveOps public promotion is disabled pending owner approval", async () => {
    const page = await openPage();
    try {
      const ops = await panel(page, "v148-live-ops", ["Ship"]);
      const promote = ops.getByTestId("v148-liveops-public-promote");
      await promote.waitFor({ state: "visible" });
      assert.equal(await promote.isDisabled(), true);
      assert.match(
        await ops.getByText("Private staging only — public promotion requires explicit owner approval").innerText(),
        /requires explicit owner approval/,
      );
      assert.deepEqual(consoleErrors, []);
    } finally {
      await page.close();
    }
  });
});
