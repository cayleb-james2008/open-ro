import { memo, useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  Box,
  Check,
  ChevronDown,
  ChevronRight,
  Circle,
  Copy,
  FileCode,
  FileDiff,
  GitPullRequest,
  PencilLine,
  RefreshCw,
  Terminal,
  Trash2,
  X,
} from "lucide-react";
import { TextShimmer } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { AdaptiveAgentCards } from "./AdaptiveAgentCards";
import { stripGenerativeUiBlocks } from "./GenerativeUiRenderer";
import { ApprovalGateCard } from "./affect/ApprovalGateCard";
import { CheckpointTimeline, type CheckpointNode } from "./affect/CheckpointTimeline";
import { OpenRoLogo } from "./OpenRoLogo";
import { GoKeyFix, isGoKeyRejected } from "./GoKeyFix";
import type { CreatorHubSetupResult } from "./ship/api";
import { Spinner } from "@/components/ui/spinner";
import { Pill } from "@/components/kibo-ui/pill";
import { useReducedMotion } from "@/motion";
import {
  BUILD_PHASES,
  FAILURE,
  agentText,
  classify,
  plain,
  stepInfo,
  type BuildPhaseId,
  type BuildStreamPhase,
  type Idea,
  type PendingProposal,
  type Row,
  type ScriptFileDiff,
} from "./data";

const STEP_ICONS = {
  doc: FileCode,
  box: Box,
  trash: Trash2,
  check: Check,
} as const;

const PHASE_ORDER: BuildPhaseId[] = ["planning", "compiling", "checking", "playtest", "repair"];

const FILE_EXT_RE = /\.(?:luau|lua|tsx|ts|jsx|js|rs|json|md|css|toml)$/i;
const ROBLOX_PATH_RE = /^(?:ServerScriptService|ReplicatedStorage|StarterPlayer|StarterGui|Workspace|Lighting|SoundService)\.[A-Za-z0-9_.]+$/;

export function isLikelyCodePath(token: string): boolean {
  const s = token.trim().replace(/^`+|`+$/g, "");
  if (!s || s.length > 160 || /\s/.test(s)) return false;
  return FILE_EXT_RE.test(s) || ROBLOX_PATH_RE.test(s);
}

export function shortFileName(path: string): string {
  const clean = path.trim();
  if (clean.includes("/")) return clean.split("/").pop() || clean;
  if (clean.includes(".") && !FILE_EXT_RE.test(clean)) return clean.split(".").pop() || clean;
  return clean;
}

function formatElapsed(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function formatWorkDuration(sec: number): string {
  const safe = Math.max(0, Math.round(sec));
  const intlAny = Intl as unknown as {
    DurationFormat?: new (locale: string, opts: { style: "narrow" | "short" }) => {
      format: (d: { minutes?: number; seconds?: number }) => string;
    };
  };
  const m = Math.floor(safe / 60);
  const s = safe % 60;
  if (typeof intlAny.DurationFormat === "function") {
    try {
      const fmt = new intlAny.DurationFormat("en-US", { style: "narrow" });
      return fmt.format(m > 0 ? { minutes: m, seconds: s } : { seconds: s });
    } catch {
      // Fallback below
    }
  }
  return m > 0 ? (s > 0 ? `${m}m ${s}s` : `${m}m`) : `${s}s`;
}

function formatRelativeAgo(tsMs: number, nowMs: number): string {
  const diffSec = Math.max(0, Math.round((nowMs - tsMs) / 1000));
  if (diffSec < 15) return "just now";
  const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto", style: "narrow" });
  if (diffSec < 60) return rtf.format(-diffSec, "second");
  const diffMin = Math.round(diffSec / 60);
  if (diffMin < 60) return rtf.format(-diffMin, "minute");
  const diffHr = Math.round(diffMin / 60);
  if (diffHr < 24) return rtf.format(-diffHr, "hour");
  return rtf.format(-Math.round(diffHr / 24), "day");
}

export function RelativeTime({ tsMs, className = "" }: { tsMs?: number | null; className?: string }) {
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!tsMs) return;
    const id = window.setInterval(() => setNowMs(Date.now()), 30_000);
    return () => window.clearInterval(id);
  }, [tsMs]);
  if (!tsMs || !Number.isFinite(tsMs)) return null;
  const iso = new Date(tsMs).toISOString();
  return (
    <time dateTime={iso} title={new Date(tsMs).toLocaleString()} className={`text-xs text-ink-3 ${className}`}>
      {formatRelativeAgo(tsMs, nowMs)}
    </time>
  );
}

let lastCopyAnnouncement = "";

function fallbackLegacyCopy(text: string): boolean {
  const prev = document.activeElement as HTMLElement | null;
  const area = Object.assign(document.createElement("textarea"), { value: text });
  area.setAttribute("readonly", "");
  area.style.cssText = "position:fixed;inset-block-start:0;opacity:0";
  document.body.append(area);
  area.select();
  try {
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    area.remove();
    prev?.focus({ preventScroll: true });
  }
}

export function CopyButton({
  text,
  label = "Copy text",
  className = "",
}: {
  text: string;
  label?: string;
  className?: string;
}) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const [statusMsg, setStatusMsg] = useState("");
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, []);

  const announce = useCallback((ok: boolean) => {
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    setState(ok ? "copied" : "failed");
    let msg = ok ? "Copied" : "Copy failed";
    if (msg === lastCopyAnnouncement) msg += "\u00A0";
    lastCopyAnnouncement = msg;
    setStatusMsg("");
    requestAnimationFrame(() => setStatusMsg(msg));
    timerRef.current = window.setTimeout(() => {
      setState("idle");
      setStatusMsg("");
    }, 2000);
  }, []);

  const onCopy = useCallback(async () => {
    const clean = text.trim();
    if (!clean) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(clean);
        announce(true);
      } else {
        announce(fallbackLegacyCopy(clean));
      }
    } catch {
      announce(fallbackLegacyCopy(clean));
    }
  }, [announce, text]);

  return (
    <span className="inline-flex items-center">
      <button
        type="button"
        onClick={() => void onCopy()}
        aria-label={label}
        data-copied={state === "copied" ? "" : undefined}
        data-failed={state === "failed" ? "" : undefined}
        className={`inline-flex min-h-6 min-w-6 max-md:min-h-11 max-md:min-w-11 cursor-pointer items-center justify-center rounded-sm px-1 text-ink-3 transition-opacity duration-150 hover:bg-board hover:text-ink focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-focus data-[copied]:text-dot-green data-[copied]:opacity-100 data-[failed]:text-pill-pro-fg data-[failed]:opacity-100 ${className}`}
      >
        {state === "copied" ? (
          <Check className="size-3.5" strokeWidth={2} aria-hidden />
        ) : (
          <Copy className="size-3.5" strokeWidth={1.5} aria-hidden />
        )}
      </button>
      <span role="status" className="sr-only">
        {statusMsg}
      </span>
    </span>
  );
}

