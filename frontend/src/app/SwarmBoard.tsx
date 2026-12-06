/** Live Swarm board: one public log, disjoint ownership cards, bounces and dissolution.
 * Plain wording only. Theme is Settings-only; this view never renders a theme toggle. */
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { AlertTriangle, CircleCheck, Loader2, Moon, Radio, ShieldAlert, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Pill, PillIndicator } from "@/components/kibo-ui/pill";

export type SwarmSize = "small_scoped_fix" | "full_studio";
export type BriefStatus = "pending" | "in_progress" | "awaiting_verification" | "changes_requested" | "verified";
export type MemberState = "active" | "sleeping";

export type SwarmBrief = {
  id: string;
  title: string;
  owner: string;
  role: string;
  verifier: string;
  owns: string[];
  must_not_touch: string[];
  done_criteria: string;
  status: BriefStatus;
  mention_thread: number[];
  bounce_count: number;
  wake_pending: boolean;
  proof_checks?: string[];
  written?: string[];
  started_ms?: number;
  done_ms?: number;
};

export type GoalLoopSummary = {
  id: string;
  title: string;
  status: string;
  cycles: number;
  max_cycles: number;
  cost_usd: number;
  max_cost_usd: number;
  finish_line_passed: boolean;
  checks?: {
    luau_ok: boolean;
    sightline_ok: boolean;
    overlaps_ok: boolean;
    critic_ok: boolean;
  };
};

export type SwarmMember = { name: string; role: string; state: MemberState; cursor_seq: number; current_brief: string | null };

export type ActivityStep = {
  at_ms: number;
  kind: string;
  tool: string;
  target: string;
  summary: string;
  ok: boolean;
};

export type ActiveModelCall = {
  model_id: string;
  turn: number;
  streaming: boolean;
  in_flight: boolean;
  started_at_ms: number;
};

export type AgentActivity = {
  agent_id: string;
  role: string;
  state: "thinking" | "running_tool" | "waiting_verifier" | "retrying" | "sleeping" | "stopped" | "done";
  current_tool: string;
  target_path_or_arg: string;
  last_action_summary: string;
  started_at_ms: number;
  elapsed_ms: number;
  active_model_call: ActiveModelCall | null;
  steps: ActivityStep[];
  thinking?: string | null;
  turns?: number;
};

export type SwarmPost = {
  seq: number;
  tick: number;
  author: string;
  kind: string;
  text: string;
  mentions: string[];
  task_id: string | null;
  is_done: boolean;
  is_bounce: boolean;
};

export type DissolutionSummary = {
  goal: string;
  brief_count: number;
  bounce_total: number;
  final_seq: number;
  tick: number;
};

export type ClarifyOption = {
  id: string;
  label: string;
  description: string;
};

export type ClarifyQuestion = {
  id: string;
  header: string;
  question: string;
  options: ClarifyOption[];
  allow_custom?: boolean;
};

export type SwarmSignalOverlap = {
  path: string;
  departments: string[];
  brief_ids: string[];
};

export type SwarmMissingCriticBrief = {
  brief_id: string;
  title: string;
  owner: string;
  role: string;
  verifier: string;
  status: string;
};

export type SwarmSignalSummary = {
  total_posts: number;
  signal_posts: number;
  chatter_posts: number;
  signal_ratio_pct: number;
  overlap_count: number;
  overlaps: SwarmSignalOverlap[];
  missing_critic_count: number;
  missing_critic: SwarmMissingCriticBrief[];
};

export type SwarmBoardSnapshot = {
  goal: string;
  size: SwarmSize;
  director: string;
  posts: SwarmPost[];
  briefs: SwarmBrief[];
  roster: SwarmMember[];
  dissolved: boolean;
  dissolution: DissolutionSummary | null;
  activity: AgentActivity[];
  team_run_id?: string | null;
  awaiting_user?: boolean;
  clarifying_questions?: ClarifyQuestion[];
  clarify_answers?: Record<string, string> | null;
  signal?: SwarmSignalSummary | null;
};

const STATUS_LABEL: Record<BriefStatus, string> = {
  pending: "Queued",
  in_progress: "Working",
  awaiting_verification: "Awaiting check",
  changes_requested: "Changes requested",
  verified: "Verified",
};

