/** Live feed of every agent step on the swarm board, shown under the embedded Studio view.
 * Pick a ninja to follow one agent; any row opens that agent on the Swarm board. */
import { useState } from "react";
import { TextShimmer } from "@/components/ui";
import { PixelNinja } from "../SwarmWorkspacePanel";
import type { SwarmBoardSnapshot } from "../SwarmBoard";

function firstLine(text: string): string {
  return text.replace(/^@\S+\s*/, "").split("\n")[0].trim();
}

export function LiveSteps({
  snapshot,
  onOpenMember,
}: {
  snapshot: SwarmBoardSnapshot | null;
  onOpenMember: (member: string | null) => void;
}) {
  const [who, setWho] = useState<string | null>(null);
  const roster = snapshot?.roster ?? [];
  const posts = [...(snapshot?.posts ?? [])].reverse().filter((p) => !who || p.author === who).slice(0, 40);
  const live = Boolean(snapshot && !snapshot.dissolved);

  return (
    <section aria-label="What the team is doing" data-live-steps className="flex min-h-0 flex-col border-t border-hairline">
      <div className="flex flex-none items-center gap-2 px-3 pt-3 pb-2">
        <h2 className="min-w-0 truncate text-sm font-medium text-ink">What the team is doing</h2>
        {live && (
          <span className="inline-flex items-center gap-1.5 rounded-chip bg-pill-active-bg px-2 py-0.5 text-xs font-medium text-pill-active-fg">
            <span className="size-1.5 rounded-full bg-dot-green" aria-hidden />Live
          </span>
        )}
        {snapshot && (
          <button type="button" onClick={() => onOpenMember(who)} className="ms-auto whitespace-nowrap rounded-md px-1.5 py-1 text-sm text-blue hover:underline">
            Open board
          </button>
        )}
      </div>

      {!snapshot ? (
        <p className="px-3 pb-4 text-sm text-ink-2">
          No team is running. Type <span className="font-mono text-ink">/swarm</span> and your game idea in the chat, and every step the agents take shows up here.
        </p>
      ) : (
        <>
          <div role="group" aria-label="Follow one agent" className="flex flex-none gap-1.5 overflow-x-auto px-3 pb-2">
            <button
              type="button"
              aria-pressed={who === null}
              onClick={() => setWho(null)}
              className={"grid h-10 min-w-10 place-items-center rounded-lg border px-2 text-xs font-medium transition " + (who === null ? "border-ink text-ink" : "border-hairline text-ink-2 hover:text-ink")}
            >
              All
            </button>
            {roster.map((m) => (
              <button
                key={m.name}
                type="button"
                aria-pressed={who === m.name}
                aria-label={"Follow " + m.name}
                title={m.name + " (" + m.role + ")"}
                onClick={() => setWho(who === m.name ? null : m.name)}
                className={"relative grid size-10 flex-none place-items-center rounded-lg border transition " + (who === m.name ? "border-ink" : "border-transparent hover:border-hairline")}
              >
                <PixelNinja name={m.name} size={32} />
                {m.state === "active" && <span className="absolute -right-0.5 -bottom-0.5 size-2.5 rounded-full border-2 border-surface bg-dot-green" aria-hidden />}
              </button>
            ))}
          </div>
          <ol className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto px-2 pb-2">
            {posts.length === 0 && <li className="px-2 py-3 text-sm text-ink-2">No steps yet.</li>}
            {posts.map((p, i) => (
              <li key={p.seq}>
                <button
                  type="button"
                  onClick={() => onOpenMember(p.author)}
                  className={"flex w-full min-w-0 flex-col gap-0.5 rounded-lg px-2.5 py-2 text-left text-sm transition hover:bg-board " + (i === 0 && live ? "bg-board/70" : "")}
                >
                  <span className="flex min-w-0 items-baseline gap-1.5">
                    <span className="font-medium text-ink">@{p.author}</span>
                    {p.mentions[0] && <span className="truncate text-xs text-ink-3">to @{p.mentions[0]}</span>}
                    <span className="ms-auto flex-none font-mono text-xs tabular-nums text-ink-3">#{p.seq}</span>
                  </span>
                  {i === 0 && live ? (
                    <TextShimmer className="line-clamp-2">{firstLine(p.text) || p.kind}</TextShimmer>
                  ) : (
                    <span className="line-clamp-2 text-ink-2">{firstLine(p.text) || p.kind}</span>
                  )}
                </button>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