export function FileChipButton({
  path,
  additions,
  deletions,
  prefixLabel,
  onOpenScriptDiff,
}: {
  path: string;
  additions?: number;
  deletions?: number;
  prefixLabel?: string;
  onOpenScriptDiff?: (path: string) => void;
}) {
  const name = shortFileName(path);
  const inner = (
    <>
      <FileCode className="size-3 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
      {prefixLabel && <span className="text-ink-2">{prefixLabel}</span>}
      <span className="max-w-[14rem] truncate font-mono text-ink">{name}</span>
      {(additions !== undefined || deletions !== undefined) && (
        <span className="flex-none font-mono tabular-nums">
          <span className="text-pill-active-fg">+{additions ?? 0}</span>{" "}
          <span className="text-pill-pro-fg">-{deletions ?? 0}</span>
        </span>
      )}
    </>
  );
  if (!onOpenScriptDiff) {
    return (
      <span
        title={path}
        className="inline-flex max-w-full items-center gap-1 rounded-md border border-hairline bg-board/60 px-1.5 py-0.5 text-xs"
      >
        {inner}
      </span>
    );
  }
  return (
    <button
      type="button"
      title={path}
      onClick={(e) => {
        e.stopPropagation();
        onOpenScriptDiff(path);
      }}
      aria-label={`Open ${path} in Code & Diff`}
      className="inline-flex min-h-6 max-w-full cursor-pointer items-center gap-1 rounded-md border border-hairline bg-board/70 px-1.5 py-0.5 text-xs transition hover:border-focus/50 hover:bg-board focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
    >
      {inner}
    </button>
  );
}

function renderInlineMarkdown(
  line: string,
  onOpenScriptDiff?: (path: string) => void,
  keyPrefix = "in",
): ReactNode[] {
  const tokens = line.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/g);
  return tokens.filter(Boolean).map((tok, i) => {
    const key = `${keyPrefix}-${i}`;
    if (tok.startsWith("`") && tok.endsWith("`") && tok.length > 2) {
      const inner = tok.slice(1, -1);
      if (onOpenScriptDiff && isLikelyCodePath(inner)) {
        return <FileChipButton key={key} path={inner} onOpenScriptDiff={onOpenScriptDiff} />;
      }
      return (
        <code key={key} className="rounded-sm bg-board/80 px-1 py-0.5 font-mono text-xs text-ink">
          {inner}
        </code>
      );
    }
    if (tok.startsWith("**") && tok.endsWith("**") && tok.length > 4) {
      return (
        <strong key={key} className="font-medium text-ink">
          {tok.slice(2, -2)}
        </strong>
      );
    }
    const linkMatch = tok.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
    if (linkMatch) {
      const [, label, href] = linkMatch;
      const safeHref = /^https?:\/\//i.test(href) ? href : undefined;
      if (!safeHref && onOpenScriptDiff && isLikelyCodePath(href)) {
        return <FileChipButton key={key} path={href} onOpenScriptDiff={onOpenScriptDiff} />;
      }
      if (safeHref) {
        return (
          <a
            key={key}
            href={safeHref}
            target="_blank"
            rel="noopener noreferrer"
            className="text-blue underline decoration-blue/40 underline-offset-2 hover:decoration-blue"
          >
            {label}
          </a>
        );
      }
      return <span key={key}>{label}</span>;
    }
    return tok;
  });
}

export function MarkdownProse({
  text,
  onOpenScriptDiff,
  className = "",
}: {
  text: string;
  onOpenScriptDiff?: (path: string) => void;
  className?: string;
}) {
  const blocks = useMemo(() => {
    const lines = text.replace(/\r\n/g, "\n").split("\n");
    const parsed: (
      | { kind: "code"; lang: string; code: string }
      | { kind: "heading"; level: number; text: string }
      | { kind: "list"; ordered: boolean; items: string[] }
      | { kind: "para"; text: string }
    )[] = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (line.trimStart().startsWith("```")) {
        const lang = line.trimStart().slice(3).trim();
        const codeLines: string[] = [];
        i++;
        while (i < lines.length && !lines[i].trimStart().startsWith("```")) {
          codeLines.push(lines[i]);
          i++;
        }
        if (i < lines.length) i++;
        parsed.push({ kind: "code", lang, code: codeLines.join("\n") });
        continue;
      }
      if (!line.trim()) {
        i++;
        continue;
      }
      const heading = line.match(/^(#{1,4})\s+(.+)$/);
      if (heading) {
        parsed.push({ kind: "heading", level: heading[1].length, text: heading[2].trim() });
        i++;
        continue;
      }
      if (/^\s*[-*]\s+/.test(line)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
          i++;
        }
        parsed.push({ kind: "list", ordered: false, items });
        continue;
      }
      if (/^\s*\d+\.\s+/.test(line)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
          i++;
        }
        parsed.push({ kind: "list", ordered: true, items });
        continue;
      }
      const paraLines: string[] = [];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !lines[i].trimStart().startsWith("```") &&
        !/^(#{1,4})\s+/.test(lines[i]) &&
        !/^\s*[-*]\s+/.test(lines[i]) &&
        !/^\s*\d+\.\s+/.test(lines[i])
      ) {
        paraLines.push(lines[i]);
        i++;
      }
      parsed.push({ kind: "para", text: paraLines.join(" ") });
    }
    return parsed;
  }, [text]);

  return (
    <div className={`flex flex-col gap-2 text-sm leading-6 text-ink [overflow-wrap:anywhere] ${className}`}>
      {blocks.map((b, idx) => {
        if (b.kind === "code") {
          return (
            <div key={idx} className="group/code relative overflow-hidden rounded-lg border border-hairline bg-board/70">
              <div className="flex items-center justify-between border-b border-hairline px-2.5 py-1">
                <span className="font-mono text-xs text-ink-3">{b.lang || "code"}</span>
                <CopyButton text={b.code} label={`Copy ${b.lang || "code"} snippet`} />
              </div>
              <pre className="overflow-x-auto p-2.5 font-mono text-xs leading-5 text-ink">
                <code>{b.code}</code>
              </pre>
            </div>
          );
        }
        if (b.kind === "heading") {
          return (
            <p key={idx} className="max-w-[65ch] pt-0.5 text-sm font-medium text-ink">
              {renderInlineMarkdown(b.text, onOpenScriptDiff, `h-${idx}`)}
            </p>
          );
        }
        if (b.kind === "list") {
          const Tag = b.ordered ? "ol" : "ul";
          return (
            <Tag
              key={idx}
              className={`m-0 flex max-w-[65ch] flex-col gap-1 pl-5 ${b.ordered ? "list-decimal" : "list-disc"}`}
            >
              {b.items.map((item, j) => (
                <li key={j} className="text-sm leading-6 text-ink">
                  {renderInlineMarkdown(item, onOpenScriptDiff, `li-${idx}-${j}`)}
                </li>
              ))}
            </Tag>
          );
        }
        return (
          <p key={idx} className="max-w-[65ch] text-sm leading-6 text-ink">
            {renderInlineMarkdown(b.text, onOpenScriptDiff, `p-${idx}`)}
          </p>
        );
      })}
    </div>
  );
}