export function humanizeSwarmPost(text: string): { summary: string; details: string | null } {
  const cleaned = text
    .replace(/^(?:@[A-Za-z0-9_-]+\s+)+/, "")
    .replace(/^Goal:\s*/i, "")
    .trim();
  if (!cleaned) return { summary: "", details: null };

  const briefMatch = cleaned.match(/^Brief\s+[A-Za-z0-9_-]+:\s*(.+)$/is);
  if (briefMatch) {
    const firstLine = briefMatch[1].split("\n")[0].trim();
    const parts = firstLine.split("|").map((s) => s.trim()).filter(Boolean);
    const title = parts[0] || firstLine;
    const extra = parts.slice(1).join("\n");
    const restLines = briefMatch[1].split("\n").slice(1).join("\n").trim();
    const details = [extra, restLines].filter(Boolean).join("\n") || null;
    const summary = title.length > 100 ? `Assigned: ${title.slice(0, 99)}…` : `Assigned: ${title}`;
    return { summary, details };
  }

  const pipeIdx = cleaned.search(/\s*\|\s*(?:owns|must not touch|done when|verifier):/i);
  if (pipeIdx > 0) {
    const head = cleaned.slice(0, pipeIdx).split("\n")[0].trim();
    const tail = cleaned
      .slice(pipeIdx)
      .replace(/^\s*\|\s*/, "")
      .split("|")
      .map((s) => s.trim())
      .filter(Boolean)
      .join("\n");
    const summary = head.length > 110 ? `${head.slice(0, 109)}…` : head;
    return { summary, details: tail || null };
  }

  const firstLine = cleaned.split("\n")[0].trim();
  const extraLines = cleaned.split("\n").slice(1).join("\n").trim();
  const summary = firstLine.length > 110 ? `${firstLine.slice(0, 109)}…` : firstLine;
  return { summary, details: extraLines || null };
}

function shortPost(post: SwarmPost): string {
  return humanizeSwarmPost(post.text).summary || post.kind;
}

/** Compact Goal Loop Finish-Line pill summarizing cycle/cost budget and finish-line gate status. */
export function GoalLoopFinishPill({ goal }: { goal?: GoalLoopSummary | null }) {
  if (!goal) return null;
  const passed = goal.finish_line_passed || goal.status === "achieved";
  return (
    <Pill
      className={
        passed
          ? "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
          : "bg-surface px-2 py-0.5 text-xs text-ink-2"
      }
      data-goal-loop-pill
    >
      <PillIndicator variant={passed ? "success" : goal.status === "stopped_budget" ? "warning" : "info"} />
      <span>Finish line:</span>
      <span className="font-medium text-ink">
        {passed ? "Passed" : goal.status === "stopped_budget" ? "Budget cap" : "In loop"}
      </span>
      <span className="font-mono tabular-nums text-ink-2">
        {goal.cycles}/{goal.max_cycles}
      </span>
    </Pill>
  );
}

