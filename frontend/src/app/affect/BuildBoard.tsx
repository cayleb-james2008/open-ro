/** The live build, in the chat: what is happening, who is doing what right now, what has been made, how long
 * it has taken, and a plain done / needs-a-fix / stopped state. One row per task, in a fixed order. */
import { useEffect, useState, type ReactNode } from "react";
import { Check, CircleAlert, Circle, FileText, ScanSearch, Wrench } from "lucide-react";
import { Spinner, TextShimmer } from "@/components/ui";
import { PixelNinja, activityStatus } from "../SwarmWorkspacePanel";
import type { AgentActivity, SwarmBoardSnapshot, SwarmBrief } from "../SwarmBoard";

const IMAGE_RE = /\.(png|jpe?g|webp)$/i;
const fileName = (path: string) => path.split("/").pop() || path;

export function clock(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}

/** A tool call in words a player understands. */
export function doing(tool: string, target: string): string {
  const what = target && !target.startsWith("{") ? fileName(target) : "";
  if (/write_file|edit_file/.test(tool)) return `Writing ${what || "a script"}`;
  if (/delete_file/.test(tool)) return `Removing ${what || "a file"}`;
  if (/read|search|symbols|skills|get$|list$|status/.test(tool)) return `Reading ${what || "the project"}`;
  if (/playtest/.test(tool)) return "Playtesting the game";
  if (/check|critique|audit|validate|gate/.test(tool)) return "Checking for mistakes";
  if (/material|texture/.test(tool)) return `Painting a material${what ? `: ${what.replace(/_/g, " ")}` : ""}`;
  if (/vfx|flipbook/.test(tool)) return `Making an effect${what ? `: ${what.replace(/_/g, " ")}` : ""}`;
  if (/audio|music|sfx/.test(tool)) return "Making sound";
  if (/art|image|sheet|kit|mesh|blender|generate/.test(tool)) return `Making ${what.replace(/_/g, " ") || "art"}`;
  if (tool === "submit_task") return "Handing it over to be checked";
  if (tool === "verify_task") return "Writing the check result";
  if (tool === "create_task") return "Splitting up the work";
  if (tool === "board_post") return "Telling the team";
  return `Using ${tool.replace(/_/g, " ")}`;
}

const busy = (a?: AgentActivity) => Boolean(a && a.state !== "done" && a.state !== "stopped" && (a.current_tool || a.active_model_call));

