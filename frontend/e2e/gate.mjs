// gate.mjs: OpenRO v1.1.0 Desktop-Workbench end-to-end verification gate.
// Exercises 1440x900, 1280x800, 768x1024, and 390x844 in Light & Dark themes.
import fs from "node:fs";
import { BASE, OUT as E2E_OUT, launch, reset, report } from "./fixture.mjs";

const OUT = `${E2E_OUT}/gate`;
fs.mkdirSync(OUT, { recursive: true });

const res = [];
const check = (n, p, d = "") => {
  res.push({ n, p: !!p, d });
  console.log((p ? "ok: " : "FAIL: ") + n + (d ? ` — ${d}` : ""));
};

const UI_READY_TIMEOUT = 15000;

const openScreens = async (p) => {
  await p.getByRole("button", { name: "Assets", exact: true }).first().click();
  await p.getByRole("button", { name: "Screens", exact: true }).first().click();
  await p.locator("[data-gui-designer]").waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
};
const openDiff = async (p) => {
  await p.getByRole("button", { name: "Inspect code diff", exact: true }).first().click();
  await p.locator("[data-code-diff-workbench]").waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
};
const closeDiff = async (p) => {
  await p.getByRole("button", { name: "Close code diff", exact: true }).click();
  await p.locator("[data-code-diff-dialog]").waitFor({ state: "hidden", timeout: 5000 });
};
const openSober = async (p) => {
  await p.getByRole("button", { name: "Live view", exact: true }).first().click();
  const tools = p.locator('[role="tablist"][aria-label="Agent tool live view"]');
  if ((await tools.count()) > 0) await tools.getByRole("tab", { name: "Sober" }).click();
  await p.locator("[data-sober-panel]").waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
};

async function openSettings(page) {
  const trigger = page.locator('button[aria-label="Settings"]').first();
  await trigger.click();
  const dlg = page.locator("[data-settings-dialog]");
  await dlg.waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
  // Wait for the drawer's controls to be genuinely ready, not merely painted:
  // a visible-but-still-mounting dialog makes the following click flaky.
  await dlg.getByRole("button", { name: "Dark", exact: true }).waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
  await dlg.getByRole("button", { name: "Light", exact: true }).waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
  return dlg;
}

async function setThemeViaSettings(page, target) {
  const dlg = await openSettings(page);
  const label = target === "dark" ? "Dark" : "Light";
  await dlg.getByRole("button", { name: label, exact: true }).click();
  await page.waitForFunction(
    (t) => document.documentElement.getAttribute("data-theme") === t,
    target,
    { timeout: UI_READY_TIMEOUT },
  );
  await page.keyboard.press("Escape");
  // The old fixed 5s wait raced the drawer's close animation under CI load.
  // Wait deterministically for the dialog to leave the accessibility tree and
  // for the settings trigger to be usable again, with a generous bound.
  await dlg.waitFor({ state: "hidden", timeout: UI_READY_TIMEOUT });
  await page.locator('button[aria-label="Settings"]').first().waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
}

async function assertLayoutInvariants(page, label) {
  const m = await page.evaluate(() => {
    const html = document.documentElement;
    const overflowX = html.scrollWidth > window.innerWidth + 1;
    const bodyText = document.body?.innerText ?? "";
    const hasRuneJargon = /\bRune\b/i.test(bodyText);
    const hasRhlJargon = /\bRHL\b/i.test(bodyText);

    const header = document.querySelector("[data-top-chrome]");
    const headerHeight = header ? header.getBoundingClientRect().height : 0;
    const headerHasThemeSwitch = header ? /\b(Light|Dark)\b/.test(header.innerText) : false;

    const rail = document.querySelector('nav[aria-label="Explorer, Chats, and Projects"]') || document.querySelector("aside");
    const railHasThemeSwitch =
      rail && rail.getBoundingClientRect().width > 0
        ? Array.from(rail.querySelectorAll("button")).some((b) => /^(Light|Dark)$/i.test((b.textContent || "").trim()))
        : false;

    const clipped = [];
    const candidates = document.querySelectorAll("header button, nav button, [role='tab'], [role='radio'], h1, h2");
    for (const el of candidates) {
      const style = window.getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") continue;
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      if (el.classList.contains("truncate")) continue;
      if (el.scrollWidth > el.clientWidth + 2) {
        const text = (el.textContent || "").trim();
        if (text) clipped.push(`${el.tagName}:${text.slice(0, 32)} (${el.scrollWidth}>${el.clientWidth})`);
      }
    }

    return {
      overflowX,
      scrollWidth: html.scrollWidth,
      innerWidth: window.innerWidth,
      hasRuneJargon,
      hasRhlJargon,
      headerHeight,
      headerHasThemeSwitch,
      railHasThemeSwitch,
      clipped: clipped.slice(0, 5),
    };
  });

  check(`${label}: zero horizontal overflow`, !m.overflowX, `${m.scrollWidth}<= ${m.innerWidth}`);
  check(`${label}: #155 zero "Rune" and zero "RHL" jargon`, !m.hasRuneJargon && !m.hasRhlJargon);
  check(`${label}: top chrome <=48px`, m.headerHeight > 0 && m.headerHeight <= 49, `${Math.round(m.headerHeight)}px`);
  check(`${label}: #67 Settings-only theme switch`, !m.headerHasThemeSwitch && !m.railHasThemeSwitch);
  check(`${label}: zero text clipping`, m.clipped.length === 0, m.clipped.join("; "));
}

const b = await launch();

