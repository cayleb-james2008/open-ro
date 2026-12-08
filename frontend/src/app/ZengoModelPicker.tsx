import { useMemo } from "react";

import { HermesModelPicker, type PickerGroup, type PickerSelection } from "./HermesModelPicker";

/** Redacted status only. No key, token, secret or credential field is part of this shape. */
export type ZengoProviderStatus = {
  provider: "opencode" | "opencode-go";
  connected: boolean;
  source_label: string;
  models: readonly string[];
};

export type ReasoningEffort = "low" | "medium" | "high";
export type ZengoProviderId = "antigravity" | ZengoProviderStatus["provider"];

const FIXED_MODEL = "hy4-flash-free" as const;
const DEFAULT_AGY_MODEL = "gemini-4-hydrogen-high" as const;
const AGY_MODELS: ReadonlyArray<{ id: string; meta?: string }> = [
  { id: "gemini-4-hydrogen-high", meta: "Default" },
  { id: "gemini-4-hydrogen-xhigh", meta: "XHigh" },
  { id: "gemini-4-hydrogen-medium", meta: "Medium" },
  { id: "gemini-4-hydrogen-low", meta: "Low" },
];
const PROVIDERS: ReadonlyArray<{ id: ZengoProviderStatus["provider"]; label: string; help: string }> = [
  { id: "opencode-go", label: "Go", help: "OpenCode Go (recommended)" },
  { id: "opencode", label: "Zen", help: "Hosted OpenCode" },
];
const EFFORTS: ReadonlyArray<{ id: ReasoningEffort; label: string; help: string }> = [
  { id: "low", label: "Low", help: "Quick answers" },
  { id: "medium", label: "Medium", help: "Balanced" },
  { id: "high", label: "High", help: "Most careful" },
];

export type ZengoModelPickerProps = {
  /** All redacted provider statuses from /api/zengo/status. */
  statuses: readonly ZengoProviderStatus[];
  provider: ZengoProviderId;
  model?: string;
  effort: ReasoningEffort;
  antigravityAvailable?: boolean;
  onProviderChange: (provider: ZengoProviderStatus["provider"]) => void;
  onModelChange?: (provider: ZengoProviderId, model: string, effort: ReasoningEffort) => void;
  onEffortChange: (effort: ReasoningEffort) => void;
  onClose: () => void;
};

/**
 * OpenRO adapter for the Hermes-style picker. Builds a grouped, searchable
 * catalog from Antigravity + redacted Zen/Go status only — no credential is
 * read, stored or displayed.
 */
export function ZengoModelPicker({
  statuses,
  provider,
  model,
  effort,
  antigravityAvailable = true,
  onProviderChange,
  onModelChange,
  onEffortChange,
  onClose,
}: ZengoModelPickerProps) {
  const activeModel = model?.trim() || (provider === "antigravity" ? DEFAULT_AGY_MODEL : FIXED_MODEL);
  const activeStatus = provider === "antigravity" ? undefined : statuses.find((s) => s.provider === provider);
  const sourceLabel =
    provider === "antigravity"
      ? "Antigravity CLI (agy)"
      : activeStatus?.source_label?.trim() || "No source reported";
  const modelCount =
    provider === "antigravity" ? AGY_MODELS.length : activeStatus?.models?.length ?? 0;

  const groups = useMemo<PickerGroup[]>(() => {
    const agyGroup: PickerGroup = {
      id: "provider:antigravity",
      heading: "Antigravity",
      subheading: "antigravity · " + AGY_MODELS.length,
      badge: antigravityAvailable
        ? { label: "Connected", tone: "active", title: "Local Antigravity CLI" }
        : { label: "Not connected", tone: "warn" },
      note: "Optional: Gemini 4 Hydrogen via the Antigravity app you are signed in to",
      rows: AGY_MODELS.map((item) => ({
        id: "antigravity:" + item.id,
        label: item.id,
        searchText: item.id + " Gemini 4 Hydrogen Antigravity agy",
        meta: item.meta,
        current: provider === "antigravity" && activeModel === item.id,
      })),
    };

    const zengoGroups = PROVIDERS.map((item): PickerGroup => {
      const status = statuses.find((s) => s.provider === item.id);
      const listed = (status?.models ?? []).filter((m) => typeof m === "string" && m.trim().length > 0);
      const models = listed.length ? listed : [FIXED_MODEL];

      return {
        id: "provider:" + item.id,
        heading: item.label,
        subheading: item.id + " · " + models.length,
        badge: status?.connected === true
          ? { label: "Connected", tone: "active", title: "Redacted connection status" }
          : { label: "Not connected", tone: "warn" },
        note: item.help,
        rows: models.map((m) => ({
          id: item.id + ":" + m,
          label: m,
          searchText: m + " " + item.label + " " + item.id + " " + item.help,
          meta: /-flash\b/i.test(m) ? "Flash" : undefined,
          badge: /-free\b/i.test(m) ? { label: "Free", tone: "mint" as const } : undefined,
          current: item.id === provider && activeModel === m,
        })),
      };
    });

    const effortGroup: PickerGroup = {
      id: "effort",
      heading: "Reasoning effort",
      subheading: "Higher takes longer",
      rows: EFFORTS.map((item) => ({
        id: "effort:" + item.id,
        label: item.label,
        searchText: item.label + " " + item.help + " reasoning effort",
        meta: item.help,
        current: item.id === effort,
      })),
    };

    return [...zengoGroups, agyGroup, effortGroup];
  }, [statuses, provider, activeModel, effort, antigravityAvailable]);

  const onSelect = (selection: PickerSelection) => {
    if (selection.groupId === "effort") {
      const value = selection.rowId.slice("effort:".length);
      if (value === "low" || value === "medium" || value === "high") onEffortChange(value);
    } else {
      const sep = selection.rowId.indexOf(":");
      const selectedProvider = selection.rowId.slice(0, sep);
      const selectedModel = selection.rowId.slice(sep + 1);
      if (selectedProvider === "antigravity") {
        const nextEffort: ReasoningEffort = selectedModel.endsWith("-low")
          ? "low"
          : selectedModel.endsWith("-medium")
            ? "medium"
            : "high";
        if (onModelChange) onModelChange("antigravity", selectedModel, nextEffort);
      } else if (selectedProvider === "opencode" || selectedProvider === "opencode-go") {
        if (onModelChange) onModelChange(selectedProvider, selectedModel || FIXED_MODEL, effort);
        else onProviderChange(selectedProvider);
      }
    }
    onClose();
  };

  const connected = provider === "antigravity" ? antigravityAvailable : activeStatus?.connected === true;
  return (
    <HermesModelPicker
      groups={groups}
      currentLabel={activeModel + " · " + provider + " · " + effort}
      onSelect={onSelect}
      onCancel={onClose}
      footerNote={
        (connected ? "Connected" : "Not connected")
        + " · " + sourceLabel + ". " + modelCount + (modelCount === 1 ? " model" : " models") + " available."
      }
    />
  );
}
