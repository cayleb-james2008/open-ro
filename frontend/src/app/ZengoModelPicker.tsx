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
export type ZengoProviderId = ZengoProviderStatus["provider"];

const FIXED_MODEL = "hy4-flash-free" as const;
const PROVIDERS: ReadonlyArray<{ id: ZengoProviderId; label: string; help: string }> = [
  { id: "opencode", label: "Zen", help: "Hosted OpenCode" },
  { id: "opencode-go", label: "Go", help: "Local CLI / Go provider" },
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
  effort: ReasoningEffort;
  onProviderChange: (provider: ZengoProviderId) => void;
  onEffortChange: (effort: ReasoningEffort) => void;
  onClose: () => void;
};

/**
 * OpenRO adapter for the Hermes-style picker. Builds a grouped, searchable
 * catalog from redacted provider status only — no credential is read, stored
 * or displayed. Provider/model and effort selections keep the existing
 * /api/config + /api/zengo/config callers in App.tsx unchanged.
 */
export function ZengoModelPicker({
  statuses,
  provider,
  effort,
  onProviderChange,
  onEffortChange,
  onClose,
}: ZengoModelPickerProps) {
  const activeStatus = statuses.find((s) => s.provider === provider);
  const sourceLabel = activeStatus?.source_label?.trim() || "No source reported";
  const modelCount = activeStatus?.models?.length ?? 0;

  const groups = useMemo<PickerGroup[]>(() => {
    const providerGroups = PROVIDERS.map((item): PickerGroup => {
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
        rows: models.map((model) => ({
          id: item.id + ":" + model,
          label: model,
          searchText: model + " " + item.label + " " + item.id + " " + item.help,
          meta: /-flash\b/i.test(model) ? "Flash" : undefined,
          badge: /-free\b/i.test(model) ? { label: "Free", tone: "mint" as const } : undefined,
          current: item.id === provider && model === FIXED_MODEL,
        })),
      };
    });

    providerGroups.push({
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
    });

    return providerGroups;
  }, [statuses, provider, effort]);

  const onSelect = (selection: PickerSelection) => {
    if (selection.groupId === "effort") {
      const value = selection.rowId.slice("effort:".length);
      if (value === "low" || value === "medium" || value === "high") onEffortChange(value);
    } else {
      const value = selection.rowId.slice(0, selection.rowId.indexOf(":"));
      if (value === "opencode" || value === "opencode-go") onProviderChange(value);
    }
    onClose();
  };

  return (
    <HermesModelPicker
      groups={groups}
      currentLabel={FIXED_MODEL + " · " + provider + " · " + effort}
      onSelect={onSelect}
      onCancel={onClose}
      footerNote={
        (activeStatus?.connected === true ? "Connected" : "Not connected")
        + " · " + sourceLabel + ". " + modelCount + (modelCount === 1 ? " model" : " models") + " available."
      }
    />
  );
}
