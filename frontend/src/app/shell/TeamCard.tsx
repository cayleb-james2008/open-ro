/** The running team, shown in the chat: the goal you sent, progress, and the Director's latest word. */
import { ChevronRight } from "lucide-react";
import { ProgressBar, TextShimmer } from "@/components/ui";
import { PixelNinja } from "../SwarmWorkspacePanel";
import type { SwarmBoardSnapshot } from "../SwarmBoard";

export function TeamCard({ snapshot, onOpen }: { snapshot: SwarmBoardSnapshot; onOpen: () => void }) {
  const done = snapshot.briefs.filter((b) => b.status === "verified").length;
  const total = snapshot.briefs.length;
  const working = snapshot.briefs.filter((b) => b.status === "in_progress" || b.status === "awaiting_verification").length;
  const live = !snapshot.dissolved;
  // What you said to the team, oldest first, without the board addressing.
  const asked = snapshot.posts
    .filter((p) => p.author === "human")
    .map((p) => p.text.replace(/^@director\s*/i, "").replace(/^Goal:\s*/i, "").trim())
    .filter(Boolean);

  return (
    <div className="flex flex-col gap-3" data-team-card>
      {(asked.length ? asked : [snapshot.goal]).map((text, i) => (
        <p key={i} className="ms-auto max-w-[85%] rounded-2xl bg-track px-4 py-2.5 text-base text-ink">{text}</p>
      ))}
      <p className="text-sm leading-6 text-ink">
        {live
          ? `${snapshot.roster.length} agents are on it, split into ${total} ${total === 1 ? "task" : "tasks"} that never touch the same files. Click any agent in Swarm to watch what it's building live, or open the board to follow its steps.`
          : "The team finished and every task was checked. Tell me what to build next."}
      </p>
      <button
        type="button"
        onClick={onOpen}
        aria-label="Open swarm board"
        className="flex w-full min-w-0 flex-col overflow-hidden whitespace-nowrap rounded-card border border-hairline bg-surface text-left transition hover:border-ink-3 focus-visible:outline-2 focus-visible:outline-focus"
      >
        <span className="flex w-full min-w-0 items-center gap-3 px-3.5 py-2.5">
          <span className="flex flex-none -space-x-1.5">
            {snapshot.roster.slice(0, 3).map((m) => (
              <span key={m.name} className="rounded-md ring-2 ring-surface">
                <PixelNinja name={m.name} size={26} />
              </span>
            ))}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate whitespace-nowrap text-sm font-medium text-ink">
              Swarm, {snapshot.roster.length} {snapshot.roster.length === 1 ? "agent" : "agents"}
            </span>
            {live && working > 0 ? (
              <TextShimmer className="block truncate whitespace-nowrap text-xs">
                {done} of {total} tasks done, {working} working
              </TextShimmer>
            ) : (
              <span className="block truncate whitespace-nowrap text-xs text-ink-2">
                {live ? `${done} of ${total} tasks done` : "Finished, every card verified"}
              </span>
            )}
          </span>
          <span className="flex-none font-mono text-xs tabular-nums text-ink-2">
            {done}/{total}
          </span>
          <ChevronRight className="size-4 flex-none text-icon" strokeWidth={1.5} aria-hidden />
        </span>
        <ProgressBar
          value={live && total === 0 ? undefined : done}
          max={Math.max(1, total)}
          tone={!live ? "success" : "accent"}
          label="Swarm task progress"
          className="h-0.5 rounded-none"
        />
      </button>
    </div>
  );
}
