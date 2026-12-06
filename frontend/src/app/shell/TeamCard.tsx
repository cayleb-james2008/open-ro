/** The running team in affectUI Handoff Relay + Antigravity style: right-aligned user prompt, live agent relay + tool ticker, collapsible checkpoints & brief list, bare-canvas summary + single-row diff bar. */
import { useMemo, useState } from "react";
import { AlertTriangle, Check, Circle } from "lucide-react";
import { Spinner } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { stopRun } from "../teamwork/api";
import { type ScriptFileDiff } from "../data";
import {
  CollapsibleUserBubble,
  CopyButton,
  FileChipButton,
  FileDiffBar,
  MarkdownProse,
  RelativeTime,
  formatWorkDuration,
  isLikelyCodePath,
} from "../Thread";
import { ApprovalGateCard } from "../affect/ApprovalGateCard";
import { HandoffRelay, type RelayAgent, type RelayLiveActivity } from "../affect/HandoffRelay";
import { ACQUIRE_LABEL, isToolRequest, PixelNinja, type ToolAcquire } from "../SwarmWorkspacePanel";
import { humanizeSwarmPost, type SwarmBoardSnapshot } from "../SwarmBoard";

function extractFilePaths(text: string): string[] {
  const seen = new Set<string>();
  const matches = text.match(/`([^`]+)`|(?:src\/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+|(?:ServerScriptService|ReplicatedStorage|StarterPlayer|StarterGui)\.[A-Za-z0-9_.]+)/g) ?? [];
  for (const m of matches) {
    const clean = m.replace(/^`+|`+$/g, "");
    if (isLikelyCodePath(clean)) seen.add(clean);
  }
  return [...seen];
}

function isInternalSwarmDirective(text: string): boolean {
  const t = text.trim();
  if (!t) return true;
  if (/^@(?:builder|worker|coder|designer|tycoon|growth|tester|tester_2|verifier|world|art|audio|ui|systems|researcher|coordinator)\b/i.test(t)) {
    return true;
  }
  return /^\[(?:brief|claim|done|bounce|clarify|stall_recovery)\]/i.test(t);
}

function cleanUserSummary(text: string): string {
  return text
    .replace(/^(?:@[A-Za-z0-9_-]+\s+)+/, "")
    .replace(/^\[(?:done|brief|clarify)\]\s*/i, "")
    .trim();
}

export function TeamCard({
  snapshot,
  fileDiffs = [],
  updatedAtMs,
  onOpen,
  onWatchMember,
  onOpenScriptDiff,
  onEditPrompt,
  toolAcquire,
  clarifyBusy = false,
  onSubmitClarifyAnswers,
  onOpenSettings,
  onRetry,
}: {
  snapshot: SwarmBoardSnapshot;
  fileDiffs?: ScriptFileDiff[];
  updatedAtMs?: number | null;
  onOpen: () => void;
  onWatchMember?: (member: string) => void;
  onOpenScriptDiff?: (path: string) => void;
  onEditPrompt?: (text: string) => void;
  /** Agents' tool requests, approved right here in the chat (shared with the board). */
  toolAcquire?: ToolAcquire;
  clarifyBusy?: boolean;
  onSubmitClarifyAnswers?: (answers: Record<string, string>, extraText?: string) => void;
  onOpenSettings?: () => void;
  onRetry?: () => void;
}) {
  const done = snapshot.briefs.filter((b) => b.status === "verified").length;
  const total = snapshot.briefs.length;
  const running = snapshot.briefs.find((b) => b.status === "in_progress" || b.status === "awaiting_verification") ?? null;
  const latestPost = [...snapshot.posts].reverse().find((p) => p.author !== "human") ?? null;
  const live = !snapshot.dissolved;
  // A worker that hit an error posts it to the board; say so here, where the person is looking, instead of "Working".
  const stoppedMsg = live && latestPost && /stopped on error:/.test(latestPost.text) ? latestPost.text.replace(/^.*?stopped on error:\s*/, "").replace(/\s*\(Details:.*\)\s*$/, "") : null;
  const requests = toolAcquire
    ? snapshot.posts.filter((p) => {
        const phase = toolAcquire.acquire[p.seq]?.state ?? "requested";
        return p.author !== "human" && isToolRequest(p) && (phase === "requested" || phase === "building");
      })
    : [];
  // Collapsed by default so the thread stays calm and scannable until clicked.
  const [expanded, setExpanded] = useState(false);
  const [stopped, setStopped] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [clarifyChoices, setClarifyChoices] = useState<Record<string, string>>({});
  const [clarifyCustom, setClarifyCustom] = useState("");
  const clarifyQuestions = snapshot.clarifying_questions ?? [];
  const awaitingUser = Boolean(snapshot.awaiting_user && clarifyQuestions.length > 0);

  const orderedBriefs = [...snapshot.briefs].sort((a, b) => {
    const rank = (s: string) => (s === "in_progress" || s === "awaiting_verification" ? 0 : s === "changes_requested" ? 1 : s === "pending" ? 2 : 3);
    return rank(a.status) - rank(b.status);
  });
  const visibleBriefs = showAll ? orderedBriefs : orderedBriefs.slice(0, 6);
  const hiddenCount = orderedBriefs.length - visibleBriefs.length;

  const latestSummary = latestPost ? humanizeSwarmPost(latestPost.text).summary : "";
  const echoesBrief = Boolean(
    latestSummary && snapshot.briefs.some((b) => latestSummary.toLowerCase().includes(b.title.toLowerCase())),
  );
  const showLatestPost = Boolean(live && !awaitingUser && latestPost && latestSummary && !echoesBrief);

  // Only show genuine user prompts/answers in right-aligned bubbles (never internal @worker directives).
  const asked = snapshot.posts
    .filter((p) => p.author === "human" && !isInternalSwarmDirective(p.text.replace(/^@director\s*/i, "").replace(/^Goal:\s*/i, "")))
    .map((p) => p.text.replace(/^@director\s*/i, "").replace(/^Goal:\s*/i, "").split("\n\n[Locked Game Spec]")[0].trim())
    .filter(Boolean);

  const mentionedFiles = useMemo(() => {
    const files = new Set<string>();
    for (const fd of fileDiffs) files.add(fd.path);
    for (const p of snapshot.posts.slice(-24)) {
      for (const path of extractFilePaths(p.text)) files.add(path);
    }
    return [...files].slice(0, 8);
  }, [fileDiffs, snapshot.posts]);

  const approxDurationSec = Math.max(4, (snapshot.posts.length || snapshot.briefs.length || 1) * 6);
  const stepSummaryCount = total > 0 ? `${done}/${total} steps` : `${snapshot.roster.length} agents`;
  const finalAssistantSummary = latestPost && latestPost.is_done
    ? cleanUserSummary(humanizeSwarmPost(latestPost.text).summary)
    : done < total
      ? `Stopped with ${done} of ${total} ${total === 1 ? "task" : "tasks"} done. Tell me what to do next.`
      : `All ${total} ${total === 1 ? "task" : "tasks"} finished and verified. Tell me what to build next.`;

  const resolvedChoices = useMemo(() => {
    const out: Record<string, string> = {};
    for (const q of clarifyQuestions) {
      out[q.id] = clarifyChoices[q.id] || q.options[0]?.id || "";
    }
    return out;
  }, [clarifyChoices, clarifyQuestions]);

  const relayAgents = useMemo<RelayAgent[]>(() => {
    const workers = snapshot.roster.filter(
      (m) => m.name !== snapshot.director && m.name !== "human" && m.name !== "owner",
    );
    const list = workers.length > 0 ? workers : snapshot.roster;
    return list.map((m) => {
      const act = snapshot.activity.find((a) => a.agent_id === m.name);
      const ownedBriefs = snapshot.briefs.filter((b) => b.owner === m.name);
      const hasRunning =
        act?.state === "running_tool" ||
        act?.state === "thinking" ||
        act?.state === "retrying" ||
        ownedBriefs.some((b) => b.status === "in_progress" || b.status === "awaiting_verification");
      const allDone =
        !live ||
        act?.state === "done" ||
        (ownedBriefs.length > 0 && ownedBriefs.every((b) => b.status === "verified"));
      return {
        id: m.name,
        name: m.name,
        role: m.role,
        turns: act?.turns ?? 0,
        state: hasRunning ? "active" : allDone ? "done" : "idle",
        avatar: (
          <span className="rounded-sm ring-1 ring-surface">
            <PixelNinja name={m.name} size={16} />
          </span>
        ),
      };
    });
  }, [live, snapshot.activity, snapshot.briefs, snapshot.director, snapshot.roster]);

  const activeWorkerRows = useMemo(() => {
    if (!live) return [];
    return snapshot.activity
      .filter((a) => a.agent_id !== snapshot.director && a.agent_id !== "human")
      .sort((a, b) => {
        const score = (x: typeof a) =>
          x.state === "running_tool" ? 0 : x.state === "thinking" || x.state === "retrying" ? 1 : x.thinking ? 2 : 3;
        return score(a) - score(b);
      })
      .slice(0, 6);
  }, [live, snapshot.activity, snapshot.director]);

  const liveActivity = useMemo<RelayLiveActivity | null>(() => {
    if (!live) return null;
    const active =
      snapshot.activity.find((a) => a.state === "running_tool" || a.state === "thinking" || a.state === "retrying") ??
      snapshot.activity[0];
    if (active) {
      return {
        agent: active.agent_id,
        tool: active.current_tool || undefined,
        target: active.target_path_or_arg || undefined,
        summary: active.last_action_summary || undefined,
        thinking: active.thinking || undefined,
        turns: active.turns ?? 0,
      };
    }
    if (running) {
      return { agent: running.owner, summary: running.title };
    }
    return null;
  }, [live, running, snapshot.activity]);

  return (
    <div className="flex flex-col gap-3" data-team-card>
      {(asked.length ? asked : [snapshot.goal.split("\n\n[Locked Game Spec]")[0].trim()]).filter(Boolean).map((text, i) => (
        <CollapsibleUserBubble key={i} text={text} onEditPrompt={onEditPrompt} />
      ))}

      {awaitingUser && (
        <section
          aria-label="Clarifying design questions"
          data-clarify-card
          className="classical-card flex flex-col gap-3 rounded-card border border-hairline bg-surface p-3.5"
        >
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <h3 className="text-sm font-medium text-ink">Quick design check before building</h3>
              <p className="text-xs text-ink-2">Pick your preferences or add a note: I’ll lock the game spec and start the team.</p>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            {clarifyQuestions.map((q) => {
              const selected = resolvedChoices[q.id] ?? "";
              return (
                <div key={q.id} className="flex flex-col gap-1.5">
                  <div className="text-xs font-medium text-ink">
                    <span className="text-ink-3">{q.header} · </span>
                    <span>{q.question}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {q.options.map((opt) => {
                      const active = selected === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          aria-pressed={active}
                          title={opt.description}
                          onClick={() => setClarifyChoices((prev) => ({ ...prev, [q.id]: opt.id }))}
                          className={`inline-flex min-h-8 cursor-pointer items-center rounded-full border px-2.5 py-1 text-left text-xs transition focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11 ${
                            active
                              ? "border-ink bg-ink text-surface"
                              : "border-hairline bg-board/60 text-ink-2 hover:bg-board hover:text-ink"
                          }`}
                        >
                          {opt.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <input
              type="text"
              value={clarifyCustom}
              onChange={(e) => setClarifyCustom(e.target.value)}
              placeholder="Optional custom twist or style note…"
              aria-label="Optional custom note"
              className="h-8 min-w-44 flex-1 rounded-md border border-hairline bg-board/60 px-2.5 text-xs text-ink placeholder:text-ink-3 outline-none focus:outline-none max-md:h-11"
            />
            <Button
              type="button"
              size="sm"
              loading={clarifyBusy}
              disabled={clarifyBusy || !onSubmitClarifyAnswers}
              onClick={() => onSubmitClarifyAnswers?.(resolvedChoices, clarifyCustom)}
              className="max-md:min-h-11"
            >
              Start Building
            </Button>
          </div>
        </section>
      )}

      {stoppedMsg && (
        <div role="alert" className="mb-2 flex flex-col gap-2 rounded-card border border-hairline bg-pill-warn-bg px-3 py-2.5 text-sm text-pill-warn-fg">
          <span><strong className="font-medium">The team stopped.</strong> {stoppedMsg}</span>
          <div className="flex flex-wrap gap-2">
            {onOpenSettings && <Button type="button" size="sm" variant="outline" onClick={onOpenSettings} className="bg-surface max-md:min-h-11">Open Settings</Button>}
            {onRetry && <Button type="button" size="sm" onClick={onRetry} className="max-md:min-h-11">Try again</Button>}
          </div>
        </div>
      )}

      {!awaitingUser && (
        <HandoffRelay
          agents={relayAgents}
          live={live}
          statusTitle={
            live
              ? (total > 0
                  ? `Working · ${done} of ${total} done`
                  : `Working · ${relayAgents.length} agents`)
              : `Worked for ${formatWorkDuration(approxDurationSec)} · ${done}/${total} tasks`
          }
          stepSummaryCount={stepSummaryCount}
          liveActivity={liveActivity}
          liveFeed={
            live && (activeWorkerRows.length > 0 || orderedBriefs.length > 0) ? (
              <ul data-multi-agent-feed aria-live="polite" aria-label="Team progress" className="m-0 flex list-none flex-col divide-y divide-hairline/60 border-t border-hairline/50 p-0">
                {(orderedBriefs.length > 0
                  ? orderedBriefs.slice(0, 6).map((b) => {
                      const act = activeWorkerRows.find((w) => w.agent_id === b.owner);
                      const isActive = b.status === "in_progress" || b.status === "awaiting_verification";
                      return {
                        key: b.id,
                        owner: b.owner,
                        title: b.title,
                        state: b.status === "verified" ? "done" : b.status === "changes_requested" ? "retry" : isActive ? "active" : "queued",
                        note: isActive ? act?.thinking || act?.last_action_summary || "Working on it" : "",
                      };
                    })
                  : activeWorkerRows.map((w) => ({
                      key: w.agent_id,
                      owner: w.agent_id,
                      title: w.last_action_summary || "Working",
                      state: "active",
                      note: w.thinking || "",
                    }))
                ).map((r) => (
                  <li key={r.key}>
                    <button
                      type="button"
                      onClick={() => (onWatchMember ? onWatchMember(r.owner) : onOpen())}
                      title={`Watch ${r.owner} work`}
                      className="flex w-full min-w-0 cursor-pointer items-start gap-2.5 rounded-lg px-1 py-2 text-left transition hover:bg-board/70 focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
                    >
                      <span className="mt-0.5 flex size-5 flex-none items-center justify-center">
                        {r.state === "done" ? (
                          <Check className="size-[18px] text-dot-green" strokeWidth={2} aria-hidden />
                        ) : r.state === "active" ? (
                          <Spinner className="size-4 text-blue" />
                        ) : r.state === "retry" ? (
                          <AlertTriangle className="size-4 text-dot-amber" strokeWidth={1.75} aria-hidden />
                        ) : (
                          <Circle className="size-4 text-ink-3" strokeWidth={1.5} aria-hidden />
                        )}
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className={`text-[15px] leading-[22px] [overflow-wrap:anywhere] ${r.state === "active" ? "font-medium text-ink" : "text-ink-2"}`}>{r.title}</span>
                        <span className="flex items-center gap-1.5 text-[13px] leading-[18px] text-ink-2">
                          <PixelNinja name={r.owner} size={14} />
                          <span className="capitalize">{r.owner}</span>
                          <span aria-hidden>·</span>
                          <span>{{ done: "Done", active: "Working", retry: "Fixing", queued: "Up next" }[r.state]}</span>
                        </span>
                        {r.note && <span className="line-clamp-2 text-[13px] leading-[18px] text-ink-2">{r.note}</span>}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : null
          }
          expanded={expanded}
          onToggleExpand={() => setExpanded((v) => !v)}
          onSelectAgent={(name) => (onWatchMember ? onWatchMember(name) : onOpen())}
          headerAction={
            <div className="flex items-center gap-1">
              {live && snapshot.team_run_id && (
                <Button
                  variant="ghost"
                  size="xs"
                  disabled={stopped}
                  onClick={() => {
                    setStopped(true);
                    void stopRun(snapshot.team_run_id as string).catch(() => setStopped(false));
                  }}
                  aria-label="Stop the team"
                  className="h-7 px-2 text-xs text-ink-2 hover:text-ink max-md:min-h-11"
                >
                  {stopped ? "Stopped" : "Stop"}
                </Button>
              )}
              <Button
                variant="ghost"
                size="xs"
                onClick={onOpen}
                aria-label="Open swarm board"
                className="h-7 px-2 text-xs text-blue hover:text-ink max-md:min-h-11"
              >
                Open board
              </Button>
            </div>
          }
        >
          <div className="ml-1 flex flex-col gap-2 border-l border-hairline pl-3">
            <div className="text-xs text-ink-3">
              Explored files, ran commands, edited files
            </div>

            {mentionedFiles.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {mentionedFiles.map((path) => {
                  const diff = fileDiffs.find((d) => d.path === path);
                  return (
                    <FileChipButton
                      key={path}
                      path={path}
                      prefixLabel={diff ? "Edited" : "Analyzed"}
                      additions={diff?.additions}
                      deletions={diff?.deletions}
                      onOpenScriptDiff={onOpenScriptDiff}
                    />
                  );
                })}
              </div>
            )}

            {snapshot.briefs.length > 0 && (
              <ol className="m-0 flex list-none flex-col gap-1 p-0">
                {visibleBriefs.map((b) => {
                  const isActive = b.status === "in_progress" || b.status === "awaiting_verification";
                  const isDone = b.status === "verified";
                  const isBounced = b.status === "changes_requested";
                  return (
                    <li key={b.id} className="flex items-center gap-2 py-0.5 text-xs">
                      {isDone ? (
                        <Check className="size-3.5 shrink-0 text-dot-green" strokeWidth={2} aria-hidden />
                      ) : isActive ? (
                        <Spinner className="size-3 shrink-0 text-blue" />
                      ) : isBounced ? (
                        <AlertTriangle className="size-3 shrink-0 text-dot-amber" strokeWidth={1.75} aria-hidden />
                      ) : (
                        <Circle className="size-3 shrink-0 text-ink-3" strokeWidth={1.5} aria-hidden />
                      )}
                      <span className={`min-w-0 flex-1 truncate ${isActive ? "font-medium text-ink" : "text-ink-2"}`}>
                        {b.title}
                      </span>
                      <button
                        type="button"
                        onClick={() => (onWatchMember ? onWatchMember(b.owner) : onOpen())}
                        aria-label={"Watch " + b.owner}
                        className="flex-none cursor-pointer rounded-sm px-1.5 py-0.5 text-xs text-ink-3 transition hover:bg-board hover:text-ink active:translate-y-px disabled:pointer-events-none disabled:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
                      >
                        @{b.owner}
                      </button>
                    </li>
                  );
                })}
                {hiddenCount > 0 && (
                  <li>
                    <button
                      type="button"
                      onClick={() => setShowAll(true)}
                      className="flex w-full cursor-pointer items-center justify-start py-1 text-xs text-ink-2 transition hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
                    >
                      Show {hiddenCount} more {hiddenCount === 1 ? "task" : "tasks"}
                    </button>
                  </li>
                )}
              </ol>
            )}

            {showLatestPost && latestPost && (
              <div className="flex items-center gap-1.5 text-xs text-ink-2">
                <button
                  type="button"
                  onClick={() => (onWatchMember ? onWatchMember(latestPost.author) : onOpen())}
                  className="flex-none cursor-pointer font-medium text-ink hover:underline"
                >
                  @{latestPost.author}
                </button>
                <span className="min-w-0 flex-1 truncate text-ink-3">
                  {latestSummary}
                </span>
              </div>
            )}
          </div>
        </HandoffRelay>
      )}

      {toolAcquire && requests.map((p) => {
        const card = toolAcquire.acquire[p.seq];
        const phase = card?.state ?? "requested";
        const busy = card?.busy ?? false;
        return (
          <ApprovalGateCard
            key={p.seq}
            title={`@${p.author} requested a tool`}
            subtitle={ACQUIRE_LABEL[phase]}
            sourceAvatar={<PixelNinja name={p.author} size={20} />}
            risk="medium"
            dataAttr={{ "data-chat-tool-request": String(p.seq) }}
            ariaLabel={`Tool request from @${p.author}`}
            secondaryActions={
              <div className="flex flex-wrap gap-2">
                {phase === "building" ? (
                  <Button size="xs" variant="outline" loading={busy} disabled={busy} onClick={() => void toolAcquire.runAcquire(p, "approve")}>Approve draft</Button>
                ) : (
                  <>
                    <Button size="xs" variant="outline" loading={busy} disabled={busy} onClick={() => void toolAcquire.runAcquire(p, "install")}>Install from library</Button>
                    <Button size="xs" variant="ghost" loading={busy} disabled={busy} onClick={() => void toolAcquire.runAcquire(p, "build")}>Build draft</Button>
                  </>
                )}
                <Button size="xs" variant="ghost" loading={busy} disabled={busy} onClick={() => void toolAcquire.runAcquire(p, "reject")}>Decline</Button>
              </div>
            }
          >
            <p className="text-sm text-ink [overflow-wrap:anywhere]">{humanizeSwarmPost(p.text).summary}</p>
            {card?.error && <p role="alert" className="text-xs text-pill-pro-fg">{card.error}</p>}
          </ApprovalGateCard>
        );
      })}

      <FileDiffBar fileDiffs={fileDiffs} onOpenScriptDiff={onOpenScriptDiff} />

      {!live && (
        <div className="group/msg flex flex-col gap-1.5 py-0.5">
          <MarkdownProse text={finalAssistantSummary} onOpenScriptDiff={onOpenScriptDiff} />
          <div className="flex items-center gap-2 pt-0.5">
            <CopyButton
              text={finalAssistantSummary}
              label="Copy swarm summary"
              className="opacity-0 group-hover/msg:opacity-100 group-focus-within/msg:opacity-100 [@media(hover:none)]:opacity-100"
            />
            <RelativeTime tsMs={updatedAtMs} />
          </div>
        </div>
      )}
    </div>
  );
}
