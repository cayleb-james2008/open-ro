import { useEffect, useId, useState, type FormEvent } from "react";
import { ChevronDown, CircleCheck, Loader2, Play, Radio, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";
import type { SwarmBoardSnapshot, SwarmMember } from "./SwarmBoard";

export type SwarmWorkspacePanelProps = {
  snapshot: SwarmBoardSnapshot | null;
  onPost?: (text: string) => void;
  onTick?: () => void;
  onBounce?: (briefId: string, note: string) => void;
  onDissolve?: () => void;
  busy?: boolean;
  /** Opens the Board filtered to one agent; `nonce` changes on every request so the same agent can be reopened. */
  focus?: { member: string | null; nonce: number };
};

type View = "overview" | "board" | "members" | "graph";
const VIEWS: ReadonlyArray<{ id: View; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "board", label: "Board" },
  { id: "members", label: "Members" },
  { id: "graph", label: "Graph" },
];
const NINJA_COLORS = ["#fb923c", "#38bdf8", "#a3e635", "#c084fc", "#f472b6", "#22d3ee", "#fbbf24", "#f87171", "#34d399", "#818cf8"];
const NINJA_ROWS = [
  "....####....",
  "...######...",
  "..########..",
  "..##ee##ee..",
  "..########..",
  "..###bb###..",
  "...######...",
  "....####....",
  ".....##.....",
];

function hue(name: string): string {
  let n = 0;
  for (let i = 0; i < name.length; i++) n = (n * 31 + name.charCodeAt(i)) >>> 0;
  return NINJA_COLORS[n % NINJA_COLORS.length];
}

/** Original pixel ninja avatar. No bee, mascot or external artwork. */
export function PixelNinja({ name, size = 36 }: { name: string; size?: number }) {
  const accent = hue(name);
  return (
    <svg width={size} height={size} viewBox="0 0 12 10" shapeRendering="crispEdges" role="img" aria-label={name + " avatar"} className="shrink-0 rounded-md bg-board/60">
      {NINJA_ROWS.flatMap((row, y) =>
        [...row].map((cell, x) =>
          cell === "." ? null : (
            <rect key={x + ":" + y} x={x} y={y} width="1" height="1" fill={cell === "e" ? accent : cell === "b" ? "#020617" : "#1e293b"} />
          ),
        ),
      )}
    </svg>
  );
}

function ThreadRow({ label, done, total, state }: { label: string; done: number; total: number; state: string }) {
  return (
    <div className="flex min-w-0 items-center gap-3 rounded-lg border border-hairline bg-board/40 px-3 py-2">
      <PixelNinja name={label} size={30} />
      <span className="min-w-0 flex-1 truncate text-sm text-ink">{label}</span>
      <span className="text-xs text-ink-3">{state}</span>
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-hairline"><div className="h-full rounded-full bg-dot-green" style={{ width: (total ? (done / total) * 100 : 0) + "%" }} /></div>
      <span className="font-mono text-xs tabular-nums text-ink-2">{done}/{total}</span>
    </div>
  );
}

