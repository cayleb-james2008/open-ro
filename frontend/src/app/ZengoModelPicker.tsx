import { useId, useState } from "react";
import { Badge } from "@/components/ui/badge";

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
  { id: "opencode-go", label: "Go", help: "Go provider" },
];
const EFFORTS: ReadonlyArray<{ id: ReasoningEffort; label: string; help: string }> = [
  { id: "low", label: "Low", help: "Quick answers" },
  { id: "medium", label: "Medium", help: "Balanced" },
  { id: "high", label: "High", help: "Most careful" },
];

export type ZengoModelPickerProps = {
  /** Redacted, display-safe status. Pass null when status has not loaded yet. */
  status: ZengoProviderStatus | null;
  provider?: ZengoProviderId;
  effort?: ReasoningEffort;
  onProviderChange?: (provider: ZengoProviderId) => void;
  onEffortChange?: (effort: ReasoningEffort) => void;
};

/** Compact model/provider selector for a narrow rail. Never reads credentials. */
export function ZengoModelPicker({
  status,
  provider: providerProp,
  effort: effortProp,
  onProviderChange,
  onEffortChange,
}: ZengoModelPickerProps) {
  const baseId = useId();
  const [localProvider, setLocalProvider] = useState<ZengoProviderId>(status?.provider ?? "opencode");
  const [localEffort, setLocalEffort] = useState<ReasoningEffort>("high");
  const provider = providerProp ?? localProvider;
  const effort = effortProp ?? localEffort;

  // Derived only from the redacted shape plus the visible choice. No key/token fields exist here.
  const connected = status?.connected === true && status.provider === provider;
  const sourceLabel = status?.source_label?.trim() || "No source reported";
  const modelCount = status?.models?.length ?? 0;

  const selectProvider = (id: ZengoProviderId) => {
    setLocalProvider(id);
    onProviderChange?.(id);
  };
  const selectEffort = (id: ReasoningEffort) => {
    setLocalEffort(id);
    onEffortChange?.(id);
  };

  return (
    <section
      data-testid="v148-zengo-model-picker"
      data-v148="zengo-model-picker"
      aria-labelledby={baseId + "-title"}
      className="card-stock @container flex min-w-0 flex-col gap-3 p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={baseId + "-title"} className="font-heading text-ui font-medium text-ink">
          Model
        </h2>
        <Badge
          role="status"
          data-testid="v148-connection-badge"
          className={connected
            ? "border-transparent bg-pill-active-bg text-pill-active-fg"
            : "border-hairline bg-board text-ink-2"}
        >
          <span
            aria-hidden
            className={"size-2 shrink-0 rounded-full " + (connected ? "bg-dot-green" : "bg-dot-amber")}
          />
          {connected ? "Connected" : "Not connected"}
        </Badge>
      </div>

      <div className="flex min-w-0 flex-wrap gap-x-5 gap-y-3 @min-[480px]:gap-x-6">
        <fieldset className="min-w-48 flex-1">
          <legend className="mb-1 text-xs font-medium text-ink-2">Provider</legend>
          <div className="flex flex-wrap gap-1.5">
            {PROVIDERS.map((item) => (
              <label
                key={item.id}
                htmlFor={baseId + "-provider-" + item.id}
                className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-hairline bg-surface px-2.5 text-sm text-ink has-checked:border-focus has-checked:bg-blue-soft focus-within:outline-2 focus-within:outline-focus focus-within:outline-offset-2"
              >
                <input
                  id={baseId + "-provider-" + item.id}
                  name={baseId + "-provider"}
                  type="radio"
                  className="size-3.5 accent-[var(--blue)]"
                  checked={provider === item.id}
                  onChange={() => selectProvider(item.id)}
                />
                <span>{item.label}</span>
              </label>
            ))}
          </div>
          <p className="mt-1 text-xs leading-4 text-ink-3">
            {PROVIDERS.find((item) => item.id === provider)?.help}
          </p>
        </fieldset>

        <fieldset className="min-w-48 flex-1">
          <legend className="mb-1 text-xs font-medium text-ink-2">Reasoning effort</legend>
          <div className="flex flex-wrap gap-1.5">
            {EFFORTS.map((item) => (
              <label
                key={item.id}
                htmlFor={baseId + "-effort-" + item.id}
                className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-hairline bg-surface px-2.5 text-sm text-ink has-checked:border-focus has-checked:bg-blue-soft focus-within:outline-2 focus-within:outline-focus focus-within:outline-offset-2"
              >
                <input
                  id={baseId + "-effort-" + item.id}
                  name={baseId + "-effort"}
                  type="radio"
                  className="size-3.5 accent-[var(--blue)]"
                  checked={effort === item.id}
                  onChange={() => selectEffort(item.id)}
                />
                <span>{item.label}</span>
              </label>
            ))}
          </div>
          <p className="mt-1 text-xs leading-4 text-ink-3">
            {EFFORTS.find((item) => item.id === effort)?.help}. Higher takes longer.
          </p>
        </fieldset>
      </div>

      <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1 border-t border-hairline pt-2">
        <span className="text-xs font-medium text-ink-2">Model</span>
        <code className="min-w-0 break-all font-mono text-sm tabular-nums text-ink">{FIXED_MODEL}</code>
        <span className="text-xs text-ink-3">Fixed for this release</span>
      </div>
      <p className="text-xs leading-4 text-ink-3">
        Connection: {sourceLabel}. {modelCount} {modelCount === 1 ? "model" : "models"} available.
      </p>
    </section>
  );
}
