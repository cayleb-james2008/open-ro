/** The running team in Antigravity / Claude Desktop style: right-aligned user prompt, collapsed-by-default work trace pill, clickable indented trace, bare-canvas summary + single-row diff bar. */
import { useMemo, useState } from "react";
import { AlertTriangle, Check, ChevronDown, Circle } from "lucide-react";
import { Spinner, TextShimmer } from "@/components/ui";
import { Button } from "@/components/ui/button";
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

export function TeamCard({
  snapshot,
  fileDiffs = [],
  updatedAtMs,
  onOpen,
  onWatchMember,
  onOpenScriptDiff,
  toolAcquire,
}: {
  snapshot: SwarmBoardSnapshot;
  fileDiffs?: ScriptFileDiff[];
  updatedAtMs?: number | null;
  onOpen: () => void;
  onWatchMember?: (member: string) => void;
  onOpenScriptDiff?: (path: string) => void;
  /** Agents' tool requests, approved right here in the chat (shared with the board). */
  toolAcquire?: ToolAcquire;
}) {
  const done = snapshot.briefs.filter((b) => b.status === "verified").length;
  const total = snapshot.briefs.length;
  const running = snapshot.briefs.find((b) => b.status === "in_progress" || b.status === "awaiting_verification") ?? null;
  const latestPost = [...snapshot.posts].reverse().find((p) => p.author !== "human") ?? null;
  const live = !snapshot.dissolved;
  const requests = toolAcquire
    ? snapshot.posts.filter((p) => {
        const phase = toolAcquire.acquire[p.seq]?.state ?? "requested";
        return p.author !== "human" && isToolRequest(p) && (phase === "requested" || phase === "building");
      })
    : [];
  // Collapsed by default so the thread stays calm and scannable until clicked.
  const [expanded, setExpanded] = useState(false);
  const [showAll, setShowAll] = useState(false);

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
  const showLatestPost = Boolean(live && latestPost && latestSummary && !echoesBrief);

  // What you said to the team, oldest first, without the board addressing.
  const asked = snapshot.posts
    .filter((p) => p.author === "human")
    .map((p) => p.text.replace(/^@director\s*/i, "").replace(/^Goal:\s*/i, "").trim())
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
    ? humanizeSwarmPost(latestPost.text).summary
    : `All ${total} ${total === 1 ? "task" : "tasks"} finished and verified. Tell me what to build next.`;

  return (
    <div className="flex flex-col gap-3" data-team-card>
      {(asked.length ? asked : [snapshot.goal]).map((text, i) => (
        <CollapsibleUserBubble key={i} text={text} />
      ))}

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            aria-expanded={expanded}
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex min-h-8 min-w-0 max-w-full cursor-pointer items-center gap-2 rounded-full border border-hairline bg-surface/80 px-3 py-1 text-left text-xs text-ink-2 outline-none transition hover:bg-board/70 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
          >
            {live ? (
              <Spinner className="size-3 shrink-0 text-ink-2" />
            ) : (
              <Check className="size-3 shrink-0 text-dot-green" strokeWidth={2} aria-hidden />
            )}
            <span className="flex flex-none -space-x-1">
              {snapshot.roster.slice(0, 3).map((m) => (
                <span key={m.name} className="rounded-sm ring-1 ring-surface">
                  <PixelNinja name={m.name} size={18} />
                </span>
              ))}
            </span>
            {live ? (
              <TextShimmer className="min-w-0 truncate font-medium text-ink">
                {running ? `Thinking · ${running.title}` : `Thinking · ${snapshot.roster.length} agents`}
              </TextShimmer>
            ) : (
              <span className="truncate font-medium text-ink">
                Worked for {formatWorkDuration(approxDurationSec)}
              </span>
            )}
            <ChevronDown
              className={`size-3.5 shrink-0 text-ink-3 duration-(--dur-swap) ease-(--ease-house) motion-safe:transition-transform ${expanded ? "rotate-0" : "-rotate-90"}`}
              strokeWidth={1.75}
              aria-hidden
            />
            <span className="inline-flex flex-none items-center gap-1 font-mono text-xs tabular-nums text-ink-3">
              <Circle className="size-2.5 text-ink-3" strokeWidth={2} aria-hidden />
              <span>{stepSummaryCount}</span>
            </span>
          </button>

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

        {expanded && (
          <div className="ml-2 flex flex-col gap-2 border-l border-hairline pl-3.5">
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
        )}
      </div>

      {toolAcquire && requests.map((p) => {
        const card = toolAcquire.acquire[p.seq];
        const phase = card?.state ?? "requested";
        const busy = card?.busy ?? false;
        return (
          <section key={p.seq} data-chat-tool-request className="flex flex-col gap-2 rounded-card border border-hairline bg-surface px-3 py-2.5">
            <p className="flex min-w-0 items-center gap-2 text-sm text-ink">
              <PixelNinja name={p.author} size={20} />
              <span className="font-medium">@{p.author}</span>
              <span className="min-w-0 flex-1 truncate text-ink-2">{humanizeSwarmPost(p.text).summary}</span>
              <span className="flex-none text-xs text-ink-3">{ACQUIRE_LABEL[phase]}</span>
            </p>
            {card?.error && <p role="alert" className="text-xs text-pill-pro-fg">{card.error}</p>}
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
          </section>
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