export function FileDiffBar({
  fileDiffs,
  onOpenScriptDiff,
}: {
  fileDiffs: ScriptFileDiff[];
  onOpenScriptDiff?: (path: string) => void;
}) {
  const [open, setOpen] = useState(false);
  if (!fileDiffs.length) return null;
  const totalAdd = fileDiffs.reduce((s, d) => s + (d.additions ?? 0), 0);
  const totalDel = fileDiffs.reduce((s, d) => s + (d.deletions ?? 0), 0);

  return (
    <section
      aria-label="Changed files"
      className="overflow-hidden rounded-xl border border-hairline bg-surface"
    >
      <div className="flex items-center gap-2 px-3 py-1.5">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
          className="inline-flex min-h-7 min-w-0 flex-1 cursor-pointer items-center gap-2 text-left text-xs text-ink outline-none focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
        >
          <FileDiff className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
          <span className="truncate font-medium">
            {fileDiffs.length} {fileDiffs.length === 1 ? "file" : "files"} changed
          </span>
          {totalAdd + totalDel > 0 && (
            <span className="flex flex-none items-center gap-1.5 font-mono text-xs tabular-nums">
              <span className="text-pill-active-fg">+{totalAdd}</span>
              <span className="text-pill-pro-fg">-{totalDel}</span>
            </span>
          )}
          <ChevronRight
            className={`size-3.5 shrink-0 text-ink-3 transition-transform duration-150 ${open ? "rotate-90" : ""}`}
            strokeWidth={1.75}
            aria-hidden
          />
        </button>
        {onOpenScriptDiff && (
          <Button
            variant="outline"
            size="xs"
            onClick={() => onOpenScriptDiff(fileDiffs[0].path)}
            aria-label={`Review diff for ${fileDiffs[0].path}`}
            className="h-6 shrink-0 px-2.5 text-xs max-md:min-h-11"
          >
            Review
          </Button>
        )}
      </div>

      {open && (
        <div className="flex flex-wrap gap-1.5 border-t border-hairline bg-board/30 px-3 py-2">
          {fileDiffs.map((fd) => (
            <FileChipButton
              key={fd.path}
              path={fd.path}
              additions={fd.additions}
              deletions={fd.deletions}
              onOpenScriptDiff={onOpenScriptDiff}
            />
          ))}
        </div>
      )}
    </section>
  );
}

