import { lazy, Suspense, useMemo, useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { ChevronDown, CircleCheck, Play, Radio, Search } from "lucide-react";
import { Spinner } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";
import {
  GoalLoopFinishPill,
  SwarmSignalPills,
  humanizeSwarmPost,
  type AgentActivity,
  type GoalLoopSummary,
  type SwarmBoardSnapshot,
  type SwarmMember,
  type SwarmPost,
} from "./SwarmBoard";
import { call, enc } from "./ship/api";

export type SwarmWorkspacePanelProps = {
  snapshot: SwarmBoardSnapshot | null;
  onPost?: (text: string) => void;
  onTick?: () => void;
  onBounce?: (briefId: string, note: string) => void;
  onDissolve?: () => void;
  busy?: boolean;
  /** Opens the Board filtered to one agent; `nonce` changes on every request so the same agent can be reopened. */
  focus?: { member: string | null; nonce: number };
  /** Opens the live view of one agent: the tool it is using and its steps. */
  onWatch?: (member: string) => void;
  /** Project slug for the local tool-acquire endpoint; defaults to the default board. */
  projectId?: string;
  /** Shared tool-request state, so approvals made in the chat show on the board too. */
  toolAcquire?: ToolAcquire;
};

type AcquirePhase = "requested" | "installing" | "building" | "ready" | "rejected";
type AcquireDecision = "install" | "build" | "approve" | "reject";
type AcquireCardState = {
  requestId: string;
  state: AcquirePhase;
  requireApproval: boolean;
  busy: boolean;
  error?: string;
};
type AcquireReply = {
  ok: boolean;
  request_id?: string;
  requestId?: string;
  state?: AcquirePhase;
  require_approval?: boolean;
  error?: string;
};

const ACQUIRE_LABEL: Record<AcquirePhase, string> = {
  requested: "Requested",
  installing: "Installing",
  building: "Draft awaiting approval",
  ready: "Ready",
  rejected: "Rejected",
};

const ACTIVITY_STATE_LABEL: Record<AgentActivity["state"], string> = {
  thinking: "Thinking",
  running_tool: "Using tool",
  waiting_verifier: "Awaiting check",
  retrying: "Retrying",
  sleeping: "Asleep",
  stopped: "Stopped",
  done: "Done",
};

export function activityStateLabel(state: string): string {
  return ACTIVITY_STATE_LABEL[state as AgentActivity["state"]] ?? state.replace(/_/g, " ");
}

export function activityFor(snapshot: SwarmBoardSnapshot | null, agent: string | null): AgentActivity | null {
  if (!snapshot || !agent) return null;
  return snapshot.activity.find((a) => a.agent_id === agent) ?? null;
}

const STALL_MS = 45_000;

/** An agent is busy while it runs a tool or waits on a model; idle ones fold into one "waiting" line. */
function isBusy(a: AgentActivity): boolean {
  return Boolean(a.current_tool || a.active_model_call);
}

/** LIVE while work is in flight; STALLED once a running action outlives the stall window. */
export function activityStatus(a: AgentActivity | null): "LIVE" | "STALLED" | "IDLE" | null {
  if (!a) return null;
  const call = a.active_model_call;
  const active = Boolean(call && (call.in_flight || call.streaming)) ||
    ["thinking", "running_tool", "waiting_verifier", "retrying"].includes(a.state);
  if (!active) return "IDLE";
  const age = Number.isFinite(a.elapsed_ms) && a.elapsed_ms >= 0
    ? a.elapsed_ms
    : Math.max(0, Date.now() - a.started_at_ms);
  return age > STALL_MS ? "STALLED" : "LIVE";
}

export function formatElapsed(ms: number): string {
  if (!Number.isFinite(ms) || ms < 0) return "0s";
  if (ms < 1000) return (ms / 1000).toFixed(1) + "s";
  if (ms < 60_000) return Math.floor(ms / 1000) + "s";
  return Math.floor(ms / 60_000) + "m " + Math.floor((ms % 60_000) / 1000) + "s";
}

/** Declarative label only: the server resolves the real allow-listed tool id. */
function inferToolId(text: string): string {
  const words = text.toLowerCase().match(/[a-z0-9._-]+/g) ?? [];
  const idx = words.findIndex((w) => w === "tool" || w === "kit" || w === "skill" || w === "pack");
  const candidate = idx >= 0 && idx + 1 < words.length ? words[idx + 1] : "requested-tool";
  const raw = candidate.replace(/[^a-z0-9_-]/g, "-");
  return raw.replace(/^-+|-+$/g, "").slice(0, 64) || "requested-tool";
}

function prevCard(card: AcquireCardState | undefined, requestId: string): AcquireCardState {
  return card ?? { requestId, state: "requested", requireApproval: false, busy: false };
}

/** Tool requests from agents (install, build, approve, reject), shared by the board and the chat so a decision shows in both. */
export function useToolAcquire(projectId?: string) {
  const [acquire, setAcquire] = useState<Record<number, AcquireCardState>>({});
  const acquireUrl = "/api/projects/" + encodeURIComponent(projectId ?? "default") + "/tool-acquire";
  async function runAcquire(post: SwarmPost, decision: AcquireDecision) {
    const key = post.seq;
    const requestId = acquire[key]?.requestId ?? "post-" + post.seq;
    const reason =
      decision === "approve"
        ? "Owner approved the declarative draft"
        : decision === "reject"
          ? "Owner rejected this tool request"
          : decision === "install"
            ? "Install from allow-listed library"
            : "Build a declarative draft";
    setAcquire((prev) => ({
      ...prev,
      [key]: {
        requestId,
        state: prev[key]?.state ?? "requested",
        requireApproval: prev[key]?.requireApproval ?? false,
        busy: true,
        error: undefined,
      },
    }));
    const reply = await call<AcquireReply>(acquireUrl, {
      request_id: requestId,
      tool_id: inferToolId(post.text),
      actor: decision === "approve" ? "owner" : "human",
      at: new Date().toISOString(),
      decision,
      reason,
    });
    if (!reply.ok) {
      const current: AcquireCardState = prevCard(acquire[key], requestId);
      setAcquire((prev) => ({
        ...prev,
        [key]: { ...current, busy: false, error: reply.error ?? "The server did not accept this request." },
      }));
      return;
    }
    const nextState: AcquirePhase =
      reply.state ?? (decision === "build" ? "building" : decision === "reject" ? "rejected" : "ready");
    setAcquire((prev) => ({
      ...prev,
      [key]: {
        requestId: reply.request_id ?? reply.requestId ?? requestId,
        state: nextState,
        requireApproval: reply.require_approval ?? (nextState === "building"),
        busy: false,
      },
    }));
  }

  return { acquire, runAcquire };
}
export type ToolAcquire = ReturnType<typeof useToolAcquire>;

/** A board post where an agent asks for a tool, kit, skill or pack. */
export function isToolRequest(p: SwarmPost): boolean {
  return p.kind === "tool_request" || /need(s)? (a |the )?(tool|kit|skill|pack)/i.test(p.text);
}

export { ACQUIRE_LABEL };
export type { AcquirePhase };

const TeamGraph = lazy(() => import("./shell/TeamGraph"));
const GRAPH_ART = { Ninja: PixelNinja, Gate: ShrineGate };

type View = "overview" | "board" | "members" | "graph";
const VIEWS: ReadonlyArray<{ id: View; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "board", label: "Board" },
  { id: "members", label: "Members" },
  { id: "graph", label: "Graph" },
];
const NINJA_COLORS = ["#fb923c", "#38bdf8", "#a3e635", "#c084fc", "#f472b6", "#22d3ee", "#fbbf24", "#f87171", "#34d399", "#818cf8"];
// s suit, h headband, f face, e eyes. Each agent gets its own suit colour.
const NINJA_ROWS = [
  "....ssss....",
  "...ssssss...",
  "..hhhhhhhhhh",
  "..sffffffs.h",
  "..sfeffefs..",
  "..ssssssss..",
  "...ssssss...",
  "..ssssssss..",
  ".ssssssssss.",
  ".ss.ssss.ss.",
];