/** Compact institutional signal, cross-department overlap, and critic verification pills. */
export function SwarmSignalPills({ signal }: { signal?: SwarmSignalSummary | null }) {
  if (!signal) return null;
  const hasAlerts = signal.overlap_count > 0 || signal.missing_critic_count > 0;
  return (
    <div className="flex flex-col gap-1.5" data-swarm-signal>
      <div className="flex flex-wrap items-center gap-1.5" aria-label="Swarm signal summary">
        <Pill className="bg-surface px-2 py-0.5 text-xs text-ink-2">
          <Radio className="size-3 text-icon" strokeWidth={1.5} aria-hidden />
          <span>Signal</span>
          <span className="font-mono tabular-nums text-ink">
            {signal.signal_posts}/{signal.total_posts} ({signal.signal_ratio_pct}%)
          </span>
        </Pill>

        <Pill
          className={
            signal.overlap_count > 0
              ? "bg-pill-warn-bg px-2 py-0.5 text-xs text-pill-warn-fg"
              : "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
          }
        >
          <PillIndicator variant={signal.overlap_count > 0 ? "warning" : "success"} />
          <span className="font-mono tabular-nums">{signal.overlap_count}</span>
          <span>{signal.overlap_count === 1 ? "file overlap" : "file overlaps"}</span>
        </Pill>

        <Pill
          className={
            signal.missing_critic_count > 0
              ? "bg-pill-warn-bg px-2 py-0.5 text-xs text-pill-warn-fg"
              : "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
          }
        >
          {signal.missing_critic_count > 0 ? (
            <AlertTriangle className="size-3" strokeWidth={1.5} aria-hidden />
          ) : (
            <ShieldCheck className="size-3" strokeWidth={1.5} aria-hidden />
          )}
          <span>
            {signal.missing_critic_count > 0 ? (
              <>
                <span className="font-mono tabular-nums">{signal.missing_critic_count}</span> awaiting critic
              </>
            ) : (
              "Critic gate clear"
            )}
          </span>
        </Pill>
      </div>

      {hasAlerts && (
        <details className="rounded-sm border border-hairline bg-board/40 px-2.5 py-1.5 text-xs text-ink-2">
          <summary className="cursor-pointer font-medium text-ink outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus">
            Inspect overlaps and critic queue
          </summary>
          <ul className="mt-1.5 flex flex-col gap-1">
            {signal.overlaps.map((ov) => (
              <li key={ov.path} className="font-mono text-xs text-ink-2">
                Overlap: {ov.path} ({ov.departments.join(", ")})
              </li>
            ))}
            {signal.missing_critic.map((mc) => (
              <li key={mc.brief_id} className="text-xs text-ink-2">
                Needs critic review: <span className="font-medium text-ink">{mc.title}</span> (@{mc.owner})
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/** Badge with a status tone; the label carries the meaning, not the color alone. */
function Badge({ children, tone }: { children: ReactNode; tone?: "green" | "blue" | "amber" | "muted" }) {
  const cls =
    tone === "green" ? "bg-tag-green-bg text-tag-green-fg" :
    tone === "blue" ? "bg-tag-sky-bg text-tag-sky-fg" :
    tone === "amber" ? "bg-tag-sky-bg text-tag-sky-fg" :
    "bg-surface text-ink-2";
  return <Pill className={"px-2 py-0.5 text-xs " + cls}>{children}</Pill>;
}

export function SwarmBoard({
  snapshot,
  onPost,
  goalLoop,
}: {
  snapshot: SwarmBoardSnapshot | null;
  onPost?: (text: string) => void;
  goalLoop?: GoalLoopSummary | null;
}) {
  const [draft, setDraft] = useState("");
  const composerId = useId();

  if (!snapshot) {
    return <section aria-label="Swarm board" className="p-4 text-sm text-ink-2">No swarm is running yet. Send a chat message to start one.</section>;
  }

  const { goal, size, briefs, roster, posts, dissolved, dissolution } = snapshot;
  const verified = briefs.filter((b) => b.status === "verified").length;
  const bounced = briefs.reduce((n, b) => n + b.bounce_count, 0);
  const roles = Array.from(new Set(roster.map((m) => m.role))).sort();
  const statusLine = dissolved
    ? "Done. " + verified + " of " + briefs.length + " cards verified."
    : verified + " of " + briefs.length + " cards verified, " + bounced + " change request" + (bounced === 1 ? "" : "s") + ", " + (size === "full_studio" ? "Full studio" : "Focused fix");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text || dissolved || !onPost) return;
    onPost(text);
    setDraft("");
  };

  return (
    <section aria-labelledby="swarm-board-title" className="flex flex-col gap-4 p-4" data-swarm-board>
      <header className="flex flex-col gap-1">
        <h2 id="swarm-board-title" className="text-base font-semibold text-ink">Swarm board</h2>
        <p className="text-sm text-ink-2">{goal}</p>
        <p role="status" aria-live="polite" className="text-xs text-ink-2">{statusLine}</p>
        <div className="flex flex-wrap items-center gap-1.5">
          <GoalLoopFinishPill goal={goalLoop} />
        </div>
        <SwarmSignalPills signal={snapshot.signal} />
      </header>

      <div aria-label="Roster" className="flex flex-wrap items-center gap-1.5">
        {roles.map((role) => {
          const members = roster.filter((m) => m.role === role);
          const allAsleep = members.every((m) => m.state === "sleeping");
          return (
            <span key={role} className="inline-flex items-center gap-1.5 rounded-chip border border-hairline bg-surface px-2 py-1 text-xs text-ink">
              <span className="capitalize">{role}</span>
              <Badge tone={allAsleep ? "muted" : "green"}>{allAsleep ? "Asleep" : "On it"}</Badge>
            </span>
          );
        })}
      </div>

      <div>
        <h3 className="mb-2 text-sm font-semibold text-ink">Ownership cards</h3>
        <ol aria-label="Ownership cards" className="grid gap-2 md:grid-cols-2">
          {briefs.map((brief) => {
            const titleId = "swarm-card-" + brief.id;
            const isVerified = brief.status === "verified";
            const tone = isVerified ? "green" : brief.status === "changes_requested" ? "amber" : brief.status === "awaiting_verification" ? "blue" : "muted";
            const ownerState = roster.find((m) => m.name === brief.owner)?.state ?? "sleeping";
            return (
              <li key={brief.id} className="rounded-card border border-hairline bg-board/40 p-3">
                <article aria-labelledby={titleId} className="flex flex-col gap-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 id={titleId} className="text-sm font-medium text-ink">{brief.title}</h4>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {brief.proof_checks && brief.proof_checks.length > 0 && (
                        <Badge tone="green">Proof verified</Badge>
                      )}
                      <Badge tone={tone}>{STATUS_LABEL[brief.status]}</Badge>
                    </div>
                  </div>
                  <p className="text-xs text-ink-2">
                    Owner <span className="font-medium text-ink">{brief.owner}</span>, Checker {brief.verifier},{" "}
                    {ownerState === "sleeping" ? <Badge tone="muted">Asleep</Badge> : <Badge tone="blue">Awake</Badge>}
                  </p>
                  <dl className="grid gap-1 text-xs text-ink-2">
                    <div><dt className="inline font-medium text-ink">Owns: </dt><dd className="inline break-all">{brief.owns.join(", ") || "none"}</dd></div>
                    <div><dt className="inline font-medium text-ink">Must not touch: </dt><dd className="inline break-all">{brief.must_not_touch.join(", ") || "none"}</dd></div>
                    <div><dt className="inline font-medium text-ink">Done when: </dt><dd className="inline">{brief.done_criteria}</dd></div>
                  </dl>
                  {brief.status === "changes_requested" && (
                    <p className="flex items-center gap-1.5 text-xs text-tag-sky-fg">
                      <ShieldAlert className="size-3.5 shrink-0" aria-hidden /> Back to {brief.owner} for rework ({brief.bounce_count}).
                    </p>
                  )}
                  {brief.mention_thread.length > 0 && (
                    <p className="text-xs text-ink-3">{brief.mention_thread.length} mention{brief.mention_thread.length === 1 ? "" : "s"} on the public log.</p>
                  )}
                </article>
              </li>
            );
          })}
        </ol>
      </div>

      <div>
        <h3 className="mb-2 text-sm font-semibold text-ink">Public board log</h3>
        <ol aria-label="Public board log" aria-live="polite" className="flex flex-col gap-1.5">
          {posts.map((post) => (
            <li key={post.seq} className="rounded-sm border border-hairline bg-board/35 px-2.5 py-2 text-xs">
              <details>
                <summary className="flex min-h-8 cursor-pointer list-none items-center gap-2 outline-none focus-visible:ring-2 focus-visible:ring-focus">
                  <span className="font-mono tabular-nums text-ink-3">{post.seq}</span>
                  {post.is_bounce ? <ShieldAlert className="size-3.5 shrink-0 text-tag-sky-fg" aria-hidden /> :
                    post.is_done ? <CircleCheck className="size-3.5 shrink-0 text-dot-green" aria-hidden /> :
                    post.kind === "wake" ? <Radio className="size-3.5 shrink-0 text-blue" aria-hidden /> :
                    <Loader2 className="size-3.5 shrink-0 text-ink-3" aria-hidden />}
                  <span className="min-w-0 flex-1 truncate text-ink">
                    <span className="font-medium text-ink-2">{post.author}</span> {shortPost(post)}
                  </span>
                  {post.mentions.length > 0 && <Badge tone="blue">@{post.mentions.join(" @")}</Badge>}
                </summary>
                <p className="mt-1.5 whitespace-pre-wrap break-words border-t border-hairline pt-1.5 text-ink-2">{post.text}</p>
              </details>
            </li>
          ))}
        </ol>
      </div>

      {dissolved && dissolution && (
        <section aria-labelledby="swarm-dissolved-title" className="rounded-card border border-hairline bg-board/40 p-3">
          <h3 id="swarm-dissolved-title" className="flex items-center gap-1.5 text-sm font-semibold text-ink">
            <CircleCheck className="size-4 text-dot-green" aria-hidden /> Team closed
          </h3>
          <p className="mt-1 text-xs text-ink-2">
            {dissolution.brief_count} cards verified, {dissolution.bounce_total} change requests, board closed at entry {dissolution.final_seq}.
          </p>
        </section>
      )}

      {onPost && (
        <form onSubmit={submit} className="flex flex-col gap-1.5">
          <label htmlFor={composerId} className="text-xs font-medium text-ink">Message the swarm</label>
          <div className="flex gap-2">
            <input
              id={composerId}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              disabled={dissolved}
              placeholder="Everyone sees this message"
              className="min-h-10 flex-1 rounded-md border border-hairline bg-surface px-2.5 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus disabled:cursor-not-allowed disabled:text-ink-3"
            />
            <Button type="submit" disabled={dissolved || draft.trim().length === 0}>Send to board</Button>
          </div>
          <p className="text-xs text-ink-3">Posts go to the shared board. Mention a role with @ to wake them.</p>
        </form>
      )}

      <p className="flex items-center gap-1.5 text-xs text-ink-3">
        <Moon className="size-3.5 shrink-0" aria-hidden /> Appearance is managed in Settings.
      </p>
    </section>
  );
}