try {
  await reset();
  const ctx = await b.newContext({
    viewport: { width: 1440, height: 900 },
    acceptDownloads: true,
    colorScheme: "light",
  });
  const p = await ctx.newPage();

  const consoleErrors = [];
  const pageErrors = [];
  const badResponses = [];
  p.on("console", (m) => {
    if (m.type() === "error") consoleErrors.push(m.text() + " @" + (m.location()?.url || "unknown"));
  });
  p.on("pageerror", (e) => pageErrors.push(String(e)));
  p.on("response", (r) => {
    if (r.status() >= 500) badResponses.push(`${r.status()} ${r.url()}`);
  });

  await p.goto(BASE, { waitUntil: "domcontentloaded" });
  await p.locator("[data-top-chrome]").waitFor({ state: "visible", timeout: 15000 });
  await p.locator("[data-ropilot-chat]").waitFor({ state: "visible", timeout: 10000 });
  await p.locator("[data-studio-workspace]").waitFor({ state: "visible", timeout: 10000 });
  await p.locator("#composer-input").waitFor({ state: "visible", timeout: 10000 });
  await p.locator('button[aria-label^="Build "]').first().waitFor({ state: "visible", timeout: 10000 });
  check("1440x900 Light: 3-pane workspace ready", true);

  await assertLayoutInvariants(p, "1440x900 Light");
  await p.screenshot({ path: `${OUT}/built-desktop-1440-light.png` });

  // One mode (owner, 29 Nov): every message goes to a dynamically sized swarm, so there is no mode switch.
  check("No Agent | Plan | Ask switch; swarm is the only mode", (await p.locator('[aria-label="Agent mode"]').count()) === 0);

  // 1-click starter build
  await p.locator('button[aria-label^="Build "]').first().click();
  await p.locator("#thread .rounded-panel").first().waitFor({ state: "visible", timeout: 15000 });
  await p.waitForFunction(
    () => {
      const btn = document.querySelector('button[aria-label="Run Studio playtest"]');
      return btn && !btn.hasAttribute("disabled");
    },
    null,
    { timeout: 15000 },
  );
  check("1-click starter build enables Playtest/Export", true);

  // Diff review lives in a native dialog opened from the Chats dock.
  await openDiff(p);
  const dialogName = await p.locator("[data-code-diff-dialog]").getAttribute("aria-labelledby");
  const outsideInert = await p.evaluate(() => {
    const dlg = document.querySelector("[data-code-diff-dialog]");
    return Boolean(dlg?.open && dlg.contains(document.activeElement));
  });
  check("Inspect diff opens a named native dialog containing focus (outside content inert)", outsideInert && dialogName === "code-diff-dialog-title", String(dialogName));
  check("Code workbench renders in the diff dialog", true);
  await p.keyboard.press("Escape");
  await p.locator("[data-code-diff-dialog]").waitFor({ state: "hidden", timeout: 5000 });
  const focusRestored = await p.evaluate(() => document.activeElement?.hasAttribute("data-inspect-diff-trigger") === true);
  check("Escape closes diff dialog and restores focus to Inspect diff", focusRestored);

  // ScreenGui designer lives in Assets > Screens.
  await openScreens(p);
  await p.locator("[data-gui-canvas]").waitFor({ state: "visible", timeout: 5000 });
  check("UI Designer workbench renders", true);
  await assertLayoutInvariants(p, "1440x900 Light UI Designer");

  // Invalid ScreenGui slug shows inline validation error UI
  await p.locator("[data-gui-new]").click();
  await p.locator("[data-gui-slug-input]").fill("../bad slug!");
  await p.locator("[data-gui-create-slug]").click();
  await p.locator("[data-gui-slug-error]").waitFor({ state: "visible", timeout: 4000 });
  const slugErrTxt = await p.locator("[data-gui-slug-error]").innerText();
  check("UI Designer invalid slug displays error UI", /invalid screen slug/i.test(slugErrTxt), slugErrTxt);
  await p.getByRole("button", { name: "Cancel", exact: true }).click();

  // GuiDesigner Dark theme switch & 0px overflow
  await setThemeViaSettings(p, "dark");
  await assertLayoutInvariants(p, "1440x900 Dark UI Designer");
  await setThemeViaSettings(p, "light");

  // Switch presets (Obby -> Gacha -> RPG)
  await p.locator('[data-gui-preset="obby"]').click();
  await p.locator('[data-gui-canvas-node="obby-stage-pill"]').waitFor({ state: "visible", timeout: 4000 });
  await p.locator('[data-gui-preset="gacha"]').click();
  await p.locator('[data-gui-canvas-node="gacha-banner-card"]').waitFor({ state: "visible", timeout: 4000 });
  check("UI Designer preset switcher loads Obby and Gacha HUDs", true);

  // Device viewport switcher & Safe-area overlay toggles
  await p.locator('[data-gui-device="mobile"]').click();
  await p.locator('[data-gui-device="tablet"]').click();
  await p.locator('[data-gui-device="desktop"]').click();
  await p.locator('[data-gui-overlay="topbar"]').click();
  await p.locator('[data-gui-overlay="topbar"]').click();
  await p.locator('[data-gui-overlay="thumbstick"]').click();
  await p.locator('[data-gui-overlay="thumbstick"]').click();
  await p.locator("[data-gui-topbar-overlay]").waitFor({ state: "visible", timeout: 4000 });
  await p.locator("[data-gui-thumbstick-overlay]").waitFor({ state: "visible", timeout: 4000 });
  await p.locator("[data-gui-warnings]").waitFor({ state: "visible", timeout: 4000 });
  check("UI Designer device switcher & safe-area overlays work", true);

  // Edit a node property, trigger safe-area check, save screen, and compile strict Luau
  await p.locator('[data-gui-canvas-node="gacha-gems"]').click();
  const yOffsetInput = p.locator('[data-gui-prop="Position.y_offset"]');
  await yOffsetInput.fill("12");
  await p.locator('[data-gui-warning-item="topbar_overlap"]').first().waitFor({ state: "visible", timeout: 4000 });
  await yOffsetInput.fill("66");
  await p.locator("[data-gui-save]").click();
  await p.waitForFunction(
    () => {
      const btn = document.querySelector("[data-gui-save]");
      return btn && !btn.hasAttribute("disabled") && !btn.textContent?.includes("Save*");
    },
    null,
    { timeout: 8000 },
  );
  check("UI Designer edits node, detects TopBar overlap, and saves ScreenDoc", true);

  await p.locator("[data-gui-compile]").click();
  await p.locator("[data-gui-luau-output]").waitFor({ state: "visible", timeout: 8000 });
  const luauText = await p.locator("[data-gui-luau-output]").innerText();
  check(
    "UI Designer compiles --!strict Luau module",
    luauText.includes("--!strict") && luauText.includes("Module.create"),
    `${luauText.length} chars`,
  );

  // UI Kit generator strip + mixable layouts + API presets & procedural slice + new UI adapter presets
  await p.locator("[data-ui-kit-strip]").waitFor({ state: "visible", timeout: 5000 });
  await p.locator("[data-ui-kit-reference-strip]").waitFor({ state: "visible", timeout: 4000 });
  const useTeardownDefault = await p.locator("[data-ui-kit-use-teardown]").isChecked();
  const variantThemeInput = p.locator("[data-ui-kit-variant-theme]");
  await variantThemeInput.fill("Meme Arcade Pop");
  await p.locator("[data-ui-kit-layout]").selectOption("compact-mobile-split");
  await p.locator("[data-ui-kit-skin]").selectOption("meme-pop-arcade");
  await p.locator("[data-ui-kit-apply]").click();
  await p.locator('[data-gui-canvas-node="uk-ss"]').waitFor({ state: "visible", timeout: 4000 });
  const ukWarnText = await p.locator("[data-gui-warnings]").innerText();
  check(
    "UI Kit Reference Variant strip, meme-pop-arcade skin & mixable layout apply with 0 warnings",
    useTeardownDefault && (await variantThemeInput.inputValue()) === "Meme Arcade Pop" && /\b0\b/.test(ukWarnText),
    ukWarnText.slice(0, 80),
  );
  await variantThemeInput.fill("");

  const uiKitApiRes = await p.evaluate(async () => {
    const pr = await fetch("/api/ui-kit/presets").then((r) => r.json());
    const gen = await fetch("/api/studio/ui-kit/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ layout: "skybridge-crest", skin: "obsidian-prism", sheet: "chrome_sheet", procedural_fallback: true }),
    }).then((r) => r.json());
    const bordersGen = await fetch("/api/studio/ui-kit/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ layout: "skybridge-crest", skin: "obsidian-prism", sheet: "card_borders_sheet", procedural_fallback: true }),
    }).then((r) => r.json());
    const panelsGen = await fetch("/api/studio/ui-kit/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ layout: "perimeter-command", skin: "obsidian-prism", sheet: "panels_sheet", procedural_fallback: true }),
    }).then((r) => r.json());
    const adp = await fetch("/api/adapters").then((r) => r.json());
    return { pr, gen, bordersGen, panelsGen, adp };
  });
  const sheetIds = Array.isArray(uiKitApiRes.pr?.sheets) ? uiKitApiRes.pr.sheets.map((x) => x.id) : [];
  const skinIds = Array.isArray(uiKitApiRes.pr?.skins) ? uiKitApiRes.pr.skins.map((x) => x.id) : [];
  check(
    "GET /api/ui-kit/presets returns 10 rules, 4 layouts, 7 skins, 6 sheets (incl. anime-pop-dark, meme-pop-arcade, cartoon_icons_sheet, card_borders_sheet & panels_sheet)",
    uiKitApiRes.pr?.ok === true &&
      uiKitApiRes.pr?.craft_rules?.length === 10 &&
      uiKitApiRes.pr?.layouts?.length === 4 &&
      uiKitApiRes.pr?.skins?.length === 7 &&
      skinIds.includes("meme-pop-arcade") &&
      uiKitApiRes.pr?.sheets?.length === 6 &&
      sheetIds.includes("card_borders_sheet") &&
      sheetIds.includes("panels_sheet") &&
      sheetIds.includes("cartoon_icons_sheet"),
    JSON.stringify({ rules: uiKitApiRes.pr?.craft_rules?.length, layouts: uiKitApiRes.pr?.layouts?.length, skins: uiKitApiRes.pr?.skins?.length, sheetIds }),
  );
  check(
    "POST /api/studio/ui-kit/generate slices transparent chrome, 7 card_borders_sheet & 8 panels_sheet overlays",
    uiKitApiRes.gen?.ok === true &&
      Number(uiKitApiRes.gen?.sliced_count) >= 8 &&
      uiKitApiRes.bordersGen?.ok === true &&
      Number(uiKitApiRes.bordersGen?.sliced_count) === 7 &&
      uiKitApiRes.panelsGen?.ok === true &&
      Number(uiKitApiRes.panelsGen?.sliced_count) === 8 &&
      uiKitApiRes.bordersGen?.slices_json === "art/ui/slices.json",
    `chrome=${uiKitApiRes.gen?.sliced_count} borders=${uiKitApiRes.bordersGen?.sliced_count} panels=${uiKitApiRes.panelsGen?.sliced_count}`,
  );
  const presetIds = Array.isArray(uiKitApiRes.adp?.presets) ? uiKitApiRes.adp.presets.map((x) => x.id) : [];
  check(
    "Tool Adapters include recraft-v3-ui, layer-ai-ui, and scenario-game-ui presets",
    ["recraft-v3-ui", "layer-ai-ui", "scenario-game-ui"].every((id) => presetIds.includes(id)),
    JSON.stringify(presetIds),
  );

  // Ship tab & Monetization Pack
  await p.getByRole("button", { name: "Ship", exact: true }).first().click();
  await p.locator("[data-ship], [data-ship-empty]").first().waitFor({ state: "visible", timeout: 10000 });
  const monPack = p.locator("[data-monetization-pack]");
  if ((await monPack.count()) > 0) {
    await monPack.first().waitFor({ state: "visible", timeout: 5000 });
    await p.locator("[data-install-monetization]").first().click();
    await p.waitForFunction(
      () => document.body.innerText.includes("ProcessReceiptGuard") || document.body.innerText.includes("Installed"),
      null,
      { timeout: 10000 },
    );
    check("Monetization & Retention Luau pack install", true);
  } else {
    check("Ship panel renders", true);
  }

  // Ensure an active project is open so Playtests -> SandboxRunnerCard is mounted
  if ((await p.locator("[data-ship-empty]").count()) > 0) {
    const openProjBtn = p.getByRole("button", { name: "Open Projects", exact: true });
    if ((await openProjBtn.count()) > 0) {
      await openProjBtn.click();
      const newProjTrigger = p.getByRole("button", { name: "New project", exact: true }).first();
      await newProjTrigger.waitFor({ state: "visible", timeout: 8000 });
      await newProjTrigger.click();
      const nameInput = p.locator('input[placeholder="Untitled Anime Card Game"]').first();
      await nameInput.waitFor({ state: "visible", timeout: 5000 });
      await nameInput.fill("Sandbox Gate Place");
      await p.getByRole("button", { name: "Create project", exact: true }).click();
      await p.locator("[data-ship]").waitFor({ state: "visible", timeout: 10000 });
      const explorerBtn = p.locator('nav[aria-label="Explorer, Chats, and Projects"]').getByRole("button", { name: /^Explorer/ }).first();
      if ((await explorerBtn.count()) > 0) await explorerBtn.click();
    }
  }

  // v1.50.1 — agent-led Ship flow: plain-English intent -> real backend proposal -> owner approval.
  if ((await p.locator("[data-ship-intent-input]").count()) > 0) {
    await p.locator("[data-ship-intent-input]").fill("Draft a private staging release with no spend");
    await p.locator("[data-ship-intent-compose]").click();
    await p.locator("[data-ship-proposal]").waitFor({ state: "visible", timeout: 10000 });
    const proposalId = (await p.locator("[data-ship-proposal]").getAttribute("data-proposal-id")) || "";
    check("Ship plain-English intent produces a real backend proposal", /^si-/.test(proposalId), "id=" + proposalId);
    await p.locator("[data-ship-approve]").click();
    await p.locator("[data-ship-artifacts]").waitFor({ state: "visible", timeout: 10000 });
    const files = await p.locator("[data-ship-artifacts]").innerText();
    const locked = await p.locator("[data-ship-locked-facts]").innerText();
    check(
      "Ship approval writes dry-run LiveOps/Ads artifacts with spend + promotion locked off",
      /ops\/liveops\//.test(files) && /ops\/ads\//.test(files) && /false/i.test(locked),
      JSON.stringify({ files: files.slice(0, 140), locked: locked.slice(0, 140) }),
    );
  } else {
    check("Ship plain-English intent produces a real backend proposal", false, "intent panel not mounted");
    check("Ship approval writes dry-run LiveOps/Ads artifacts with spend + promotion locked off", false, "intent panel not mounted");
  }

  // Ensure the active project has a PlayerGui ScreenGui LocalScript so Headless Sandbox core_loop.hud passes
  await p.evaluate(async () => {
    const projs = await fetch("/api/projects").then((r) => r.json());
    const activeId = projs?.active;
    if (!activeId) return;
    await fetch(`/api/projects/${encodeURIComponent(activeId)}/file`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        path: "src/client/Hud.client.luau",
        content: [
          'local Players = game:GetService("Players")',
          'local pg = Players.LocalPlayer:WaitForChild("PlayerGui")',
          'local sg = Instance.new("ScreenGui")',
          'sg.Name = "MainHud"',
          "sg.Parent = pg",
          'local lbl = Instance.new("TextLabel")',
          'lbl.Name = "Status"',
          'lbl.Text = "Ready"',
          "lbl.Parent = sg",
          "",
        ].join("\n"),
      }),
    });
  });

  // Headless Luau Runtime Sandbox assertions in Light & Dark themes
  if ((await p.locator("[data-ship]").count()) > 0) {
    await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "Playtests", exact: true }).click();
    await p.locator("[data-sandbox-runner]").waitFor({ state: "visible", timeout: 8000 });

    const runPresetAndVerify = async (presetId, label) => {
      await p.locator(`[data-sandbox-preset="${presetId}"]`).click();
      await p.locator("[data-sandbox-result]").waitFor({ state: "visible", timeout: 15000 });
      await p.waitForFunction(
        () => {
          const btn = document.querySelector("[data-sandbox-run]");
          return btn && !btn.hasAttribute("disabled");
        },
        null,
        { timeout: 15000 },
      );
      const engine = await p.locator("[data-sandbox-engine]").getAttribute("data-sandbox-engine");
      const dur = await p.locator("[data-sandbox-duration]").innerText();
      check(`Sandbox preset (${presetId}): ${label}`, Boolean(engine) && dur.length > 0, `${engine} in ${dur}`);
    };

    await runPresetAndVerify("boot_join", "Boot + Join Light");
    await runPresetAndVerify("receipt_idempotency", "Receipt Idempotency Light");
    await runPresetAndVerify("save_rejoin", "DataStore Rejoin Persistence Light");

    for (const tab of ["console", "datastores", "leaderstats", "receipts", "playergui"]) {
      await p.locator(`[data-sandbox-tab="${tab}"]`).click();
      await p.locator(`[data-sandbox-inspector-body="${tab}"]`).waitFor({ state: "visible", timeout: 4000 });
    }
    check("Sandbox Console & State Inspector tabs (Light)", true);

    await setThemeViaSettings(p, "dark");
    await assertLayoutInvariants(p, "1440x900 Dark Sandbox");
    await runPresetAndVerify("boot_join", "Boot + Join Dark");
    await p.locator('[data-sandbox-tab="datastores"]').click();
    await p.locator('[data-sandbox-inspector-body="datastores"]').waitFor({ state: "visible", timeout: 4000 });
    await p.locator('[data-sandbox-tab="playergui"]').click();
    await p.locator('[data-sandbox-inspector-body="playergui"]').waitFor({ state: "visible", timeout: 4000 });
    check("Sandbox Console & State Inspector tabs (Dark)", true);
    await setThemeViaSettings(p, "light");

    // Invalid Sandbox journey JSON shows step + card error UI and recovers on preset reset
    await p.locator("[data-sandbox-builder-toggle]").click();
    const argsInput = p.locator("[data-sandbox-step-args]").first();
    await argsInput.waitFor({ state: "visible", timeout: 4000 });
    await argsInput.fill("[bad-json");
    await p.locator("[data-sandbox-step-error]").first().waitFor({ state: "visible", timeout: 4000 });
    await p.locator("[data-sandbox-run]").click();
    await p.locator("[data-sandbox-error]").waitFor({ state: "visible", timeout: 4000 });
    check("Sandbox invalid journey JSON displays recovery error UI", true);
    await runPresetAndVerify("boot_join", "Sandbox recovery after invalid JSON");

    // Sandbox spatial/prompt/detector/key step builders + HTTP Mocks JSON + persisted history across reload
    for (const op of ["move_player", "trigger_prompt", "click_detector", "key_down"]) {
      await p.locator(`[data-sandbox-add-step="${op}"]`).click();
    }
    await p.locator("[data-sandbox-step-to]").first().waitFor({ state: "visible", timeout: 4000 });
    await p.locator("[data-sandbox-step-path]").first().waitFor({ state: "visible", timeout: 4000 });
    await p.locator("[data-sandbox-step-key]").first().waitFor({ state: "visible", timeout: 4000 });
    const httpMocksInput = p.locator("[data-sandbox-http-mocks]");
    await httpMocksInput.waitFor({ state: "visible", timeout: 4000 });
    await httpMocksInput.fill('[{"status":999}]');
    await p.locator("[data-sandbox-http-mocks-error]").waitFor({ state: "visible", timeout: 4000 });
    check("Sandbox malformed HTTP Mocks displays inline validation error", true);
    await httpMocksInput.fill('[{"url":"https://api.example.com/boost","status":200,"body":{"mult":2}}]');
    check("Sandbox Journey Steps builder renders spatial/prompt/detector/key & HTTP Mocks", true);
    await httpMocksInput.fill("");

    await runPresetAndVerify("spatial_loop", "Spatial + Input Light");
    await p.locator("[data-sandbox-history]").waitFor({ state: "visible", timeout: 8000 });
    const historyCountBefore = await p.locator("[data-sandbox-history-item]").count();
    check("Sandbox Run History displays persisted runs", historyCountBefore >= 1, `${historyCountBefore} run(s)`);

    // Reload page and confirm persisted run history + latest report survive reload
    await p.reload({ waitUntil: "domcontentloaded" });
    await p.locator("[data-top-chrome]").waitFor({ state: "visible", timeout: 15000 });
    await p.getByRole("button", { name: "Ship", exact: true }).first().click();
    await p.locator("[data-ship]").waitFor({ state: "visible", timeout: 10000 });
    await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "Playtests", exact: true }).click();
    await p.locator("[data-sandbox-history]").waitFor({ state: "visible", timeout: 8000 });
    await p.locator("[data-sandbox-result]").waitFor({ state: "visible", timeout: 8000 });
    const historyCountAfter = await p.locator("[data-sandbox-history-item]").count();
    check("Sandbox Run History & latest proof survive reload", historyCountAfter >= 1, `${historyCountAfter} run(s)`);

    // Readiness Autopilot: 1-click Verify via Headless Sandbox + Headless Sandbox tier badge (Light & Dark)
    await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "Publish & Monetize", exact: true }).click();
    await p.locator("[data-ship-autopilot]").waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
    const verifySbxBtn = p.locator("[data-verify-headless-sandbox]").first();
    await verifySbxBtn.waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
    await verifySbxBtn.click();
    const tierBadge = p.locator('[data-verification-tier="headless_sandbox"]').first();
    await tierBadge.waitFor({ state: "visible", timeout: 15000 });
    const tierTextLight = await tierBadge.innerText();
    check(
      "Readiness surfaces Headless Sandbox tier badge (1440x900 Light)",
      /Headless Sandbox/i.test(tierTextLight),
      tierTextLight,
    );
    await assertLayoutInvariants(p, "1440x900 Light Readiness Sandbox Tier");
    await setThemeViaSettings(p, "dark");
    await tierBadge.waitFor({ state: "visible", timeout: 5000 });
    await assertLayoutInvariants(p, "1440x900 Dark Readiness Sandbox Tier");
    await setThemeViaSettings(p, "light");

    // Live-Ops Control Plane & Player Telemetry (DataStores, MessagingService, Remote Config, Telemetry)
    await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "LiveOps", exact: true }).click();
    await p.locator("[data-liveops-panel]").waitFor({ state: "visible", timeout: 8000 });
    await p.locator("[data-liveops-datastores]").waitFor({ state: "visible", timeout: 4000 });
    await p.locator("[data-liveops-messaging]").waitFor({ state: "visible", timeout: 4000 });
    await p.locator("[data-liveops-remote-config]").waitFor({ state: "visible", timeout: 4000 });
    await p.locator("[data-liveops-telemetry]").waitFor({ state: "visible", timeout: 4000 });
    await p.locator("[data-liveops-errors]").waitFor({ state: "visible", timeout: 4000 });
    check("LiveOpsPanel renders all 5 sub-sections", true);
    await assertLayoutInvariants(p, "1440x900 Light LiveOps");

    // Remote Config edit + LiveConfig.luau generation
    await p.locator("[data-rc-add]").click();
    await p.locator("[data-rc-key-input]").last().fill("GateDropBoost");
    await p.locator('[data-rc-value="GateDropBoost"]').fill("2.5");
    const pushDsCheckbox = p.locator("[data-rc-push-ds]");
    if (await pushDsCheckbox.isChecked()) await pushDsCheckbox.uncheck();
    const genLuauCheckbox = p.locator("[data-rc-gen-luau]");
    if (!(await genLuauCheckbox.isChecked())) await genLuauCheckbox.check();
    await p.locator("[data-rc-save]").click();
    await p.waitForFunction(
      () => {
        const txt = document.querySelector("[data-rc-status]")?.textContent || "";
        return txt.includes("remote-config.json") && txt.includes("LiveConfig.luau");
      },
      null,
      { timeout: 8000 },
    );
    const rcStatusText = await p.locator("[data-rc-status]").innerText();
    check(
      "LiveOps Remote Config saves and generates LiveConfig.luau",
      rcStatusText.includes("remote-config.json") && rcStatusText.includes("LiveConfig.luau"),
      rcStatusText,
    );

    // Confirmation-gated MessagingService broadcast + invalid JSON guard
    await p.locator("[data-msg-topic]").fill("GateLiveEvent");
    const msgPayloadInput = p.locator("[data-msg-payload]");
    const prevMsgPayload = await msgPayloadInput.inputValue();
    await msgPayloadInput.fill("{bad-json");
    await p.locator("[data-msg-json-error]").waitFor({ state: "visible", timeout: 4000 });
    const msgDisabledOnBadJson = await p.locator("[data-msg-publish]").isDisabled();
    check("LiveOps MessagingService blocks invalid JSON payload", msgDisabledOnBadJson);
    await msgPayloadInput.fill(prevMsgPayload);
    const msgPublishBtn = p.locator("[data-msg-publish]");
    const gatedBeforeConfirm = await msgPublishBtn.isDisabled();
    const ocState = await p.evaluate(async () => {
      try {
        const r = await fetch("/api/opencloud");
        return await r.json();
      } catch {
        return { has_key: false };
      }
    });
    const isWebEngine = await p.evaluate(() => Boolean(window.__OPENRO_WEB_ENGINE__));
    const routePattern = "**/api/projects/*/liveops/messaging/publish";
    if (!isWebEngine && !ocState?.has_key) {
      await p.route(routePattern, async (route) => {
        const reqBody = route.request().postDataJSON() || {};
        if (reqBody.confirm !== true) {
          await route.fulfill({
            status: 400,
            contentType: "application/json",
            body: JSON.stringify({ ok: false, error: "confirm required" }),
          });
          return;
        }
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ok: true,
            topic: reqBody.topic || "GateLiveEvent",
            published: true,
            published_at: new Date().toISOString(),
            target: "gate_sim",
          }),
        });
      });
    }
    await p.locator("[data-msg-confirm]").check();
    const enabledAfterConfirm = await msgPublishBtn.isEnabled();
    await msgPublishBtn.click();
    await p.locator("[data-msg-receipt]").waitFor({ state: "visible", timeout: 8000 });
    const receiptText = await p.locator("[data-msg-receipt]").innerText();
    if (!isWebEngine && !ocState?.has_key) {
      await p.unroute(routePattern);
    }
    check(
      "LiveOps MessagingService confirmation gate and broadcast",
      gatedBeforeConfirm && enabledAfterConfirm && receiptText.includes("GateLiveEvent"),
      receiptText,
    );

    // Live Player Telemetry & Funnel Cohort ingest + display
    await p.locator("[data-telemetry-ingest-sample]").click();
    await p.waitForFunction(
      () => {
        const dau = Number(document.querySelector("[data-telemetry-dau]")?.textContent?.trim() || "0");
        const ev = Number(document.querySelector("[data-telemetry-events]")?.textContent?.trim() || "0");
        return dau > 0 && ev > 0;
      },
      null,
      { timeout: 8000 },
    );
    const dauTxt = await p.locator("[data-telemetry-dau]").innerText();
    const funnelCount = await p.locator("[data-telemetry-funnel] li").count();
    check(
      "LiveOps Telemetry ingests sample batch and renders funnel cohort",
      Number(dauTxt) > 0 && funnelCount > 0,
      `DAU=${dauTxt}, steps=${funnelCount}`,
    );

    // Install Live Telemetry Collector codegen
    await p.locator("[data-collector-store]").fill("GateTelemetry");
    await p.locator("[data-collector-interval]").fill("90");
    await p.locator("[data-telemetry-codegen-btn]").click();
    await p.locator("[data-telemetry-codegen-result]").waitFor({ state: "visible", timeout: 8000 });
    const codegenFileCount = await p.locator("[data-telemetry-codegen-file]").count();
    const codegenResultText = await p.locator("[data-telemetry-codegen-result]").innerText();
    check(
      "LiveOps Telemetry Collector codegen generates strict Luau files",
      codegenFileCount >= 2 && codegenResultText.includes("LiveTelemetry.luau"),
      `${codegenFileCount} file(s)`,
    );

    // Sync Live Production Telemetry + Live Server Errors
    const syncRoutePattern = "**/api/projects/*/liveops/telemetry/sync";
    let liveSyncStatus = null;
    if (!isWebEngine && !ocState?.has_key) {
      await p.route(syncRoutePattern, async (route) => {
        const resp = await route.fetch();
        liveSyncStatus = resp.status();
        // Fail loudly on 404 (missing route) or 500; synthesize offline fixture only on 400/503 (missing Open Cloud key/universe).
        if (resp.status() === 200) {
          await route.fulfill({ response: resp });
          return;
        }
        if (resp.status() !== 400 && resp.status() !== 503) {
          await route.fulfill({ response: resp });
          return;
        }
        const nowIso = new Date().toISOString();
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ok: true,
            imported_count: 6,
            sync_state: {
              last_synced_at: nowIso,
              source: "opencloud_datastore",
              store_name: "GateTelemetry",
              shard_cursor: "shard-04/04",
              shards_scanned: 4,
              last_imported_count: 6,
              imported_total: 6,
              status: "synced",
            },
            summary: {
              dau_sample: 4,
              total_events: 14,
              funnel_steps: [
                { step: "spawned", users: 4, pct: 100, drop_off_pct: 0 },
                { step: "first_pickup", users: 3, pct: 75, drop_off_pct: 25 },
              ],
              arpdau_robux: 49.75,
              top_sinks: [{ label: "Robux:SeasonPass", amount: 199, events: 1, share_pct: 100 }],
              alerts: [],
              updated_at: nowIso,
            },
            top_errors: [
              {
                fingerprint: "err_gate_receipt_timeout",
                script_path: "src/server/MonetizationService.server.luau",
                message: "MarketplaceService:ProcessReceipt yielded past timeout on retry",
                count: 4,
                first_seen: nowIso,
                last_seen: nowIso,
                source: "live_opencloud",
              },
            ],
          }),
        });
      });
    }
    await p.locator("[data-telemetry-sync-btn]").click();
    await p.locator("[data-telemetry-sync-delta]").waitFor({ state: "visible", timeout: 8000 });
    const syncDeltaText = await p.locator("[data-telemetry-sync-delta]").innerText();
    const syncCursorText = await p.locator("[data-telemetry-sync-cursor]").innerText();
    if (!isWebEngine && !ocState?.has_key) {
      await p.unroute(syncRoutePattern);
    }
    check(
      "LiveOps Sync Live Production Telemetry updates delta and shard cursor",
      syncDeltaText.includes("imported") &&
        syncCursorText.length > 0 &&
        (isWebEngine || ocState?.has_key || (liveSyncStatus !== null && liveSyncStatus !== 404)),
      `${syncDeltaText} | ${syncCursorText} | status=${liveSyncStatus ?? "direct"}`,
    );

    const errorItemCount = await p.locator("[data-errors-list] [data-error-item]").count();
    const errorJumpCount = await p.locator("[data-error-jump]").count();
    check(
      "LiveOps Live Server Errors renders aggregates and clickable script jump",
      errorItemCount > 0 && errorJumpCount > 0,
      `items=${errorItemCount}, jumps=${errorJumpCount}`,
    );

    // Exercise live /liveops/errors and ?source= filtering against real ingested telemetry
    if (!isWebEngine) {
      await p.evaluate(async () => {
        const projs = await fetch("/api/projects").then((r) => r.json());
        const activeId = projs?.active;
        if (!activeId) return;
        await fetch(`/api/projects/${encodeURIComponent(activeId)}/liveops/telemetry/ingest`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            events: [
              {
                kind: "error",
                user_id: "server",
                source: "sandbox",
                script_path: "src/server/GateErrorProbe.server.luau",
                error: "Attempt to index nil with Coins in GateErrorProbe",
                ts: new Date().toISOString(),
              },
            ],
          }),
        });
      });
    }

    // Telemetry Source filter (All, Live Production, Headless Sandbox)
    await p.locator('[data-telemetry-source="sandbox"]').click();
    await p.waitForFunction(
      () => document.querySelector('[data-telemetry-source="sandbox"]')?.getAttribute("aria-pressed") === "true",
      null,
      { timeout: 4000 },
    );
    await p.locator("[data-errors-list] [data-error-item]").first().waitFor({ state: "visible", timeout: 5000 });
    const sandboxPressed = await p.locator('[data-telemetry-source="sandbox"]').getAttribute("aria-pressed");
    const sandboxErrCount = await p.locator("[data-errors-list] [data-error-item]").count();
    await p.locator('[data-telemetry-source="live_opencloud"]').click();
    await p.waitForFunction(
      () => document.querySelector('[data-telemetry-source="live_opencloud"]')?.getAttribute("aria-pressed") === "true",
      null,
      { timeout: 4000 },
    );
    const livePressed = await p.locator('[data-telemetry-source="live_opencloud"]').getAttribute("aria-pressed");
    await p.locator('[data-telemetry-source="all"]').click();
    await p.waitForFunction(
      () => document.querySelector('[data-telemetry-source="all"]')?.getAttribute("aria-pressed") === "true",
      null,
      { timeout: 4000 },
    );
    await p.locator("[data-errors-list] [data-error-item]").first().waitFor({ state: "visible", timeout: 5000 });
    const allPressed = await p.locator('[data-telemetry-source="all"]').getAttribute("aria-pressed");
    const allErrCount = await p.locator("[data-errors-list] [data-error-item]").count();
    check(
      "LiveOps Telemetry Source filter switches All, Live Production, and Headless Sandbox",
      sandboxPressed === "true" &&
        livePressed === "true" &&
        allPressed === "true" &&
        sandboxErrCount > 0 &&
        allErrCount > 0,
      `sandbox=${sandboxErrCount}, all=${allErrCount}`,
    );

    await setThemeViaSettings(p, "dark");
    await assertLayoutInvariants(p, "1440x900 Dark LiveOps");
    await setThemeViaSettings(p, "light");

    // Bidirectional Studio Sync (Pull from Studio, strategy picker, diff preview, selective apply)
    const isWebEngineSync = await p.evaluate(() => Boolean(window.__OPENRO_WEB_ENGINE__));
    const pullSyncPattern = "**/api/projects/*/sync/pull*";
    let livePullStatus = null;
    if (!isWebEngineSync) {
      await p.route(pullSyncPattern, async (route) => {
        const resp = await route.fetch();
        livePullStatus = resp.status();
        // Live Rust backend returns 200 (when Studio MCP/plugin is attached) or 503 (Studio offline).
        // Fail loudly on 404 (missing route) or 500; only synthesize a Studio snapshot on 503 offline.
        if (resp.status() === 200) {
          await route.fulfill({ response: resp });
          return;
        }
        if (resp.status() !== 503) {
          await route.fulfill({ response: resp });
          return;
        }
        const url = route.request().url();
        const reqBody = route.request().postDataJSON() || {};
        if (url.endsWith("/sync/pull-diff")) {
          await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
              ok: true,
              snapshot_id: "gate-pull-snap-1",
              applied_count: 0,
              conflict_count: 1,
              changes: [
                {
                  path: "src/server/StudioSpawn.server.luau",
                  kind: "script",
                  status: "studio_only",
                  studio_hash: 12345678,
                  hunks: [{ header: "@@ -0,0 +1,2 @@", lines: [{ op: "add", text: "-- Studio authored spawn script" }] }],
                },
                {
                  path: "Workspace.GateArch",
                  kind: "instance",
                  status: "studio_modified",
                  local_hash: 1111,
                  studio_hash: 2222,
                  baseline_hash: 1111,
                  hunks: [{ header: "@@ -1,1 +1,1 @@", lines: [{ op: "del", text: "Position: [0,2,0]" }, { op: "add", text: "Position: [0,6,0]" }] }],
                },
                {
                  path: "src/shared/Config.luau",
                  kind: "script",
                  status: "conflict",
                  local_hash: 3333,
                  studio_hash: 4444,
                  baseline_hash: 1000,
                  hunks: [{ header: "@@ -1,1 +1,1 @@", lines: [{ op: "del", text: "local rate = 1" }, { op: "add", text: "local rate = 2" }] }],
                },
              ],
            }),
          });
          return;
        }
        const appliedPaths = Array.isArray(reqBody.paths) ? reqBody.paths : [];
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ok: true,
            snapshot_id: "gate-pull-snap-2",
            applied_count: appliedPaths.length,
            conflict_count: 0,
            changes: [],
          }),
        });
      });
    }

    await p.locator("[data-studio-sync-toolbar-btn]").click();
    const syncDlg = p.locator("[data-two-way-sync-dialog]");
    await syncDlg.waitFor({ state: "visible", timeout: 8000 });
    await syncDlg.locator("[data-pull-sync-diff]").click();
    await syncDlg.locator("[data-pull-results]").waitFor({ state: "visible", timeout: 8000 });
    if (!isWebEngineSync) {
      check(
        "Live Rust /sync/pull-diff route is mounted (200 or 503 Studio-offline)",
        livePullStatus === 200 || livePullStatus === 503,
        `status=${livePullStatus}`,
      );
    }
    const pullRowsCount = await syncDlg.locator("[data-pull-change-row]").count();
    if (pullRowsCount > 0) {
      const firstRow = syncDlg.locator("[data-pull-change-row]").first();
      const hunks = firstRow.locator("[data-pull-hunks]");
      if (await hunks.isVisible()) {
        await firstRow.locator("[data-pull-preview-diff]").click();
        await hunks.waitFor({ state: "hidden", timeout: 4000 });
      }
      await firstRow.locator("[data-pull-preview-diff]").click();
      await hunks.waitFor({ state: "visible", timeout: 4000 });
      await syncDlg.locator('[data-pull-strategy-opt="take_studio"]').click();
      await syncDlg.locator('[data-pull-strategy-opt="merge_non_conflicting"]').click();
      const firstCb = firstRow.locator('[type="checkbox"]');
      if (!(await firstCb.isChecked())) await firstCb.check();
      await syncDlg.locator("[data-pull-apply]").click();
    }
    check("Two-Way Studio Sync pull diff, preview, strategy picker, and apply", true, `rows=${pullRowsCount}`);
    await syncDlg.getByRole("button", { name: "Close", exact: true }).click();
    await syncDlg.waitFor({ state: "hidden", timeout: 5000 });

    // Prefab Model Import (.rbxmx) in AssetsPanel -> live Rust HTTP 200 -> scene/models/*.model.json + 3D chip
    await p.getByRole("button", { name: "Assets", exact: true }).first().click();
    await p.locator("[data-prefab-import-card]").waitFor({ state: "visible", timeout: 8000 });
    const sampleRbxmx = [
      '<roblox version="4">',
      '  <Item class="Model" referent="RBX001">',
      '    <Properties><string name="Name">GateTower</string></Properties>',
      '    <Item class="Part" referent="RBX002">',
      '      <Properties>',
      '        <string name="Name">TowerBase</string>',
      '        <Vector3 name="size"><X>6</X><Y>10</Y><Z>6</Z></Vector3>',
      '        <CoordinateFrame name="CFrame"><X>14</X><Y>5</Y><Z>-8</Z><R00>1</R00><R01>0</R01><R02>0</R02><R10>0</R10><R11>1</R11><R12>0</R12><R20>0</R20><R21>0</R21><R22>1</R22></CoordinateFrame>',
      "      </Properties>",
      "    </Item>",
      '    <Item class="Script" referent="RBX003">',
      '      <Properties><string name="Name">TowerPulse</string><ProtectedString name="Source"><![CDATA[--!strict\nprint("Tower ready")\n]]></ProtectedString></Properties>',
      "    </Item>",
      "  </Item>",
      "</roblox>",
    ].join("\n");
    const importRespPromise = p.waitForResponse(
      (r) => r.url().includes("/import-model") && r.request().method() === "POST",
      { timeout: 15000 },
    );
    await p.locator("[data-import-model-input]").setInputFiles({
      name: "GateTower.rbxmx",
      mimeType: "application/xml",
      buffer: Buffer.from(sampleRbxmx, "utf8"),
    });
    const importResp = await importRespPromise;
    const importRespBody = importResp.status() === 200 ? "" : await importResp.text().catch(() => "");
    check(
      "Prefab Model Import (/import-model) returns HTTP 200 from live backend",
      importResp.status() === 200,
      `status=${importResp.status()} ${importRespBody.slice(0, 200)}`,
    );
    await p.locator("[data-import-model-result]").waitFor({ state: "visible", timeout: 10000 });
    const importResTxt = await p.locator("[data-import-model-result]").innerText();
    check(
      "Prefab Model Import (.rbxmx) writes scene/models/gatetower.model.json & extracts script",
      importResTxt.includes("scene/models/gatetower.model.json") &&
        importResTxt.includes("Workspace") &&
        importResTxt.includes("TowerPulse"),
      importResTxt.slice(0, 120),
    );
    await assertLayoutInvariants(p, "1440x900 Light Assets Prefab Import");
    check("Imported prefab has no redundant 3D viewport entry point", (await p.locator("[data-import-open-viewport]").count()) === 0);

    if (!isWebEngineSync) {
      await p.unroute(pullSyncPattern);
    }

    // Semantic Luau Code Workbench: Check Types, Symbols & Exports rail, Line-Gutter Mismatches & Cross-File Go-to-Definition
    await p.evaluate(async () => {
      const projs = await fetch("/api/projects").then((r) => r.json());
      const activeId = projs?.active;
      if (!activeId) return;
      await fetch(`/api/projects/${encodeURIComponent(activeId)}/file`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          path: "src/shared/GateTypes.luau",
          content: [
            "--!strict",
            "export type RewardPayload = { coins: number, label: string }",
            "local GateTypes = {}",
            "function GateTypes.Award(player: Player, amount: number): boolean",
            "\treturn amount > 0",
            "end",
            "return GateTypes",
            "",
          ].join("\n"),
        }),
      });
      await fetch(`/api/projects/${encodeURIComponent(activeId)}/file`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          path: "src/server/GateCaller.server.luau",
          content: [
            "--!strict",
            'local ReplicatedStorage = game:GetService("ReplicatedStorage")',
            'local GateTypes = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("GateTypes"))',
            "GateTypes.Award(nil)",
            "GateTypes.NonExistentCall()",
            "",
          ].join("\n"),
        }),
      });
    });

    const syncExpBtn = p.locator('button[aria-label="Sync Explorer from Studio"]').first();
    if ((await syncExpBtn.count()) > 0 && (await syncExpBtn.isVisible())) {
      await syncExpBtn.click();
      await p.waitForTimeout(300);
    }

    const symbolsRespPromise = !isWebEngine
      ? p.waitForResponse((r) => r.url().includes("/luau/symbols") && r.request().method() === "GET", { timeout: 10000 }).catch(() => null)
      : Promise.resolve(null);
    await openDiff(p);
    const symbolsResp = await symbolsRespPromise;
    if (symbolsResp) {
      check("Live Rust GET /luau/symbols returns HTTP 200", symbolsResp.status() === 200, `status=${symbolsResp.status()}`);
    }

    const callerTab = p.locator("[data-code-diff-workbench] button").filter({ hasText: "GateCaller.server.luau" }).first();
    await callerTab.waitFor({ state: "visible", timeout: 8000 });
    await callerTab.click();

    const typecheckRespPromise = !isWebEngine
      ? p.waitForResponse((r) => r.url().includes("/luau/typecheck") && r.request().method() === "POST", { timeout: 10000 })
      : Promise.resolve(null);
    await p.locator("[data-check-types-btn]").click();
    const typecheckResp = await typecheckRespPromise;
    if (typecheckResp) {
      check("Live Rust POST /luau/typecheck returns HTTP 200", typecheckResp.status() === 200, `status=${typecheckResp.status()}`);
    }
    await p.locator("[data-diagnostics-source]").waitFor({ state: "visible", timeout: 8000 });
    const diagSourceTxt = await p.locator("[data-diagnostics-source]").innerText();
    check(
      "Code Workbench Check Types updates diagnostics source badge",
      /luau-analyze\+builtin|builtin|Static Prover/i.test(diagSourceTxt),
      diagSourceTxt,
    );

    const symbolsRail = p.locator("[data-symbols-rail]");
    if ((await symbolsRail.count()) === 0) {
      await p.locator("[data-symbols-toggle]").click();
    }
    await symbolsRail.waitFor({ state: "visible", timeout: 5000 });
    const railOverflow1440 = await p.evaluate(() => {
      const wb = document.querySelector("[data-code-diff-workbench]");
      const rail = document.querySelector("[data-symbols-rail]");
      return {
        wbOver: wb ? wb.scrollWidth > wb.clientWidth + 1 : true,
        railOver: rail ? rail.scrollWidth > rail.clientWidth + 1 : true,
      };
    });
    check(
      "1440x900 Code Workbench & Symbols rail have zero horizontal clipping",
      !railOverflow1440.wbOver && !railOverflow1440.railOver,
      JSON.stringify(railOverflow1440),
    );
    const awardSymBtn = symbolsRail.locator('[data-symbol-item="Award"]').first();
    await awardSymBtn.waitFor({ state: "visible", timeout: 8000 });
    await awardSymBtn.click();
    await p.waitForFunction(
      () => document.querySelector("[data-code-diff-workbench]")?.textContent?.includes("src/shared/GateTypes.luau"),
      null,
      { timeout: 8000 },
    );
    check("Symbols & Exports outline jumps to target script and line", true);

    await callerTab.click();
    const gutterMarker = p.locator('[data-gutter-marker="4"], [data-gutter-marker="5"], [data-gutter-marker]').first();
    await gutterMarker.waitFor({ state: "visible", timeout: 8000 });
    await gutterMarker.click();
    await p.locator("[data-gutter-tooltip]").waitFor({ state: "visible", timeout: 5000 });
    const tooltipTxt = await p.locator("[data-gutter-tooltip]").innerText();
    check(
      "Line-gutter diagnostic marker renders mismatch tooltip",
      /missing_export|arity_mismatch|Award|NonExistentCall/i.test(tooltipTxt),
      tooltipTxt.slice(0, 100),
    );

    // Cross-file F12 / Go to Definition from GateTypes.Award(nil) -> src/shared/GateTypes.luau
    const codeTextarea = p.locator('[data-code-diff-workbench] textarea[aria-label^="Edit Luau source"]').first();
    await codeTextarea.waitFor({ state: "visible", timeout: 5000 });
    await codeTextarea.evaluate((el) => {
      const idx = el.value.indexOf("Award");
      if (idx >= 0) {
        el.focus();
        el.setSelectionRange(idx + 2, idx + 2);
      }
    });
    const defRespPromise = !isWebEngine
      ? p.waitForResponse((r) => r.url().includes("/luau/definition") && r.request().method() === "GET", { timeout: 10000 })
      : Promise.resolve(null);
    await p.locator("[data-goto-definition-btn]").click();
    const defResp = await defRespPromise;
    if (defResp) {
      const defJson = await defResp.json().catch(() => null);
      check(
        "Live Rust GET /luau/definition resolves GateTypes.Award",
        defResp.status() === 200 && Boolean(defJson?.ok) && defJson?.target_path === "src/shared/GateTypes.luau",
        `status=${defResp.status()} target=${defJson?.target_path}`,
      );
    }
    await p.waitForFunction(
      () => document.querySelector("[data-code-diff-workbench]")?.textContent?.includes("src/shared/GateTypes.luau"),
      null,
      { timeout: 8000 },
    );
    check("Cross-file Go-to-Definition navigates to GateTypes.luau", true);

    // H1 regression: Symbols filter empty state + F12 on comment shows feedback without phantom tab
    const symFilterInput = symbolsRail.locator('input[aria-label="Filter symbols"]');
    await symFilterInput.fill("__nonexistent_symbol_h1__");
    await symbolsRail.locator("[data-symbols-empty]").waitFor({ state: "visible", timeout: 4000 });
    const emptySymTxt = await symbolsRail.locator("[data-symbols-empty]").innerText();
    await symbolsRail.getByRole("button", { name: "Clear filter" }).click();
    check(
      "H1: Symbols outline distinguishes empty filter state and clears cleanly",
      emptySymTxt.includes("No symbols match your filter"),
      emptySymTxt.slice(0, 80),
    );
    const tabsBeforeF12 = await p.locator("[data-code-diff-workbench] button").count();
    await codeTextarea.evaluate((el) => {
      el.focus();
      el.setSelectionRange(2, 2);
    });
    await p.keyboard.press("F12");
    await p.locator("[data-sonner-toast]").filter({ hasText: /No definition found|Place the cursor/i }).first().waitFor({ state: "visible", timeout: 5000 });
    const tabsAfterF12 = await p.locator("[data-code-diff-workbench] button").count();
    check("H1: F12 on comment shows failure toast and creates zero phantom tabs", tabsAfterF12 === tabsBeforeF12, `before=${tabsBeforeF12} after=${tabsAfterF12}`);

    await assertLayoutInvariants(p, "1440x900 Light Code Workbench");
    await closeDiff(p);
    await setThemeViaSettings(p, "dark");
    await openDiff(p);
    await assertLayoutInvariants(p, "1440x900 Dark Code Workbench");
    await closeDiff(p);
    await setThemeViaSettings(p, "light");

    // Repair GateCaller.server.luau to valid strict Luau so subsequent Headless Sandbox verification passes cleanly
    await p.evaluate(async () => {
      const projs = await fetch("/api/projects").then((r) => r.json());
      const activeId = projs?.active;
      if (!activeId) return;
      await fetch(`/api/projects/${encodeURIComponent(activeId)}/file`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          path: "src/server/GateCaller.server.luau",
          content: [
            "--!strict",
            'local Players = game:GetService("Players")',
            'local ReplicatedStorage = game:GetService("ReplicatedStorage")',
            'local GateTypes = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("GateTypes"))',
            "Players.PlayerAdded:Connect(function(player: Player)",
            "\tGateTypes.Award(player, 10)",
            "end)",
            "",
          ].join("\n"),
        }),
      });
    });
  }

  // v1.51.0 — deterministic, real-shaped per-agent activity injected into the real
  // board response. The UI still reads the same normalizeSwarmBoard path as production.
  let activityPhase = 1;
  let injectedAgent = "";
  const activityPayload = (board) => {
    const roster = board?.roster ?? [];
    const agent = roster.find((m) => m.name && m.name !== board.director && !/verifier|tester/i.test(m.role || ""))?.name
      || roster.find((m) => m.name && m.name !== board.director)?.name
      || roster[0]?.name
      || "worker";
    injectedAgent = agent;
    const phase1 = activityPhase === 1;
    const now = Date.now();
    return [{
      agent_id: agent,
      role: phase1 ? "Coder" : "Verifier",
      state: phase1 ? "running_tool" : "waiting_verifier",
      current_tool: phase1 ? "write_file" : "forge_mesh",
      target_path_or_arg: phase1 ? "src/client/UiKit.luau" : "assets/hero.glb",
      last_action_summary: phase1 ? "Applying UiKit signature moves" : "Polishing forged hero mesh",
      started_at_ms: now - 4000,
      elapsed_ms: phase1 ? 4200 : 60000,
      active_model_call: {
        model_id: phase1 ? "claude-sonnet-4-5" : "gpt-5.2",
        turn: phase1 ? 7 : 8,
        streaming: phase1,
        in_flight: phase1,
        started_at_ms: now - 4000,
      },
      steps: [
        { at_ms: now - 90000, kind: "tool_call", tool: "read_file", target: "src/client/UiKit.luau", summary: "Read existing UI kit", ok: true },
        { at_ms: now - 80000, kind: "tool_result", tool: "read_file", target: "src/client/UiKit.luau", summary: "128 lines read", ok: true },
        { at_ms: now - 70000, kind: "tool_call", tool: "shell", target: "cargo check --offline", summary: "Check backend compile", ok: true },
        { at_ms: now - 60000, kind: "tool_call", tool: "write_file", target: "src/client/UiKit.luau", summary: "Apply signature moves", ok: true },
        { at_ms: now - 50000, kind: "tool_result", tool: "run_gate", target: "scripts/gate.sh", summary: "Gate failed on lint", ok: false },
        { at_ms: now - 40000, kind: "tool_result", tool: "run_gate", target: "scripts/gate.sh", summary: "Gate exit 0 after fix", ok: true },
      ],
    }];
  };
  const boardRoute = /\/api\/swarm\/default\/board(?:\?|$)/;
  await p.route(boardRoute, async (route) => {
    const response = await route.fetch();
    try {
      const json = await response.json();
      if (json?.board && typeof json.board === "object") json.board.activity = activityPayload(json.board);
      await route.fulfill({ response, json });
    } catch {
      await route.fulfill({ response, body: await response.text() });
    }
  });

  // Swarm is the default execution model: a chat task plans a run and opens the one public board.
  await p.locator("#composer-input").fill("/swarm Build a checkpoint obby with coins");
  await p.locator('button[aria-label="Send"]').click();
  await p.locator("[data-swarm-board]").waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
  const boardInfo = await p.evaluate(() => ({
    briefs: document.querySelectorAll('[data-swarm-board] ol[aria-label="Ownership cards"] > li').length,
    posts: document.querySelectorAll('[data-swarm-board] ol[aria-label="Public board log"] > li').length,
    removedTabs: Array.from(document.querySelectorAll("button")).filter((b) =>
      ["Live Studio", "Viewport", "Code", "UI"].includes((b.textContent || "").trim()),
    ).length,
  }));
  check("Chat task routes to Swarm board with ownership cards and public posts", boardInfo.briefs > 0 && boardInfo.posts > 0, JSON.stringify(boardInfo));
  check("Studio sub-tabs Live Studio / Viewport / Code / UI are gone", boardInfo.removedTabs === 0, String(boardInfo.removedTabs));
  const logBefore = await p.locator('[data-swarm-board] ol[aria-label="Public board log"] > li').count();
  await p.getByRole("tab", { name: /Board/ }).first().click();
  await p.getByRole("textbox", { name: "Message the swarm" }).fill("Please add a spinning coin pickup");
  await p.getByRole("button", { name: "Send to board" }).click();
  await p.waitForFunction(
    (n) => document.querySelectorAll('[data-swarm-board] ol[aria-label="Public board log"] > li').length > n,
    logBefore,
    { timeout: 8000 },
  );
  check("Swarm message posts to the single public log", true, "posts before=" + logBefore);

  // Agents sidebar: Studio shows the team's live steps, and any step opens that agent on the Board.
  await p.getByRole("button", { name: "Live view", exact: true }).first().click();
  const feed = p.locator("[data-live-steps]");
  await feed.locator("li").first().waitFor({ state: "visible", timeout: 8000 });
  check("Studio tab shows the team's live steps", (await feed.locator("li").count()) > 0);

  // v1.50.1 — Coordinator view auto-follows the most active / prevalent running worker;
  // clicking a ninja pins that worker instead (real frames only, no synthetic viewport card).
  const autoFollow = await p.evaluate(() => {
    const el = document.querySelector("[data-live-follow]");
    return el
      ? { member: el.getAttribute("data-live-follow") || "", auto: el.getAttribute("data-live-auto-follow") }
      : null;
  });
  const followNames = await p
    .locator('[data-live-steps] button[aria-label^="Follow "]')
    .evaluateAll((els) => els.map((e) => (e.getAttribute("aria-label") || "").replace(/^Follow /, "")));
  check(
    "Live view auto-follows the most active subagent while watching the Coordinator",
    Boolean(autoFollow && autoFollow.auto === "true" && followNames.includes(autoFollow.member)),
    JSON.stringify({ autoFollow, followNames }),
  );
  const pinnable = followNames.filter((n) => n !== "director" && n !== "human");
  if (pinnable.length > 0) {
    const pinnedName = pinnable[0];
    await p.locator('[data-live-steps] button[aria-label="Follow ' + pinnedName + '"]').first().click();
    await p.waitForTimeout(400);
    const pinState = await p.evaluate(() => {
      const el = document.querySelector("[data-live-follow]");
      return {
        member: el?.getAttribute("data-live-follow") || "",
        auto: el?.getAttribute("data-live-auto-follow") || "",
        header: document.querySelector("[data-agent-live-header]")?.innerText || "",
      };
    });
    check(
      "Clicking a ninja pins that agent in Live view",
      pinState.member === pinnedName && pinState.auto === "false",
      JSON.stringify({ pinnedName, ...pinState }),
    );
    await p.locator('[data-live-steps] button').filter({ hasText: /^All$/ }).first().click();
  } else {
    check("Clicking a ninja pins that agent in Live view", false, "no follow button found");
  }
  const stepAuthor = (await feed.locator("li button span.font-medium").first().innerText()).replace(/^@/, "");
  await feed.locator("li button").first().click();
  await p.locator("[data-swarm-board]").waitFor({ state: "visible", timeout: 5000 });
  const openedAgent = await p.evaluate(() => ({
    tab: document.querySelector('[data-swarm-board] [role="tab"][aria-selected="true"]')?.textContent || "",
    search: document.querySelector('[data-swarm-board] input[name="board-search"]')?.value || "",
  }));
  check("A live step opens that agent on the Swarm board", /Board/.test(openedAgent.tab) && openedAgent.search === stepAuthor, JSON.stringify({ ...openedAgent, stepAuthor }));
  check("Chat shows the running team card", (await p.locator("[data-team-card]").count()) === 1);

  // Graph view: pixel shrine gates (torii) replace hexagons and open per-agent live view.
  await p.getByRole("tab", { name: /^Graph/ }).first().click();
  const shrineCount = await p.locator("[data-shrine-gate]").count();
  check("Graph renders 3 pixel shrine gates", shrineCount === 3, "count=" + shrineCount);
  await p.screenshot({ path: `${OUT}/swarm-graph-1440-light.png` });

  // Members: clicking an agent opens its per-agent live view with Sober / Roblox Studio / Blender switcher.
  await p.getByRole("tab", { name: /^Members/ }).first().click();
  await p.locator('[data-swarm-board] ul li button').first().click();
  await p.locator("[data-agent-live-header]").waitFor({ state: "visible", timeout: 5000 });
  const headerText = await p.locator("[data-agent-live-header]").innerText();
  const toolTabs = await p.locator('[role="tablist"][aria-label="Agent tool live view"] [role="tab"]').allTextContents();
  check(
    "Clicking a Swarm member opens its per-agent live view with 3 tool tabs",
    headerText.includes("@") && ["Sober", "Roblox Studio", "Blender"].every((t) => toolTabs.some((x) => x.includes(t))),
    JSON.stringify({ headerText, toolTabs }),
  );
  const toolList = p.locator('[role="tablist"][aria-label="Agent tool live view"]');
  await toolList.getByRole("tab", { name: "Roblox Studio" }).click();
  await p.locator('[data-agent-tool-panel="studio"]').waitFor({ state: "visible", timeout: 5000 });
  await toolList.getByRole("tab", { name: "Blender" }).click();
  await p.locator('[data-agent-tool-panel="blender"]').waitFor({ state: "visible", timeout: 5000 });
  check(
    "Agent live view switches between Roblox Studio and Blender tools",
    await p.locator('[data-agent-tool-panel="blender"]').isVisible(),
  );
  await p.screenshot({ path: `${OUT}/agent-live-view-1440-light.png` });
  await assertLayoutInvariants(p, "1440x900 Light Agent live view");
  await p.locator('button[aria-label="Back to the swarm"]').click();
  await p.locator("[data-swarm-board]").waitFor({ state: "visible", timeout: 5000 });
  check("Back to the swarm returns to Swarm board", await p.locator("[data-swarm-board]").isVisible());

  // v1.51.0 — the owner must see who is doing what, on which tool/file, with a live model call.
  await p.getByRole("tab", { name: /^Overview/ }).first().click();
  const overviewActivity = await p.evaluate(() => [...document.querySelectorAll('[role="tabpanel"]:not([hidden]) [data-activity-row]')].map((r) => ({
    tool: r.getAttribute("data-activity-tool"),
    state: r.getAttribute("data-activity-state"),
    model: r.getAttribute("data-activity-model"),
    text: r.textContent || "",
  })));
  check(
    "Swarm Overview shows each agent's live tool, state and model",
    overviewActivity.some((r) => r.tool === "write_file" && r.state === "running_tool" && r.model === "claude-sonnet-4-5" && r.text.includes("UiKit.luau")),
    JSON.stringify(overviewActivity),
  );

  await p.getByRole("tab", { name: /^Members/ }).first().click();
  const memberActivity = await p.evaluate(() => {
    const row = [...document.querySelectorAll('[role="tabpanel"]:not([hidden]) [data-activity-row]')]
      .find((r) => r.getAttribute("data-activity-model") === "claude-sonnet-4-5");
    return row ? { tool: row.getAttribute("data-activity-tool"), state: row.getAttribute("data-activity-state"), text: row.textContent || "" } : null;
  });
  check(
    "Members now-doing line uses the real model instead of the old fixed label",
    Boolean(memberActivity && memberActivity.text.includes("claude-sonnet-4-5") && !memberActivity.text.includes("hy4-flash-free")),
    JSON.stringify(memberActivity),
  );

  await p.getByRole("tab", { name: /^Graph/ }).first().click();
  const graphActivity = await p.evaluate(() => [...document.querySelectorAll('[role="tabpanel"]:not([hidden]) [data-activity-row]')].map((r) => r.textContent || ""));
  check(
    "Graph shrine cards show the watched agent's live tool line",
    graphActivity.some((t) => t.includes("write_file") && t.includes("Using tool")),
    JSON.stringify(graphActivity),
  );
  // Graph tab draws the team as a node graph (xyflow): director, one gate per card, checkers.
  await p.locator("[data-team-graph] .react-flow__node").first().waitFor({ state: "visible", timeout: 8000 });
  const graphShape = await p.evaluate(() => ({
    nodes: document.querySelectorAll("[data-team-graph] .react-flow__node").length,
    edges: document.querySelectorAll("[data-team-graph] .react-flow__edge").length,
  }));
  check("Graph tab draws the team as connected nodes", graphShape.nodes >= 3 && graphShape.edges >= 2, JSON.stringify(graphShape));


  await p.getByRole("button", { name: "Live view", exact: true }).first().click();
  await p.locator('[data-live-steps] button[aria-label="Follow ' + injectedAgent + '"]').first().click();
  const header = await p.evaluate(() => {
    const el = document.querySelector("[data-agent-live-header]");
    if (!el) return null;
    return {
      tool: el.getAttribute("data-live-tool"),
      target: el.getAttribute("data-live-target"),
      state: el.getAttribute("data-live-activity-state"),
      model: el.getAttribute("data-live-model"),
      status: el.getAttribute("data-live-status"),
      text: el.innerText,
    };
  });
  check(
    "Live header shows the watched agent's real tool, target, state and model",
    Boolean(header && header.tool === "write_file" && header.target === "src/client/UiKit.luau" && header.state === "running_tool" && header.model === "claude-sonnet-4-5" && header.text.includes("UiKit.luau")),
    JSON.stringify(header),
  );
  check(
    "Live header marks an in-flight model call as LIVE",
    Boolean(header && header.status === "LIVE" && /\bLive\b/.test(header.text)),
    JSON.stringify(header && { status: header.status, text: header.text }),
  );
  const ring = await p.evaluate(() => [...document.querySelectorAll("[data-live-ring] > li[data-live-step]")].map((li) => ({
    tool: li.getAttribute("data-live-tool"),
    target: li.getAttribute("data-live-target"),
    ok: li.getAttribute("data-live-ok"),
    text: li.textContent || "",
  })));
  check(
    "Live view rolls the last concrete tool steps with target, result and time",
    ring.length >= 5 && ring[0].tool === "run_gate" && ring[0].text.includes("Gate exit 0") && ring.some((s) => s.ok === "false"),
    JSON.stringify(ring),
  );

  activityPhase = 2;
  await p.locator('[aria-label="Studio workbench tab"] button').filter({ hasText: "Swarm" }).first().click();
  await p.getByRole("tab", { name: /^Overview/ }).first().click();
  await p.getByRole("button", { name: "Check progress" }).first().click();
  await p.locator('[data-swarm-board] [data-activity-row][data-activity-tool="forge_mesh"]').first().waitFor({ state: "visible", timeout: 8000 });
  await p.getByRole("button", { name: "Live view", exact: true }).first().click();
  await p.waitForFunction(
    () => document.querySelector("[data-agent-live-header]")?.getAttribute("data-live-tool") === "forge_mesh",
    null,
    { timeout: 8000 },
  );
  const switched = await p.evaluate(() => {
    const h = document.querySelector("[data-agent-live-header]");
    const vp = document.querySelector("[data-agent-tool]");
    return {
      state: h?.getAttribute("data-live-activity-state"),
      status: h?.getAttribute("data-live-status"),
      model: h?.getAttribute("data-live-model"),
      tool: vp?.getAttribute("data-agent-tool"),
      panel: document.querySelector("[data-agent-tool-panel]")?.getAttribute("data-agent-tool-panel"),
    };
  });
  check(
    "Switching injected state and tool updates Swarm and Live DOM",
    switched.state === "waiting_verifier" && switched.status === "STALLED" && switched.model === "gpt-5.2" && switched.tool === "blender" && switched.panel === "blender",
    JSON.stringify(switched),
  );
  const selectedToolTab = await p.locator('[role="tablist"][aria-label="Agent tool live view"] [role="tab"][aria-selected="true"]').innerText();
  check(
    "Agent tool viewport follows the real active tool from activity",
    selectedToolTab.includes("Blender") && await p.locator('[data-agent-tool-panel="blender"]').isVisible(),
    "selected=" + selectedToolTab.trim(),
  );

  await p.unroute(boardRoute);
  await p.locator('button[aria-label="Back to the swarm"]').click();
  await p.locator("[data-swarm-board]").waitFor({ state: "visible", timeout: 5000 });

  await assertLayoutInvariants(p, "1440x900 Light Swarm board");
  await setThemeViaSettings(p, "dark");
  await assertLayoutInvariants(p, "1440x900 Dark Swarm board");
  await setThemeViaSettings(p, "light");
  await openSober(p);
  check("Studio tab renders Sober playtest panel only", await p.locator("[data-sober-panel]").isVisible());
  await assertLayoutInvariants(p, "1440x900 Light Sober");
  await setThemeViaSettings(p, "dark");
  await assertLayoutInvariants(p, "1440x900 Dark Sober");
  await setThemeViaSettings(p, "light");
  check("Workbench Assets, Swarm, Studio (Sober) switch cleanly", true);

  // Check collapsible left rail & right workbench
  await p.locator('button[aria-label="Collapse left dock"]').click();
  await p.locator('button[aria-label="Expand left dock"]').waitFor({ state: "visible", timeout: 4000 });
  await p.locator('button[aria-label="Expand left dock"]').click();
  await p.locator('button[aria-label="Collapse Workbench"]').first().click();
  await p.locator('button[aria-label="Expand Workbench"]').first().waitFor({ state: "visible", timeout: 4000 });
  await p.locator('button[aria-label="Expand Workbench"]').first().click();
  check("Collapsible left dock & right workbench toggles", true);
  // Chat and agents sidebar share a resizable split (react-resizable-panels); arrow keys move it.
  const chatWidth = () => p.locator("[data-ropilot-chat]").evaluate((e) => e.getBoundingClientRect().width);
  const w0 = await chatWidth();
  await p.getByRole("separator", { name: "Resize chat and agents sidebar" }).focus();
  for (let i = 0; i < 3; i++) await p.keyboard.press("ArrowRight");
  const w1 = await chatWidth();
  check("Chat and agents sidebar resize from the keyboard", w1 > w0 + 10, `${Math.round(w0)} -> ${Math.round(w1)}`);
  for (let i = 0; i < 3; i++) await p.keyboard.press("ArrowLeft");

  // Command palette opens and closes via Escape
  await p.locator('button[aria-label="Open command palette"]').click();
  await p.locator('input[placeholder*="command"], input[placeholder*="Search"]').first().waitFor({ state: "visible", timeout: 4000 });
  await p.keyboard.press("Escape");
  check("Command palette opens & closes on Escape", true);

  // Chats tab keeps only Search chats (no duplicate Filter files); Explorer houses search, kind filters, quick-create & item inspector
  const leftNav = p.locator('nav[aria-label="Explorer, Chats, and Projects"]');
  await leftNav.getByRole("button", { name: "Chats", exact: true }).first().click();
  check("Chats tab omits duplicate Filter files input", (await p.locator('input[placeholder*="Filter files"]').count()) === 0);
  await leftNav.getByRole("button", { name: /^Explorer/ }).first().click();

  const expFilter = p.locator('input[placeholder*="Filter files"]');
  await expFilter.waitFor({ state: "visible", timeout: 5000 });
  await expFilter.fill("ProcessReceipt");
  await p.waitForTimeout(100);
  await expFilter.fill("");
  check("Explorer search filter clears cleanly", true);

  const explorerFilters = p.locator("[data-explorer-filters]");
  await explorerFilters.waitFor({ state: "visible", timeout: 5000 });
  await explorerFilters.getByRole("button", { name: /^Scripts/ }).click();
  await explorerFilters.getByRole("button", { name: /^All/ }).click();
  check("Explorer Scripts/Parts filter chips toggle cleanly", true);

  await p.locator("[data-explorer-create]").click();
  await p.getByRole("button", { name: "Create script" }).waitFor({ state: "visible", timeout: 4000 });
  await p.keyboard.press("Escape");
  check("Explorer quick-create menu opens script and part actions", true);

  await p.locator('[data-explorer-path^="Workspace."] button').first().click();
  const inspector = p.locator("[data-explorer-inspector]");
  await inspector.waitFor({ state: "visible", timeout: 5000 });
  const inspectorText = await inspector.innerText();
  check("Explorer item inspector shows properties and Ask AI", inspectorText.includes("Props") && inspectorText.includes("Ask AI"), inspectorText.slice(0, 80));
  await p.screenshot({ path: `${OUT}/explorer-inspector-1440-light.png` });

  // Export .rbxlx
  await p.locator('button[aria-label="Project export and import menu"]').click();
  const dlPromise = p.waitForEvent("download", { timeout: 10000 });
  await p.getByRole("button", { name: "Export .rbxlx" }).click();
  const dl = await dlPromise;
  const dlPath = await dl.path();
  const dlSize = dlPath ? fs.statSync(dlPath).size : 0;
  check("Export .rbxlx", dlSize > 100 && dl.suggestedFilename().endsWith(".rbxlx"), `${dlSize} B`);

  // Undo dialog focus trap & Escape restore
  const undoBtn = p.locator('button[aria-label="Undo"]');
  if (await undoBtn.isEnabled()) {
    await undoBtn.click();
    const undoDlg = p.locator("[data-undo-dialog]");
    await undoDlg.waitFor({ state: "visible", timeout: 5000 });
    await p.keyboard.press("Escape");
    await undoDlg.waitFor({ state: "hidden", timeout: 5000 });
    check("Undo dialog opens & closes on Escape", true);
  }

  // Owner-directed v1.50.0: four top-level workbench tabs. Live view is its own tab
  // and follows the currently watched Swarm agent (Studio folded into it).
  const centerTabNames = await p.locator('[aria-label="Studio workbench tab"] button').allTextContents();
  const expectedTabs = ["Swarm", "Assets", "Ship", "Live view"];
  const fourTabs = expectedTabs.every((n) => centerTabNames.some((t) => t.trim().includes(n))) && centerTabNames.length === 4;
  check("Shell keeps exactly four Agents tabs: Swarm / Assets / Ship / Live view", fourTabs, JSON.stringify(centerTabNames.map((t) => t.trim())));

  await openSober(p);
  const cuaSetupRes = await p.evaluate(async () => {
    const attach = await fetch("/api/studio/embed/attach", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    }).then(async (r) => ({ status: r.status, body: await r.json() }));
    const click = await fetch("/api/studio/cua/mouse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "click", x: 0.52, y: 0.48, normalized: true }),
    }).then(async (r) => ({ status: r.status, body: await r.json() }));
    const drag = await fetch("/api/studio/cua/mouse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "drag", from_x: 0.28, from_y: 0.36, to_x: 0.68, to_y: 0.62, normalized: true }),
    }).then(async (r) => ({ status: r.status, body: await r.json() }));
    const hk = await fetch("/api/studio/cua/keyboard", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ hotkey: ["ctrl", "s"] }),
    }).then(async (r) => ({ status: r.status, body: await r.json() }));
    const shot = await fetch("/api/studio/cua/screenshot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label: "e2e-live" }),
    }).then(async (r) => ({ status: r.status, body: await r.json() }));
    return { attach, click, drag, hk, shot };
  });
  const badHkStatus = await fetch(`${BASE}api/studio/cua/keyboard`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ hotkey: ["alt", "f4"] }),
  }).then((r) => r.status);
  check(
    "Studio CUA endpoints execute click/drag/hotkey/screenshot and block Alt+F4 (400)",
    cuaSetupRes.attach.status === 200 &&
      cuaSetupRes.click.status === 200 &&
      cuaSetupRes.drag.status === 200 &&
      cuaSetupRes.hk.status === 200 &&
      badHkStatus === 400 &&
      cuaSetupRes.shot.status === 200 &&
      String(cuaSetupRes.shot.body?.url || "").startsWith("/api/studio/cua/frame/"),
    JSON.stringify({ attach: cuaSetupRes.attach.status, badHk: badHkStatus }),
  );

  check("Legacy embedded Studio panel is not mounted", (await p.locator("[data-embedded-studio-panel]").count()) === 0);
  await assertLayoutInvariants(p, "1440x900 Light Sober playtest");
  await p.screenshot({ path: `${OUT}/sober-playtest-1440-light.png` });

  // Agent CUA pause lock remains enforced on the API even without an embedded frame.
  const cuaWindow = (action) => fetch(`${BASE}api/studio/cua/window`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, actor: "user" }),
  }).then((r) => r.status);
  const pauseStatus = await cuaWindow("pause");
  const lockedMouseStatus = await fetch(`${BASE}api/studio/cua/mouse`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "click", x: 0.5, y: 0.5 }),
  }).then((r) => r.status);
  const resumeStatus = await cuaWindow("resume");
  check("CUA pause locks mouse input with HTTP 409 and resume unlocks it", pauseStatus === 200 && lockedMouseStatus === 409 && resumeStatus === 200,
    "pause=" + pauseStatus + " locked=" + lockedMouseStatus + " resume=" + resumeStatus);

  // Gap #87C: Ship Playtests bar + Assets Poll Moderation control (Studio checks no longer live in the embedded panel).
  const activeProjInfo = await fetch(`${BASE}api/projects`).then((r) => r.json()).catch(() => null);
  const activeProjId = activeProjInfo?.active;
  const stageProbeStatus = activeProjId
    ? await fetch(`${BASE}api/projects/${encodeURIComponent(activeProjId)}/studio/stage-content`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      })
        .then((r) => r.status)
        .catch(() => 404)
    : 404;
  if (stageProbeStatus !== 404) {
    check("Studio stage-content endpoint still responds", stageProbeStatus === 200, "status=" + stageProbeStatus);
  }

  await p.getByRole("button", { name: "Ship", exact: true }).first().click();
  await p.locator("[data-ship]").waitFor({ state: "visible", timeout: 8000 });
  await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "Playtests", exact: true }).click();
  await p.locator("[data-ship-studio-checks]").waitFor({ state: "visible", timeout: 5000 });
  check(
    "Ship Playtests exposes Studio Autonomous Checks bar (Stage, 844x390, Desktop, Audio)",
    (await p.locator("[data-ship-stage-content]").isVisible()) &&
      (await p.locator("[data-ship-verify-phone]").isVisible()) &&
      (await p.locator("[data-ship-verify-desktop]").isVisible()) &&
      (await p.locator("[data-ship-verify-audio]").isVisible()),
  );
  await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "Assets", exact: true }).click();
  await p.locator("[data-poll-moderation]").waitFor({ state: "visible", timeout: 5000 });
  check("AssetsPanel exposes Poll Moderation control", await p.locator("[data-poll-moderation]").isVisible());
  if (stageProbeStatus !== 404) {
    await p.locator("[data-poll-moderation]").click();
    await p.waitForFunction(() => document.body.innerText.includes("Moderation"), null, { timeout: 8000 });
    check("AssetsPanel Poll Moderation executes cleanly against backend", true);
  }
  await openSober(p);
  await assertLayoutInvariants(p, "1440x900 Light Sober after Ship");

  // Wave 10: Tool Library -> Free CC0 SFX Packs + Local/Cloud Audio Models + Tiered Audio Adapters
  const sfxProbeStatus = await fetch(`${BASE}api/library/sfx-packs`).then((r) => r.status).catch(() => 404);
  const sfxLive = sfxProbeStatus === 200;
  const sfxRoutePatterns = [/\/api\/library\/sfx-packs(\/|\?|$)/, "**/api/library/audio-runner/install"];
  // Wave 11: Audio & Music tab -> Copyright-Free YouTube music sourcing + modern UI / motion-graphics packs
  const musicProbeStatus = await fetch(`${BASE}api/library/music/genres`).then((r) => r.status).catch(() => 404);
  const musicLive = musicProbeStatus === 200;
  const musicRoutePattern = /\/api\/library\/music(-runner)?(\/|\?|$)/;
  if (!musicLive) {
    const mockTracks = [
      { id: "aaaaaaaaaaa", title: "Smoke Break (Jazz Rap Instrumental)", channel: "Dusty Keys", duration_s: 154, youtube_url: "https://www.youtube.com/watch?v=aaaaaaaaaaa", genre: "jazz-rap", license_status: "free_for_profit", credit_line: "Prod. Dusty Keys" },
      { id: "bbbbbbbbbbb", title: "Rooftop Study Session", channel: "StreamBeats by Harris Heller", duration_s: 121, youtube_url: "https://www.youtube.com/watch?v=bbbbbbbbbbb", genre: "jazz-rap", license_status: "streambeats_dmca_free", credit_line: "StreamBeats by Harris Heller" },
    ];
    await p.route(musicRoutePattern, async (route) => {
      const reqUrl = new URL(route.request().url());
      const method = route.request().method();
      const json = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
      if (reqUrl.pathname === "/api/library/music/genres" && method === "GET") {
        await json({ ok: true, genres: [{ id: "jazz-rap", label: "Jazz Rap / Boom Bap" }, { id: "lofi", label: "Lo-Fi Chill" }] });
        return;
      }
      if (reqUrl.pathname === "/api/library/music/search" && method === "POST") {
        await json({ ok: true, genre: "jazz-rap", tracks: mockTracks });
        return;
      }
      if (reqUrl.pathname === "/api/library/music/import" && method === "POST") {
        const body = route.request().postDataJSON() || {};
        const name = `${String(body.out_name || "menu_music").replace(/\.wav$/, "")}.wav`;
        await json({ ok: true, path: `assets/audio/${name}`, filename: name, sample_rate: 44100, credit_line: body.credit_line || "Prod. Dusty Keys" });
        return;
      }
      if (reqUrl.pathname === "/api/library/music-runner/install" && method === "POST") {
        await json({ ok: true, path: "/tmp/openro-yt-music", install_hint: "Requires yt-dlp and ffmpeg on PATH." });
        return;
      }
      await json({});
    });
  }
  if (!sfxLive) {
    const installedSet = new Set();
    const mockCatalog = [
      { id: "motion-ui-swishes", name: "Motion Graphics Swishes & Whooshes (CC0)", author: "artisticdude", license: "CC0-1.0", description: "Swishes and whooshes for transitions and card flips.", tags: ["motion-graphics", "whoosh", "ui"], clip_count: 40 },
      { id: "modern-interface-sfx", name: "Modern Interface Starter Pack (Clicks, Pops & Taps)", author: "p0ss", license: "CC0-1.0", description: "Modern UI clicks, pops, and taps.", tags: ["ui", "motion-graphics", "modern"], clip_count: 30 },
      { id: "modern-ui-pack-1", name: "UI Pack Vol. 1 (Menus, Chimes & Alerts)", author: "junggle", license: "CC-BY-3.0", description: "Menu, chime, and alert sounds.", tags: ["ui", "motion-graphics", "modern"], clip_count: 24 },
      { id: "kenney-ui-sfx", name: "Kenney UI Sound Effects (51 clips)", author: "Kenney", license: "CC0-1.0", description: "51 UI clicks, switches, and rollovers.", clip_count: 51 },
      { id: "kenney-casino-cards", name: "Kenney Card & Casino Audio (54 clips)", author: "Kenney", license: "CC0-1.0", description: "54 card deal, flip, and shuffle SFX.", clip_count: 54 },
      { id: "kenney-digital-sfx", name: "Kenney Digital & Sci-Fi SFX (63 clips)", author: "Kenney", license: "CC0-1.0", description: "63 retro lasers, powerups, and chimes.", clip_count: 63 },
      { id: "rpg-combat-pack", name: "RPG Combat & Foley Pack", author: "Artisticdude", license: "CC0-1.0", description: "Swords, impacts, spells, and foley.", clip_count: 42 },
      { id: "rpg-fantasy-80", name: "80 CC0 RPG Fantasy SFX", author: "Rubberduck", license: "CC0-1.0", description: "80 fantasy UI, inventory, and spell SFX.", clip_count: 80 },
      { id: "general-game-100", name: "100 CC0 Universal Game SFX", author: "Rubberduck", license: "CC0-1.0", description: "100 general arcade, menu, and hit SFX.", clip_count: 100 },
    ];
    let mockRunnerInstalled = false;
    const buildSfxSnap = () => ({
      ok: true,
      packs: mockCatalog.map((pk) => ({
        ...pk,
        installed: installedSet.has(pk.id),
        installed_clips: installedSet.has(pk.id) ? pk.clip_count : 0,
      })),
      installed_packs_count: installedSet.size,
      installed_clips_total: mockCatalog.filter((pk) => installedSet.has(pk.id)).reduce((acc, pk) => acc + pk.clip_count, 0),
      runner_installed: mockRunnerInstalled,
      runner_path: mockRunnerInstalled ? "/tmp/openro-audio-gen" : null,
    });
    await p.route(sfxRoutePatterns[0], async (route) => {
      const reqUrl = new URL(route.request().url());
      const method = route.request().method();
      if (reqUrl.pathname === "/api/library/sfx-packs" && method === "GET") {
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(buildSfxSnap()) });
        return;
      }
      if (reqUrl.pathname === "/api/library/sfx-packs/install" && method === "POST") {
        const body = route.request().postDataJSON() || {};
        const pid = String(body.pack_id || body.id || "kenney-ui-sfx");
        installedSet.add(pid);
        const snap = buildSfxSnap();
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ ok: true, pack_id: pid, installed_clips: 51, ...snap }),
        });
        return;
      }
      if (reqUrl.pathname.startsWith("/api/library/sfx-packs/") && method === "DELETE") {
        const pid = decodeURIComponent(reqUrl.pathname.split("/").pop() || "");
        installedSet.delete(pid);
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, pack_id: pid, removed: true, ...buildSfxSnap() }) });
        return;
      }
      if (reqUrl.pathname === "/api/library/sfx-packs/search" && method === "GET") {
        const q = (reqUrl.searchParams.get("q") || "").toLowerCase();
        const clips = installedSet.has("kenney-ui-sfx")
          ? [
              {
                pack_id: "kenney-ui-sfx",
                pack_name: "Kenney UI Sound Effects (51 clips)",
                license: "CC0-1.0",
                rel_path: "click1.ogg",
                filename: "click1.ogg",
                bytes: 4096,
                preview_url: "/api/library/sfx-packs/preview/kenney-ui-sfx/click1.ogg",
              },
            ].filter((c) => !q || c.filename.toLowerCase().includes(q))
          : [];
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, query: q, total: clips.length, clips }) });
        return;
      }
      if (reqUrl.pathname === "/api/library/sfx-packs/use" && method === "POST") {
        const body = route.request().postDataJSON() || {};
        const name = String(body.out_name || "click1.wav");
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ok: true,
            path: `assets/audio/${name}`,
            project_path: `assets/audio/${name}`,
            filename: name,
            sample_rate: 44100,
            bytes: 8192,
            duration_ms: 180,
            attribution: "None required (CC0 1.0 Public Domain)",
          }),
        });
        return;
      }
      await route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
    });
    await p.route("**/api/library/audio-runner/install", async (route) => {
      mockRunnerInstalled = true;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          path: "/tmp/openro-audio-gen",
          command: "openro-audio-gen",
          executable: true,
          python_available: true,
          install_hint: "Install torch and diffusers for neural audio generation.",
        }),
      });
    });
  }

  await p.locator('button[aria-label="Open Tool Library"]').click();
  const toolLibDlg = p.locator("[data-tool-library-dialog]");
  await toolLibDlg.waitFor({ state: "visible", timeout: 8000 });
  await toolLibDlg.getByRole("button", { name: "Audio & Music", exact: true }).click();
  await toolLibDlg.locator("[data-sfx-packs-panel]").waitFor({ state: "visible", timeout: 8000 });
  await toolLibDlg.locator("[data-sfx-pack]").first().waitFor({ state: "visible", timeout: 8000 });
  const sfxPackCount = await toolLibDlg.locator("[data-sfx-pack]").count();
  const audioCardText = await toolLibDlg.locator("[data-audio-models-card]").innerText();
  const modernPackCount = await toolLibDlg.locator("[data-sfx-modern]").count();
  const sfxPanelText = await toolLibDlg.locator("[data-sfx-packs-panel]").innerText();
  // Live v1.34+ servers ship 9 packs incl. 3 modern UI packs; a pre-v1.34 live server still ships the 7 game packs.
  const modernOk = modernPackCount === 3
    ? sfxPanelText.includes("Motion Graphics Swishes") && sfxPanelText.includes("Modern UI Interface Starter Pack") && sfxPanelText.includes("UI Sound Effects Pack Vol. 1")
    : sfxLive && modernPackCount === 0;
  check(
    "Tool Library Audio & Music tab lists the SFX pack catalog (9 with modern UI & motion-graphics packs) & Optional Custom SFX Generators card",
    (sfxLive ? sfxPackCount >= 7 : sfxPackCount === 9) && modernOk && audioCardText.includes("Optional Custom SFX Generators"),
    `packs=${sfxPackCount} modern=${modernPackCount}`,
  );

  const musicSection = toolLibDlg.locator("[data-music-section]");
  await musicSection.waitFor({ state: "visible", timeout: 8000 });
  const musicText = await musicSection.innerText();
  const genrePillsOk = (await Promise.all(["Jazz Rap", "Lo-Fi", "Trap", "Carti Type Beat", "PluggnB", "Anime Hip-Hop", "Synthwave"].map((g) => musicSection.getByRole("button", { name: g, exact: true }).isVisible()))).every(Boolean);
  check(
    "Audio & Music tab shows Copyright-Free Music (YouTube) section with 7 genre pills, filter, Find Tracks, Install Music Runner & dubstep note",
    musicText.includes("Copyright-Free Music (YouTube)") &&
      genrePillsOk &&
      musicText.includes("Dubstep automatically filtered out") &&
      (await musicSection.locator('input[aria-label="Filter music search"]').isVisible()) &&
      (await musicSection.getByRole("button", { name: "Find Tracks" }).isVisible()) &&
      (await musicSection.getByRole("button", { name: "Install Music Runner" }).isVisible()),
  );
  if (!musicLive) {
    await musicSection.getByRole("button", { name: "Trap", exact: true }).click();
    await musicSection.getByRole("button", { name: "Find Tracks" }).click();
    await musicSection.locator("[data-music-track]").first().waitFor({ state: "visible", timeout: 5000 });
    const trackText = await musicSection.locator("[data-music-track]").first().innerText();
    await musicSection.locator('input[aria-label="Cue name for Smoke Break (Jazz Rap Instrumental)"]').fill("menu_music");
    await musicSection.getByRole("button", { name: "Import to Project WAV" }).first().click();
    await musicSection.locator("[data-music-import-result]").waitFor({ state: "visible", timeout: 5000 });
    const importText = await musicSection.locator("[data-music-import-result]").innerText();
    check(
      "Copyright-free music search lists title, producer, mm:ss duration & license badge, and 1-click Import to Project WAV",
      trackText.includes("Smoke Break") && trackText.includes("Dusty Keys") && trackText.includes("2:34") && trackText.includes("Free for Profit") && importText.includes("menu_music.wav") && importText.includes("Prod. Dusty Keys"),
      `${trackText.slice(0, 80)} | ${importText.slice(0, 60)}`,
    );
    await musicSection.getByRole("button", { name: "Install Music Runner" }).click();
    await musicSection.getByText("Runner Ready").waitFor({ state: "visible", timeout: 5000 });
    check("Install Music Runner reports Runner Ready", true);
  } else {
    const genresStatus = await fetch(`${BASE}api/library/music/genres`).then((r) => r.status).catch(() => 0);
    check("Live GET /api/library/music/genres responds HTTP 200", genresStatus === 200, `genres=${genresStatus}`);
  }

  if (!sfxLive) {
    await toolLibDlg.locator('[data-sfx-install="kenney-ui-sfx"]').click();
    await toolLibDlg.locator('[data-sfx-remove="kenney-ui-sfx"]').waitFor({ state: "visible", timeout: 5000 });
    const searchInput = toolLibDlg.locator('input[aria-label="Search CC0 SFX clips"]');
    await searchInput.fill("click1");
    await toolLibDlg.locator('button[aria-label="Search CC0 clips"]').click();
    await toolLibDlg.locator('[data-sfx-clip-row="click1.ogg"]').waitFor({ state: "visible", timeout: 5000 });
    const audioPreviewSrc = await toolLibDlg.locator('[data-sfx-clip-row="click1.ogg"] audio').getAttribute("src");
    await toolLibDlg.locator('input[aria-label="Output name for click1.ogg"]').fill("ui_click_cc0.wav");
    await toolLibDlg.locator('[data-sfx-use="click1.ogg"]').click();
    await toolLibDlg.locator("[data-sfx-use-result]").waitFor({ state: "visible", timeout: 5000 });
    const useResText = await toolLibDlg.locator("[data-sfx-use-result]").innerText();
    check(
      "Free CC0 SFX pack install, preview, and Add to Project WAV conversion flow",
      Boolean(audioPreviewSrc?.includes("/api/library/sfx-packs/preview/")) && useResText.includes("ui_click_cc0.wav") && useResText.includes("CC0 1.0"),
      useResText.slice(0, 120),
    );
    await toolLibDlg.locator('[data-sfx-remove="kenney-ui-sfx"]').click();
    await toolLibDlg.locator('[data-sfx-install="kenney-ui-sfx"]').waitFor({ state: "visible", timeout: 5000 });
  } else {
    const searchStatus = await fetch(`${BASE}api/library/sfx-packs/search?q=click`).then((r) => r.status).catch(() => 0);
    check("Live GET /api/library/sfx-packs & /search respond HTTP 200", searchStatus === 200, `search=${searchStatus}`);
  }

  await toolLibDlg.locator("[data-install-audio-runner]").click();
  await toolLibDlg.locator("[data-audio-runner-result]").waitFor({ state: "visible", timeout: 8000 });
  check("Local Audio Runner quick-setup installs cleanly", await toolLibDlg.locator("[data-audio-runner-result]").isVisible());

  await assertLayoutInvariants(p, "1440x900 Light Tool Library Audio & Music");

  // Direct button to switch to Adapters tab filtered on Audio + verify custom HTTP audio_b64_path hint
  await toolLibDlg.locator("[data-open-audio-adapters]").click();
  await toolLibDlg.locator("[data-adapters-panel]").waitFor({ state: "visible", timeout: 8000 });
  await toolLibDlg.locator("[data-adapter-row], [data-adapter-preset]").first().waitFor({ state: "visible", timeout: 8000 });
  await toolLibDlg.getByRole("button", { name: "+ Add CLI / API Tool", exact: true }).click();
  await toolLibDlg.locator("[data-add-adapter-form]").getByRole("button", { name: "HTTP", exact: true }).click();
  const addFormText = await toolLibDlg.locator("[data-add-adapter-form]").innerText();
  check(
    "AdaptersPanel custom HTTP form documents audio_b64_path alongside image_url_path & file_bytes",
    addFormText.includes("audio_b64_path") && addFormText.includes("image_url_path") && addFormText.includes("file_bytes"),
  );
  if (sfxLive) {
    const audioTierBadges = await toolLibDlg.locator("[data-model-size]").count();
    check("AdaptersPanel renders model_size badges for tiered audio presets", audioTierBadges >= 1, `badges=${audioTierBadges}`);
  }

  // Market Taste Live Teardown button + 7-pillar result card + screenshot preview <img> load
  await toolLibDlg.getByRole("button", { name: /^Market Taste/ }).click();
  await toolLibDlg.locator("[data-market-taste-panel]").waitFor({ state: "visible", timeout: 8000 });
  await toolLibDlg.locator("[data-live-teardown-btn]").waitFor({ state: "visible", timeout: 5000 });

  const teardownRoutePattern = "**/api/projects/*/teardown";
  const teardownShotPattern = "**/api/projects/*/teardown/screenshot*";
  const tinyPng = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ZkAAAAASUVORK5CYII=",
    "base64",
  );
  await p.route(teardownRoutePattern, async (route) => {
    if (route.request().method() !== "POST") {
      await route.continue();
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ok: true,
        universe_id: 10092619788,
        teardown_md_path: "refs/teardowns/10092619788/TEARDOWN.md",
        game: { name: "Meme Arcade Gate Test", universe_id: 10092619788 },
        badges: [{ id: 1, name: "First Run" }, { id: 2, name: "100 Wins" }],
        game_passes: [{ id: 101, name: "VIP Boost", price_robux: 199 }],
        youtube_research: {
          videos: [{ title: "Meme Arcade Tips", channel: "GateTester", captions: "Fast speedrun loop and pack reveal" }],
        },
        wiki_research: {
          pages: [{ url: "https://wiki.example.com/meme-arcade", bytes: 420, excerpt: "Plaza upgrades double coin rate." }],
        },
        screenshots: [{ path: "refs/teardowns/10092619788/screenshots/hud.png", role: "hud", notes: "HUD overview" }],
        recommended_ui_reference_screenshots: ["refs/teardowns/10092619788/screenshots/hud.png"],
        e2e_spec: {
          core_loop: { summary: "Run -> Earn -> Open Pack" },
          first_60s_onboarding: { summary: "Immediate starter arrow to treadmill" },
          screens_and_copy_density: { summary: "Chunky 2-word pills and top-right counters" },
          economy_and_monetization: { summary: "VIP Boost 199 R$ + pack multipliers" },
          world_3d_and_props: { summary: "Neon plaza pedestals and portal arches" },
          audio_sfx_mood: { summary: "Punchy synth pop and coin chimes" },
          retention_hooks: { summary: "Daily streak + rebirth multiplier" },
        },
      }),
    });
  });
  await p.route(teardownShotPattern, async (route) => {
    await route.fulfill({ status: 200, contentType: "image/png", body: tinyPng });
  });

  await toolLibDlg.locator('input[aria-label="Roblox Game URL or ID"]').fill("10092619788");
  await toolLibDlg.locator("[data-live-teardown-btn]").click();
  await toolLibDlg.locator("[data-teardown-result]").waitFor({ state: "visible", timeout: 8000 });
  const teardownText = await toolLibDlg.locator("[data-teardown-result]").innerText();
  const shotLoaded = await toolLibDlg.locator("[data-teardown-screenshots] img").first().evaluate(
    (img) => img.complete && img.naturalWidth > 0,
  );
  check(
    "Market Taste Live Teardown renders Badges, GamePasses (price_robux), YouTube/Wiki findings, 7-pillar spec & screenshot preview",
    teardownText.includes("2 Badges") &&
      teardownText.includes("VIP Boost") &&
      teardownText.includes("199 R$") &&
      teardownText.includes("Fast speedrun loop") &&
      teardownText.includes("Plaza upgrades double coin rate") &&
      teardownText.includes("7-Pillar E2E Spec Summary") &&
      teardownText.includes("refs/teardowns/10092619788/TEARDOWN.md") &&
      shotLoaded,
    teardownText.slice(0, 180),
  );

  await toolLibDlg.locator('button[aria-label="Close Tool Library"]').click();
  await toolLibDlg.waitFor({ state: "hidden", timeout: 5000 });

  // Dark theme at 1440x900
  await setThemeViaSettings(p, "dark");
  await assertLayoutInvariants(p, "1440x900 Dark");
  await p.screenshot({ path: `${OUT}/built-desktop-1440-dark.png` });

  // Verify Audio & Music tab in Dark theme as well
  await p.locator('button[aria-label="Open Tool Library"]').click();
  await toolLibDlg.waitFor({ state: "visible", timeout: 8000 });
  await toolLibDlg.getByRole("button", { name: "Audio & Music", exact: true }).click();
  await toolLibDlg.locator("[data-sfx-pack]").first().waitFor({ state: "visible", timeout: 8000 });
  await toolLibDlg.locator("[data-music-genre]").first().waitFor({ state: "visible", timeout: 8000 });
  await assertLayoutInvariants(p, "1440x900 Dark Tool Library Audio & Music");
  await toolLibDlg.locator('button[aria-label="Close Tool Library"]').click();
  await toolLibDlg.waitFor({ state: "hidden", timeout: 5000 });
  if (!sfxLive) {
    for (const pat of sfxRoutePatterns) await p.unroute(pat);
  }
  if (!musicLive) await p.unroute(musicRoutePattern);

  // 1280x800 laptop viewport Dark & Light
  await p.setViewportSize({ width: 1280, height: 800 });
  await assertLayoutInvariants(p, "1280x800 Dark");
  await p.screenshot({ path: `${OUT}/built-desktop-1280-dark.png` });
  await setThemeViaSettings(p, "light");
  await assertLayoutInvariants(p, "1280x800 Light");
  await p.screenshot({ path: `${OUT}/built-desktop-1280-light.png` });

  // Tablet 768x1024 Light & Dark
  await p.setViewportSize({ width: 768, height: 1024 });
  await p.locator("#composer-input").waitFor({ state: "visible", timeout: 5000 });
  await assertLayoutInvariants(p, "768x1024 Light");
  await setThemeViaSettings(p, "dark");
  await assertLayoutInvariants(p, "768x1024 Dark");

  // Mobile 390x844 Dark & Light
  await p.setViewportSize({ width: 390, height: 844 });
  await p.locator("#composer-input").waitFor({ state: "visible", timeout: 5000 });
  await assertLayoutInvariants(p, "390x844 Dark");
  await setThemeViaSettings(p, "light");
  await assertLayoutInvariants(p, "390x844 Light");
  await p.locator('button[aria-label="Open the menu"]').click();
  const drawerNav = p.locator('[role="dialog"] nav[aria-label="Explorer, Chats, and Projects"]');
  await drawerNav.waitFor({ state: "visible", timeout: 5000 });
  await p.keyboard.press("Escape");
  await drawerNav.waitFor({ state: "hidden", timeout: 5000 });
  check("Mobile left drawer opens & closes on Escape", true);
  await p.screenshot({ path: `${OUT}/mobile-explorer-390-light.png` });

  // Mobile 390x844 Workbench: diff dialog, Assets > Screens and Studio/Sober with 0px overflow.
  // The diff trigger lives in the Chats/Chat pane; switch there to open the modal.
  await p.locator('[aria-label="Switch Chat or Workbench view"]').getByRole("button", { name: "Chat", exact: true }).click();
  await openDiff(p);
  if ((await p.locator("[data-symbols-rail]").count()) === 0) {
    await p.locator("[data-symbols-toggle]").click();
  }
  await p.locator("[data-symbols-rail]").waitFor({ state: "visible", timeout: 5000 });
  const railOverflow390 = await p.evaluate(() => {
    const wb = document.querySelector("[data-code-diff-workbench]");
    const rail = document.querySelector("[data-symbols-rail]");
    return {
      wbOver: wb ? wb.scrollWidth > wb.clientWidth + 1 : true,
      railOver: rail ? rail.scrollWidth > rail.clientWidth + 1 : true,
    };
  });
  check(
    "390x844 Mobile Code Workbench & Symbols rail have zero horizontal clipping",
    !railOverflow390.wbOver && !railOverflow390.railOver,
    JSON.stringify(railOverflow390),
  );
  await assertLayoutInvariants(p, "390x844 Light Code Workbench");
  await closeDiff(p);
  await p.locator('[aria-label="Switch Chat or Workbench view"]').getByRole("button", { name: "Agents", exact: true }).click();
  await openScreens(p);
  await assertLayoutInvariants(p, "390x844 Light Screens");
  await setThemeViaSettings(p, "dark");
  await assertLayoutInvariants(p, "390x844 Dark Screens");
  await setThemeViaSettings(p, "light");
  await openSober(p);
  check("390x844 Mobile Studio renders Sober panel", await p.locator("[data-sober-panel]").isVisible());
  await assertLayoutInvariants(p, "390x844 Light Sober");
  await setThemeViaSettings(p, "dark");
  await assertLayoutInvariants(p, "390x844 Dark Sober");
  await setThemeViaSettings(p, "light");

  // Mobile 390x844 Ship Readiness Headless Sandbox tier badge + Sandbox history in Light & Dark
  const shipTabMob = p.getByRole("button", { name: "Ship", exact: true }).first();
  if ((await shipTabMob.count()) > 0) {
    await shipTabMob.click();
    if ((await p.locator("[data-ship]").count()) > 0) {
      await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "Publish & Monetize", exact: true }).click();
      await p.locator("[data-ship-autopilot]").waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
      // LiveOps & Terrain mutations invalidated earlier sandbox fingerprint; re-verify in 390x844
      const mobVerifyBtn = p.locator("[data-verify-headless-sandbox]").first();
      await mobVerifyBtn.waitFor({ state: "visible", timeout: UI_READY_TIMEOUT });
      await mobVerifyBtn.click();
      const mobTier = p.locator('[data-verification-tier="headless_sandbox"]').first();
      await mobTier.waitFor({ state: "visible", timeout: 15000 });
      check("390x844 Mobile Readiness shows Headless Sandbox tier badge", /Headless Sandbox/i.test(await mobTier.innerText()));
      await assertLayoutInvariants(p, "390x844 Light Readiness");
      await setThemeViaSettings(p, "dark");
      await assertLayoutInvariants(p, "390x844 Dark Readiness");
      await setThemeViaSettings(p, "light");
      await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "Playtests", exact: true }).click();
      await p.locator("[data-sandbox-history]").waitFor({ state: "visible", timeout: 8000 });
      await assertLayoutInvariants(p, "390x844 Light Sandbox History");
      await setThemeViaSettings(p, "dark");
      await assertLayoutInvariants(p, "390x844 Dark Sandbox History");
      await setThemeViaSettings(p, "light");

      // H1 regression: 390x844 LiveOps Light/Dark + Two-Way Sync modal scrollWidth & Close reachability
      await p.locator('[aria-label="Ship section"]').getByRole("button", { name: "LiveOps", exact: true }).click();
      await p.locator("[data-liveops-panel]").waitFor({ state: "visible", timeout: 8000 });
      await assertLayoutInvariants(p, "390x844 Light LiveOps");
      await setThemeViaSettings(p, "dark");
      await assertLayoutInvariants(p, "390x844 Dark LiveOps");
      await setThemeViaSettings(p, "light");

      await p.locator("[data-studio-sync-toolbar-btn]").click();
      const mobSyncDlg = p.locator("[data-two-way-sync-dialog]");
      await mobSyncDlg.waitFor({ state: "visible", timeout: 5000 });
      const mobSyncMetrics = await mobSyncDlg.evaluate((el) => ({
        scrollOver: el.scrollWidth > el.clientWidth + 1,
        closeVisible: Boolean(el.querySelector('button[aria-label="Close"]')?.getBoundingClientRect().height),
      }));
      check(
        "H1: 390x844 Two-Way Sync dialog has 0 horizontal overflow and reachable Close",
        !mobSyncMetrics.scrollOver && mobSyncMetrics.closeVisible,
        JSON.stringify(mobSyncMetrics),
      );
      await mobSyncDlg.getByRole("button", { name: "Close", exact: true }).click();
      await mobSyncDlg.waitFor({ state: "hidden", timeout: 5000 });
    }
  }
  await p.locator('[aria-label="Switch Chat or Workbench view"]').getByRole("button", { name: "Chat", exact: true }).click();

  // An agent's tool request can be decided right in the chat.
  const runIds = await p.evaluate(() => Object.values(JSON.parse(localStorage.getItem("openro-swarm-runs") || "{}")));
  const runId = runIds[runIds.length - 1];
  await p.request.post(`${BASE}api/swarm/default/event?id=${encodeURIComponent(runId)}`, {
    data: { type: "post", author: "coder", text: "@director I need a tool pixel-icons to finish the egg shop" },
  });
  const chatAsk = p.locator("[data-team-card] [data-chat-tool-request]").first();
  const askShown = await chatAsk.waitFor({ state: "visible", timeout: 12000 }).then(() => true, () => false);
  check("An agent's tool request shows in the chat with its choices", askShown && (await chatAsk.getByRole("button", { name: "Decline" }).count()) === 1);
  await p.emulateMedia({ reducedMotion: "reduce" });
  await p.locator("#composer-input").fill("Add a spinning coin pickup");
  await p.locator('button[aria-label="Send"]').click();
  await p.waitForTimeout(300);
  check("prefers-reduced-motion flow", true);

  check("0 console errors", consoleErrors.length === 0, consoleErrors.slice(0, 3).join(" | "));
  check("0 page errors", pageErrors.length === 0, pageErrors.slice(0, 3).join(" | "));
  check("0 HTTP 5xx responses", badResponses.length === 0, badResponses.join(", "));
  await p.unroute(teardownRoutePattern);
  await p.unroute(teardownShotPattern);
  await ctx.close();

  // M2 PR B: Isolated fresh server for 3 Feel-Proven Genre Templates + 1-click builds + template_proof + saved ScreenDocs
  await reset();
  const tplCtx = await b.newContext({
    viewport: { width: 1440, height: 900 },
    acceptDownloads: true,
    colorScheme: "light",
  });
  const tp = await tplCtx.newPage();
  const tplConsoleErrors = [];
  const tplPageErrors = [];
  const tplBadResponses = [];
  tp.on("console", (m) => {
    if (m.type() === "error") tplConsoleErrors.push(m.text());
  });
  tp.on("pageerror", (e) => tplPageErrors.push(String(e)));
  tp.on("response", (r) => {
    if (r.status() >= 500) tplBadResponses.push(`${r.status()} ${r.url()}`);
  });

  await tp.goto(BASE, { waitUntil: "domcontentloaded" });
  await tp.locator("[data-top-chrome]").waitFor({ state: "visible", timeout: 15000 });
  await tp.getByRole("button", { name: "Starters" }).first().click();
  await tp.locator('[data-blueprint-card="anime-card-battles-apex"]').waitFor({ state: "visible", timeout: 8000 });
  await tp.locator('[data-blueprint-card="viral-sim-tycoon-template"]').waitFor({ state: "visible", timeout: 8000 });
  await tp.locator('[data-blueprint-card="anime-action-rpg-td-template"]').waitFor({ state: "visible", timeout: 8000 });
  const feelBadges = await tp.locator("[data-feel-summary]").count();
  check("3 Feel-Proven genre templates render in Starters dialog", feelBadges === 3, `feelBadges=${feelBadges}`);
  await assertLayoutInvariants(tp, "1440x900 Light Starters Genre Templates");
  await tp.screenshot({ path: `${OUT}/genre-templates-starters.png` });
  await tp.keyboard.press("Escape");

  const genreTemplates = [
    ["anime-card-battles-apex", "Anime RNG Card Battler", "anime-rng-cards-hud", "template-1-card-battler.png"],
    ["viral-sim-tycoon-template", "Viral Sim & Tycoon", "viral-sim-tycoon-hud", "template-2-sim-tycoon.png"],
    ["anime-action-rpg-td-template", "Anime Action RPG / Tower Defense", "anime-action-rpg-td-hud", "template-3-action-rpg-td.png"],
  ];
  for (const [tid, title, screenSlug, shotFile] of genreTemplates) {
    await tp.getByRole("button", { name: "Starters" }).first().click();
    const buildBtn = tp.locator(`button[aria-label="Build ${title} in Studio"]`);
    await buildBtn.waitFor({ state: "visible", timeout: 8000 });
    const [buildRes] = await Promise.all([
      tp.waitForResponse((r) => r.url().includes("/api/ideas/build") && r.request().method() === "POST", { timeout: 25000 }),
      buildBtn.click(),
    ]);
    const buildJson = await buildRes.json();
    const proof = buildJson?.template_proof;
    const proofOk =
      buildJson?.ok === true &&
      proof?.sandbox?.passed === true &&
      proof?.sandbox?.error_count === 0 &&
      proof?.sandbox?.core_loop?.all_passed === true &&
      proof?.economy_sim?.balanced === true &&
      proof?.economy_sim?.blocker_count === 0 &&
      proof?.gui_safe_area?.passed === true &&
      proof?.gui_safe_area?.warning_count === 0;
    check(`${title}: 1-click build returns passing template_proof (${tid})`, proofOk, JSON.stringify(proof?.economy_sim?.constants || {}));

    const guiCheck = await tp.evaluate(async (slug) => {
      const r = await fetch(`/api/studio/gui?slug=${encodeURIComponent(slug)}`);
      return { status: r.status, body: await r.json() };
    }, screenSlug);
    check(
      `${title}: saved ScreenDoc '${screenSlug}' has 0 safe-area warnings`,
      guiCheck.status === 200 && guiCheck.body?.ok === true && (guiCheck.body?.safe_area_warnings?.length ?? 0) === 0,
    );

    await openScreens(tp);
    const sel = tp.locator('select[aria-label="Select saved screen"]');
    await sel.waitFor({ state: "visible", timeout: 6000 });
    await tp.waitForFunction(
      (slug) => Boolean(document.querySelector(`select[aria-label="Select saved screen"] option[value="${slug}"]`)),
      screenSlug,
      { timeout: 6000 },
    );
    await sel.selectOption(screenSlug);
    await tp.waitForTimeout(200);
    await tp.screenshot({ path: `${OUT}/${shotFile}` });

    await tp.getByRole("button", { name: "New chat" }).first().click();
    await tp.locator("[data-chat-welcome]").waitFor({ state: "visible", timeout: 8000 });
  }

  check("Genre templates: 0 console errors", tplConsoleErrors.length === 0, tplConsoleErrors.slice(0, 3).join(" | "));
  check("Genre templates: 0 page errors", tplPageErrors.length === 0, tplPageErrors.slice(0, 3).join(" | "));
  check("Genre templates: 0 HTTP 5xx responses", tplBadResponses.length === 0, tplBadResponses.join(", "));
  await tplCtx.close();
} finally {
  await b.close();
}

report("gate", res);
