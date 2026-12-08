import { AlertTriangle, Check, Circle, FileCode2, GitBranch, RotateCcw } from "lucide-react";
import { Spinner } from "@/components/ui";
import { cn } from "@/components/ui";

export type CheckpointNode = {
  id: string;
  label: string;
  status: "done" | "running" | "failed" | "skipped";
  target?: string;
  fileCount?: number;
  durationLabel?: string;
  attempt?: number;
  detail?: string;
  canRewind?: boolean;
  onRewind?: () => void;
  onInspectTarget?: (target: string) => void;
};

/**
 * affectUI Checkpoints & Rewind timeline: git-like vertical architectural stem
 * with attempt branches, file counts, durations, and inline Rewind actions.
 */
export function CheckpointTimeline({
  title = "Checkpoints",
  nodes,
  totalDurationLabel,
  attemptCount,
  className,
}: {
  title?: string;
  nodes: readonly CheckpointNode[];
  totalDurationLabel?: string;
  attemptCount?: number;
  className?: string;
}) {
  if (!nodes.length) return null;

  return (
    <div data-checkpoint-timeline className={cn("flex flex-col gap-2", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-2">
        <span className="inline-flex items-center gap-1.5 font-medium text-ink">
          <GitBranch className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
          <span>{title}</span>
          <span className="font-mono tabular-nums text-ink-3">· {nodes.length}</span>
          {attemptCount && attemptCount > 1 && (
            <span className="rounded-chip bg-board px-1.5 py-0 font-mono text-xs text-ink-2">
              {attemptCount} attempts
            </span>
          )}
        </span>
        {totalDurationLabel && (
          <span className="font-mono text-xs tabular-nums text-ink-3">{totalDurationLabel}</span>
        )}
      </div>

      <ol className="m-0 flex list-none flex-col p-0">
        {nodes.map((node, idx) => {
          const isLast = idx === nodes.length - 1;
          const isFailed = node.status === "failed";
          const isRunning = node.status === "running";
          const isDone = node.status === "done";
          const isBranch = Boolean(node.attempt && node.attempt > 1);

          return (
            <li
              key={node.id}
              data-checkpoint-node={node.id}
              className="group/cp relative flex items-stretch gap-2.5"
            >
              {/* Vertical stem + circular node */}
              <div className="flex w-4 shrink-0 flex-col items-center">
                <span
                  className={cn(
                    "relative z-10 mt-1.5 flex size-4 shrink-0 items-center justify-center rounded-full border",
                    isDone
                      ? "border-dot-green/50 bg-pill-active-bg text-pill-active-fg"
                      : isFailed
                        ? "border-dot-red/50 bg-pill-pro-bg text-pill-pro-fg"
                        : isRunning
                          ? "border-blue/60 bg-blue-soft text-blue"
                          : "border-hairline bg-surface text-ink-3",
                  )}
                >
                  {isDone ? (
                    <Check className="size-2.5" strokeWidth={2.25} aria-hidden />
                  ) : isFailed ? (
                    <AlertTriangle className="size-2.5" strokeWidth={2} aria-hidden />
                  ) : isRunning ? (
                    <Spinner className="size-2.5" />
                  ) : (
                    <Circle className="size-2" strokeWidth={2} aria-hidden />
                  )}
                </span>
                {!isLast && (
                  <span
                    aria-hidden
                    className={cn(
                      "my-0.5 w-px flex-1",
                      isFailed ? "bg-dot-red/40" : "bg-hairline",
                    )}
                  />
                )}
              </div>

              {/* Row content */}
              <div className={cn("min-w-0 flex-1 pb-2", isBranch && "pl-2 border-l border-dashed border-blue/45")}>
                <div className="flex flex-wrap items-center gap-1.5 rounded-md px-1.5 py-1 transition-[background-color] duration-(--dur-press) ease-(--ease-house) group-hover/cp:bg-board/55">
                  <span
                    className={cn(
                      "min-w-0 flex-1 text-sm [overflow-wrap:anywhere]",
                      isRunning ? "font-medium text-ink" : isFailed ? "font-medium text-pill-pro-fg" : "text-ink",
                    )}
                  >
                    {node.label}
                  </span>

                  {isBranch && (
                    <span className="rounded-chip bg-blue-soft px-1.5 py-0 font-mono text-xs text-blue">
                      Attempt {node.attempt}
                    </span>
                  )}

                  {node.target && (
                    <button
                      type="button"
                      onClick={() => node.onInspectTarget?.(node.target!)}
                      className="inline-flex max-w-[11rem] cursor-pointer items-center gap-1 truncate rounded-sm border border-hairline bg-surface/80 px-1.5 py-0.5 font-mono text-xs text-ink-2 transition-[border-color,color] duration-(--dur-press) hover:border-focus/50 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11"
                      title={node.target}
                    >
                      <FileCode2 className="size-3 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                      <span className="truncate">{node.target.split("/").pop() || node.target}</span>
                    </button>
                  )}

                  {typeof node.fileCount === "number" && node.fileCount > 0 && (
                    <span className="font-mono text-xs tabular-nums text-ink-3">
                      {node.fileCount} {node.fileCount === 1 ? "file" : "files"}
                    </span>
                  )}

                  {node.durationLabel && (
                    <span className="font-mono text-xs tabular-nums text-ink-3">{node.durationLabel}</span>
                  )}

                  {node.canRewind && node.onRewind && (
                    <button
                      type="button"
                      data-checkpoint-rewind={node.id}
                      onClick={node.onRewind}
                      aria-label={`Rewind to ${node.label}`}
                      className="inline-flex min-h-6 cursor-pointer items-center gap-1 rounded-sm border border-hairline bg-surface px-1.5 py-0.5 text-xs font-medium text-ink-2 opacity-0 transition-[opacity,background-color,color] duration-(--dur-press) ease-(--ease-house) hover:bg-board hover:text-ink group-hover/cp:opacity-100 group-focus-within/cp:opacity-100 focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-focus [@media(hover:none)]:opacity-100 max-md:min-h-11"
                    >
                      <RotateCcw className="size-3 shrink-0" strokeWidth={1.5} aria-hidden />
                      <span>Rewind</span>
                    </button>
                  )}
                </div>

                {node.detail && (
                  <pre className="mt-1 whitespace-pre-wrap break-all rounded-sm bg-board/65 px-2 py-1.5 font-mono text-xs text-ink-2">
                    {node.detail}
                  </pre>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
