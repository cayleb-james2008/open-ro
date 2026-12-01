/** Live feed of every agent step on the swarm board, shown under the live tool view.
 * Pick a ninja to follow one agent; any row opens that agent on the Swarm board. */
import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { TextShimmer } from "@/components/ui";
import { PixelNinja, activityFor, activityStateLabel, activityStatus, formatElapsed } from "../SwarmWorkspacePanel";
import { humanizeSwarmPost, type ActivityStep, type SwarmBoardSnapshot } from "../SwarmBoard";

function stepTime(ms: number): string {
  return ms > 0 ? new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
}
import { toolLabel, type AgentToolId } from "./AgentToolViewport";

/** Top of the live view: who you are watching, what tool they are in, and a way back to the board. */
export function AgentLiveHeader({
  snapshot,
  member,
  activeTool,
  following = false,
  onBack,
}: {
  snapshot: SwarmBoardSnapshot | null;
  member: string | null;
  activeTool: AgentToolId;
  /** True while the Coordinator view is auto-following the most active worker. */
  following?: boolean;
  onBack: () => void;
}) {
  const activity = activityFor(snapshot, member);
  const status = activityStatus(activity);
  const model = activity?.active_model_call?.model_id ?? "";
  return (
    <div
      data-agent-live-header
      data-live-tool={activity?.current_tool || undefined}
      data-live-target={activity?.target_path_or_arg || undefined}
      data-live-activity-state={activity?.state || undefined}
      data-live-model={model || undefined}
      data-live-status={status || undefined}
      className="flex flex-none flex-col gap-1 border-b border-hairline px-2.5 py-2"
    >
      <div className="flex items-center gap-2.5">
        <button type="button" onClick={onBack} aria-label="Back to the swarm" className="grid size-8 place-items-center rounded-md text-ink-2 transition hover:bg-board hover:text-ink max-md:size-11">
          <ArrowLeft className="size-4" strokeWidth={1.5} aria-hidden />
        </button>
        {member && <PixelNinja name={member} size={28} />}
        <p className="min-w-0 flex-1 truncate text-sm text-ink">
          <span className="font-medium">{member ? "@" + member : "All agents"}</span>
          <span className="text-ink-2">{" in " + toolLabel(activeTool)}</span>
        </p>
        {status ? (
          <span data-live-marker className={"flex-none rounded-chip border border-hairline bg-board px-2 py-0.5 text-xs " + (status === "LIVE" ? "text-pill-active-fg" : status === "STALLED" ? "text-pill-warn-fg" : "text-ink-3")}>{status.charAt(0) + status.slice(1).toLowerCase()}</span>
        ) : null}
        {following && (
          <span data-live-auto-tag className="flex-none rounded-full border border-hairline bg-board px-2 py-0.5 text-[11px] text-ink-2">
            Following most active
          </span>
        )}
      </div>
      {activity ? (
        <div className="flex min-w-0 items-baseline gap-2 pl-10 text-xs text-ink-2">
          <span className="min-w-0 flex-none font-mono text-ink">{activity.current_tool || "idle"}</span>
          <span className="min-w-0 truncate font-mono text-ink-3">{activity.target_path_or_arg || activity.last_action_summary}</span>
          <span className="flex-none">{activityStateLabel(activity.state)}</span>
          {model ? <span className="max-w-[8rem] flex-none truncate font-mono text-ink-3">{model}</span> : null}
          <span className="ms-auto flex-none font-mono tabular-nums text-ink-3">{formatElapsed(activity.elapsed_ms)}</span>
        </div>
      ) : null}
    </div>
  );
}

