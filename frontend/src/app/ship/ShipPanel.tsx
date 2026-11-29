import { Suspense, lazy, memo, useEffect, useState } from "react";
import { Check, FolderOpen, FolderSync, FlaskConical, Images, Monitor, Palette, Radio, RefreshCw, Rocket, ShieldCheck, Smartphone, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";
import { SegmentedControl, SegmentedControlItem } from "@/components/ui/segmented-control";
import { call, projUrl, type StudyStatus } from "./api";
import { ShipIntentPanel, ShipReadinessEvidence, type ShipIntentView } from "./ShipIntentPanel";
import { PublishPanel } from "./PublishPanel";
import { EconomyBalanceSimCard } from "./EconomyBalanceSimCard";
import { MonetizationAuditCard } from "./MonetizationAuditCard";
import { PublishGuardCard } from "./PublishGuardCard";
import { ReadinessAutopilot } from "./ReadinessAutopilot";
import { EconomySimulatorCard } from "./EconomySimulatorCard";
import { MonetizationPackCard } from "../MonetizationPackCard";
import type { Place } from "../data";
import type { Ship, StudioDeviceProfile } from "./useShip";

const LiveOpsPanel = lazy(() => import("./LiveOpsPanel").then((m) => ({ default: m.LiveOpsPanel })));
const AssetsPanel = lazy(() => import("./AssetsPanel").then((m) => ({ default: m.AssetsPanel })));
const ArtStudioPanel = lazy(() => import("./ArtStudioPanel").then((m) => ({ default: m.ArtStudioPanel })));
const PlaytestPanel = lazy(() => import("./PlaytestPanel").then((m) => ({ default: m.PlaytestPanel })));

type Section = "publish" | "liveops" | "assets" | "art" | "playtests";
const SECTIONS: { id: Section; label: string; Icon: typeof Rocket }[] = [
  { id: "publish", label: "Publish & Monetize", Icon: Rocket },
  { id: "liveops", label: "LiveOps", Icon: Radio },
  { id: "assets", label: "Assets", Icon: Images },
  { id: "art", label: "Art & Refs", Icon: Palette },
  { id: "playtests", label: "Playtests", Icon: FlaskConical },
];

// Primary views: intent -> proposal -> approval -> evidence. Legacy SECTIONS
// remain as secondary evidence views (existing gates and deep diagnostics).
const INTENT_VIEWS: ReadonlyArray<{ id: ShipIntentView; label: string; Icon: typeof Rocket }> = [
  { id: "publish", label: "Publish & manage", Icon: Rocket },
  { id: "readiness", label: "Readiness", Icon: ShieldCheck },
  { id: "growth", label: "Growth & ads", Icon: Radio },
];

/** The Ship & Monetize surface: readiness autopilot, live-ops control plane, publish readiness, monetization pack, assets, and playtests. */
export const ShipPanel = memo(function ShipPanel({
  ship,
  studioOk,
  place,
  onOpenProjects,
  onOpenSettings,
  onInstalledMonetization,
  onRunPlaytest,
  onOpenCodeDiff,
  onOpenViewport,
  initialSection = "publish",
}: {
  ship: Ship;
  studioOk: boolean;
  place?: Place | null | "error";
  onOpenProjects: () => void;
  onOpenSettings: () => void;
  onInstalledMonetization?: () => Promise<void> | void;
  onRunPlaytest?: () => Promise<void> | void;
  onOpenCodeDiff?: (scriptPath: string) => void;
  onOpenViewport?: () => void;
  initialSection?: Section;
}) {
  const [section, setSection] = useState<Section>(initialSection);
  const [intentView, setIntentView] = useState<ShipIntentView>("publish");
  const [study, setStudy] = useState<StudyStatus | null>(null);
  const [studioCheckBusy, setStudioCheckBusy] = useState<"" | "stage" | "device" | "audio">("");
  const [studioCheckStatus, setStudioCheckStatus] = useState<{ label: string; ok: boolean; detail: string } | null>(null);
  const activeId = ship.active?.id ?? null;

  const runStageContent = async () => {
    if (studioCheckBusy) return;
    setStudioCheckBusy("stage");
    try {
      const r = await ship.stageStudioContent();
      setStudioCheckStatus({
        label: r.ok ? "Staged" : "Stage",
        ok: r.ok,
        detail: r.ok ? `${r.staged_count ?? 0} file(s) staged` : r.error || "Unavailable",
      });
    } finally {
      setStudioCheckBusy("");
    }
  };

  const runVerifyDevice = async (profile: StudioDeviceProfile) => {
    if (studioCheckBusy) return;
    setStudioCheckBusy("device");
    try {
      const r = await ship.verifyStudioDevice(profile);
      const vp = profile === "phone_844x390" ? "844x390" : profile === "tablet_1024x768" ? "1024x768" : "1920x1080";
      setStudioCheckStatus({
        label: r.ok && r.passed ? `${vp} Pass` : vp,
        ok: Boolean(r.ok && r.passed),
        detail: r.mode === "studio_disconnected"
          ? "Studio disconnected"
          : r.ok && r.passed
            ? `${r.checked_buttons ?? 0} buttons checked`
            : r.error || "Issues detected",
      });
    } finally {
      setStudioCheckBusy("");
    }
  };

  const runVerifyAudio = async () => {
    if (studioCheckBusy) return;
    setStudioCheckBusy("audio");
    try {
      const r = await ship.verifyStudioAudio();
      const wavCount = Array.isArray(r.offline_wav_checks) ? r.offline_wav_checks.length : 0;
      setStudioCheckStatus({
        label: r.ok && r.passed ? "Audio Pass" : "Audio",
        ok: Boolean(r.ok && r.passed),
        detail: r.ok && r.passed
          ? `${r.studio_sounds_loaded ?? 0}/${r.studio_sounds_checked ?? 0} loaded`
          : r.live_studio_connected === false
            ? `${wavCount} WAV checked (Studio offline)`
            : r.error || "Check failed",
      });
    } finally {
      setStudioCheckBusy("");
    }
  };

  useEffect(() => {
    setSection(initialSection);
  }, [initialSection]);

  useEffect(() => {
    let live = true;
    if (!activeId || !ship.available) {
      setStudy(null);
      return;
    }
    void call<StudyStatus>(projUrl(activeId, "/study/status")).then((r) => {
      if (!live) return;
      if (r.ok && Array.isArray(r.stages)) setStudy(r as StudyStatus);
      else setStudy(null);
    });
    return () => {
      live = false;
    };
  }, [activeId, ship.available, section]);

  if (!ship.available || !ship.active) {
    return (
      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pb-4" data-ship-empty>
        {ship.error && (
          <div role="alert" className="card-stock flex items-center justify-between gap-2 border-pill-pro-bg/60 bg-pill-pro-bg/40 p-3 text-sm text-pill-pro-fg">
            <span>{ship.error}</span>
            <Button variant="outline" size="xs" onClick={() => void ship.refresh()}>
              <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
              Retry
            </Button>
          </div>
        )}
        <p className="text-sm text-ink-2">
          No setup steps. Open a project, describe the outcome you want, and approve the agent's proposal.
        </p>
        <MonetizationPackCard
          place={place ?? null}
          studioOk={studioOk}
          activeProjectId={activeId}
          onInstalled={onInstalledMonetization ?? (() => {})}
          onRunPlaytest={onRunPlaytest}
          onOpenCodeDiff={onOpenCodeDiff}
        />
        <EconomySimulatorCard projectId={activeId} studioOk={studioOk} />
        <PublishGuardCard
          studioOk={studioOk}
          hideWhenClean
          onJumpToIssue={onOpenCodeDiff}
          onFixed={onInstalledMonetization}
        />
        <MonetizationAuditCard
          studioOk={studioOk}
          hideWhenClean
          onJumpToIssue={onOpenCodeDiff}
          onRepaired={onInstalledMonetization}
        />
        <EconomyBalanceSimCard
          studioOk={studioOk}
          hideWhenClean
          onJumpToIssue={onOpenCodeDiff}
          onApplied={onInstalledMonetization}
        />
        {ship.available && (
          <div className="card-stock flex flex-col items-start gap-2.5 p-4">
            <h3 className="font-heading text-ui font-medium text-ink">Link a Roblox project to publish</h3>
            <p className="text-sm text-ink-2">
              Open or create a project to run Ship &amp; Monetization Autopilot, sync GamePasses, configure Creator Hub metadata, and publish builds live.
            </p>
            <Button variant="outline" size="sm" onClick={onOpenProjects} className="max-md:min-h-11">
              <FolderOpen className="size-4" strokeWidth={1.5} aria-hidden />
              Open Projects
            </Button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden" data-ship>
      <div className="flex min-h-9 flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h2 className="min-w-0 truncate font-heading text-ui font-medium">{ship.active.name}</h2>
          {study && (
            <div className="flex flex-wrap items-center gap-1.5" data-study-status-bar>
              <div
                className="inline-flex items-center gap-1.5 rounded-full border border-hairline bg-board/60 px-2.5 py-0.5 text-xs"
                aria-label="Project readiness stages"
              >
                {study.stages.map((st) => {
                  const active = study.stage === st.id;
                  return (
                    <span
                      key={st.id}
                      className={`inline-flex items-center gap-1 ${
                        st.done ? "font-medium text-pill-active-fg" : active ? "font-medium text-ink" : "text-ink-3"
                      }`}
                    >
                      {st.done && <Check className="size-3" strokeWidth={2} aria-hidden />}
                      <span>{st.label}</span>
                    </span>
                  );
                })}
              </div>
              <Pill
                className={
                  study.clean_room
                    ? "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
                    : "bg-pill-warn-bg px-2 py-0.5 text-xs text-pill-warn-fg"
                }
                data-clean-room-badge
              >
                <ShieldCheck className="size-3" strokeWidth={1.5} aria-hidden />
                <span>{study.clean_room ? "Clean Room" : "Deep Mode"}</span>
              </Pill>
            </div>
          )}
        </div>
        <SegmentedControl aria-label="Ship section" size="sm" className="max-w-full flex-wrap">
          {SECTIONS.map(({ id, label, Icon }) => (
            <SegmentedControlItem
              key={id}
              data-checked={section === id ? "" : undefined}
              aria-pressed={section === id}
              onClick={() => setSection(id)}
              className="gap-1 max-md:!h-11 max-md:px-2"
            >
              <Icon className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>{label}</span>
            </SegmentedControlItem>
          ))}
        </SegmentedControl>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
          <SegmentedControl aria-label="Ship intent view" size="sm" className="max-w-full flex-wrap">
            {INTENT_VIEWS.map(({ id, label, Icon }) => (
              <SegmentedControlItem
                key={id}
                data-checked={intentView === id ? "" : undefined}
                aria-pressed={intentView === id}
                onClick={() => setIntentView(id)}
                className="gap-1 max-md:!h-11 max-md:px-2"
              >
                <Icon className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{label}</span>
              </SegmentedControlItem>
            ))}
          </SegmentedControl>
        </div>
        <ShipIntentPanel projectId={ship.active.id} view={intentView} ship={ship} />
        {intentView === "publish" && (
        <details open className="mt-3 flex flex-col gap-3" data-ship-evidence>
          <summary className="w-fit cursor-pointer rounded-sm px-1 text-xs text-ink-3 outline-none transition hover:text-ink focus-visible:outline-2 focus-visible:outline-focus">
            Evidence &amp; diagnostics
          </summary>
        {section === "publish" && (
          <div className="flex flex-col gap-4">
            <ReadinessAutopilot
              projectId={ship.active.id}
              projectName={ship.active.name}
              onCompleted={async () => {
                await ship.refresh();
                await onInstalledMonetization?.();
              }}
              onOpenCodeFile={onOpenCodeDiff}
              onOpenSettings={onOpenSettings}
              onOpenSection={setSection}
            />
            <ShipReadinessEvidence projectId={ship.active.id} />
            <MonetizationPackCard
              place={place ?? null}
              studioOk={studioOk}
              activeProjectId={activeId}
              onInstalled={onInstalledMonetization ?? (() => {})}
              onRunPlaytest={onRunPlaytest}
              onOpenCodeDiff={onOpenCodeDiff}
            />
            <EconomySimulatorCard
              projectId={ship.active.id}
              studioOk={studioOk}
              onTriggerFixAction={(act) => {
                if (act === "install_monetization_pack") {
                  document.querySelector<HTMLButtonElement>("[data-install-monetization]")?.click();
                } else if (act === "add_shop_hud") {
                  onOpenCodeDiff?.("src/client/ShopPromptBridge.client.luau");
                }
              }}
            />
            <PublishPanel ship={ship} onOpenSettings={onOpenSettings} />
          </div>
        )}
        <Suspense fallback={<div className="p-3 text-sm text-ink-2">Loading section…</div>}>
          {section === "liveops" && <LiveOpsPanel ship={ship} onOpenCodeFile={onOpenCodeDiff} />}
          {section === "assets" && (
            <AssetsPanel
              ship={ship}
              onOpenSettings={onOpenSettings}
              onImportedModel={onInstalledMonetization}
              onOpenViewport={onOpenViewport}
            />
          )}
          {section === "art" && <ArtStudioPanel ship={ship} />}
          {section === "playtests" && (
            <div className="flex flex-col gap-4">
              <div
                data-ship-studio-checks
                className="card-stock flex flex-wrap items-center justify-between gap-2 px-3 py-2"
              >
                <div className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-ink">Studio Autonomous Checks</span>
                  {studioCheckStatus && (
                    <Pill
                      data-ship-studio-check-badge
                      className={studioCheckStatus.ok ? "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg" : "bg-pill-warn-bg px-2 py-0.5 text-xs text-pill-warn-fg"}
                    >
                      <span>{studioCheckStatus.label}</span>
                      <span className="font-mono">{studioCheckStatus.detail}</span>
                    </Pill>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    variant="outline"
                    size="xs"
                    data-ship-stage-content
                    loading={studioCheckBusy === "stage"}
                    disabled={studioCheckBusy !== ""}
                    onClick={() => void runStageContent()}
                    className="bg-surface max-md:min-h-11"
                  >
                    <FolderSync className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Stage Art/Audio</span>
                  </Button>
                  <Button
                    variant="outline"
                    size="xs"
                    data-ship-verify-phone
                    loading={studioCheckBusy === "device"}
                    disabled={studioCheckBusy !== ""}
                    onClick={() => void runVerifyDevice("phone_844x390")}
                    className="bg-surface max-md:min-h-11"
                  >
                    <Smartphone className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Verify 844x390</span>
                  </Button>
                  <Button
                    variant="outline"
                    size="xs"
                    data-ship-verify-desktop
                    disabled={studioCheckBusy !== ""}
                    onClick={() => void runVerifyDevice("desktop_1920x1080")}
                    className="bg-surface max-md:min-h-11"
                  >
                    <Monitor className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Verify Desktop</span>
                  </Button>
                  <Button
                    variant="outline"
                    size="xs"
                    data-ship-verify-audio
                    loading={studioCheckBusy === "audio"}
                    disabled={studioCheckBusy !== ""}
                    onClick={() => void runVerifyAudio()}
                    className="bg-surface max-md:min-h-11"
                  >
                    <Volume2 className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Verify Audio</span>
                  </Button>
                </div>
              </div>
              <PlaytestPanel ship={ship} studioOk={studioOk} onJumpToIssue={onOpenCodeDiff} />
            </div>
          )}
        </Suspense>
        </details>
        )}
      </div>
    </div>
  );
});