/** The agent's own words, when they are words and not the raw tool request. */
const words = (a?: AgentActivity) => (a?.thinking && !/^\s*[{\[`]/.test(a.thinking) && a.thinking !== "Done." ? a.thinking : null);

/** What this agent is doing this very second, or null when it is not working. */
function now(a?: AgentActivity): string | null {
  if (!busy(a) || !a) return null;
  if (a.current_tool) return doing(a.current_tool, a.target_path_or_arg);
  const last = [...a.steps].reverse().find((s) => s.kind === "tool_result");
  if (last && !last.ok) return "That step failed, working out another way";
  if (words(a)) return words(a);
  // Between tools, the last thing done says more than "thinking".
  const call = [...a.steps].reverse().find((s) => s.kind === "tool_call");
  if (!call) return "Thinking about the next step";
  const did = doing(call.tool, call.target);
  return `Just finished ${did[0].toLowerCase()}${did.slice(1)}`;
}

type RowState = "queued" | "working" | "waiting" | "fixing" | "done" | "halted";
const STATE_WORD: Record<RowState, string> = { queued: "Up next", working: "Working", waiting: "To be checked", fixing: "Fixing", done: "Done", halted: "Not finished" };

function rowState(b: SwarmBrief, live: boolean): RowState {
  if (b.status === "verified") return "done";
  if (!live) return "halted";
  if (b.status === "changes_requested") return "fixing";
  if (b.status === "awaiting_verification") return "waiting";
  return b.status === "in_progress" ? "working" : "queued";
}

function StateIcon({ state }: { state: RowState }) {
  const cls = "size-[18px] shrink-0";
  if (state === "done") return <Check className={`${cls} text-dot-green`} strokeWidth={2.25} aria-hidden />;
  if (state === "working") return <Spinner className="size-4 shrink-0 text-blue" />;
  if (state === "waiting") return <ScanSearch className={`${cls} text-blue`} strokeWidth={1.75} aria-hidden />;
  if (state === "fixing") return <Wrench className={`${cls} text-dot-amber`} strokeWidth={1.75} aria-hidden />;
  if (state === "halted") return <CircleAlert className={`${cls} text-dot-red`} strokeWidth={1.75} aria-hidden />;
  return <Circle className={`${cls} text-ink-3`} strokeWidth={1.5} aria-hidden />;
}

const SEGMENT: Record<RowState, string> = {
  done: "bg-dot-green",
  working: "bg-blue",
  waiting: "bg-blue/45",
  fixing: "bg-dot-amber",
  halted: "bg-dot-red",
  queued: "bg-hairline",
};

const NOISE_RE = /(manifest\.json|AssetIds\.luau|MaterialPacks\.luau|\.jsonl)$/;

/** Pictures show themselves, newest last, as soon as they exist. */
function Pictures({ files, runId }: { files: string[]; runId: string }) {
  if (!files.length) return null;
  // Material helper maps look like noise to a player; one colour picture per material says what was made.
  const shown = files.filter((f) => !/\/(normal|roughness|metalness)\.png$/.test(f)).slice(-5);
  return (
    <ul data-made className="m-0 mt-2.5 flex list-none flex-wrap gap-2 p-0" aria-label="Pictures made so far">
      {shown.map((f) => {
        const url = `/api/teamwork/${encodeURIComponent(runId)}/file?path=${encodeURIComponent(f)}`;
        const label = f.split("/").slice(-2).join(" ").replace(/\.\w+$|[_-]/g, " ").replace(/^(vfx|materials) | albedo\b/g, "").trim();
        return (
          <li key={f}>
            <a href={url} target="_blank" rel="noreferrer" title={label} className="block rounded-lg focus-visible:outline-2 focus-visible:outline-focus">
              <img src={url} alt={label} onError={(e) => e.currentTarget.closest("li")?.remove()} width={56} height={56} className="size-14 rounded-lg border border-hairline bg-board object-cover motion-safe:animate-[fade-in_.4s_ease-out]" />
            </a>
          </li>
        );
      })}
    </ul>
  );
}

/** The newest script a task wrote; the rest are one tap away. */
function Files({ files, openable, onOpenScript }: { files: string[]; openable: Set<string>; onOpenScript?: (path: string) => void }) {
  const [all, setAll] = useState(false);
  const list = files.filter((f) => !IMAGE_RE.test(f) && !NOISE_RE.test(f));
  if (!list.length) return null;
  const chip = "inline-flex min-h-7 max-w-full items-center gap-1 rounded-md border border-hairline bg-board/60 px-1.5 text-xs text-ink-2 enabled:cursor-pointer enabled:hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11";
  return (
    <ul className="m-0 mt-1 flex list-none flex-wrap gap-1.5 p-0" aria-label="Files written">
      {(all ? list : list.slice(-1)).map((f) => (
        <li key={f} className="min-w-0 max-w-full">
          {/* Only a file the viewer holds can be opened; otherwise it would show an empty, unsaved script. */}
          <button type="button" disabled={!openable.has(f)} onClick={() => onOpenScript?.(f)} title={f} className={`${chip} font-mono`}>
            <FileText className="size-3 shrink-0" strokeWidth={1.75} aria-hidden />
            <span className="truncate">{fileName(f)}</span>
          </button>
        </li>
      ))}
      {list.length > 1 && (
        <li>
          <button type="button" aria-expanded={all} onClick={() => setAll((v) => !v)} className={chip}>
            {all ? "Less" : `+${list.length - 1} more`}
          </button>
        </li>
      )}
    </ul>
  );
}

export function BuildBoard({
  snapshot,
  stopped,
  actions,
  onWatch,
  openable,
  onOpenScript,
}: {
  openable: Set<string>;
  snapshot: SwarmBoardSnapshot;
  stopped: boolean;
  actions: ReactNode;
  onWatch: (member: string) => void;
  onOpenScript?: (path: string) => void;
}) {
  const live = !snapshot.dissolved && !stopped;
  // A real team shows placeholder cards until its coordinator has split the work; those carry no start time.
  const planning = Boolean(snapshot.team_run_id) && !snapshot.briefs.some((b) => b.started_ms);
  const briefs = planning ? [] : snapshot.briefs;
  const rows = briefs.map((b) => ({ b, state: rowState(b, live) }));
  const done = rows.filter((r) => r.state === "done").length;
  const total = rows.length;
  const agent = (name: string) => snapshot.activity.find((a) => a.agent_id === name);

  const start = Math.min(...briefs.map((b) => b.started_ms || Infinity));
  const end = Math.max(0, ...briefs.map((b) => b.done_ms ?? 0));
  const [tick, setTick] = useState(() => Date.now());
  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => setTick(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [live]);
  // Quiet only counts as stuck after a real pause: turns, retries and quota waits all leave short gaps.
  const lastStep = Math.max(0, ...snapshot.activity.flatMap((a) => a.steps.map((s) => s.at_ms)));
  const quiet = lastStep > 0 && tick - lastStep > 45_000 && !snapshot.activity.some((a) => busy(a) && activityStatus(a) === "LIVE");
  const elapsed = Number.isFinite(start) ? (live ? tick : end || start) - start : 0;

  const headline = stopped
    ? "The team stopped"
    : !live
      ? total > 0 && done === total ? "Your build is finished" : "The build ended early"
      : planning
        ? "Planning the work"
        : rows.some((r) => r.state === "fixing")
          ? "Fixing what the check found"
          : rows.some((r) => r.state === "working")
            ? "Building your game"
            : done === total
              ? "Wrapping up"
              : "Checking the work";
  const planner = planning ? snapshot.activity.find(busy) : undefined;
  const count = total ? `${done} of ${total} done` : "";
  const images = [...new Set(briefs.flatMap((b) => (b.written ?? []).filter((f) => IMAGE_RE.test(f))))];

  return (
    <section data-build-board aria-label="Build progress" className="classical-card flex flex-col rounded-panel border border-hairline bg-surface p-3 text-ink">
      <p className="sr-only" role="status">{[headline, count].filter(Boolean).join(", ")}</p>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {live ? <Spinner className="size-4 shrink-0 text-blue" /> : <StateIcon state={total > 0 && done === total ? "done" : "halted"} />}
        <h3 className="m-0 min-w-0 flex-1 text-base font-medium leading-6">
          {live ? <TextShimmer>{headline}</TextShimmer> : headline}
        </h3>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-x-2">
        <p className="m-0 text-[13px] leading-[18px] tabular-nums text-ink-2">
          {[count, elapsed > 0 ? clock(elapsed) : ""].filter(Boolean).join(" · ") || "This usually takes a few seconds"}
        </p>
        <div className="ms-auto">{actions}</div>
      </div>
      {total > 0 && (
        <div role="progressbar" aria-label="Tasks done" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} className="mt-2 flex h-1.5 gap-1">
          {rows.map(({ b, state }) => <span key={b.id} className={`h-full flex-1 rounded-full transition-[background-color] duration-(--dur-swap) ease-(--ease-house) motion-reduce:transition-none ${SEGMENT[state]}`} />)}
        </div>
      )}
      {snapshot.team_run_id && <Pictures files={images} runId={snapshot.team_run_id} />}
      {planning && live && (
        <p className="m-0 mt-2 line-clamp-3 text-[15px] leading-[22px] text-ink-2 [overflow-wrap:anywhere]">{now(planner) ?? snapshot.activity.map(words).find(Boolean) ?? "Reading your idea"}</p>
      )}
      {live && !planning && quiet && done < total && (
        <p className="m-0 mt-2 text-[13px] leading-[18px] text-pill-warn-fg">Nobody is working right now. Send a message to nudge the team.</p>
      )}
      {total > 0 && (
        <ol data-multi-agent-feed aria-label="Team progress" className="m-0 mt-2 flex list-none flex-col divide-y divide-hairline p-0">
          {rows.map(({ b, state }) => {
            const worker = agent(b.owner);
            const checker = state === "waiting" ? now(agent(b.verifier)) : null;
            const line =
              state === "working" || state === "fixing"
                ? now(worker) ?? "Waiting for its turn"
                : state === "waiting"
                  ? checker ? `${b.verifier}: ${checker.toLowerCase()}` : `Waiting for the ${b.verifier}`
                  : null;
            const took = b.started_ms ? (b.done_ms ? b.done_ms - b.started_ms : live ? tick - b.started_ms : 0) : 0;
            return (
              <li key={b.id} data-task-state={state} className="flex items-start gap-2.5 py-2">
                <span className="mt-0.5 flex w-5 flex-none justify-center"><StateIcon state={state} /></span>
                <div className="flex min-w-0 flex-1 flex-col">
                  <button type="button" onClick={() => onWatch(b.owner)} title={`Watch ${b.owner} work`} className="flex min-w-0 cursor-pointer flex-col max-md:min-h-11 rounded-md text-left focus-visible:outline-2 focus-visible:outline-focus">
                    <span className="flex w-full items-baseline gap-2">
                      <span className={`min-w-0 flex-1 text-[15px] leading-[22px] [overflow-wrap:anywhere] ${state === "done" || state === "queued" ? "text-ink-2" : "font-medium"}`}>{b.title}</span>
                      {took > 0 && <span className="flex-none text-[13px] tabular-nums text-ink-2">{clock(took)}</span>}
                    </span>
                    <span className="flex items-center gap-1.5 text-[13px] leading-[18px] text-ink-2">
                      <PixelNinja name={b.owner} size={14} />
                      <span className="capitalize">{b.owner}</span>
                      <span aria-hidden>·</span>
                      <span className={state === "fixing" ? "text-pill-warn-fg" : ""}>{STATE_WORD[state]}</span>
                    </span>
                  </button>
                  {line && <span data-now className="line-clamp-2 text-[13px] leading-[18px] text-ink [overflow-wrap:anywhere]">{line}</span>}
                  {state === "fixing" && b.done_criteria && <span className="mt-1 rounded-md bg-pill-warn-bg px-2 py-1 text-[13px] leading-[18px] text-pill-warn-fg [overflow-wrap:anywhere]">The check found: {b.done_criteria}</span>}
                  <Files files={b.written ?? []} openable={openable} onOpenScript={onOpenScript} />
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