export function LiveSteps({
  snapshot,
  member = null,
  autoFollow = false,
  onSelectMember,
  onOpenMember,
}: {
  snapshot: SwarmBoardSnapshot | null;
  member?: string | null;
  /** While auto-following, clicking the shown ninja pins it instead of clearing it. */
  autoFollow?: boolean;
  onSelectMember?: (member: string | null) => void;
  onOpenMember: (member: string | null) => void;
}) {
  const [who, setWho] = useState<string | null>(member);
  useEffect(() => {
    setWho(member);
  }, [member]);
  const pickWho = (next: string | null) => {
    setWho(next);
    onSelectMember?.(next);
  };
  const roster = snapshot?.roster ?? [];
  const posts = [...(snapshot?.posts ?? [])].reverse().filter((p) => !who || p.author === who).slice(0, 40);
  const live = Boolean(snapshot && !snapshot.dissolved);
  const activities = snapshot?.activity ?? [];
  const activeActivity = activityFor(snapshot, who);
  const ring: Array<ActivityStep & { agent: string }> = (
    who
      ? (activeActivity?.steps ?? []).map((s) => ({ ...s, agent: who }))
      : activities.flatMap((a) => a.steps.map((s) => ({ ...s, agent: a.agent_id })))
  ).slice(-8).reverse();

  return (
    <section aria-label="What the team is doing" data-live-steps data-answers="5" className="flex min-h-0 flex-col border-t border-hairline">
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
          No team is running. Describe your game idea in the chat, and every step the agents take shows up here.
        </p>
      ) : (
        <>
          <div role="group" aria-label="Follow one agent" className="flex flex-none gap-1.5 overflow-x-auto px-3 pb-2">
            <button
              type="button"
              aria-pressed={who === null}
              onClick={() => pickWho(null)}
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
                onClick={() => pickWho(who === m.name && !autoFollow ? null : m.name)}
                className={"relative grid size-10 flex-none place-items-center rounded-lg border transition " + (who === m.name ? "border-ink" : "border-transparent hover:border-hairline")}
              >
                <PixelNinja name={m.name} size={32} />
                {m.state === "active" && <span className="absolute -right-0.5 -bottom-0.5 size-2.5 rounded-full border-2 border-surface bg-dot-green" aria-hidden />}
              </button>
            ))}
          </div>
          {snapshot ? (
            <>
              <p className="px-3 pb-1 text-xs font-medium text-ink-2">Recent tool steps</p>
              <ol data-live-ring aria-label="Recent agent steps" className="flex flex-none flex-col gap-0.5 px-2 pb-2">
                {ring.length === 0 ? <li className="px-2 py-2 text-xs text-ink-3">No tool steps yet.</li> : ring.map((s, i) => (
                  <li key={i} data-live-step data-live-tool={s.tool} data-live-target={s.target} data-live-ok={String(s.ok)} className="flex min-w-0 items-baseline gap-1.5 rounded-md bg-board/40 px-2 py-1 text-xs">
                    {!who ? <span className="min-w-0 flex-none font-medium text-ink">@{s.agent}</span> : null}
                    <span className="min-w-0 flex-none font-mono text-ink">{s.tool}</span>
                    <span className="min-w-0 max-w-[8rem] truncate font-mono text-ink-3">{s.target}</span>
                    <span className="min-w-0 flex-1 truncate text-ink-2">{s.summary}</span>
                    <span className="flex-none font-mono tabular-nums text-ink-3">{stepTime(s.at_ms)}</span>
                  </li>
                ))}
              </ol>
              <p className="px-3 pb-1 text-xs font-medium text-ink-2">Board posts</p>
            </>
          ) : null}
          <ol className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto px-2 pb-2">
            {posts.length === 0 && <li className="px-2 py-3 text-sm text-ink-2">No steps yet.</li>}
            {posts.map((p, i) => {
              const summary = humanizeSwarmPost(p.text).summary || p.kind;
              return (
                <li key={p.seq}>
                  <button
                    type="button"
                    title={p.text}
                    onClick={() => onOpenMember(p.author)}
                    className={"flex w-full min-w-0 flex-col gap-0.5 rounded-lg px-2.5 py-2 text-left text-sm transition hover:bg-board " + (i === 0 && live ? "bg-board/70" : "")}
                  >
                    <span className="flex min-w-0 items-baseline gap-1.5">
                      <span className="font-medium text-ink">@{p.author}</span>
                      {p.mentions[0] && <span className="truncate text-xs text-ink-3">to @{p.mentions[0]}</span>}
                      <span className="ms-auto flex-none font-mono text-xs tabular-nums text-ink-3">#{p.seq}</span>
                    </span>
                    {i === 0 && live ? (
                      <TextShimmer className="line-clamp-2">{summary}</TextShimmer>
                    ) : (
                      <span className="line-clamp-2 text-ink-2">{summary}</span>
                    )}
                  </button>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </section>
  );
}
