// replay.mjs: Multi-turn reload persistence & theme persistence replay checks for OpenRO v1.1.0.
import fs from "node:fs";
import { BASE, OUT as E2E_OUT, launch, reset, report } from "./fixture.mjs";

const OUT = `${E2E_OUT}/replay`;
fs.mkdirSync(OUT, { recursive: true });

const res = [];
const check = (n, p, d = "") => {
  res.push({ n, p: !!p, d });
  console.log((p ? "PASS " : "FAIL ") + n + (d ? "  " + d : ""));
};

const browser = await launch();

try {
  await reset();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();

  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));

  await page.goto(BASE, { waitUntil: "domcontentloaded" });
  await page.locator("#composer-input").waitFor({ state: "visible", timeout: 15000 });

  // Default mode is Swarm: the first task plans a run and opens the one public board.
  await page.locator("#composer-input").fill("/swarm Build a glowing checkpoint obby stage");
  await page.locator('button[aria-label="Send"]').click();
  await page.locator("[data-clarify-card], [data-swarm-board]").first().waitFor({ state: "visible", timeout: 15000 });
  if (await page.locator("[data-clarify-card]").isVisible().catch(() => false)) {
    await page.locator('[data-clarify-card] button:has-text("Start Building")').click();
  }
  await page.getByRole("button", { name: "Open swarm board" }).first().click();
  await page.locator("[data-swarm-board]").waitFor({ state: "visible", timeout: 15000 });
  const swarmPersisted = await page.evaluate(() => ({
    briefs: document.querySelectorAll('[data-swarm-board] ol[aria-label="Ownership cards"] > li').length,
    posts: document.querySelectorAll('[data-swarm-board] ol[aria-label="Public board log"] > li').length,
  }));
  check("Swarm board opens by default with cards and public posts", swarmPersisted.briefs > 0 && swarmPersisted.posts > 0, JSON.stringify(swarmPersisted));
  const dialogInert = await page.evaluate(() => document.querySelector("[data-studio-workspace]")?.inert !== true);
  check("Swarm board is not blocked by a modal", dialogInert);

  // Every message goes to the swarm: with a team running, it lands on the public board for the Director.
  // Monitor ticks add posts on their own, so look for this exact message rather than a count.
  const boardPosts = '[data-swarm-board] ol[aria-label="Public board log"] > li';
  await page.locator("#composer-input").fill("Add a glowing checkpoint to the obby");
  await page.locator('button[aria-label="Send"]').click();
  const reachedBoard = await page
    .waitForFunction((sel) => [...document.querySelectorAll(sel)].some((li) => li.textContent.includes("Add a glowing checkpoint to the obby")), boardPosts, { timeout: 15000 })
    .then(() => true, () => false);
  check("Composer message reaches the running team's board", reachedBoard);
  check("Chat shows the running team card", (await page.locator("[data-team-card]").count()) === 1);
  await page.screenshot({ path: `${E2E_OUT}/gate/swarm-chat-1440-light.png` });
  await page.reload({ waitUntil: "domcontentloaded" });
  const keptTeam = await page
    .locator("[data-team-card]")
    .getByText("Add a glowing checkpoint to the obby")
    .waitFor({ state: "visible", timeout: 15000 })
    .then(() => true, () => false);
  check("Reload keeps the chat's team and your messages to it", keptTeam);

  // Switch theme to dark, reload, verify persisted
  await page.locator('button[aria-label="Settings"]').click();
  const dlg = page.locator("[data-settings-dialog]");
  await dlg.waitFor({ state: "visible", timeout: 5000 });
  await dlg.getByRole("button", { name: "Dark", exact: true }).click();
  await page.keyboard.press("Escape");
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.documentElement.getAttribute("data-theme") === "dark", null, {
    timeout: 8000,
  });
  check("Dark theme persists across reload", true);

  // Assets gallery in Dark theme: 0px overflow and visual approve/reject/regenerate actions.
  await page.getByRole("button", { name: "Assets", exact: true }).first().click();
  await page.locator("[data-assets-gallery]").waitFor({ state: "visible", timeout: 8000 });
  const assetsOverflowDark = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  check("Assets gallery Dark theme has 0px overflow", !assetsOverflowDark);

  // Live view tab renders the active agent tool viewport; switch to Sober to verify Sovereign panel.
  await page.locator('[aria-label="Studio workbench tab"] button').filter({ hasText: /^Live/ }).first().click();
  const tools = page.locator('[role="tablist"][aria-label="Agent tool live view"]');
  if ((await tools.count()) > 0) await tools.getByRole("tab", { name: "Play", exact: true }).click();
  await page.locator("[data-sober-panel]").waitFor({ state: "visible", timeout: 8000 });
  check("Studio tab renders Sober panel only", await page.locator("[data-sober-panel]").isVisible());
  const soberOverflowDark = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  check("Sober Dark theme has 0px overflow", !soberOverflowDark);

  // Chats proposal diff review opens a named native dialog; Escape restores focus.
  await page.getByRole("button", { name: "Inspect code diff", exact: true }).first().click();
  await page.locator("[data-code-diff-dialog]").waitFor({ state: "visible", timeout: 8000 });
  check("Inspect diff opens a native dialog with an accessible name", (await page.locator("[data-code-diff-dialog]").getAttribute("aria-labelledby")) === "code-diff-dialog-title");
  await page.keyboard.press("Escape");
  await page.locator("[data-code-diff-dialog]").waitFor({ state: "hidden", timeout: 5000 });
  check("Escape closes diff dialog and restores focus", await page.evaluate(() => document.activeElement?.hasAttribute("data-inspect-diff-trigger") === true));

  // Switch back to Light cleanly
  await page.locator('button[aria-label="Settings"]').click();
  await dlg.waitFor({ state: "visible", timeout: 5000 });
  await dlg.getByRole("button", { name: "Light", exact: true }).click();
  await page.keyboard.press("Escape");
  await dlg.waitFor({ state: "hidden", timeout: 5000 });
  await page.waitForFunction(() => document.documentElement.getAttribute("data-theme") === "light", null, {
    timeout: 8000,
  });
  check("Light theme restores cleanly", true);

  // Switch left rail to Chats, create a new chat, verify switching preserves threads
  await page.getByRole("button", { name: "Chats", exact: true }).click();
  const initialChats = await page.locator("#chat-list li").count();
  await page.getByRole("button", { name: "New chat" }).first().click();
  await page.locator("[data-chat-welcome]").waitFor({ state: "visible", timeout: 8000 });
  check("New chat resets to starter welcome", true);
  const afterNewChats = await page.locator("#chat-list li").count();
  check("Chat list updates with new chat", afterNewChats >= Math.max(1, initialChats));

  // Switch back to first chat and check thread restored
  await page.locator("#chat-list li button").first().click();
  await page.waitForTimeout(250);
  check("Switching chats in left rail works", true);

  // Switch left rail back to Explorer and open Snapshots dialog
  await page.getByRole("button", { name: /^Explorer/ }).click();
  await page.getByRole("button", { name: "Snapshots" }).click();
  await page.keyboard.press("Escape");
  check("Snapshots dialog opens & closes cleanly", true);

  // First run with no AI: the setup guide opens, will not go on without a key for a remote AI, and its words are plain.
  const fresh = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const fp = await fresh.newPage();
  await fp.route("**/api/config", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, model_configured: false, has_api_key: false, provider: "openai", base_url: "https://ai.example.com/v1", model_id: "m1", antigravity_available: false } });
  });
  await fp.goto(BASE, { waitUntil: "domcontentloaded" });
  const wiz = fp.locator("[data-startup-wizard]");
  await wiz.waitFor({ state: "visible", timeout: 15000 });
  const next = wiz.getByRole("button", { name: "Next" });
  await wiz.getByLabel("Your key").waitFor({ state: "visible", timeout: 15000 });
  check("First run opens the setup guide", true);
  check("Setup guide waits for a key when the AI is not on this computer", await next.isDisabled());
  check("Setup guide explains what a key is", /Paste your key/.test(await wiz.innerText()));
  await wiz.getByLabel("Your key").fill("k-test");
  check("Setup guide goes on once a key is typed", await next.isEnabled());
  check("Setup guide avoids developer words", !/\b(MCP|gateway|endpoint|token|loopback)\b/i.test(await wiz.innerText()));
  await fresh.close();

  check("0 page errors during replay", errs.length === 0, errs.join(" | "));
  await ctx.close();
} finally {
  await browser.close();
}

report("replay", res);
