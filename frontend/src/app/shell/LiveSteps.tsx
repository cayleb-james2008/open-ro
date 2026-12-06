/** Live feed of every agent step on the swarm board, shown under the live tool view.
 * Pick a ninja to follow one agent; any row opens that agent on the Swarm board. */
import { useEffect, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { TextShimmer } from "@/components/ui";
import { PixelNinja, activityFor, activityStateLabel, activityStatus, formatElapsed } from "../SwarmWorkspacePanel";
import { humanizeSwarmPost, type ActivityStep, type SwarmBoardSnapshot } from "../SwarmBoard";
import { getAgentTrace, type AgentState, type TraceEntry } from "../teamwork/api";

function stepTime(ms: number): string {
  return ms > 0 ? new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
}

function formatTracePayload(data: unknown): string {
  if (data === undefined || data === null) return "";
  if (typeof data === "string") return data;
  try {
    return JSON.stringify(data, null, 2);
  } catch {
    return String(data);
  }
}

function traceThought(entry: TraceEntry): string {
  if (!entry.data || typeof entry.data !== "object") return "";
  const d = entry.data as Record<string, unknown>;
  const raw = d.thought ?? d.preview;
  return typeof raw === "string" ? raw.trim() : "";
}

function traceToolName(entry: TraceEntry): string {
  if (!entry.data || typeof entry.data !== "object") return "";
  const d = entry.data as Record<string, unknown>;
  return typeof d.tool === "string" ? d.tool : "";
}

function traceTarget(entry: TraceEntry): string {
  if (!entry.data || typeof entry.data !== "object") return "";
  const args = (entry.data as Record<string, unknown>).args;
  if (!args || typeof args !== "object") return "";
  const a = args as Record<string, unknown>;
  for (const k of ["path", "rel", "file", "target", "url", "query", "name", "id", "key", "action"]) {
    const v = a[k];
    if (typeof v === "string" && v.trim()) return v.trim();
  }
  return "";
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
        <button type="button" onClick={onBack} aria-label="Back to Live view" className="grid size-8 place-items-center rounded-md text-ink-2 transition hover:bg-board hover:text-ink max-md:size-11">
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
  const [traceEntries, setTraceEntries] = useState<TraceEntry[]>([]);
  const [agentMeta, setAgentMeta] = useState<AgentState | null>(null);
  const sinceRef = useRef(0);
  useEffect(() => {
    setWho(member);
  }, [member]);
  const pickWho = (next: string | null) => {
    setWho(next);
    onSelectMember?.(next);
  };
  const roster = snapshot?.roster ?? [];
  const allPosts = [...(snapshot?.posts ?? [])].reverse();
  const scopedPosts = who && !autoFollow ? allPosts.filter((p) => p.author === who) : allPosts;
  const posts = scopedPosts.slice(0, 40);
  const live = Boolean(snapshot && !snapshot.dissolved);
  const teamRunId = snapshot?.team_run_id ?? null;

  useEffect(() => {
    setTraceEntries([]);
    setAgentMeta(null);
    sinceRef.current = 0;
    if (!who || !teamRunId) return;
    let active = true;
    const poll = async () => {
      try {
        const res = await getAgentTrace(teamRunId, who, sinceRef.current);
        if (!active || !res || res.ok === false) return;
        if (res.agent) setAgentMeta(res.agent);
        const entries = Array.isArray(res.trace) ? res.trace : [];
        if (entries.length > 0) {
          const maxSeq = entries.reduce((m, e) => Math.max(m, e.seq ?? 0), sinceRef.current);
          sinceRef.current = maxSeq;
          setTraceEntries((prev) => {
            const seen = new Set(prev.map((p) => p.seq));
            const next = [...prev];
            for (const e of entries) {
              if (!seen.has(e.seq)) next.push(e);
            }
            return next.slice(-120);
          });
        }
      } catch {
        /* ignore transient poll error */
      }
    };
    void poll();
    if (!live) return () => { active = false; };
    const iv = window.setInterval(() => void poll(), 2500);
    return () => {
      active = false;
      window.clearInterval(iv);
    };
  }, [who, teamRunId, live]);

  const activities = snapshot?.activity ?? [];
  const activeActivity = activityFor(snapshot, who);
  const activeBrief = who ? (snapshot?.briefs.find((b) => b.owner === who) ?? null) : null;
  const ring: Array<ActivityStep & { agent: string }> = (
    who
      ? (activeActivity?.steps ?? []).map((s) => ({ ...s, agent: who }))
      : activities
          .flatMap((a) => {
            const list: Array<ActivityStep & { agent: string }> = a.steps.map((s) => ({ ...s, agent: a.agent_id }));
            if (a.thinking && !a.steps.some((s) => s.kind === "thought" && s.summary === a.thinking)) {
              list.push({
                at_ms: a.started_at_ms || Date.now(),
                kind: "thought",
                tool: "thinking",
                target: "",
                summary: a.thinking,
                ok: true,
                agent: a.agent_id,
              });
            }
            if (a.current_tool && !a.steps.some((s) => s.kind === "tool_call" && s.tool === a.current_tool && s.target === a.target_path_or_arg)) {
              list.push({
                at_ms: a.started_at_ms || Date.now(),
                kind: "tool_call",
                tool: a.current_tool,
                target: a.target_path_or_arg,
                summary: a.last_action_summary || `Running ${a.current_tool}`,
                ok: true,
                agent: a.agent_id,
              });
            }
            return list;
          })
          .sort((a, b) => a.at_ms - b.at_ms)
  ).slice(-20).reverse();

  return (
    <section aria-label="What the team is doing" data-live-steps data-answers="5" className="flex min-h-0 flex-col border-t border-hairline">
      <div className="flex flex-none items-center gap-2 px-3 pt-3 pb-2">
        <h2 className="min-w-0 truncate text-sm font-medium text-ink">What the team is doing</h2>
        {live && (
          <span className="inline-flex items-center gap-1.5 rounded-chip bg-pill-active-bg px-2 py-0.5 text-xs font-medium text-pill-active-fg">
            Live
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
                {m.state === "active" && <span className="sr-only">(active)</span>}
              </button>
            ))}
          </div>
          {snapshot ? (
            <>
              {who && (
                <div data-agent-session-card className="mx-2 mb-2 flex flex-col gap-1.5 rounded-lg border border-hairline bg-board/50 p-2.5 text-xs">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-medium text-ink">@{who}</span>
                    <span className="rounded-chip border border-hairline bg-surface px-1.5 py-0.5 text-[11px] text-ink-2">
                      {agentMeta?.state || activityStateLabel(activeActivity?.state ?? "waiting")}
                    </span>
                    <span className="font-mono text-[11px] tabular-nums text-ink-3">
                      {agentMeta?.turns ?? activeActivity?.turns ?? 0} turns
                    </span>
                    {activeActivity ? (
                      <span className="font-mono text-[11px] tabular-nums text-ink-3">
                        {formatElapsed(activeActivity.elapsed_ms)}
                      </span>
                    ) : null}
                    {(agentMeta?.model_id || activeActivity?.active_model_call?.model_id) ? (
                      <span className="ms-auto max-w-[9rem] truncate font-mono text-[11px] text-ink-3">
                        {agentMeta?.model_id || activeActivity?.active_model_call?.model_id}
                      </span>
                    ) : null}
                  </div>
                  {activeBrief ? (
                    <p className="text-ink-2">
                      <span className="font-medium text-ink">{activeBrief.id}:</span> {activeBrief.title}
                    </p>
                  ) : null}
                  {activeActivity?.thinking ? (
                    <p aria-live="polite" className="rounded-md bg-surface/80 px-2 py-1 text-ink-2">
                      {activeActivity.thinking}
                    </p>
                  ) : null}
                </div>
              )}

              {who && traceEntries.length > 0 && (
                <div className="px-2 pb-2">
                  <p className="px-1 pb-1 text-xs font-medium text-ink-2">Session reasoning &amp; tool trace</p>
                  <ol data-agent-trace-log className="flex max-h-64 flex-col gap-1 overflow-y-auto pr-0.5">
                    {[...traceEntries].reverse().map((e) => {
                      const isReply = e.kind === "model_reply" || e.kind === "thought";
                      const isTool = e.kind === "tool_call" || e.kind === "tool_result";
                      const thought = isReply ? traceThought(e) : "";
                      const tname = isTool ? traceToolName(e) : "";
                      const target = isTool ? traceTarget(e) : "";
                      const okFlag = e.data && typeof e.data === "object" && "ok" in (e.data as Record<string, unknown>)
                        ? (e.data as Record<string, unknown>).ok === true
                        : e.kind !== "error";
                      const payload = formatTracePayload(e.data);
                      return (
                        <li key={e.seq} className="rounded-md border border-hairline/70 bg-board/40 px-2 py-1 text-xs">
                          <details>
                            <summary className="flex cursor-pointer items-center gap-1.5 py-0.5 text-ink focus-visible:outline-2 focus-visible:outline-focus">
                              <span className="font-mono text-[11px] tabular-nums text-ink-3">#{e.seq}</span>
                              <span className="rounded-sm bg-surface px-1 py-0.5 font-mono text-[11px] text-ink-2">
                                {isReply ? "reasoning" : tname || e.kind}
                              </span>
                              <span className="min-w-0 flex-1 truncate text-ink-2">
                                {thought || target || e.summary}
                              </span>
                              {!okFlag && (
                                <span className="flex-none text-[11px] font-medium text-pill-pro-fg">fail</span>
                              )}
                            </summary>
                            {payload && (
                              <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-sm bg-surface p-1.5 font-mono text-[11px] text-ink-2">
                                {payload}
                              </pre>
                            )}
                          </details>
                        </li>
                      );
                    })}
                  </ol>
                </div>
              )}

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
