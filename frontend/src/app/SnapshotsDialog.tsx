import { useState } from "react";
import { Download, History, Plus, RotateCcw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmMorph } from "@/components/arc/confirm-morph";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";
import {
  MorphingDialog,
  MorphingDialogClose,
  MorphingDialogContainer,
  MorphingDialogContent,
  MorphingDialogDescription,
  MorphingDialogTitle,
} from "@/components/ui/morphing-dialog";
import { open as dialogSpring } from "@/motion";
import type { PlaceSnapshot } from "./data";

function formatSnapTime(ts: number): string {
  try {
    const ms = ts > 1e12 ? ts : ts * 1000;
    return new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return "saved";
  }
}

export function SnapshotsDialog({
  open,
  onOpenChange,
  snapshots,
  busy,
  onCreateSnapshot,
  onRestoreSnapshot,
  onExportSnapshot,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  snapshots: PlaceSnapshot[];
  busy: boolean;
  onCreateSnapshot: (label: string) => void;
  onRestoreSnapshot: (snap: PlaceSnapshot) => void;
  onExportSnapshot: (snap: PlaceSnapshot) => void;
}) {
  const [label, setLabel] = useState("");

  const createNow = () => {
    const clean = label.trim() || `Checkpoint ${snapshots.length + 1}`;
    onCreateSnapshot(clean);
    setLabel("");
  };

  return (
    <MorphingDialog transition={dialogSpring} open={open} onOpenChange={onOpenChange}>
      <MorphingDialogContainer>
        <MorphingDialogContent className="relative mx-3 flex max-h-[84dvh] w-full max-w-[560px] flex-col rounded-dialog border border-hairline bg-surface text-ink shadow-lift">
          <div data-snapshots-dialog className="flex min-h-0 flex-1 flex-col">
            <div className="flex items-start justify-between gap-3 border-b border-hairline px-5 py-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <History className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                  <MorphingDialogTitle className="text-title font-medium text-ink">
                    Snapshots
                  </MorphingDialogTitle>
                </div>
                <MorphingDialogDescription className="mt-0.5 text-[15px] leading-[22px] text-ink-2">
                  Go back to an earlier version of your game, or export it.
                </MorphingDialogDescription>
              </div>
              <MorphingDialogClose
                aria-label="Close snapshots"
                className="static inline-flex size-11 flex-none cursor-pointer items-center justify-center rounded-lg border border-hairline bg-surface text-ink-2 transition-[color,background-color,border-color] duration-(--dur-press) ease-(--ease-house) hover:bg-board hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus md:size-8"
              >
                <X className="size-4" strokeWidth={1.5} aria-hidden />
              </MorphingDialogClose>
            </div>

            <div className="flex flex-wrap items-center gap-2 border-b border-hairline bg-board/40 px-5 py-3">
              <Input
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    createNow();
                  }
                }}
                aria-label="Snapshot label"
                placeholder="Name it, e.g. Before boss arena"
                className="min-w-[10rem] flex-1 bg-surface text-[15px]"
              />
              <Button
                variant="default"
                size="sm"
                disabled={busy}
                onClick={createNow}
                className="shrink-0 max-md:min-h-11"
              >
                <Plus className="size-3.5" strokeWidth={1.5} aria-hidden />
                Save snapshot
              </Button>
              {snapshots.length > 0 && (
                <Button
                  variant="outline"
                  size="sm"
                  disabled={busy}
                  data-dialog-restore-verified
                  onClick={() => {
                    const target = snapshots.find((s) => s.verified !== false) ?? snapshots[0];
                    if (target) onRestoreSnapshot(target);
                  }}
                  className="shrink-0 max-md:min-h-11"
                >
                  <RotateCcw className="size-3.5" strokeWidth={1.5} aria-hidden />
                  Restore Verified
                </Button>
              )}
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
              {snapshots.length === 0 ? (
                <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
                  <span className="flex size-12 items-center justify-center rounded-full bg-board text-icon">
                    <History className="size-6" strokeWidth={1.75} aria-hidden />
                  </span>
                  <p className="text-base font-medium text-ink">No restore points yet</p>
                  <p className="max-w-[34ch] text-[15px] leading-[22px] text-ink-2">
                    Saved snapshots of your game show up here, so you can go back to any of them.
                  </p>
                </div>
              ) : (
                <ul className="divide-y divide-hairline overflow-hidden rounded-card border border-hairline">
                  {snapshots.map((snap) => {
                    const addN = snap.diff?.added.length ?? 0;
                    const modN = snap.diff?.modified.length ?? 0;
                    const remN = snap.diff?.removed.length ?? 0;
                    return (
                      <li key={snap.id} className="flex flex-col gap-2 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between">
                        <div className="flex min-w-0 flex-1 items-start gap-3">
                          <History className="mt-0.5 size-[18px] flex-none text-icon" strokeWidth={1.75} aria-hidden />
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-baseline gap-x-2">
                              <span className="truncate text-base font-medium text-ink">{snap.label}</span>
                              <span className="text-[13px] tabular-nums text-ink-2">{formatSnapTime(snap.created_at)}</span>
                            </div>
                            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[13px] tabular-nums text-ink-2">
                              <span>{snap.parts_count} parts, {snap.scripts_count} scripts</span>
                              {addN > 0 && <Pill className="bg-pill-active-bg px-1.5 py-0 text-[13px] text-pill-active-fg">+{addN}</Pill>}
                              {modN > 0 && <Pill className="bg-pill-warn-bg px-1.5 py-0 text-[13px] text-pill-warn-fg">~{modN}</Pill>}
                              {remN > 0 && <Pill className="bg-pill-pro-bg px-1.5 py-0 text-[13px] text-pill-pro-fg">-{remN}</Pill>}
                            </div>
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1.5 max-sm:pl-[30px]">
                          <ConfirmMorph
                            label="Restore"
                            prompt={`Restore ${snap.label}?`}
                            confirmLabel="Confirm restore"
                            cancelLabel="Cancel"
                            pendingLabel="Restoring"
                            doneLabel="Restored"
                            tone="neutral"
                            disabled={busy}
                            icon={<RotateCcw className="size-3.5" strokeWidth={1.5} aria-hidden />}
                            onConfirm={() => onRestoreSnapshot(snap)}
                          />
                          <Button
                            variant="ghost"
                            size="xs"
                            onClick={() => onExportSnapshot(snap)}
                            aria-label={`Export snapshot ${snap.label} as .rbxlx`}
                            className="max-md:min-h-11"
                          >
                            <Download className="size-3.5" strokeWidth={1.5} aria-hidden />
                            Export
                          </Button>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </div>
        </MorphingDialogContent>
      </MorphingDialogContainer>
    </MorphingDialog>
  );
}