function hue(name: string): string {
  let n = 0;
  for (let i = 0; i < name.length; i++) n = (n * 31 + name.charCodeAt(i)) >>> 0;
  return NINJA_COLORS[n % NINJA_COLORS.length];
}

/** Darker shade of a #rrggbb colour, for the headband. */
function shade(hex: string): string {
  const v = parseInt(hex.slice(1), 16);
  const c = (x: number) => Math.round(x * 0.45).toString(16).padStart(2, "0");
  return "#" + c(v >> 16) + c((v >> 8) & 255) + c(v & 255);
}

/** Original pixel ninja avatar, one suit colour per agent. No bee, mascot or external artwork. */
export function PixelNinja({ name, size = 36 }: { name: string; size?: number }) {
  const suit = hue(name);
  const fill: Record<string, string> = { s: suit, h: shade(suit), f: "#f6d7bd", e: "#16131c" };
  return (
    <svg width={size} height={size} viewBox="-1 -1 14 12" shapeRendering="crispEdges" role="img" aria-label={name + " avatar"} className="shrink-0 rounded-md bg-board">
      {NINJA_ROWS.flatMap((row, y) =>
        [...row].map((cell, x) =>
          cell === "." ? null : <rect key={x + ":" + y} x={x} y={y} width="1" height="1" fill={fill[cell]} />,
        ),
      )}
    </svg>
  );
}

