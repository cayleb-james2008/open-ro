import type { ReactNode } from "react";
import { Check, ChevronDown, Circle } from "lucide-react";
import { Spinner, TextShimmer } from "@/components/ui";
import { cn } from "@/components/ui";
import { useReducedMotion } from "@/motion";

export type RelayAgent = {
  id: string;
  name: string;
  role: string;
  state: "done" | "active" | "waiting" | "idle";
  turns?: number;
  avatar?: ReactNode;
};

export type RelayLiveActivity = {
  agent: string;
  tool?: string;
  target?: string;
  summary?: string;
  thinking?: string;
  turns?: number;
};

/**
 * affectUI-inspired Multi-Agent Handoff Relay card for Swarm turns in Chat:
 * pairs a horizontal clickable agent baton stepper + live tool ticker with a
 * clean docked board button, optional always-visible live feed, and collapsible detail tray.
 */
export function HandoffRelay({
  agents,
  live,
  statusTitle,
  stepSummaryCount,
  liveActivity,
  liveFeed,
  expanded,
  onToggleExpand,
  onSelectAgent,
  headerAction,
  children,
}: {
  agents: readonly RelayAgent[];
  live: boolean;
  statusTitle: string;
  stepSummaryCount: string;
  liveActivity?: RelayLiveActivity | null;
  liveFeed?: ReactNode;
  expanded: boolean;
  onToggleExpand: () => void;
  onSelectAgent?: (name: string) => void;
  headerAction?: ReactNode;
  children?: ReactNode;
}) {
  const reduced = useReducedMotion();

  return (
    <section
      data-handoff-relay
      className="classical-card flex flex-col gap-2.5 rounded-panel border border-hairline bg-surface/85 p-3 text-ink"
    >
      {/* Top status bar with docked Open board action */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          aria-expanded={expanded}
          onClick={onToggleExpand}
          className="inline-flex min-h-8 min-w-0 flex-1 cursor-pointer items-center gap-2 rounded-full border border-hairline bg-board/65 px-3 py-1 text-left text-xs text-ink-2 outline-none transition-[background-color,color,border-color] duration-(--dur-press) ease-(--ease-house) hover:bg-board hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
        >
          {live ? (
            <Spinner className="size-3 shrink-0 text-blue" />
          ) : (
            <Check className="size-3 shrink-0 text-dot-green" strokeWidth={2} aria-hidden />
          )}
          {live ? (
            <TextShimmer active={!reduced} className="min-w-0 truncate font-medium text-ink">
              {statusTitle}
            </TextShimmer>
          ) : (
            <span className="truncate font-medium text-ink">{statusTitle}</span>
          )}
          <ChevronDown
            className={cn(
              "size-3.5 shrink-0 text-ink-3 duration-(--dur-swap) ease-(--ease-house) motion-safe:transition-transform",
              expanded ? "rotate-0" : "-rotate-90",
            )}
            strokeWidth={1.75}
            aria-hidden
          />
          <span className="ms-auto inline-flex flex-none items-center gap-1 font-mono text-xs tabular-nums text-ink-3">
            <Circle className="size-2 text-ink-3" strokeWidth={2} aria-hidden />
            <span>{stepSummaryCount}</span>
          </span>
        </button>

        {headerAction && <div className="flex shrink-0 items-center gap-1.5">{headerAction}</div>}
      </div>

      {/* Horizontal Handoff Baton Stepper */}
      {agents.length > 0 && (
        <div
          aria-label="Agent handoff relay"
          className="flex items-center gap-1 overflow-x-auto pb-0.5"
        >
          {agents.map((ag, idx) => {
            const isActive = ag.state === "active";
            const isDone = ag.state === "done";
            return (
              <div key={ag.id} className="flex shrink-0 items-center gap-1">
                <button
                  type="button"
                  onClick={() => onSelectAgent?.(ag.name)}
                  aria-label={`Watch ${ag.name}`}
                  title={`Open @${ag.name}'s live session${ag.turns ? ` · turn ${ag.turns}` : ""}`}
                  className={cn(
                    "inline-flex min-h-7 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs transition-[background-color,border-color,color,transform] duration-(--dur-press) ease-(--ease-house) active:scale-[0.97] focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11",
                    isActive
                      ? "border-blue/45 bg-blue-soft font-medium text-ink"
                      : isDone
                        ? "border-hairline bg-board/70 text-ink-2 hover:bg-board hover:text-ink"
                        : "border-hairline/70 bg-surface/60 text-ink-3 hover:bg-board hover:text-ink",
                  )}
                >
                  {ag.avatar}
                  <span className="truncate max-w-[6.5rem]">@{ag.name}</span>
                  {ag.turns ? <span className="font-mono text-[11px] tabular-nums text-ink-3">t{ag.turns}</span> : null}
                  {isDone && <Check className="size-3 shrink-0 text-dot-green" strokeWidth={2} aria-hidden />}
                  {isActive && <Spinner className="size-3 shrink-0 text-blue" />}
                </button>
                {idx < agents.length - 1 && (
                  <span
                    aria-hidden
                    className={cn(
                      "h-px w-3 shrink-0",
                      isDone ? "bg-dot-green/50" : isActive ? "bg-blue/60" : "bg-hairline",
                    )}
                  />
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Live active tool / step ticker */}
      {live && liveActivity && (
        <div
          data-relay-live-ticker
          aria-live="polite"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-hairline/70 bg-board/50 px-2.5 py-1.5 text-xs text-ink-2"
        >
          <Spinner className="size-3 shrink-0 text-blue" />
          <span className="font-medium text-ink">@{liveActivity.agent}</span>
          {liveActivity.turns ? (
            <span className="font-mono text-[11px] tabular-nums text-ink-3">t{liveActivity.turns}</span>
          ) : null}
          {liveActivity.tool && (
            <code className="rounded-sm bg-surface px-1.5 py-0.5 font-mono text-xs text-ink">
              {liveActivity.tool}
            </code>
          )}
          <span className="min-w-0 flex-1 truncate text-ink-2">
            {liveActivity.target || liveActivity.thinking || liveActivity.summary || "Working…"}
          </span>
        </div>
      )}

      {live && liveFeed}

      {expanded && children}
    </section>
  );
}
