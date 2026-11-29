import { memo, useEffect, useState } from "react";
import {
  AlertTriangle,
  Box,
  Check,
  ChevronDown,
  Circle,
  FileCode,
  FileDiff,
  GitPullRequest,
  RefreshCw,
  Terminal,
  Trash2,
  X,
} from "lucide-react";
import { TextShimmer } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { AdaptiveAgentCards } from "./AdaptiveAgentCards";
import type { CreatorHubSetupResult } from "./ship/api";
import { Spinner } from "@/components/ui/spinner";
import { Pill } from "@/components/kibo-ui/pill";
import { useReducedMotion } from "@/motion";
import {
  BUILD_PHASES,
  FAILURE,
  agentText,
  classify,
  plain,
  stepInfo,
  type BuildPhaseId,
  type BuildStreamPhase,
  type Idea,
  type PendingProposal,
  type Row,
  type ScriptFileDiff,
} from "./data";

const STEP_ICONS = {
  doc: FileCode,
  box: Box,
  trash: Trash2,
  check: Check,
} as const;

const PHASE_ORDER: BuildPhaseId[] = ["planning", "compiling", "checking", "playtest", "repair"];

function formatElapsed(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function WorkingBanner({ label, phase }: { label: string; phase?: BuildStreamPhase | null }) {
  const reduce = useReducedMotion();
  const [elapsed, setElapsed] = useState(0);
  const activeIdx = phase ? Math.max(0, PHASE_ORDER.indexOf(phase.phase)) : 0;

  useEffect(() => {
    setElapsed(0);
    const id = window.setInterval(() => {
      setElapsed((n) => n + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [label]);

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col gap-2 py-1 text-sm text-ink"
    >
      <div className="flex items-center gap-2">
        <Spinner className="size-3.5 shrink-0 text-ink-2" />
        <TextShimmer active={!reduce} className="min-w-0 flex-1 text-sm font-medium [overflow-wrap:anywhere]">
          {phase?.label || label}
        </TextShimmer>
        {elapsed >= 1 && (
          <span className="shrink-0 font-mono text-xs tabular-nums text-ink-3">
            {formatElapsed(elapsed)}
          </span>
        )}
      </div>

      {phase && (
        <ol className="m-0 ml-1.5 flex list-none flex-col gap-1 border-l border-hairline pl-3.5 p-0">
          {BUILD_PHASES.map((step, idx) => {
            const done = idx < activeIdx;
            const current = idx === activeIdx || (phase.phase === "repair" && step.id === "playtest");
            return (
              <li key={step.id} className="flex flex-col gap-0.5">
                <div className="flex items-center gap-2">
                  {done ? (
                    <Check className="size-3.5 shrink-0 text-dot-green" strokeWidth={2} aria-hidden />
                  ) : current ? (
                    <Spinner className="size-3 shrink-0 text-blue" />
                  ) : (
                    <Circle className="size-3 shrink-0 text-ink-3/70" strokeWidth={1.5} aria-hidden />
                  )}
                  <span
                    className={`text-xs ${
                      done
                        ? "text-ink-2"
                        : current
                          ? "font-medium text-ink"
                          : "text-ink-3"
                    }`}
                  >
                    {step.label}
                  </span>
                  {current && phase.phase === "repair" && (
                    <span className="rounded-chip bg-pill-warn-bg px-2 py-0.5 text-xs font-medium text-pill-warn-fg">
                      Auto-repair
                    </span>
                  )}
                </div>
                {current && phase.detail && (
                  <span className="pl-5 text-xs text-ink-3 [overflow-wrap:anywhere]">{phase.detail}</span>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}

export function UserPrompt({ text }: { text: string; fresh?: boolean }) {
  return (
    <div className="w-full">
      <div className="w-full rounded-panel border border-hairline bg-board/70 px-3.5 py-2.5 text-sm leading-relaxed text-ink whitespace-pre-wrap [overflow-wrap:anywhere]">
        {text}
      </div>
    </div>
  );
}

export function AgentMessage({
  text,
  bad,
  whole,
  fresh,
  projectId,
  onPrefillPrompt,
  onQuickCreatorHubSetup,
  onOpenShip,
  onRetry,
  retryDisabled,
}: {
  text: string;
  bad?: boolean;
  whole?: boolean;
  fresh?: boolean;
  projectId?: string | null;
  onPrefillPrompt?: (prompt: string) => void;
  onQuickCreatorHubSetup?: () => Promise<CreatorHubSetupResult | void>;
  onOpenShip?: () => void;
  onRetry?: () => void;
  retryDisabled?: boolean;
}) {
  const { plain: say, raw } = agentText(text, !!bad, !!whole);
  const needsSummary = !whole && (say.length > 240 || say.includes("\n"));
  const shortSay = needsSummary
    ? (() => {
        const firstLine = say.split("\n")[0].trim();
        const sentEnd = firstLine.search(/[.!?](?:\s|$)/);
        const cut = sentEnd > 24 && sentEnd < 220 ? firstLine.slice(0, sentEnd + 1) : firstLine.slice(0, 220).trimEnd() + "...";
        return cut;
      })()
    : say;
  const detailsBody = raw || (needsSummary ? say : "");
  return (
    <div
      role={bad ? "alert" : undefined}
      className={
        bad
          ? "flex flex-col gap-2 rounded-card border border-pill-pro-fg/30 bg-pill-pro-bg/65 px-3.5 py-2.5 text-sm leading-relaxed text-pill-pro-fg"
          : "flex flex-col gap-2 py-0.5 text-sm leading-6 text-ink"
      }
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="min-w-0 flex-1 [overflow-wrap:anywhere]">{shortSay}</p>
        {bad && onRetry && (
          <Button
            variant="outline"
            size="sm"
            disabled={retryDisabled}
            onClick={onRetry}
            className="bg-surface text-ink max-md:min-h-11"
          >
            <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
            Try again
          </Button>
        )}
      </div>

      <AdaptiveAgentCards
        text={text}
        projectId={projectId}
        onPrefillPrompt={onPrefillPrompt}
        onQuickCreatorHubSetup={onQuickCreatorHubSetup}
        onOpenShip={onOpenShip}
        onRetry={onRetry}
        retryDisabled={retryDisabled}
      />

      {detailsBody && (
        <details className={bad ? "ag-disclosure border-t border-pill-pro-fg/20 pt-2" : "ag-disclosure pt-0.5"}>
          <summary className="inline-flex min-h-7 cursor-pointer items-center gap-1 rounded-sm px-1.5 text-xs font-medium text-ink-2 outline-none transition hover:bg-board hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
            <ChevronDown className="ag-chevron size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
            <span>Details</span>
          </summary>
          <pre className="mt-1.5 whitespace-pre-wrap break-all rounded-sm bg-board p-2.5 font-mono text-xs text-ink-2">
            {detailsBody}
          </pre>
        </details>
      )}
    </div>
  );
}

export function BuildTrace({
  rows,
  working = false,
  fileDiffs = [],
  onOpenScriptDiff,
}: {
  rows: Row[];
  working?: boolean;
  fileDiffs?: ScriptFileDiff[];
  onOpenScriptDiff?: (path: string) => void;
}) {
  const rawSteps = rows.filter((r): r is Extract<Row, { kind: "step" }> => r.kind === "step");
  const verdict = rows.find((r): r is Extract<Row, { kind: "verdict" }> => r.kind === "verdict");
  const consoleRows = rows.filter((r): r is Extract<Row, { kind: "console" }> => r.kind === "console");
  const rawInfos = rawSteps.map((s) => stepInfo(s.raw));
  const consoleText = consoleRows.map((c) => c.text).join("\n");
  const diffByPath = new Map(fileDiffs.map((d) => [d.path, d]));

  // Fold "Generated ... script" immediately followed by "Wrote ..." into a single clean Studio step row.
  const displaySteps: { raw: string; info: ReturnType<typeof stepInfo> }[] = [];
  for (let i = 0; i < rawSteps.length; i++) {
    const cur = rawInfos[i];
    const next = rawInfos[i + 1];
    if (cur.stamp === "generated" && next?.stamp === "saved") {
      displaySteps.push({
        raw: `${rawSteps[i].raw}\n${rawSteps[i + 1].raw}`,
        info: { ...next, label: next.label.replace(/^Saved script /, "Generated & saved ") },
      });
      i++;
    } else {
      displaySteps.push({ raw: rawSteps[i].raw, info: cur });
    }
  }

  const stepCount = displaySteps.length;
  const editedMap = new Map<string, { path: string; name: string; additions?: number; deletions?: number }>();
  for (const fd of fileDiffs) {
    editedMap.set(fd.path, {
      path: fd.path,
      name: fd.path.split(".").pop() || fd.path,
      additions: fd.additions,
      deletions: fd.deletions,
    });
  }
  for (const { info } of displaySteps) {
    if (info.target && info.stamp === "saved" && !editedMap.has(info.target)) {
      editedMap.set(info.target, {
        path: info.target,
        name: info.target.split(".").pop() || info.target,
      });
    }
  }
  const editedFiles = [...editedMap.values()];
  const visibleEditedFiles = editedFiles.slice(0, 3);
  const extraEditedFiles = editedFiles.slice(3);

  const renderEditedRow = (f: { path: string; name: string; additions?: number; deletions?: number }) => {
    const hasDiffCounts = f.additions !== undefined || f.deletions !== undefined;
    const content = (
      <>
        <FileCode className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
        <span className="min-w-0 flex-1 truncate font-mono text-xs text-ink">{f.name}</span>
        {hasDiffCounts && (
          <span className="flex flex-none items-center gap-1.5 font-mono text-xs tabular-nums">
            <span className="text-pill-active-fg">+{f.additions ?? 0}</span>
            <span className="text-pill-pro-fg">-{f.deletions ?? 0}</span>
          </span>
        )}
      </>
    );

    if (onOpenScriptDiff) {
      return (
        <button
          key={f.path}
          type="button"
          onClick={() => onOpenScriptDiff(f.path)}
          aria-label={`Open diff for ${f.path}`}
          className="flex w-full cursor-pointer items-center gap-2 px-3 py-1 text-left text-xs transition hover:bg-board/50 focus-visible:outline-2 focus-visible:outline-focus focus-visible:outline-offset-[-2px] max-md:min-h-11"
        >
          {content}
        </button>
      );
    }
    return (
      <div key={f.path} className="flex w-full items-center gap-2 px-3 py-1 text-xs">
        {content}
      </div>
    );
  };

  return (
    <section aria-label="Studio build trace" className="flex flex-col gap-2.5">
      <details className="ag-disclosure" open={working}>
        <summary className="inline-flex min-h-8 cursor-pointer flex-wrap items-center gap-1.5 rounded-md px-1 py-0.5 text-xs text-ink-2 outline-none transition hover:bg-board/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
          <ChevronDown className="ag-chevron size-3.5 shrink-0 text-ink-3" strokeWidth={1.75} aria-hidden />
          {working ? (
            <>
              <Spinner className="size-3 shrink-0 text-ink-2" />
              <span className="font-medium text-ink">Running Studio steps</span>
            </>
          ) : (
            <span>
              {stepCount === 0
                ? "Studio build check"
                : stepCount === 1
                  ? "Completed 1 Studio step"
                  : `Completed ${stepCount} Studio steps`}
            </span>
          )}
          {verdict?.tone === "ok" && (
            <span className="inline-flex items-center gap-1 text-xs text-ink-3">
              <Check className="size-3 text-dot-green" strokeWidth={2} aria-hidden />
              <span>Playtest passed</span>
            </span>
          )}
          {verdict?.tone === "bad" && (
            <span className="inline-flex items-center gap-1 text-xs text-pill-pro-fg">
              <X className="size-3 text-dot-red" strokeWidth={2} aria-hidden />
              <span>Playtest failed</span>
            </span>
          )}
          {verdict?.tone === "warn" && (
            <span className="inline-flex items-center gap-1 text-xs text-pill-warn-fg">
              <AlertTriangle className="size-3 text-dot-amber" strokeWidth={2} aria-hidden />
              <span>Unproven</span>
            </span>
          )}
        </summary>

        <div className="ml-2 mt-1.5 flex flex-col gap-1 border-l border-hairline pl-3.5">
          {displaySteps.length > 0 && (
            <ol className="m-0 flex list-none flex-col gap-1 p-0">
              {displaySteps.map(({ raw, info }, idx) => {
                const Icon = STEP_ICONS[info.icon];
                const matchedDiff = info.target ? diffByPath.get(info.target) : undefined;
                const isScriptStep = Boolean(info.target && (info.stamp === "saved" || matchedDiff));
                return (
                  <li key={idx}>
                    <details className="ag-disclosure">
                      <summary className="flex min-h-7 cursor-pointer items-center gap-2 rounded-sm px-1 py-0.5 text-xs text-ink-2 outline-none transition hover:bg-board/50 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
                        <Icon className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                        <span className="min-w-0 truncate [overflow-wrap:anywhere]">{info.label}</span>
                        {info.target && isScriptStep && onOpenScriptDiff ? (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.preventDefault();
                              e.stopPropagation();
                              onOpenScriptDiff(info.target!);
                            }}
                            aria-label={`Inspect ${info.target} in Code & Diff`}
                            className="inline-flex max-w-[12rem] cursor-pointer items-center gap-1 rounded-sm bg-board/80 px-1.5 py-0.5 font-mono text-xs text-ink transition hover:bg-board max-md:min-h-11"
                          >
                            <span className="truncate">{info.target.split(".").pop() || info.target}</span>
                            {matchedDiff && (
                              <span className="flex-none font-mono tabular-nums">
                                <span className="text-pill-active-fg">+{matchedDiff.additions}</span>{" "}
                                <span className="text-pill-pro-fg">-{matchedDiff.deletions}</span>
                              </span>
                            )}
                          </button>
                        ) : info.target ? (
                          <code className="max-w-[12rem] truncate rounded-sm bg-board/70 px-1.5 py-0.5 font-mono text-xs text-ink-3">
                            {info.target}
                          </code>
                        ) : null}
                        <span className="ms-auto flex-none text-xs text-ink-3">{info.result}</span>
                        <ChevronDown className="ag-chevron size-3 shrink-0 text-ink-3" strokeWidth={1.5} aria-hidden />
                      </summary>
                      <pre className="mt-1 whitespace-pre-wrap break-all rounded-sm bg-board p-2 font-mono text-xs text-ink-2">
                        {raw}
                      </pre>
                    </details>
                  </li>
                );
              })}
            </ol>
          )}

          {verdict && (
            <details className="ag-disclosure mt-0.5">
              <summary className="inline-flex min-h-7 cursor-pointer items-center gap-1.5 rounded-sm px-1 text-xs font-medium text-ink-2 outline-none transition hover:bg-board/50 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
                <ChevronDown className="ag-chevron size-3 shrink-0 text-ink-3" strokeWidth={1.5} aria-hidden />
                <Terminal className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                <span>Luau console log</span>
              </summary>
              <pre className="mt-1 max-h-44 overflow-auto whitespace-pre-wrap break-all rounded-sm border border-hairline bg-surface p-2.5 font-mono text-xs text-ink">
                {verdict.raw}
                {consoleText ? `\n${consoleText}` : "\n[0 Luau runtime errors]"}
              </pre>
            </details>
          )}
        </div>
      </details>

      {verdict && verdict.tone !== "ok" && (
        <VerdictBanner tone={verdict.tone} raw={verdict.raw} consoleText={consoleText} />
      )}

      {editedFiles.length > 0 && (
        <div className="overflow-hidden rounded-card border border-hairline bg-surface">
          <div className="flex items-center justify-between gap-2 border-b border-hairline bg-board/35 px-3 py-1.5">
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink">
              <FileDiff className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
              <span>Files edited</span>
              <span className="font-mono text-xs tabular-nums text-ink-3">{editedFiles.length}</span>
            </span>
            {onOpenScriptDiff && (
              <Button
                variant="ghost"
                size="xs"
                onClick={() => onOpenScriptDiff(editedFiles[0].path)}
                aria-label={`Open diff for ${editedFiles[0].path}`}
                className="h-6 px-2 text-xs text-ink-2 hover:text-ink max-md:min-h-11"
              >
                Inspect diff
              </Button>
            )}
          </div>
          <div className="divide-y divide-hairline">
            {visibleEditedFiles.map(renderEditedRow)}
          </div>
          {extraEditedFiles.length > 0 && (
            <details className="ag-disclosure border-t border-hairline">
              <summary className="flex min-h-8 cursor-pointer items-center gap-1.5 px-3 py-1 text-xs text-ink-2 outline-none transition hover:bg-board/50 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
                <ChevronDown className="ag-chevron size-3.5 shrink-0 text-ink-3" strokeWidth={1.5} aria-hidden />
                <span>Show {extraEditedFiles.length} more files</span>
              </summary>
              <div className="divide-y divide-hairline border-t border-hairline">
                {extraEditedFiles.map(renderEditedRow)}
              </div>
            </details>
          )}
        </div>
      )}
    </section>
  );
}

export function ProposalDiffCard({
  proposal,
  busy = false,
  onInspect,
  onApply,
  onReject,
}: {
  proposal: PendingProposal;
  busy?: boolean;
  onInspect: (proposalId: string, scriptPath?: string) => void;
  onApply: (proposalId: string) => void;
  onReject: (proposalId: string) => void;
}) {
  const totalAdded = proposal.file_diffs.reduce((s, d) => s + d.additions, 0);
  const totalRemoved = proposal.file_diffs.reduce((s, d) => s + d.deletions, 0);
  const errCount = proposal.diagnostics.filter((d) => d.severity === "error").length;
  const instancesAdded = proposal.diff?.added.filter((x) => x.kind === "instance").length ?? 0;
  const isPending = proposal.status === "pending";

  const statusTone =
    proposal.status === "applied"
      ? { label: "Applied", cls: "bg-pill-active-bg text-pill-active-fg" }
      : proposal.status === "rejected"
        ? { label: "Rejected", cls: "bg-pill-pro-bg text-pill-pro-fg" }
        : { label: "Pending review", cls: "bg-pill-warn-bg text-pill-warn-fg" };

  return (
    <section
      data-proposal-card={proposal.id}
      aria-label={`Proposed change set ${proposal.id}`}
      className={`overflow-hidden rounded-card border bg-surface ${
        isPending ? "border-focus/45" : "border-hairline"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline bg-board/60 px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <GitPullRequest className="size-4 shrink-0 text-blue" strokeWidth={1.5} aria-hidden />
          <span className="truncate text-xs font-medium text-ink">Proposed Studio Changes</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Pill className="bg-board px-1.5 py-0 font-mono text-xs capitalize text-ink-2">
            {proposal.mode || "plan"}
          </Pill>
          <Pill className={`px-2 py-0 text-xs font-medium ${statusTone.cls}`}>{statusTone.label}</Pill>
        </div>
      </div>

      <div className="flex flex-col gap-2.5 p-3.5">
        <p className="text-xs leading-relaxed text-ink [overflow-wrap:anywhere]">{proposal.summary}</p>

        <div className="flex flex-wrap items-center gap-1.5">
          <Pill className="bg-board px-2 py-0.5 font-mono text-xs tabular-nums text-ink-2">
            {proposal.file_diffs.length} {proposal.file_diffs.length === 1 ? "script" : "scripts"}
          </Pill>
          {instancesAdded > 0 && (
            <Pill className="bg-tag-mint-bg px-2 py-0.5 text-xs tabular-nums text-tag-mint-fg">
              +{instancesAdded} parts
            </Pill>
          )}
          <Pill className="bg-pill-active-bg px-2 py-0.5 font-mono text-xs tabular-nums text-pill-active-fg">
            +{totalAdded}
          </Pill>
          <Pill className="bg-pill-pro-bg px-2 py-0.5 font-mono text-xs tabular-nums text-pill-pro-fg">
            -{totalRemoved}
          </Pill>
          <Pill
            className={`px-2 py-0.5 font-mono text-xs ${
              errCount > 0 ? "bg-pill-pro-bg text-pill-pro-fg" : "bg-pill-active-bg text-pill-active-fg"
            }`}
          >
            {errCount > 0 ? `${errCount} err` : "0 Luau err"}
          </Pill>
        </div>

        {proposal.file_diffs.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {proposal.file_diffs.map((fd) => (
              <Button
                key={fd.path}
                variant="outline"
                size="xs"
                onClick={() => onInspect(proposal.id, fd.path)}
                aria-label={`Inspect diff for ${fd.path}`}
                className="gap-1.5 bg-board/55 font-mono text-xs max-md:min-h-11"
              >
                <FileDiff className="size-3 text-icon" strokeWidth={1.5} aria-hidden />
                <span className="max-w-[11rem] truncate">{fd.path.split(".").pop() || fd.path}</span>
                <span className="text-pill-active-fg">+{fd.additions}</span>
                <span className="text-pill-pro-fg">-{fd.deletions}</span>
              </Button>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-1.5 border-t border-hairline pt-2.5">
          <Button
            variant="outline"
            size="xs"
            onClick={() => onInspect(proposal.id, proposal.file_diffs[0]?.path)}
            aria-label={`Inspect diff for proposal ${proposal.id}`}
            className="bg-surface max-md:min-h-11"
          >
            <FileDiff className="size-3.5" strokeWidth={1.5} aria-hidden />
            Inspect Diff
          </Button>
          {isPending && (
            <>
              <Button
                variant="default"
                size="xs"
                disabled={busy}
                onClick={() => onApply(proposal.id)}
                aria-label={`Accept and apply proposal ${proposal.id}`}
                className="max-md:min-h-11"
              >
                <Check className="size-3.5" strokeWidth={2} aria-hidden />
                Accept &amp; Apply
              </Button>
              <Button
                variant="outline"
                size="xs"
                disabled={busy}
                onClick={() => onReject(proposal.id)}
                aria-label={`Reject proposal ${proposal.id}`}
                className="bg-surface text-pill-pro-fg max-md:min-h-11"
              >
                <X className="size-3.5" strokeWidth={1.5} aria-hidden />
                Reject
              </Button>
            </>
          )}
        </div>
      </div>
    </section>
  );
}

function VerdictBanner({
  tone,
  raw,
  consoleText,
}: {
  tone: "ok" | "bad" | "warn";
  raw: string;
  consoleText?: string;
}) {
  const cfg = {
    ok: {
      badge: "Passed",
      pillCls: "bg-pill-active-bg text-pill-active-fg",
      stripeCls: "border-l-dot-green",
      Icon: Check,
      summary: "The Studio playtest ran through with zero Luau errors.",
    },
    bad: {
      badge: "Failed",
      pillCls: "bg-pill-pro-bg text-pill-pro-fg",
      stripeCls: "border-l-dot-red",
      Icon: X,
      summary: plain(raw),
    },
    warn: {
      badge: "Not proven yet",
      pillCls: "bg-pill-warn-bg text-pill-warn-fg",
      stripeCls: "border-l-dot-amber",
      Icon: AlertTriangle,
      summary: "The playtest output could not be verified, so this build counts as unproven.",
    },
  }[tone];

  return (
    <div className={`rounded-card border border-hairline border-l-2 bg-board/40 px-3 py-2.5 text-xs ${cfg.stripeCls}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Pill className={`px-2 py-0.5 text-xs font-medium ${cfg.pillCls}`}>
          <cfg.Icon className="size-3.5" strokeWidth={2} aria-hidden />
          <span>{cfg.badge}</span>
        </Pill>
        <span className="text-xs font-medium text-ink">Playtest verdict</span>
      </div>

      <p className="mt-1.5 text-sm text-ink [overflow-wrap:anywhere]">{cfg.summary}</p>

      <details className="ag-disclosure mt-2">
        <summary className="inline-flex min-h-7 cursor-pointer items-center gap-1.5 rounded-sm px-1.5 text-xs font-medium text-ink-2 outline-none transition hover:bg-surface/70 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
          <ChevronDown className="ag-chevron size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
          <Terminal className="size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
          <span>Luau console log</span>
        </summary>
        <pre className="mt-1.5 max-h-44 overflow-auto whitespace-pre-wrap break-all rounded-sm border border-hairline bg-surface p-2.5 font-mono text-xs text-ink">
          {raw}
          {consoleText ? `\n${consoleText}` : "\n[0 Luau runtime errors]"}
        </pre>
      </details>
    </div>
  );
}

export const ThreadFeed = memo(function ThreadFeed({
  lines,
  notices,
  pending,
  ideas,
  builtTitles: _builtTitles,
  canBuild,
  busy,
  buildingIdea,
  freshFrom,
  lastTriedIdea,
  buildPhase,
  latestFileDiffs = [],
  proposals = [],
  capturedFrameUrl,
  projectId,
  onPrefillPrompt,
  onQuickCreatorHubSetup,
  onOpenShip,
  onBuild,
  onOpenScriptDiff,
  onInspectProposal,
  onApplyProposal,
  onRejectProposal,
}: {
  lines: string[];
  notices: { text: string; bad?: boolean; user?: boolean }[];
  pending: { message?: string; build?: string; undo?: boolean } | undefined;
  ideas: Idea[];
  builtTitles: string[];
  canBuild: boolean;
  busy: boolean;
  buildingIdea: string | undefined;
  freshFrom: number;
  lastTriedIdea: Idea | null;
  buildPhase?: BuildStreamPhase | null;
  latestFileDiffs?: ScriptFileDiff[];
  proposals?: PendingProposal[];
  capturedFrameUrl?: string | null;
  projectId?: string | null;
  onPrefillPrompt?: (prompt: string) => void;
  onQuickCreatorHubSetup?: () => Promise<CreatorHubSetupResult | void>;
  onOpenShip?: () => void;
  onBuild: (idea: Idea) => void;
  onOpenScriptDiff?: (path: string) => void;
  onInspectProposal?: (proposalId: string, scriptPath?: string) => void;
  onApplyProposal?: (proposalId: string) => void;
  onRejectProposal?: (proposalId: string) => void;
}) {
  // Find first user turn so pre-build pitch lines do not duplicate the starter workbench.
  const firstUserIdx = lines.findIndex((l) => l.startsWith("You: "));
  const activeLines = firstUserIdx >= 0 ? lines.slice(firstUserIdx) : [];
  const items = activeLines.map(classify);

  // Count traces so we attach latestFileDiffs to the final build trace cleanly.
  let totalTraces = 0;
  let inTrace = false;
  for (const it of items) {
    if (it.kind === "step" || it.kind === "verdict" || it.kind === "console") {
      if (!inTrace) {
        totalTraces++;
        inTrace = true;
      }
      if (it.kind === "verdict") inTrace = false;
    } else {
      inTrace = false;
    }
  }

  const out: React.ReactNode[] = [];
  let traceBuffer: Row[] = [];
  let traceSeen = 0;
  let pitchedRun: { title: string; pitch: string }[] = [];

  const flushTrace = (key: string) => {
    if (!traceBuffer.length) return;
    traceSeen++;
    const isLatestTrace = traceSeen === totalTraces;
    out.push(
      <BuildTrace
        key={key}
        rows={traceBuffer}
        fileDiffs={isLatestTrace ? latestFileDiffs : undefined}
        onOpenScriptDiff={onOpenScriptDiff}
      />,
    );
    traceBuffer = [];
  };

  const flushPitched = (key: string) => {
    if (!pitchedRun.length) return;
    const liveCards = pitchedRun
      .map((it) => ({ it, live: ideas.find((x) => x.title === it.title) }))
      .filter((x): x is { it: { title: string; pitch: string }; live: Idea } => Boolean(x.live));
    pitchedRun = [];
    if (!liveCards.length) return;
    out.push(
      <div key={key} data-answers="1" className="flex flex-col gap-1.5">
        {liveCards.map(({ it, live }) => (
          <div
            key={live.id}
            className="flex items-center justify-between gap-2.5 rounded-card border border-hairline bg-surface px-3 py-2"
          >
            <div className="min-w-0 flex-1">
              <span className="block truncate text-xs font-medium text-ink">{it.title}</span>
              <span className="block truncate text-xs text-ink-2">{plain(live.pitch || it.pitch)}</span>
            </div>
            <Button
              variant="outline"
              size="xs"
              loading={buildingIdea === it.title}
              disabled={!canBuild || busy}
              onClick={() => onBuild(live)}
              aria-label={`Build ${it.title} in Studio`}
              className="shrink-0 max-md:min-h-11"
            >
              Add
            </Button>
          </div>
        ))}
      </div>,
    );
  };

  items.forEach((it, idx) => {
    const absIdx = (firstUserIdx >= 0 ? firstUserIdx : 0) + idx;
    const fresh = absIdx >= freshFrom;
    if (it.kind === "step" || it.kind === "verdict" || it.kind === "console") {
      flushPitched(`pitched-${idx}`);
      traceBuffer.push(it);
      if (it.kind === "verdict") flushTrace(`trace-${idx}`);
      return;
    }
    flushTrace(`trace-${idx}`);
    if (it.kind === "idea") {
      pitchedRun.push({ title: it.title, pitch: it.pitch });
      return;
    }
    flushPitched(`pitched-${idx}`);
    if (it.kind === "user") {
      out.push(<UserPrompt key={`u-${idx}`} text={it.text} fresh={fresh} />);
    } else if (it.kind === "agent") {
      if (/^Building it now,\s*these are my built-in steps/i.test(it.text)) {
        return;
      }
      if (/^That landed\.\s*Next,\s*I could add:/i.test(it.text)) {
        let j = idx + 1;
        let hasLiveFollowUp = false;
        while (j < items.length && items[j].kind === "idea") {
          const ideaItem = items[j];
          if (ideaItem.kind === "idea" && ideas.some((x) => x.title === ideaItem.title)) {
            hasLiveFollowUp = true;
            break;
          }
          j++;
        }
        if (!hasLiveFollowUp) return;
      }
      const isBad = FAILURE.test(it.text);
      out.push(
        <AgentMessage
          key={`a-${idx}`}
          text={it.text}
          bad={isBad}
          fresh={fresh}
          projectId={projectId}
          onPrefillPrompt={onPrefillPrompt}
          onQuickCreatorHubSetup={onQuickCreatorHubSetup}
          onOpenShip={onOpenShip}
          onRetry={isBad && lastTriedIdea ? () => onBuild(lastTriedIdea) : undefined}
          retryDisabled={!canBuild || busy}
        />,
      );
    }
  });

  flushTrace("trace-end");
  flushPitched("pitched-end");

  // Filter out duplicate notice if the exact same failure line was already persisted in the server thread.
  const tailAgentText = items.filter((r): r is Extract<Row, { kind: "agent" }> => r.kind === "agent").pop()?.text;
  notices.forEach((n, i) => {
    if (!n.user && tailAgentText && plain(n.text) === tailAgentText) return;
    out.push(
      n.user ? (
        <UserPrompt key={`n-${i}`} text={n.text} fresh />
      ) : (
        <AgentMessage
          key={`n-${i}`}
          text={n.text}
          bad={n.bad}
          whole
          fresh
          projectId={projectId}
          onPrefillPrompt={onPrefillPrompt}
          onQuickCreatorHubSetup={onQuickCreatorHubSetup}
          onOpenShip={onOpenShip}
          onRetry={n.bad && lastTriedIdea ? () => onBuild(lastTriedIdea) : undefined}
          retryDisabled={!canBuild || busy}
        />
      ),
    );
  });

  // Render pending or recently resolved RoPilot proposals inline in the Chat feed
  if (proposals.length > 0 && onInspectProposal && onApplyProposal && onRejectProposal) {
    for (const prop of proposals.slice(0, 4)) {
      out.push(
        <ProposalDiffCard
          key={`prop-${prop.id}`}
          proposal={prop}
          busy={busy}
          onInspect={onInspectProposal}
          onApply={onApplyProposal}
          onReject={onRejectProposal}
        />,
      );
    }
  }

  if (capturedFrameUrl) {
    out.push(
      <figure
        key="captured-frame"
        className="overflow-hidden rounded-card border border-hairline bg-surface p-2"
      >
        <figcaption className="mb-1.5 flex items-center justify-between text-xs text-ink-2">
          <span>Latest Roblox Studio capture</span>
          <span className="text-xs text-ink-3">Live viewport</span>
        </figcaption>
        <img
          src={capturedFrameUrl}
          alt="Latest captured Roblox Studio viewport frame"
          className="block max-h-36 w-full rounded-sm border border-hairline object-cover"
        />
      </figure>,
    );
  }

  if (pending?.message) {
    out.push(<UserPrompt key="pending-msg" text={pending.message} fresh />);
  }
  if (pending) {
    out.push(
      <WorkingBanner
        key="working"
        phase={pending.undo ? null : buildPhase}
        label={
          pending.build
            ? `Building ${pending.build} in Roblox Studio and running playtest…`
            : pending.undo
              ? "Reverting the last Studio build…"
              : "Generating Luau and preparing Studio changes…"
        }
      />,
    );
  }

  return <div className="flex flex-col gap-3">{out}</div>;
});