export function WorkingBanner({
  label,
  phase,
  live,
}: {
  label: string;
  phase?: BuildStreamPhase | null;
  live?: { thinking: string; text: string };
}) {
  const reduce = useReducedMotion();
  const [elapsed, setElapsed] = useState(0);
  const activeIdx = phase ? Math.max(0, PHASE_ORDER.indexOf(phase.phase)) : 0;

  useEffect(() => {
    setElapsed(0);
    const id = window.setInterval(() => {
      setElapsed((n) => n + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [label]);

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col gap-2 py-1 text-[15px] text-ink"
    >
      <div className="flex items-center gap-2">
        <Spinner className="size-3.5 shrink-0 text-ink-2" />
        <TextShimmer active={!reduce} className="min-w-0 flex-1 text-[15px] font-medium [overflow-wrap:anywhere]">
          {phase?.label || label}
        </TextShimmer>
        {elapsed >= 1 && (
          <span className="shrink-0 text-[13px] tabular-nums text-ink-2">
            {formatElapsed(elapsed)}
          </span>
        )}
      </div>

      {live?.thinking && (
        <details open className="ag-disclosure text-sm text-ink-2">
          <summary className="cursor-pointer select-none font-medium text-ink-2">Thinking</summary>
          <p className="m-0 mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap border-l border-hairline pl-3 [overflow-wrap:anywhere]">{live.thinking}</p>
        </details>
      )}
      {live?.text && <p className="m-0 whitespace-pre-wrap text-[15px] text-ink [overflow-wrap:anywhere]">{live.text}</p>}

      {phase && (
        <ol className="m-0 ml-1.5 flex list-none flex-col gap-1 border-l border-hairline pl-3.5 p-0">
          {BUILD_PHASES.map((step, idx) => {
            const done = idx < activeIdx;
            const current = idx === activeIdx || (phase.phase === "repair" && step.id === "playtest");
            return (
              <li key={step.id} className="flex flex-col gap-0.5">
                <div className="flex items-center gap-2">
                  {done ? (
                    <Check className="size-3.5 shrink-0 text-dot-green" strokeWidth={2} aria-hidden />
                  ) : current ? (
                    <Spinner className="size-3 shrink-0 text-blue" />
                  ) : (
                    <Circle className="size-3 shrink-0 text-ink-3/70" strokeWidth={1.5} aria-hidden />
                  )}
                  <span
                    className={`text-[15px] ${
                      done
                        ? "text-ink-2"
                        : current
                          ? "font-medium text-ink"
                          : "text-ink-2"
                    }`}
                  >
                    {step.label}
                  </span>
                  {current && phase.phase === "repair" && (
                    <span className="rounded-chip bg-pill-warn-bg px-2 py-0.5 text-[13px] font-medium text-pill-warn-fg">
                      Auto-repair
                    </span>
                  )}
                </div>
                {current && phase.detail && (
                  <details className="pl-5 text-[13px] text-ink-2 [overflow-wrap:anywhere]">
                    <summary className="cursor-pointer">Details</summary>
                    {phase.detail}
                  </details>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}

export function CollapsibleUserBubble({
  text,
  onEditPrompt,
}: {
  text: string;
  onEditPrompt?: (text: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const bodyId = useId();
  const lines = text.split("\n");
  const isLong = lines.length > 4 || text.length > 320;
  const shownText =
    isLong && !expanded
      ? (() => {
          const head = lines.slice(0, 4).join("\n");
          return (head.length > 320 ? head.slice(0, 320).trimEnd() : head) + "…";
        })()
      : text;

  return (
    <div className="group/user flex w-full flex-col items-end gap-1">
      <div
        data-user-bubble
        className="ml-auto flex max-w-[82%] flex-col gap-1 rounded-panel rounded-2xl border border-hairline bg-board/80 px-3.5 py-2.5 text-sm leading-relaxed text-ink"
      >
        <div
          id={bodyId}
          className="whitespace-pre-wrap [overflow-wrap:anywhere]"
        >
          {shownText}
        </div>
        {isLong && (
          <button
            type="button"
            aria-expanded={expanded}
            aria-controls={bodyId}
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex min-h-8 cursor-pointer items-center self-end rounded-sm px-1.5 text-xs font-medium text-ink-2 hover:bg-surface/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus"
          >
            {expanded ? "Show less" : "Show more"}
          </button>
        )}
      </div>

      <div className="flex items-center gap-1 opacity-0 transition-opacity duration-(--dur-press) ease-(--ease-house) group-hover/user:opacity-100 group-focus-within/user:opacity-100 [@media(hover:none)]:opacity-100">
        <CopyButton text={text} label="Copy prompt" />
        {onEditPrompt && (
          <button
            type="button"
            onClick={() => onEditPrompt(text)}
            aria-label="Edit and reuse prompt"
            className="inline-flex min-h-6 cursor-pointer items-center gap-1 rounded-sm px-1.5 text-xs text-ink-3 transition-[background-color,color] duration-(--dur-press) hover:bg-board hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
          >
            <PencilLine className="size-3" strokeWidth={1.5} aria-hidden />
            <span>Reuse</span>
          </button>
        )}
      </div>
    </div>
  );
}

export function UserPrompt({
  text,
  onEditPrompt,
}: {
  text: string;
  fresh?: boolean;
  onEditPrompt?: (text: string) => void;
}) {
  return <CollapsibleUserBubble text={text} onEditPrompt={onEditPrompt} />;
}

export function AgentMessage({
  text,
  bad,
  whole,
  projectId,
  tsMs,
  onPrefillPrompt,
  onQuickCreatorHubSetup,
  onOpenShip,
  onOpenScriptDiff,
  onRetry,
  retryDisabled,
}: {
  text: string;
  bad?: boolean;
  whole?: boolean;
  fresh?: boolean;
  projectId?: string | null;
  tsMs?: number | null;
  onPrefillPrompt?: (prompt: string) => void;
  onQuickCreatorHubSetup?: () => Promise<CreatorHubSetupResult | void>;
  onOpenShip?: () => void;
  onOpenScriptDiff?: (path: string) => void;
  onRetry?: () => void;
  retryDisabled?: boolean;
}) {
  const { plain: say, raw } = agentText(text, !!bad, !!whole);
  return (
    <div
      role={bad ? "alert" : undefined}
      className={
        bad
          ? "group/msg flex flex-col gap-2 rounded-card border border-pill-pro-fg/30 bg-pill-pro-bg/65 px-3.5 py-2.5 text-sm leading-relaxed text-pill-pro-fg"
          : "group/msg flex flex-col gap-2 py-0.5 text-sm leading-6 text-ink"
      }
    >
      {!bad && (
        <div className="flex items-center gap-2 text-xs text-ink-3">
          <span className="grid size-5 place-items-center rounded-md border border-hairline bg-surface">
            <OpenRoLogo className="size-3.5" />
          </span>
          <span className="font-medium text-ink-2">OpenRO</span>
          <RelativeTime tsMs={tsMs} />
        </div>
      )}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          {bad ? (
            <p className="[overflow-wrap:anywhere]">{say}</p>
          ) : (
            <MarkdownProse text={stripGenerativeUiBlocks(say)} onOpenScriptDiff={onOpenScriptDiff} />
          )}
        </div>
        {bad && onRetry && (
          <Button
            variant="outline"
            size="sm"
            disabled={retryDisabled}
            onClick={onRetry}
            className="bg-surface text-ink max-md:min-h-11"
          >
            <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
            Try again
          </Button>
        )}
      </div>

      {bad && isGoKeyRejected(text) && <GoKeyFix />}

      <AdaptiveAgentCards
        text={text}
        projectId={projectId}
        onPrefillPrompt={onPrefillPrompt}
        onQuickCreatorHubSetup={onQuickCreatorHubSetup}
        onOpenShip={onOpenShip}
        onRetry={onRetry}
        retryDisabled={retryDisabled}
      />

      {raw && (
        <details className={bad ? "ag-disclosure border-t border-pill-pro-fg/20 pt-2" : "ag-disclosure pt-0.5"}>
          <summary className="inline-flex min-h-7 cursor-pointer items-center gap-1 rounded-sm px-1.5 text-xs font-medium text-ink-2 outline-none transition hover:bg-board hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
            <ChevronDown className="ag-chevron size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
            <span>Details</span>
          </summary>
          <pre className="mt-1.5 whitespace-pre-wrap break-all rounded-sm bg-board p-2.5 font-mono text-xs text-ink-2">
            {raw}
          </pre>
        </details>
      )}

      {!bad && (
        <div className="flex items-center gap-2 pt-0.5">
          <CopyButton
            text={say}
            label="Copy assistant reply"
            className="opacity-0 group-hover/msg:opacity-100 group-focus-within/msg:opacity-100 [@media(hover:none)]:opacity-100"
          />
          <RelativeTime tsMs={tsMs} />
        </div>
      )}
    </div>
  );
}

export function BuildTrace({
  rows,
  working = false,
  fileDiffs = [],
  onOpenScriptDiff,
  onRewindBuild,
}: {
  rows: Row[];
  working?: boolean;
  fileDiffs?: ScriptFileDiff[];
  onOpenScriptDiff?: (path: string) => void;
  onRewindBuild?: () => void;
}) {
  const rawSteps = rows.filter((r): r is Extract<Row, { kind: "step" }> => r.kind === "step");
  const verdict = rows.find((r): r is Extract<Row, { kind: "verdict" }> => r.kind === "verdict");
  const consoleRows = rows.filter((r): r is Extract<Row, { kind: "console" }> => r.kind === "console");
  const rawInfos = rawSteps.map((s) => stepInfo(s.raw));
  const consoleText = consoleRows.map((c) => c.text).join("\n");
  const diffByPath = new Map(fileDiffs.map((d) => [d.path, d]));

  // Fold "Generated ... script" immediately followed by "Wrote ..." into a single clean Studio step row.
  const displaySteps: { raw: string; info: ReturnType<typeof stepInfo> }[] = [];
  for (let i = 0; i < rawSteps.length; i++) {
    const cur = rawInfos[i];
    const next = rawInfos[i + 1];
    if (cur.stamp === "generated" && next?.stamp === "saved") {
      displaySteps.push({
        raw: `${rawSteps[i].raw}\n${rawSteps[i + 1].raw}`,
        info: { ...next, label: next.label.replace(/^Saved script /, "Generated & saved ") },
      });
      i++;
    } else {
      displaySteps.push({ raw: rawSteps[i].raw, info: cur });
    }
  }

  const stepCount = displaySteps.length;
  const editedMap = new Map<string, ScriptFileDiff>();
  for (const fd of fileDiffs) {
    editedMap.set(fd.path, fd);
  }
  for (const { info } of displaySteps) {
    if (info.target && info.stamp === "saved" && !editedMap.has(info.target)) {
      editedMap.set(info.target, {
        path: info.target,
        status: "modified",
        additions: 0,
        deletions: 0,
        before_source: "",
        after_source: "",
        hunks: [],
      });
    }
  }
  const combinedDiffs = [...editedMap.values()];
  const referencedTargets = displaySteps
    .map((s) => s.info)
    .filter((info) => info.target && isLikelyCodePath(info.target))
    .slice(0, 6);

  return (
    <section aria-label="Studio build trace" className="flex flex-col gap-2">
      {/* Collapsed-by-default work trace pill (Antigravity / Claude Desktop style) */}
      <details className="ag-disclosure">
        <summary className="inline-flex min-h-8 cursor-pointer flex-wrap items-center gap-2 rounded-full border border-hairline bg-surface/80 px-3 py-1 text-[13px] text-ink-2 outline-none transition hover:bg-board/70 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
          {working ? (
            <>
              <Spinner className="size-3 shrink-0 text-ink-2" />
              <TextShimmer className="font-medium text-ink">
                Working
              </TextShimmer>
            </>
          ) : (
            <span className="font-medium text-ink">
              What was done
            </span>
          )}
          <ChevronDown className="ag-chevron size-3.5 shrink-0 text-ink-3" strokeWidth={1.75} aria-hidden />
          <span className="inline-flex items-center gap-1 tabular-nums text-ink-2">
            <Circle className="size-2.5 text-ink-3" strokeWidth={2} aria-hidden />
            <span>
              {stepCount} {stepCount === 1 ? "step" : "steps"}
            </span>
          </span>
          {verdict?.tone === "ok" && (
            <span className="inline-flex items-center gap-1 text-[13px] text-ink-2">
              <Check className="size-3 text-dot-green" strokeWidth={2} aria-hidden />
              <span>Playtest passed</span>
            </span>
          )}
          {verdict?.tone === "bad" && (
            <span className="inline-flex items-center gap-1 text-[13px] text-pill-pro-fg">
              <X className="size-3 text-dot-red" strokeWidth={2} aria-hidden />
              <span>Playtest failed</span>
            </span>
          )}
          {verdict?.tone === "warn" && (
            <span className="inline-flex items-center gap-1 text-[13px] text-pill-warn-fg">
              <AlertTriangle className="size-3 text-dot-amber" strokeWidth={2} aria-hidden />
              <span>Not tested yet</span>
            </span>
          )}
        </summary>

        <div className="ml-2 mt-2 flex flex-col gap-2 border-l border-hairline pl-3.5">
          {referencedTargets.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {referencedTargets.map((info, idx) => {
                const diff = info.target ? diffByPath.get(info.target) : undefined;
                return (
                  <FileChipButton
                    key={`${info.target}-${idx}`}
                    path={info.target!}
                    prefixLabel={info.stamp === "saved" ? "Edited" : "Read"}
                    additions={diff?.additions}
                    deletions={diff?.deletions}
                    onOpenScriptDiff={onOpenScriptDiff}
                  />
                );
              })}
            </div>
          )}

          {displaySteps.length > 0 && (
            <CheckpointTimeline
              title="Checkpoints"
              nodes={displaySteps.map(({ raw, info }, idx): CheckpointNode => {
                const matchedDiff = info.target ? diffByPath.get(info.target) : undefined;
                const isLast = idx === displaySteps.length - 1;
                return {
                  id: `step-${idx}`,
                  label: info.label,
                  status: working && isLast ? "running" : "done",
                  target: info.target || undefined,
                  fileCount: matchedDiff ? 1 : undefined,
                  durationLabel: info.result || undefined,
                  detail: raw,
                  canRewind: Boolean(onRewindBuild && !working),
                  onRewind: onRewindBuild,
                  onInspectTarget: onOpenScriptDiff,
                };
              })}
            />
          )}

          {verdict && (
            <details className="ag-disclosure mt-0.5">
              <summary className="inline-flex min-h-7 cursor-pointer items-center gap-1.5 rounded-sm px-1 text-[13px] font-medium text-ink-2 outline-none transition hover:bg-board/50 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
                <ChevronDown className="ag-chevron size-3 shrink-0 text-ink-3" strokeWidth={1.5} aria-hidden />
                <Terminal className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                <span>Playtest log</span>
              </summary>
              <pre className="mt-1 max-h-44 overflow-auto whitespace-pre-wrap break-all rounded-sm border border-hairline bg-surface p-2.5 font-mono text-[13px] text-ink">
                {verdict.raw}
                {consoleText ? `\n${consoleText}` : "\n[0 Luau runtime errors]"}
              </pre>
            </details>
          )}
        </div>
      </details>

      {verdict && verdict.tone !== "ok" && (
        <VerdictBanner tone={verdict.tone} raw={verdict.raw} consoleText={consoleText} />
      )}

      <FileDiffBar fileDiffs={combinedDiffs} onOpenScriptDiff={onOpenScriptDiff} />
    </section>
  );
}

export function ProposalDiffCard({
  proposal,
  busy = false,
  onInspect,
  onApply,
  onReject,
}: {
  proposal: PendingProposal;
  busy?: boolean;
  onInspect: (proposalId: string, scriptPath?: string) => void;
  onApply: (proposalId: string) => void;
  onReject: (proposalId: string) => void;
}) {
  const totalAdded = proposal.file_diffs.reduce((s, d) => s + d.additions, 0);
  const totalRemoved = proposal.file_diffs.reduce((s, d) => s + d.deletions, 0);
  const errCount = proposal.diagnostics.filter((d) => d.severity === "error").length;
  const instancesAdded = proposal.diff?.added.filter((x) => x.kind === "instance").length ?? 0;
  const isPending = proposal.status === "pending";

  const statusTone =
    proposal.status === "applied"
      ? { label: "Applied", cls: "bg-pill-active-bg text-pill-active-fg" }
      : proposal.status === "rejected"
        ? { label: "Rejected", cls: "bg-pill-pro-bg text-pill-pro-fg" }
        : { label: "Pending review", cls: "bg-pill-warn-bg text-pill-warn-fg" };

  return (
    <ApprovalGateCard
      title="Proposed Studio Changes"
      sourceAvatar={<GitPullRequest className="size-4 shrink-0 text-blue" strokeWidth={1.5} aria-hidden />}
      risk={errCount > 0 ? "high" : isPending ? "medium" : "low"}
      statusPill={
        <>
          <Pill className="bg-board px-1.5 py-0 font-mono text-xs capitalize text-ink-2">
            {proposal.mode || "plan"}
          </Pill>
          <Pill className={`px-2 py-0 text-xs font-medium ${statusTone.cls}`}>{statusTone.label}</Pill>
        </>
      }
      dataAttr={{ "data-proposal-card": proposal.id }}
      ariaLabel={`Proposed change set ${proposal.id}`}
      className={isPending ? "border-focus/45" : undefined}
      approveLabel={isPending ? "Accept & Apply" : undefined}
      approveAriaLabel={`Accept and apply proposal ${proposal.id}`}
      denyLabel={isPending ? "Reject" : undefined}
      denyAriaLabel={`Reject proposal ${proposal.id}`}
      busy={busy}
      onApprove={isPending ? () => onApply(proposal.id) : undefined}
      onDeny={isPending ? () => onReject(proposal.id) : undefined}
      secondaryActions={
        <Button
          variant="outline"
          size="xs"
          onClick={() => onInspect(proposal.id, proposal.file_diffs[0]?.path)}
          aria-label={`Inspect diff for proposal ${proposal.id}`}
          className="bg-surface max-md:min-h-11"
        >
          <FileDiff className="size-3.5" strokeWidth={1.5} aria-hidden />
          Inspect Diff
        </Button>
      }
    >
      <p className="text-xs leading-relaxed text-ink [overflow-wrap:anywhere]">{proposal.summary}</p>

      <div className="flex flex-wrap items-center gap-1.5">
        <Pill className="bg-board px-2 py-0.5 font-mono text-xs tabular-nums text-ink-2">
          {proposal.file_diffs.length} {proposal.file_diffs.length === 1 ? "script" : "scripts"}
        </Pill>
        {instancesAdded > 0 && (
          <Pill className="bg-tag-mint-bg px-2 py-0.5 text-xs tabular-nums text-tag-mint-fg">
            +{instancesAdded} parts
          </Pill>
        )}
        <Pill className="bg-pill-active-bg px-2 py-0.5 font-mono text-xs tabular-nums text-pill-active-fg">
          +{totalAdded}
        </Pill>
        <Pill className="bg-pill-pro-bg px-2 py-0.5 font-mono text-xs tabular-nums text-pill-pro-fg">
          -{totalRemoved}
        </Pill>
        <Pill
          className={`px-2 py-0.5 font-mono text-xs ${
            errCount > 0 ? "bg-pill-pro-bg text-pill-pro-fg" : "bg-pill-active-bg text-pill-active-fg"
          }`}
        >
          {errCount > 0 ? `${errCount} err` : "0 Luau err"}
        </Pill>
      </div>

      {proposal.file_diffs.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {proposal.file_diffs.map((fd) => (
            <Button
              key={fd.path}
              variant="outline"
              size="xs"
              onClick={() => onInspect(proposal.id, fd.path)}
              aria-label={`Inspect diff for ${fd.path}`}
              className="gap-1.5 bg-board/55 font-mono text-xs max-md:min-h-11"
            >
              <FileDiff className="size-3 text-icon" strokeWidth={1.5} aria-hidden />
              <span className="max-w-[11rem] truncate">{fd.path.split(".").pop() || fd.path}</span>
              <span className="text-pill-active-fg">+{fd.additions}</span>
              <span className="text-pill-pro-fg">-{fd.deletions}</span>
            </Button>
          ))}
        </div>
      )}
    </ApprovalGateCard>
  );
}

function VerdictBanner({
  tone,
  raw,
  consoleText,
}: {
  tone: "ok" | "bad" | "warn";
  raw: string;
  consoleText?: string;
}) {
  const cfg = {
    ok: {
      badge: "Passed",
      pillCls: "bg-pill-active-bg text-pill-active-fg",
      stripeCls: "border-l-dot-green",
      Icon: Check,
      summary: "The Studio playtest ran through with no script errors.",
    },
    bad: {
      badge: "Failed",
      pillCls: "bg-pill-pro-bg text-pill-pro-fg",
      stripeCls: "border-l-dot-red",
      Icon: X,
      summary: plain(raw),
    },
    warn: {
      badge: "Not tested yet",
      pillCls: "bg-pill-warn-bg text-pill-warn-fg",
      stripeCls: "border-l-dot-amber",
      Icon: AlertTriangle,
      summary: "The playtest could not be read, so this build is not confirmed to work.",
    },
  }[tone];

  return (
    <div className={`rounded-card border border-hairline border-l-2 bg-board/40 px-3 py-2.5 text-[13px] ${cfg.stripeCls}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Pill className={`px-2 py-0.5 text-[13px] font-medium ${cfg.pillCls}`}>
          <cfg.Icon className="size-3.5" strokeWidth={2} aria-hidden />
          <span>{cfg.badge}</span>
        </Pill>
        <span className="text-[13px] font-medium text-ink">Playtest result</span>
      </div>

      <p className="mt-1.5 text-[15px] text-ink [overflow-wrap:anywhere]">{cfg.summary}</p>

      <details className="ag-disclosure mt-2">
        <summary className="inline-flex min-h-7 cursor-pointer items-center gap-1.5 rounded-sm px-1.5 text-[13px] font-medium text-ink-2 outline-none transition hover:bg-surface/70 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
          <ChevronDown className="ag-chevron size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
          <Terminal className="size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
          <span>Playtest log</span>
        </summary>
        <pre className="mt-1.5 max-h-44 overflow-auto whitespace-pre-wrap break-all rounded-sm border border-hairline bg-surface p-2.5 font-mono text-[13px] text-ink">
          {raw}
          {consoleText ? `\n${consoleText}` : "\n[0 Luau runtime errors]"}
        </pre>
      </details>
    </div>
  );
}

export const ThreadFeed = memo(function ThreadFeed({
  lines,
  notices,
  pending,
  ideas,
  builtTitles: _builtTitles,
  canBuild,
  busy,
  buildingIdea,
  freshFrom,
  lastTriedIdea,
  buildPhase,
  liveReply,
  latestFileDiffs = [],
  proposals = [],
  projectId,
  updatedAtMs,
  suppressUserTexts,
  onPrefillPrompt,
  onEditPrompt,
  onRewindBuild,
  onQuickCreatorHubSetup,
  onOpenShip,
  onBuild,
  onOpenScriptDiff,
  onInspectProposal,
  onApplyProposal,
  onRejectProposal,
}: {
  lines: string[];
  notices: { text: string; bad?: boolean; user?: boolean }[];
  pending: { message?: string; build?: string; undo?: boolean } | undefined;
  ideas: Idea[];
  builtTitles: string[];
  canBuild: boolean;
  busy: boolean;
  buildingIdea: string | undefined;
  freshFrom: number;
  lastTriedIdea: Idea | null;
  buildPhase?: BuildStreamPhase | null;
  liveReply?: { thinking: string; text: string };
  latestFileDiffs?: ScriptFileDiff[];
  proposals?: PendingProposal[];
  projectId?: string | null;
  updatedAtMs?: number | null;
  suppressUserTexts?: ReadonlySet<string>;
  onPrefillPrompt?: (prompt: string) => void;
  onEditPrompt?: (text: string) => void;
  onRewindBuild?: () => void;
  onQuickCreatorHubSetup?: () => Promise<CreatorHubSetupResult | void>;
  onOpenShip?: () => void;
  onBuild: (idea: Idea) => void;
  onOpenScriptDiff?: (path: string) => void;
  onInspectProposal?: (proposalId: string, scriptPath?: string) => void;
  onApplyProposal?: (proposalId: string) => void;
  onRejectProposal?: (proposalId: string) => void;
}) {
  // Find first user turn so pre-build pitch lines do not duplicate the starter workbench.
  const firstUserIdx = lines.findIndex((l) => l.startsWith("You: "));
  const activeLines = firstUserIdx >= 0 ? lines.slice(firstUserIdx) : [];
  const items = activeLines.map(classify);

  // Count traces so we attach latestFileDiffs to the final build trace cleanly.
  let totalTraces = 0;
  let inTrace = false;
  for (const it of items) {
    if (it.kind === "step" || it.kind === "verdict" || it.kind === "console") {
      if (!inTrace) {
        totalTraces++;
        inTrace = true;
      }
      if (it.kind === "verdict") inTrace = false;
    } else {
      inTrace = false;
    }
  }

  const out: React.ReactNode[] = [];
  let traceBuffer: Row[] = [];
  let traceSeen = 0;
  let pitchedRun: { title: string; pitch: string }[] = [];

  const flushTrace = (key: string) => {
    if (!traceBuffer.length) return;
    traceSeen++;
    const isLatestTrace = traceSeen === totalTraces;
    out.push(
      <BuildTrace
        key={key}
        rows={traceBuffer}
        fileDiffs={isLatestTrace ? latestFileDiffs : undefined}
        onOpenScriptDiff={onOpenScriptDiff}
        onRewindBuild={isLatestTrace ? onRewindBuild : undefined}
      />,
    );
    traceBuffer = [];
  };

  const flushPitched = (key: string) => {
    if (!pitchedRun.length) return;
    const liveCards = pitchedRun
      .map((it) => ({ it, live: ideas.find((x) => x.title === it.title) }))
      .filter((x): x is { it: { title: string; pitch: string }; live: Idea } => Boolean(x.live));
    pitchedRun = [];
    if (!liveCards.length) return;
    out.push(
      <div key={key} data-answers="1" className="flex flex-col divide-y divide-hairline rounded-card border border-hairline bg-surface">
        {liveCards.map(({ it, live }, n) => (
          <div
            key={live.id}
            className="flex items-center justify-between gap-2.5 px-3 py-2.5"
          >
            <div className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium text-ink">{it.title}</span>
              <span className="block truncate text-xs text-ink-2" title={plain(live.pitch || it.pitch)}>{plain(live.pitch || it.pitch).split(/[:.;]/)[0].slice(0, 64)}</span>
            </div>
            <Button
              variant={n === 0 ? "default" : "outline"}
              size="xs"
              loading={buildingIdea === it.title}
              disabled={!canBuild || busy}
              onClick={() => onBuild(live)}
              aria-label={`Build ${it.title} in Studio`}
              className="shrink-0 max-md:min-h-11 max-md:min-w-11"
            >
              Add
            </Button>
          </div>
        ))}
      </div>,
    );
  };

  items.forEach((it, idx) => {
    const absIdx = (firstUserIdx >= 0 ? firstUserIdx : 0) + idx;
    const fresh = absIdx >= freshFrom;
    if (it.kind === "step" || it.kind === "verdict" || it.kind === "console") {
      flushPitched(`pitched-${idx}`);
      traceBuffer.push(it);
      if (it.kind === "verdict") flushTrace(`trace-${idx}`);
      return;
    }
    flushTrace(`trace-${idx}`);
    if (it.kind === "idea") {
      pitchedRun.push({ title: it.title, pitch: it.pitch });
      return;
    }
    flushPitched(`pitched-${idx}`);
    if (it.kind === "user") {
      const normalizedUser = it.text.replace(/^\/swarm\b\s*/i, "").trim();
      if (suppressUserTexts && (suppressUserTexts.has(it.text.trim()) || suppressUserTexts.has(normalizedUser))) {
        return;
      }
      out.push(<UserPrompt key={`u-${idx}`} text={it.text} fresh={fresh} onEditPrompt={onEditPrompt} />);
    } else if (it.kind === "agent") {
      if (/^Building it now,\s*these are my built-in steps/i.test(it.text)) {
        return;
      }
      if (/^That landed\.\s*Next,\s*I could add:/i.test(it.text)) {
        let j = idx + 1;
        let hasLiveFollowUp = false;
        while (j < items.length && items[j].kind === "idea") {
          const ideaItem = items[j];
          if (ideaItem.kind === "idea" && ideas.some((x) => x.title === ideaItem.title)) {
            hasLiveFollowUp = true;
            break;
          }
          j++;
        }
        if (!hasLiveFollowUp) return;
      }
      const isBad = FAILURE.test(it.text);
      out.push(
        <AgentMessage
          key={`a-${idx}`}
          text={it.text}
          bad={isBad}
          fresh={fresh}
          projectId={projectId}
          tsMs={updatedAtMs}
          onPrefillPrompt={onPrefillPrompt}
          onQuickCreatorHubSetup={onQuickCreatorHubSetup}
          onOpenShip={onOpenShip}
          onOpenScriptDiff={onOpenScriptDiff}
          onRetry={isBad && lastTriedIdea ? () => onBuild(lastTriedIdea) : undefined}
          retryDisabled={!canBuild || busy}
        />,
      );
    }
  });

  flushTrace("trace-end");
  flushPitched("pitched-end");

  // Filter out duplicate notice if the exact same failure line was already persisted in the server thread.
  const tailAgentText = items.filter((r): r is Extract<Row, { kind: "agent" }> => r.kind === "agent").pop()?.text;
  notices.forEach((n, i) => {
    if (!n.user && tailAgentText && plain(n.text) === tailAgentText) return;
    if (n.user && suppressUserTexts) {
      const norm = n.text.replace(/^\/swarm\b\s*/i, "").trim();
      if (suppressUserTexts.has(n.text.trim()) || suppressUserTexts.has(norm)) return;
    }
    out.push(
      n.user ? (
        <UserPrompt key={`n-${i}`} text={n.text} fresh onEditPrompt={onEditPrompt} />
      ) : (
        <AgentMessage
          key={`n-${i}`}
          text={n.text}
          bad={n.bad}
          whole
          fresh
          projectId={projectId}
          tsMs={Date.now()}
          onPrefillPrompt={onPrefillPrompt}
          onQuickCreatorHubSetup={onQuickCreatorHubSetup}
          onOpenShip={onOpenShip}
          onOpenScriptDiff={onOpenScriptDiff}
          onRetry={n.bad && lastTriedIdea ? () => onBuild(lastTriedIdea) : undefined}
          retryDisabled={!canBuild || busy}
        />
      ),
    );
  });

  // Render pending or recently resolved RoPilot proposals inline in the Chat feed
  if (proposals.length > 0 && onInspectProposal && onApplyProposal && onRejectProposal) {
    for (const prop of proposals.slice(0, 4)) {
      out.push(
        <ProposalDiffCard
          key={`prop-${prop.id}`}
          proposal={prop}
          busy={busy}
          onInspect={onInspectProposal}
          onApply={onApplyProposal}
          onReject={onRejectProposal}
        />,
      );
    }
  }

  if (pending?.message) {
    out.push(<UserPrompt key="pending-msg" text={pending.message} fresh />);
  }
  if (pending) {
    out.push(
      <WorkingBanner
        key="working"
        phase={pending.undo ? null : buildPhase}
        live={liveReply}
        label={
          pending.build
            ? `Building ${pending.build} in Roblox Studio and running playtest…`
            : pending.undo
              ? "Reverting the last Studio build…"
              : "Generating Luau and preparing Studio changes…"
        }
      />,
    );
  }

  return <div className="flex flex-col gap-3">{out}</div>;
});
