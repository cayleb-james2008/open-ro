import type { ZengoProviderStatus } from "./ZengoModelPicker";
import type { AdCampaignDraft, AdCreativePack } from "./RobloxAdsPanel";
import type {
  LiveOpsGrade,
  LiveOpsIntakeItem,
  LiveOpsPatchStep,
  LiveOpsPublishStage,
  LiveOpsRollbackEntry,
} from "./LiveOpsPanelV148";

// Display-only fixtures. No credential fields, no live spend and no publish callback.
export const V148_ZENGO_STATUS: ZengoProviderStatus = {
  provider: "opencode",
  connected: true,
  source_label: "OpenCode (Zen)",
  models: ["hy4-flash-free"],
};

export const V148_CAMPAIGNS: readonly AdCampaignDraft[] = [
  { id: "draft-obby-launch", name: "Obby launch teaser", objective: "Installs - soft launch", status: "draft", budgetRobux: 12000 },
  { id: "draft-coin-rush", name: "Coin rush creative", objective: "Retargeting - A/B test", status: "ready", budgetRobux: 8000 },
];

export const V148_CREATIVES: readonly AdCreativePack[] = [
  { id: "creative-a", name: "Coin rush", variant: "A", hook: "Grab the coins before the timer runs out", format: "9:16 short" },
  { id: "creative-b", name: "Speedrun", variant: "B", hook: "Beat the starter obby in one take", format: "9:16 short" },
];

export const V148_LIVEOPS_STAGES: readonly LiveOpsPublishStage[] = [
  { id: "manifest", label: "Release manifest", status: "staged" },
  { id: "canary", label: "Canary - PRIVATE staging", status: "staged" },
  { id: "rollback", label: "Rollback snapshot", status: "queued" },
  { id: "notes", label: "Patch notes", status: "queued" },
  { id: "public", label: "Public promotion (locked)", status: "blocked" },
];

export const V148_LIVEOPS_PATCH: readonly LiveOpsPatchStep[] = [
  { id: "patch-manifest", title: "Pin release manifest to build 1.49.0", owner: "Release", status: "staged" },
  { id: "patch-canary", title: "Canary to PRIVATE staging", owner: "LiveOps", status: "planned" },
];

export const V148_LIVEOPS_ROLLBACK: readonly LiveOpsRollbackEntry[] = [
  { id: "rollback-148", target: "place-1.48.0", action: "Restore snapshot", status: "ready" },
];

export const V148_LIVEOPS_INTAKE: readonly LiveOpsIntakeItem[] = [
  { id: "intake-spawn", title: "Lag report on spawn", source: "Player report", severity: "medium" },
];

export const V148_LIVEOPS_GRADES: readonly LiveOpsGrade[] = [
  { id: "grade-spawn", label: "Spawn performance", state: "graded", note: "awaiting canary" },
];
