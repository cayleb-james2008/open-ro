/** The running team in Antigravity style: prompt block, live focus phrase, collapsible step checklist. */
import { useState } from "react";
import { AlertTriangle, Check, ChevronDown, Circle } from "lucide-react";
import { Spinner, TextShimmer } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { ACQUIRE_LABEL, isToolRequest, PixelNinja, type ToolAcquire } from "../SwarmWorkspacePanel";
import { humanizeSwarmPost, type SwarmBoardSnapshot } from "../SwarmBoard";

export function TeamCard({
  snapshot,
  onOpen,
  onWatchMember,
  toolAcquire,
}: {
  snapshot: SwarmBoardSnapshot;
  onOpen: () => void;
  onWatchMember?: (member: string) => void;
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
  const [expanded, setExpanded] = useState(live);
  const [showAll, setShowAll] = useState(false);

  const orderedBriefs = [...snapshot.briefs].sort((a, b) => {
    const rank = (s: string) => (s === "in_progress" || s === "awaiting_verification" ? 0 : s === "changes_requested" ? 1 : s === "pending" ? 2 : 3);
    return rank(a.status) - rank(b.status);
  });
  const visibleBriefs = showAll ? orderedBriefs : orderedBriefs.slice(0, 4);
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

  return (
    <div className="flex flex-col gap-3" data-team-card>
      {(asked.length ? asked : [snapshot.goal]).map((text, i) => (
        <div
          key={i}
          className="w-full rounded-panel border border-hairline bg-board/70 px-3.5 py-2.5 text-sm leading-relaxed text-ink whitespace-pre-wrap [overflow-wrap:anywhere]"
        >
          {text}
        </div>
      ))}

      {live ? (
        <div className="flex items-center gap-2 text-xs text-ink-2">
          <Spinner className="size-3.5 shrink-0 text-ink-2" />
          <TextShimmer className="min-w-0 flex-1 truncate text-sm font-medium">
            {running ? running.title : `Running ${snapshot.roster.length} agents`}
          </TextShimmer>
        </div>
      ) : (
        <div className="flex items-center gap-1.5 text-xs text-ink-2">
          <Check className="size-3.5 shrink-0 text-dot-green" strokeWidth={2} aria-hidden />
          <span>Completed {total} {total === 1 ? "task" : "tasks"}</span>
        </div>
      )}

      <section className="overflow-hidden rounded-card border border-hairline bg-surface">
        <div className="flex items-center gap-2 bg-board/35 px-3 py-2">
          <button
            type="button"
            aria-expanded={expanded}
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex min-h-8 min-w-0 flex-1 cursor-pointer items-center gap-2 text-left text-xs font-medium text-ink outline-none active:translate-y-px disabled:pointer-events-none disabled:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
          >
            <ChevronDown
              className={`size-3.5 shrink-0 text-ink-3 duration-(--dur-swap) ease-(--ease-house) motion-safe:transition-transform ${expanded ? "rotate-0" : "-rotate-90"}`}
              strokeWidth={1.75}
              aria-hidden
            />
            <span className="flex flex-none -space-x-1">
              {snapshot.roster.slice(0, 3).map((m) => (
                <span key={m.name} className="rounded-sm ring-1 ring-surface">
                  <PixelNinja name={m.name} size={20} />
                </span>
              ))}
            </span>
            <span className="truncate">Swarm steps</span>
            <span className="flex-none font-mono text-xs tabular-nums text-ink-2">
              {done}/{total}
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

        {expanded && snapshot.briefs.length > 0 && (
          <ol className="m-0 flex list-none flex-col divide-y divide-hairline border-t border-hairline p-0">
            {visibleBriefs.map((b) => {
              const isActive = b.status === "in_progress" || b.status === "awaiting_verification";
              const isDone = b.status === "verified";
              const isBounced = b.status === "changes_requested";
              return (
                <li key={b.id} className="flex items-center gap-2 px-3 py-1.5 text-xs">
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
                  className="flex w-full cursor-pointer items-center justify-center px-3 py-1.5 text-xs text-ink-2 transition hover:bg-board/50 hover:text-ink active:translate-y-px disabled:pointer-events-none disabled:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
                >
                  Show {hiddenCount} more {hiddenCount === 1 ? "task" : "tasks"}
                </button>
              </li>
            )}
          </ol>
        )}

        {showLatestPost && latestPost && (
          <div className="flex items-center gap-1.5 border-t border-hairline bg-board/25 px-3 py-1.5 text-xs text-ink-2">
            <button
              type="button"
              onClick={() => (onWatchMember ? onWatchMember(latestPost.author) : onOpen())}
              className="flex-none cursor-pointer font-medium text-ink hover:underline active:translate-y-px disabled:pointer-events-none disabled:text-ink-3"
            >
              @{latestPost.author}
            </button>
            <span className="min-w-0 flex-1 truncate text-ink-3">
              {latestSummary}
            </span>
          </div>
        )}
      </section>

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

      {!live && (
        <p className="text-sm leading-6 text-ink">
          All {total} {total === 1 ? "task" : "tasks"} finished and verified. Tell me what to build next.
        </p>
      )}
    </div>
  );
}
