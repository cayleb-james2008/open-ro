/** A team turn in the chat: the request, any questions or approvals, the live build board, and the closing summary. */
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { stopRun } from "../teamwork/api";
import { type ScriptFileDiff } from "../data";
import {
  CollapsibleUserBubble,
  CopyButton,
  FileDiffBar,
  MarkdownProse,
  RelativeTime,
} from "../Thread";
import { ApprovalGateCard } from "../affect/ApprovalGateCard";
import { BuildBoard } from "../affect/BuildBoard";
import { ACQUIRE_LABEL, isToolRequest, PixelNinja, type ToolAcquire } from "../SwarmWorkspacePanel";
import { humanizeSwarmPost, type SwarmBoardSnapshot } from "../SwarmBoard";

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
  // Remembered per run, so the next build in this chat gets a working Stop button.
  const [stoppedRun, setStoppedRun] = useState<string | null>(null);
  const stopped = Boolean(snapshot.team_run_id) && stoppedRun === snapshot.team_run_id;
  const [clarifyChoices, setClarifyChoices] = useState<Record<string, string>>({});
  const [clarifyCustom, setClarifyCustom] = useState("");
  const clarifyQuestions = snapshot.clarifying_questions ?? [];
  const awaitingUser = Boolean(snapshot.awaiting_user && clarifyQuestions.length > 0);

  // Only show genuine user prompts/answers in right-aligned bubbles (never internal @worker directives).
  const asked = snapshot.posts
    .filter((p) => p.author === "human" && !isInternalSwarmDirective(p.text.replace(/^@director\s*/i, "").replace(/^Goal:\s*/i, "")))
    .map((p) => p.text.replace(/^@director\s*/i, "").replace(/^Goal:\s*/i, "").split("\n\n[Locked Game Spec]")[0].trim())
    .filter(Boolean);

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
                          className={`inline-flex min-h-8 cursor-pointer items-center rounded-full border px-2.5 py-1 text-left text-xs transition-[background-color,border-color,color,transform] duration-(--dur-press) ease-(--ease-house) active:scale-[0.97] motion-reduce:transition-none motion-reduce:active:scale-100 focus-visible:outline-2 focus-visible:outline-focus focus-visible:outline-offset-2 max-md:min-h-11 ${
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
              className="h-8 min-w-44 flex-1 rounded-md border border-[var(--field-border)] bg-board/60 px-2.5 text-xs text-ink placeholder:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus focus-visible:outline-offset-2 max-md:h-11"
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

      {/* A team that failed before it had any tasks has nothing to show beyond the alert above. */}
      {!awaitingUser && !(stoppedMsg && !snapshot.briefs.some((b) => b.started_ms)) && (
        <BuildBoard
          snapshot={snapshot}
          stopped={Boolean(stoppedMsg)}
          onWatch={(name) => (onWatchMember ? onWatchMember(name) : onOpen())}
          openable={new Set(fileDiffs.map((d) => d.path))}
          onOpenScript={onOpenScriptDiff}
          actions={
            <div className="flex items-center gap-1">
              {live && snapshot.team_run_id && (
                <Button
                  variant="ghost"
                  size="xs"
                  disabled={stopped}
                  onClick={() => {
                    setStoppedRun(snapshot.team_run_id ?? null);
                    void stopRun(snapshot.team_run_id as string).catch(() => setStoppedRun(null));
                  }}
                  aria-label="Stop the team"
                  className="h-7 px-2 text-xs text-ink-2 hover:text-ink max-md:min-h-11"
                >
                  {stopped ? "Stopped" : "Stop"}
                </Button>
              )}
              <Button variant="ghost" size="xs" onClick={onOpen} aria-label="Open swarm board" className="h-7 px-2 text-xs text-blue hover:text-ink max-md:min-h-11">
                Open board
              </Button>
            </div>
          }
        />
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