// Pixel shrine gate (torii) for the Graph view: k beams, p pillars.
const GATE_ROWS = [
  "k..............k",
  "kkkkkkkkkkkkkkkk",
  ".kkkkkkkkkkkkkk.",
  "...pp......pp...",
  "..kkkkkkkkkkkk..",
  "...pp......pp...",
  "...pp......pp...",
  "...pp......pp...",
  "...pp......pp...",
  "...pp......pp...",
  "...pp......pp...",
  "..pppp....pppp..",
];

export function ShrineGate({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 16 12" shapeRendering="crispEdges" aria-hidden className={"block w-full fill-current " + (className ?? "")}>
      {GATE_ROWS.flatMap((row, y) => [...row].map((c, x) => (c === "." ? null : <rect key={x + ":" + y} x={x} y={y} width="1" height="1" />)))}
    </svg>
  );
}

export function SwarmWorkspacePanel({ snapshot, onPost, onTick, onBounce, onDissolve, busy, focus, onWatch, projectId, toolAcquire }: SwarmWorkspacePanelProps) {
  const baseId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const [view, setView] = useState<View>("overview");
  const [search, setSearch] = useState("");
  const [memberSearch, setMemberSearch] = useState("");
  const [draft, setDraft] = useState("");
  const [goalLoop, setGoalLoop] = useState<GoalLoopSummary | null>(null);
  const own = useToolAcquire(projectId);

  useEffect(() => {
    const pid = projectId?.trim();
    if (!pid) {
      setGoalLoop(null);
      return;
    }
    let cancelled = false;
    void call<{ goals?: GoalLoopSummary[] }>(`/api/projects/${enc(pid)}/goals`).then((res) => {
      if (!cancelled && res.ok && Array.isArray(res.goals) && res.goals.length > 0) {
        setGoalLoop(res.goals[0]);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [projectId, snapshot?.posts?.length]);
  // Busy agents' timers tick every second between board polls.
  const [now, setNow] = useState(() => Date.now());
  const receivedAt = useMemo(() => Date.now(), [snapshot]); // re-stamped on each new snapshot
  const anyBusy = Boolean(snapshot?.activity?.some(isBusy));
  useEffect(() => {
    if (!anyBusy) return;
    const iv = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(iv);
  }, [anyBusy]);
  const { acquire, runAcquire } = toolAcquire ?? own;
  useEffect(() => {
    if (!focus) return;
    setView("board");
    setSearch(focus.member ?? "");
  }, [focus]);
  const posts = snapshot?.posts ?? [];
  const briefs = snapshot?.briefs ?? [];
  const roster = snapshot?.roster ?? [];
  const verified = briefs.filter((b) => b.status === "verified").length;
  const inReview = briefs.filter((b) => b.status === "awaiting_verification").length;
  const running = briefs.find((b) => b.status === "in_progress" || b.status === "awaiting_verification") ?? null;
  const goal = snapshot?.goal || "Describe a goal in the main chat to start a team.";
  const filtered = posts.filter((p) => (p.text + " " + p.author).toLowerCase().includes(search.toLowerCase()));
  const members = roster.filter((m) => (m.name + " " + m.role).toLowerCase().includes(memberSearch.toLowerCase()));
  const directorName = snapshot?.director || "Coordinator";
  const builderTarget =
    roster.find((m) => m.name !== directorName && !/tester|verifier|monitor/i.test(m.name))?.name || directorName;
  const verifierTarget = roster.find((m) => /verifier|tester/i.test(m.name))?.name || directorName;

  const onTabKeyDown = (e: ReactKeyboardEvent<HTMLButtonElement>, idx: number) => {
    let nextIdx: number | null = null;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % VIEWS.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + VIEWS.length) % VIEWS.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = VIEWS.length - 1;
    if (nextIdx === null) return;
    e.preventDefault();
    setView(VIEWS[nextIdx].id);
    const btn = tabRefs.current[nextIdx];
    btn?.focus();
    btn?.scrollIntoView({ block: "nearest", inline: "nearest" });
  };

  const post = (e: FormEvent) => {
    e.preventDefault();
    if (!draft.trim()) return;
    onPost?.(draft.trim());
    setDraft("");
  };

  return (
    <section data-swarm-board className="flex min-h-0 flex-1 flex-col overflow-hidden" aria-label="Swarm team workspace">
      <header className="flex-none border-b border-hairline px-4 pt-3">
        <div className="flex min-w-0 items-center gap-2">
          <h2 className="min-w-0 flex-1 truncate text-ui font-medium text-ink">{goal}</h2>
          <span className="inline-flex items-center gap-1.5 text-xs text-ink-2">
            <Pill className={snapshot?.dissolved ? "bg-pill-inactive-bg text-pill-inactive-fg" : "bg-pill-active-bg text-pill-active-fg"}>
              {snapshot?.dissolved ? "Closed" : "Live"}
            </Pill>
          </span>
        </div>
        <div role="tablist" aria-label="Swarm views" className="mt-2 flex gap-4 overflow-x-auto">
          {VIEWS.map((v, idx) => {
            const count = v.id === "board" ? posts.length : v.id === "members" ? roster.length : 0;
            const selected = view === v.id;
            return (
              <button
                key={v.id}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                type="button"
                role="tab"
                id={baseId + "-tab-" + v.id}
                aria-selected={selected}
                tabIndex={selected ? 0 : -1}
                onClick={() => setView(v.id)}
                onKeyDown={(e) => onTabKeyDown(e, idx)}
                className={"-mb-px flex-none border-b-2 pb-2 text-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus " + (selected ? "border-focus text-ink" : "border-transparent text-ink-2 hover:text-ink")}
              >
                {v.label}{count ? " " + count : ""}
              </button>
            );
          })}
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        <div role="tabpanel" id={baseId + "-panel-overview"} aria-labelledby={baseId + "-tab-overview"} hidden={view !== "overview"} tabIndex={view === "overview" ? 0 : undefined} className="flex flex-col gap-3">
          {running ? (
            <div className="rounded-xl border border-hairline bg-board/50 p-3">
              <div className="flex items-center gap-2"><Spinner className="size-3.5 text-blue" /><span className="text-xs text-ink-2">Running</span></div>
              <p className="mt-1 text-sm text-ink">{running.title}</p>
              <p className="mt-1 truncate text-xs text-ink-3">{humanizeSwarmPost(running.done_criteria).summary}</p>
              <div className="mt-2 flex justify-end"><Pill>{running.status === "awaiting_verification" ? "In review" : "In progress"}</Pill></div>
            </div>
          ) : null}
          {snapshot?.activity?.length ? (
            <section aria-label="What agents are doing now" className="flex flex-col gap-1 rounded-xl border border-hairline bg-board/50 px-3 py-2">
              <p className="text-xs font-medium text-ink-2">Now doing</p>
              {snapshot.activity.filter(isBusy).slice(0, 8).map((a) => {
                const model = a.active_model_call?.model_id || a.role || "Agent";
                const status = activityStatus(a);
                return (
                  <div
                    key={a.agent_id}
                    data-activity-row
                    data-activity-tool={a.current_tool || undefined}
                    data-activity-state={a.state}
                    data-activity-model={a.active_model_call?.model_id || undefined}
                    className="flex min-w-0 flex-wrap items-baseline gap-1.5 text-xs"
                  >
                    <PixelNinja name={a.agent_id} size={18} />
                    <button
                      type="button"
                      onClick={() => onWatch?.(a.agent_id)}
                      title={`Open @${a.agent_id}'s live session`}
                      className="min-w-0 flex-none cursor-pointer font-medium text-ink hover:text-blue hover:underline focus-visible:outline-2 focus-visible:outline-focus"
                    >
                      @{a.agent_id}
                    </button>
                    <span className="min-w-0 flex-none whitespace-normal font-mono text-ink-3 [overflow-wrap:anywhere]">{model}</span>
                    {a.turns ? <span className="flex-none font-mono tabular-nums text-ink-3">t{a.turns}</span> : null}
                    {a.current_tool ? <span className="min-w-0 whitespace-normal font-mono text-ink [overflow-wrap:anywhere]">{a.current_tool}</span> : null}
                    {a.target_path_or_arg ? <span className="min-w-0 whitespace-normal font-mono text-ink-3 [overflow-wrap:anywhere]">{a.target_path_or_arg}</span> : null}
                    <span className="ms-auto flex-none text-ink-2">{activityStateLabel(a.state)}</span>
                    <span className="flex-none font-mono tabular-nums text-ink-3">{formatElapsed(a.elapsed_ms + Math.max(0, now - receivedAt))}</span>
                    {status ? (
                      <span className={"flex-none " + (status === "LIVE" ? "text-pill-active-fg" : status === "STALLED" ? "text-pill-warn-fg" : "text-ink-3")}>{status.charAt(0) + status.slice(1).toLowerCase()}</span>
                    ) : null}
                    {status === "STALLED" && briefs.some((b) => b.owner === a.agent_id && b.status !== "verified") ? (
                      <Button
                        size="xs"
                        variant="outline"
                        data-activity-retry
                        disabled={busy}
                        onClick={() => {
                          const b = briefs.find((x) => x.owner === a.agent_id && x.status !== "verified");
                          if (b) onBounce?.(b.id, "Stalled" + (a.current_tool ? " on " + a.current_tool : "") + ". Please retry.");
                        }}
                        className="h-6 flex-none px-2 text-xs"
                      >
                        Retry
                      </Button>
                    ) : null}
                    {a.thinking ? (
                      <p className="w-full truncate pl-6 text-xs text-ink-2">{a.thinking}</p>
                    ) : null}
                  </div>
                );
              })}
              {(() => {
                const waiting = snapshot.activity.filter((a) => !isBusy(a));
                return waiting.length ? (
                  <div className="flex flex-wrap items-center gap-1 text-xs text-ink-2">
                    <span>{waiting.length} waiting:</span>
                    {waiting.map((a) => (
                      <button
                        key={a.agent_id}
                        type="button"
                        onClick={() => onWatch?.(a.agent_id)}
                        title={`Open @${a.agent_id}'s session`}
                        className="cursor-pointer rounded-sm px-1 py-0.5 font-medium text-ink-2 hover:bg-board hover:text-ink"
                      >
                        @{a.agent_id}
                      </button>
                    ))}
                  </div>
                ) : null;
              })()}
            </section>
          ) : null}
          <div className="rounded-xl border border-hairline bg-board/50 px-3 py-2.5">
            <div className="flex items-center gap-2 text-xs text-ink-2"><CircleCheck className="size-3.5 text-dot-green" aria-hidden />{verified} of {briefs.length} tasks done<span className="ml-auto">{inReview ? inReview + " in review" : "No reviews open"}</span></div>
          </div>
          <GoalLoopFinishPill goal={goalLoop} />
          <SwarmSignalPills signal={snapshot?.signal} />
          <div>
            <p className="mb-2 text-xs font-medium text-ink-2">Ownership cards</p>
            <ol aria-label="Ownership cards" className="flex flex-col gap-2">
              {briefs.map((b) => (
                <li key={b.id}>
                  <button
                    type="button"
                    onClick={() => onWatch?.(b.owner)}
                    aria-label={"Watch " + b.owner + " on " + b.title}
                    className="flex w-full items-center gap-2 rounded-lg border border-hairline bg-board/40 px-3 py-2 text-left transition hover:border-ink-3 active:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus"
                  >
                    <PixelNinja name={b.owner} size={26} />
                    <span className="min-w-0 flex-1 truncate text-xs text-ink">{b.title}</span>
                    {b.proof_checks && b.proof_checks.length > 0 && (
                      <Pill className="bg-pill-active-bg px-1.5 py-0 text-xs text-pill-active-fg">
                        Proof verified
                      </Pill>
                    )}
                    <span className="text-xs text-ink-3">@{b.owner}</span>
                    <span className="text-xs text-ink-2">{b.status.replace(/_/g, " ")}</span>
                  </button>
                </li>
              ))}
              {!briefs.length ? <li className="text-xs text-ink-3">No cards yet.</li> : null}
            </ol>
          </div>
          <div>
            <p className="mb-2 text-xs font-medium text-ink-2">The team</p>
            <div className="rounded-xl border border-hairline bg-board/50 p-3">
              <button
                type="button"
                disabled={!snapshot}
                onClick={() => snapshot && onWatch?.(snapshot.director || "director")}
                className="flex w-full items-center gap-3 rounded-lg text-left transition hover:bg-board/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus disabled:pointer-events-none"
              >
                <PixelNinja name={directorName} size={40} />
                <div className="min-w-0">
                  <p className="text-sm text-ink">{directorName}</p>
                  <p className="truncate text-xs text-ink-3">{running?.title || "Waiting for a goal in chat"}</p>
                </div>
              </button>
              <div className="mt-3 flex flex-wrap gap-2">{roster.map((m) => <button key={m.name} type="button" onClick={() => onWatch?.(m.name)} aria-label={"Watch " + m.name} title={"Watch " + m.name} className="rounded-md transition hover:ring-2 hover:ring-hairline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus"><PixelNinja name={m.name} size={30} /></button>)}</div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => onTick?.()} disabled={busy}><Radio className="size-3.5" aria-hidden />Check progress</Button>
            {running ? <Button size="sm" variant="outline" onClick={() => onBounce?.(running.id, "Needs another pass")} disabled={busy}>Request rework</Button> : null}
            {snapshot && !snapshot.dissolved ? <Button size="sm" variant="ghost" onClick={() => onDissolve?.()} disabled={busy}>Close team</Button> : null}
          </div>
        </div>

        <div role="tabpanel" id={baseId + "-panel-board"} aria-labelledby={baseId + "-tab-board"} hidden={view !== "board"} tabIndex={view === "board" ? 0 : undefined} className="flex min-h-0 flex-col gap-3">
          <search>
            <form onSubmit={(e) => e.preventDefault()} className="flex items-center gap-2 rounded-lg border border-hairline bg-board/50 px-3 py-2">
              <Search className="size-3.5 shrink-0 text-ink-3" aria-hidden />
              <input type="search" name="board-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search posts" aria-label="Search board posts" className="min-w-0 flex-1 rounded-sm bg-transparent text-sm text-ink placeholder:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus" />
            </form>
          </search>
          <ol aria-label="Public board log" className="flex flex-col gap-2">
            {filtered.map((p) => {
              const parsed = humanizeSwarmPost(p.text);
              const phase: AcquirePhase = acquire[p.seq]?.state ?? "requested";
              const cardBusy = acquire[p.seq]?.busy ?? false;
              return (
                <li key={p.seq} className="rounded-lg border border-hairline bg-board/40 p-3">
                  <div className="flex items-center gap-2">
                    {p.author !== "human" ? (
                      <button
                        type="button"
                        onClick={() => onWatch?.(p.author)}
                        aria-label={"Watch " + p.author + " live"}
                        className="inline-flex items-center gap-2 rounded-md transition hover:opacity-85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus"
                      >
                        <PixelNinja name={p.author} size={26} />
                        <span className="text-xs font-medium text-ink">{p.author}</span>
                      </button>
                    ) : (
                      <>
                        <PixelNinja name={p.author} size={26} />
                        <span className="text-xs font-medium text-ink">{p.author}</span>
                      </>
                    )}
                    {p.mentions.length ? <span className="text-xs text-ink-3">→ @{p.mentions.join(" @")}</span> : null}
                    <span className="ml-auto font-mono text-xs text-ink-3">#{p.seq}{(p as { ts_ms?: number }).ts_ms ? ", " + new Date(Number((p as { ts_ms?: number }).ts_ms)).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</span>
                  </div>
                  <p className="mt-2 whitespace-pre-wrap break-words text-xs leading-5 text-ink-2">{parsed.summary}</p>
                  {parsed.details && (
                    <details className="ag-disclosure mt-1.5">
                      <summary className="inline-flex cursor-pointer items-center gap-1 rounded-sm px-1 text-xs text-ink-3 outline-none transition hover:text-ink focus-visible:outline-2 focus-visible:outline-focus">
                        <ChevronDown className="ag-chevron size-3 shrink-0" strokeWidth={1.75} aria-hidden />
                        <span>Scope &amp; rules</span>
                      </summary>
                      <pre className="mt-1 whitespace-pre-wrap break-words rounded-sm bg-surface/70 px-2 py-1.5 font-mono text-xs text-ink-3">
                        {parsed.details}
                      </pre>
                    </details>
                  )}
                  {p.kind === "question" || /\?\s*$/.test(p.text) ? (
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Button size="xs" variant="outline" onClick={() => setDraft("@" + p.author + " ")}>Answer</Button>
                    </div>
                  ) : null}
                  {isToolRequest(p) ? (
                    <div className="mt-2 flex flex-col gap-2" data-tool-acquire-card>
                      {acquire[p.seq] ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <Pill
                            className={
                              phase === "ready"
                                ? "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
                                : phase === "rejected"
                                  ? "bg-pill-pro-bg px-2 py-0.5 text-xs text-pill-pro-fg"
                                  : "bg-track px-2 py-0.5 text-xs text-ink-2"
                            }
                            data-tool-acquire-state={phase}
                          >
                            {ACQUIRE_LABEL[phase]}
                          </Pill>
                          <span className="font-mono text-xs text-ink-3">{acquire[p.seq]!.requestId}</span>
                        </div>
                      ) : null}
                      {acquire[p.seq]?.error ? (
                        <p role="alert" className="text-xs text-pill-pro-fg" data-tool-acquire-error>
                          {acquire[p.seq]!.error}
                        </p>
                      ) : null}
                      {!acquire[p.seq] || phase === "requested" ? (
                        <div className="flex flex-wrap gap-2">
                          <Button size="xs" variant="outline" loading={cardBusy} disabled={cardBusy} onClick={() => void runAcquire(p, "install")}>Install from library</Button>
                          <Button size="xs" variant="ghost" loading={cardBusy} disabled={cardBusy} onClick={() => void runAcquire(p, "build")}>Build draft</Button>
                          <Button size="xs" variant="ghost" loading={cardBusy} disabled={cardBusy} onClick={() => void runAcquire(p, "reject")}>Reject</Button>
                        </div>
                      ) : phase === "building" ? (
                        <div className="flex flex-wrap gap-2">
                          <Button size="xs" variant="outline" loading={cardBusy} disabled={cardBusy} onClick={() => void runAcquire(p, "approve")}>Approve draft</Button>
                          <Button size="xs" variant="ghost" loading={cardBusy} disabled={cardBusy} onClick={() => void runAcquire(p, "reject")}>Reject</Button>
                        </div>
                      ) : null}
                      <p className="text-xs text-ink-3">Local record only. No scripts, no network, no spend.</p>
                    </div>
                  ) : null}
                </li>
              );
            })}
            {!filtered.length ? <li className="rounded-lg border border-hairline p-4 text-center text-xs text-ink-3">No posts yet. Describe what to build in the main chat to start a team.</li> : null}
          </ol>
          <form onSubmit={post} className="flex gap-2"><input aria-label="Message the swarm" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Answer a question or give direction" className="min-w-0 flex-1 rounded-lg border border-hairline bg-board/50 px-3 py-2 text-sm text-ink focus-visible:outline-2 focus-visible:outline-focus" /><Button type="submit" size="sm" disabled={!draft.trim()}>Send to board</Button></form>
        </div>

        <div role="tabpanel" id={baseId + "-panel-members"} aria-labelledby={baseId + "-tab-members"} hidden={view !== "members"} tabIndex={view === "members" ? 0 : undefined} className="flex flex-col gap-3">
          <search><form onSubmit={(e) => e.preventDefault()} className="flex items-center gap-2 rounded-lg border border-hairline bg-board/50 px-3 py-2"><Search className="size-3.5 text-ink-3" aria-hidden /><input type="search" name="member-search" value={memberSearch} onChange={(e) => setMemberSearch(e.target.value)} placeholder="Search members" aria-label="Search members" className="min-w-0 flex-1 rounded-sm bg-transparent text-sm text-ink focus-visible:outline-2 focus-visible:outline-focus" /></form></search>
          {(["active", "sleeping"] as const).map((state) => {
            const list: SwarmMember[] = members.filter((m) => m.state === state);
            if (!list.length) return null;
            return (
              <div key={state}>
                <p className="mb-2 text-xs font-medium text-ink-3">{state === "active" ? "Standing by" : "Retired"}</p>
                <ul className="flex flex-col gap-2">
                  {list.map((m) => {
                  const a = activityFor(snapshot, m.name);
                  const model = a?.active_model_call?.model_id || a?.role || "hy4-flash-free";
                  return (
                    <li key={m.name}>
                      <button
                        type="button"
                        onClick={() => onWatch?.(m.name)}
                        data-activity-row
                        data-activity-tool={a?.current_tool || undefined}
                        data-activity-state={a?.state || undefined}
                        data-activity-model={a?.active_model_call?.model_id || undefined}
                        className="flex w-full items-center gap-3 rounded-lg border border-hairline bg-board/40 px-3 py-2 text-left transition hover:border-ink-3 active:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus"
                      >
                        <PixelNinja name={m.name} size={32} />
                        <div className="min-w-0 flex-1">
                          <p className="text-sm text-ink">@{m.name}</p>
                          <p className="truncate text-xs text-ink-3">{a?.current_tool ? a.current_tool + " " + a.target_path_or_arg : m.current_brief || m.role}</p>
                          {a?.thinking ? <p className="truncate text-xs text-ink-2">{a.thinking}</p> : null}
                          {a ? <p className="truncate text-xs text-ink-2">{activityStateLabel(a.state)} {formatElapsed(a.elapsed_ms)}</p> : null}
                        </div>
                        {a?.turns ? <span className="font-mono text-xs tabular-nums text-ink-3">t{a.turns}</span> : null}
                        <span className="max-w-[7rem] truncate font-mono text-xs text-ink-3">{model}</span>
                        <span className="font-mono text-xs tabular-nums text-ink-3">#{m.cursor_seq}</span>
                      </button>
                    </li>
                  );
                })}
                </ul>
              </div>
            );
          })}
          {!members.length ? <p className="text-xs text-ink-3">No members yet.</p> : null}
        </div>

        <div role="tabpanel" id={baseId + "-panel-graph"} aria-labelledby={baseId + "-tab-graph"} hidden={view !== "graph"} tabIndex={view === "graph" ? 0 : undefined} className="flex flex-col items-center gap-4">
          <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-ink-3"><span className="h-px w-8 bg-dot-green" />Tasks done<span className="h-px w-8 bg-ink-3" />Message sent<span className="ml-2">1×</span><ChevronDown className="size-3" aria-hidden /></div>
          <div className="grid w-full max-w-lg grid-cols-3 items-end gap-4">
            {[
              { label: "Expansion", target: builderTarget, count: briefs.filter((b) => b.status === "verified").length, total: briefs.length },
              { label: directorName, target: directorName, count: verified, total: briefs.length },
              { label: "Verification", target: verifierTarget, count: inReview, total: briefs.length },
            ].map((node, i) => (
              <button
                key={i}
                type="button"
                data-shrine-gate
                onClick={() => onWatch?.(node.target)}
                aria-label={"Watch " + node.label + " live"}
                className="flex min-w-0 flex-col items-center rounded-xl p-1.5 text-center transition hover:bg-board/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus"
              >
                <div className="relative w-full max-w-[128px]">
                  <ShrineGate className={i === 1 ? "text-blue" : node.total > 0 && node.count === node.total ? "text-dot-green" : "text-ink-3"} />
                  <span className="absolute inset-x-0 bottom-0 flex justify-center"><PixelNinja name={node.label} size={i === 1 ? 34 : 26} /></span>
                </div>
                <p className="mt-1.5 w-full truncate text-xs text-ink">{node.label}</p>
                <p className="font-mono text-xs tabular-nums text-ink-3">{node.count}/{node.total}</p>
                {(() => {
                  const a = activityFor(snapshot, node.target);
                  if (!a) return null;
                  return (
                    <p
                      data-activity-row
                      data-activity-tool={a.current_tool || undefined}
                      data-activity-state={a.state}
                      data-activity-model={a.active_model_call?.model_id || undefined}
                      className="flex w-full min-w-0 items-baseline justify-center gap-1 text-xs text-ink-3"
                    >
                      <span className="min-w-0 truncate font-mono">{a.current_tool || activityStateLabel(a.state)}</span>
                      <span className="flex-none">{activityStateLabel(a.state)}</span>
                    </p>
                  );
                })()}
              </button>
            ))}
          </div>
          {view === "graph" && snapshot && snapshot.briefs.length > 0 ? (
            <Suspense fallback={<div className="h-[440px] w-full rounded-card border border-hairline bg-board/40" aria-busy="true" />}>
              <TeamGraph snapshot={snapshot} onWatch={onWatch} art={GRAPH_ART} />
            </Suspense>
          ) : null}
          <p className="text-xs text-ink-3">{posts.length} posts over this run, <Play className="inline size-3" aria-hidden /> live</p>
        </div>
      </div>
    </section>
  );
}