export function SwarmWorkspacePanel({ snapshot, onPost, onTick, onBounce, onDissolve, busy, focus }: SwarmWorkspacePanelProps) {
  const baseId = useId();
  const [view, setView] = useState<View>("overview");
  const [search, setSearch] = useState("");
  const [draft, setDraft] = useState("");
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
  const goal = snapshot?.goal || "Describe a goal in the main chat, then send /swarm to start.";
  const filtered = posts.filter((p) => (p.text + " " + p.author).toLowerCase().includes(search.toLowerCase()));
  const members = roster.filter((m) => (m.name + " " + m.role).toLowerCase().includes(search.toLowerCase()));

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
          <span className="inline-flex items-center gap-1.5 text-xs text-ink-2"><span className={"size-2 rounded-full " + (snapshot?.dissolved ? "bg-ink-3" : "bg-dot-green")} />{snapshot?.dissolved ? "Closed" : "Live"}</span>
        </div>
        <div role="tablist" aria-label="Swarm views" className="mt-2 flex gap-4">
          {VIEWS.map((v) => {
            const count = v.id === "board" ? posts.length : v.id === "members" ? roster.length : 0;
            return (
              <button key={v.id} type="button" role="tab" id={baseId + "-tab-" + v.id} aria-selected={view === v.id} onClick={() => setView(v.id)} className={"-mb-px border-b-2 pb-2 text-sm transition " + (view === v.id ? "border-focus text-ink" : "border-transparent text-ink-2 hover:text-ink")}>
                {v.label}{count ? " " + count : ""}
              </button>
            );
          })}
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        <div role="tabpanel" id={baseId + "-panel-overview"} aria-labelledby={baseId + "-tab-overview"} hidden={view !== "overview"} tabIndex={view === "overview" ? 0 : undefined} className="flex flex-col gap-3">
          <div className="rounded-xl border border-hairline bg-board/50 p-3"><p className="text-xs font-medium text-ink-3">Goal</p><p className="mt-1 text-sm text-ink">{goal}</p></div>
          {running ? (
            <div className="rounded-xl border border-hairline bg-board/50 p-3">
              <div className="flex items-center gap-2"><Loader2 className="size-3.5 animate-spin text-blue" aria-hidden /><span className="text-xs text-ink-2">Running 1</span></div>
              <p className="mt-1 text-sm text-ink">{running.title}</p>
              <p className="mt-1 truncate font-mono text-xs text-ink-3">{running.done_criteria}</p>
              <div className="mt-2 flex justify-end"><Pill>{running.status === "awaiting_verification" ? "In review" : "In progress"}</Pill></div>
            </div>
          ) : null}
          <div className="rounded-xl border border-hairline bg-board/50 px-3 py-2">
            <div className="flex items-center gap-2 text-xs text-ink-2"><CircleCheck className="size-3.5 text-dot-green" aria-hidden />{verified} of {briefs.length} tasks done<span className="ml-auto">{inReview ? inReview + " in review" : "No reviews open"}</span></div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-hairline"><div className="h-full rounded-full bg-dot-green" style={{ width: (briefs.length ? (verified / briefs.length) * 100 : 0) + "%" }} /></div>
          </div>
          <div><p className="mb-2 text-xs font-medium text-ink-2">Threads</p><ThreadRow label="Other" done={verified} total={briefs.length} state="Moving" /></div>
          <div>
            <p className="mb-2 text-xs font-medium text-ink-2">Ownership cards</p>
            <ol aria-label="Ownership cards" className="flex flex-col gap-2">
              {briefs.map((b) => (
                <li key={b.id} className="flex items-center gap-2 rounded-lg border border-hairline bg-board/40 px-3 py-2">
                  <PixelNinja name={b.owner} size={26} />
                  <span className="min-w-0 flex-1 truncate text-xs text-ink">{b.title}</span>
                  <span className="text-xs text-ink-3">@{b.owner}</span>
                  <span className="text-xs text-ink-2">{b.status.replace(/_/g, " ")}</span>
                </li>
              ))}
              {!briefs.length ? <li className="text-xs text-ink-3">No cards yet.</li> : null}
            </ol>
          </div>
          <div>
            <p className="mb-2 text-xs font-medium text-ink-2">The team</p>
            <div className="rounded-xl border border-hairline bg-board/50 p-3">
              <div className="flex items-center gap-3"><PixelNinja name={snapshot?.director || "Coordinator"} size={40} /><div className="min-w-0"><p className="text-sm text-ink">{snapshot?.director || "Coordinator"}</p><p className="truncate text-xs text-ink-3">{running?.title || "Waiting for a /swarm goal"}</p></div></div>
              <div className="mt-3 flex flex-wrap gap-2">{roster.map((m) => <PixelNinja key={m.name} name={m.name} size={30} />)}</div>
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
              <input type="search" name="board-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search posts" aria-label="Search board posts" className="min-w-0 flex-1 bg-transparent text-sm text-ink outline-none placeholder:text-ink-3" />
            </form>
          </search>
          <ol aria-label="Public board log" className="flex flex-col gap-2">
            {filtered.map((p) => (
              <li key={p.seq} className="rounded-lg border border-hairline bg-board/40 p-3">
                <div className="flex items-center gap-2"><PixelNinja name={p.author} size={26} /><span className="text-xs font-medium text-ink">{p.author}</span>{p.mentions.length ? <span className="text-xs text-ink-3">→ @{p.mentions.join(" @")}</span> : null}<span className="ml-auto font-mono text-xs text-ink-3">#{p.seq}{(p as { ts_ms?: number }).ts_ms ? ", " + new Date(Number((p as { ts_ms?: number }).ts_ms)).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</span></div>
                <p className="mt-2 whitespace-pre-wrap break-words text-xs leading-5 text-ink-2">{p.text}</p>
                {p.kind === "question" || /\?\s*$/.test(p.text) ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button size="xs" variant="outline" onClick={() => setDraft("@" + p.author + " ")}>Answer</Button>
                  </div>
                ) : null}
                {p.kind === "tool_request" || /need(s)? (a |the )?(tool|kit|skill|pack)/i.test(p.text) ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button size="xs" variant="outline" onClick={() => onPost?.("@" + p.author + " Approved: install it from the library")}>Install from library</Button>
                    <Button size="xs" variant="ghost" onClick={() => onPost?.("@" + p.author + " Approved: build this tool")}>Build it</Button>
                  </div>
                ) : null}
              </li>
            ))}
            {!filtered.length ? <li className="rounded-lg border border-hairline p-4 text-center text-xs text-ink-3">No posts yet. Send /swarm in the main chat to start a team.</li> : null}
          </ol>
          <form onSubmit={post} className="flex gap-2"><input aria-label="Message the swarm" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Answer a question or give direction" className="min-w-0 flex-1 rounded-lg border border-hairline bg-board/50 px-3 py-2 text-sm text-ink outline-none" /><Button type="submit" size="sm" disabled={!draft.trim()}>Send to board</Button></form>
        </div>

        <div role="tabpanel" id={baseId + "-panel-members"} aria-labelledby={baseId + "-tab-members"} hidden={view !== "members"} tabIndex={view === "members" ? 0 : undefined} className="flex flex-col gap-3">
          <search><form onSubmit={(e) => e.preventDefault()} className="flex items-center gap-2 rounded-lg border border-hairline bg-board/50 px-3 py-2"><Search className="size-3.5 text-ink-3" aria-hidden /><input type="search" name="member-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search members" aria-label="Search members" className="min-w-0 flex-1 bg-transparent text-sm text-ink outline-none" /></form></search>
          {(["active", "sleeping"] as const).map((state) => {
            const list: SwarmMember[] = members.filter((m) => m.state === state);
            if (!list.length) return null;
            return (
              <div key={state}>
                <p className="mb-2 text-xs font-medium text-ink-3">{state === "active" ? "Standing by" : "Retired"}</p>
                <ul className="flex flex-col gap-2">
                  {list.map((m) => <li key={m.name} className="flex items-center gap-3 rounded-lg border border-hairline bg-board/40 px-3 py-2"><PixelNinja name={m.name} size={32} /><div className="min-w-0 flex-1"><p className="text-sm text-ink">@{m.name}</p><p className="truncate text-xs text-ink-3">{m.current_brief || m.role}</p></div><span className="font-mono text-xs text-ink-3">hy4-flash-free</span><span className="font-mono text-xs text-ink-3">#{m.cursor_seq}</span></li>)}
                </ul>
              </div>
            );
          })}
          {!members.length ? <p className="text-xs text-ink-3">No members yet.</p> : null}
        </div>

        <div role="tabpanel" id={baseId + "-panel-graph"} aria-labelledby={baseId + "-tab-graph"} hidden={view !== "graph"} tabIndex={view === "graph" ? 0 : undefined} className="flex flex-col items-center gap-4">
          <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-ink-3"><span className="h-px w-8 bg-dot-green" />Tasks done<span className="h-px w-8 bg-ink-3" />Message sent<span className="ml-2">1×</span><ChevronDown className="size-3" aria-hidden /></div>
          <div className="grid w-full max-w-lg grid-cols-3 gap-2">
            {[
              { label: "Expansion", count: briefs.filter((b) => b.status === "verified").length, total: briefs.length },
              { label: snapshot?.director || "Coordinator", count: verified, total: briefs.length },
              { label: "Verification", count: inReview, total: briefs.length },
            ].map((node, i) => (
              <div key={i} className="flex aspect-square items-center justify-center border border-hairline bg-board/60 p-2 text-center" style={{ clipPath: "polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%)" }}>
                <div className="min-w-0"><PixelNinja name={node.label} size={i === 1 ? 34 : 24} /><p className="mt-1 truncate text-xs text-ink">{node.label}</p><p className="font-mono text-xs tabular-nums text-ink-3">{node.count}/{node.total}</p></div>
              </div>
            ))}
          </div>
          <p className="text-xs text-ink-3">{posts.length} posts over this run, <Play className="inline size-3" aria-hidden /> live</p>
        </div>
      </div>
    </section>
  );
}
