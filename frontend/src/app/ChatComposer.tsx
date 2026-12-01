import { memo, useEffect, useMemo, useRef, useState, type DragEvent, type FormEvent, type KeyboardEvent as ReactKeyboardEvent, type ReactNode, type RefObject } from "react";
import * as Popover from "@radix-ui/react-popover";
import { ArrowUp, AtSign, Plus, Plug, Square, Undo2, Wrench, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { InputGroup, InputGroupTextarea } from "@/components/ui/input-group";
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
import type { Place } from "./data";

export const ChatComposer = memo(function ChatComposer({
  text,
  onTextChange,
  inputRef,
  busy,
  swarmRunning,
  onStopSwarm,
  canUndo,
  place,
  contextPaths,
  pluginSelection,
  onAddContextPath,
  onRemoveContextPath,
  onOpenSettings,
  onOpenToolLibrary,
  modelSlot,
  onSubmit,
  onConfirmUndo,
}: {
  text: string;
  onTextChange: (next: string) => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
  busy: boolean;
  swarmRunning?: boolean;
  onStopSwarm?: () => void;
  canUndo: boolean;
  place: Place | null | "error";
  contextPaths: string[];
  pluginSelection: string[];
  onAddContextPath: (path: string) => void;
  onRemoveContextPath: (path: string) => void;
  onOpenSettings?: () => void;
  onOpenToolLibrary?: () => void;
  /** The one model control, rendered in the composer's action row. */
  modelSlot?: ReactNode;
  onSubmit: (e: FormEvent) => void;
  onConfirmUndo: () => void;
}) {
  const [attachOpen, setAttachOpen] = useState(false);
  const [undoOpen, setUndoOpen] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(176, Math.max(44, el.scrollHeight))}px`;
  }, [text, inputRef]);

  const availablePaths = useMemo(() => {
    const out: string[] = [];
    for (const p of pluginSelection) if (!out.includes(p)) out.push(p);
    if (place && place !== "error") {
      for (const p of Object.keys(place.scripts || {}).sort()) if (!out.includes(p)) out.push(p);
      for (const p of Object.keys(place.instances || {}).sort()) if (!out.includes(p)) out.push(p);
    }
    return out.filter((p) => !contextPaths.includes(p)).slice(0, 20);
  }, [contextPaths, place, pluginSelection]);

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(false);
    const files = [...e.dataTransfer.files];
    for (const f of files) onAddContextPath(f.name);
    const droppedText = e.dataTransfer.getData("text/plain")?.trim();
    if (!files.length && droppedText) onAddContextPath(droppedText);
  };

  const onKeyDown = (e: ReactKeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!busy && text.trim()) onSubmit(e as unknown as FormEvent);
    }
  };

  const canStop = swarmRunning || busy;

  return (
    <div id="composer" data-chat-composer className="flex flex-none flex-col px-4 pt-1 pb-4 max-md:px-2 max-md:pb-2">
      <form
        onSubmit={onSubmit}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => onDrop(e as unknown as DragEvent<HTMLDivElement>)}
        className={`mx-auto flex w-full max-w-[720px] flex-col gap-1 rounded-2xl border bg-surface px-3 pt-2.5 pb-2 transition-[border-color,background-color] duration-(--dur-press) ease-(--ease-house) focus-within:border-focus ${dragOver ? "border-blue bg-blue-soft/30" : "border-hairline"}`}
      >
        {contextPaths.length > 0 && (
          <div className="flex flex-wrap items-center gap-1">
            {contextPaths.map((p) => (
              <Pill key={p} data-context-chip={p} className="gap-1 bg-tag-sky-bg py-0.5 pl-2 pr-1 font-mono text-xs text-tag-sky-fg">
                <AtSign className="size-3 shrink-0" strokeWidth={1.5} aria-hidden />
                <span className="max-w-[140px] truncate">{p}</span>
                <Button variant="ghost" size="icon-xs" aria-label={`Remove ${p}`} onClick={() => onRemoveContextPath(p)} className="size-5 p-0 text-tag-sky-fg hover:bg-transparent max-md:size-11">
                  <X className="size-3" strokeWidth={1.75} aria-hidden />
                </Button>
              </Pill>
            ))}
          </div>
        )}

        <InputGroup className="border-ink-3 bg-surface focus-within:border-blue">
          <InputGroupTextarea
            id="composer-input"
            ref={inputRef}
            rows={2}
            value={text}
            onChange={(e) => onTextChange(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Describe your game or @ mention a file…"
            disabled={busy}
            aria-label="Describe your game idea"
            className="min-h-[44px] max-h-44 resize-none px-1 py-1 text-sm leading-6 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          />
        </InputGroup>

        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          multiple
          className="hidden"
          onChange={(e) => {
            for (const f of [...(e.target.files ?? [])]) onAddContextPath(f.name);
            e.target.value = "";
          }}
        />

        {/* Compact Single Footer Row */}
        <div className="flex flex-wrap items-center justify-between gap-1.5 pt-1">
          <div className="flex min-w-0 items-center gap-1">
            <Popover.Root open={attachOpen} onOpenChange={setAttachOpen}>
              <Popover.Trigger asChild>
                <Button variant="ghost" size="icon-sm" aria-label="Attach reference or file" className="shrink-0 rounded-full text-ink-2 hover:text-ink max-md:size-11">
                  <Plus className="size-4" strokeWidth={1.75} aria-hidden />
                </Button>
              </Popover.Trigger>
              <Popover.Portal>
                <Popover.Content sideOffset={6} align="start" className="z-50 flex w-64 flex-col gap-1.5 rounded-dialog border border-hairline bg-surface p-2.5 text-ink shadow-lift">
                  <Button variant="outline" size="sm" onClick={() => { fileRef.current?.click(); setAttachOpen(false); }} className="justify-start max-md:min-h-11">
                    Attach reference image…
                  </Button>
                  {onOpenSettings && (
                    <Button variant="ghost" size="sm" onClick={() => { setAttachOpen(false); onOpenSettings(); }} className="justify-start text-ink max-md:min-h-11">
                      <Plug className="size-3.5 text-icon" strokeWidth={1.5} aria-hidden />
                      Connect Roblox
                    </Button>
                  )}
                  {onOpenToolLibrary && (
                    <Button variant="ghost" size="sm" onClick={() => { setAttachOpen(false); onOpenToolLibrary(); }} className="justify-start text-ink max-md:min-h-11">
                      <Wrench className="size-3.5 text-icon" strokeWidth={1.5} aria-hidden />
                      Library &amp; tools
                    </Button>
                  )}
                  {availablePaths.length > 0 && (
                    <div className="flex max-h-40 flex-col gap-1 overflow-y-auto border-t border-hairline pt-1.5">
                      {availablePaths.map((p) => (
                        <Button key={p} variant="ghost" size="xs" onClick={() => { onAddContextPath(p); setAttachOpen(false); }} className="justify-start truncate font-mono text-xs max-md:min-h-11">
                          @{p}
                        </Button>
                      ))}
                    </div>
                  )}
                </Popover.Content>
              </Popover.Portal>
            </Popover.Root>

            {canUndo && (
              <Button
                variant="outline"
                size="xs"
                onClick={() => setUndoOpen(true)}
                aria-label="Undo"
                className="gap-1 px-2 text-xs text-ink max-md:min-h-11"
              >
                <Undo2 className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>Undo</span>
              </Button>
            )}
          </div>

          <div className="ml-auto flex items-center gap-1.5">
            {modelSlot}

            {canStop && onStopSwarm && !text.trim() ? (
              <Button type="button" variant="outline" size="icon-sm" onClick={onStopSwarm} aria-label="Stop" className="shrink-0 rounded-full max-md:size-11">
                <Square className="size-3.5 fill-current" strokeWidth={1.5} aria-hidden />
              </Button>
            ) : (
              <Button type="submit" variant="default" size="icon-sm" disabled={busy || !text.trim()} aria-label="Send" className="shrink-0 rounded-full max-md:size-11">
                <ArrowUp className="size-4" strokeWidth={2} aria-hidden />
              </Button>
            )}
          </div>
        </div>
      </form>

      <MorphingDialog transition={dialogSpring} open={undoOpen} onOpenChange={setUndoOpen}>
        <MorphingDialogContainer>
          <MorphingDialogContent className="relative mx-3 w-full max-w-[420px] rounded-dialog bg-surface p-5 text-ink shadow-lift">
            <div data-undo-dialog className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <MorphingDialogTitle className="text-ui font-medium text-ink">Undo the last build?</MorphingDialogTitle>
                <MorphingDialogDescription className="text-sm text-ink-2">Reverts the scripts and parts from the last build in this chat.</MorphingDialogDescription>
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                <MorphingDialogClose aria-label="Keep it" className="static inline-flex min-h-11 cursor-pointer items-center justify-center rounded-lg border border-hairline bg-surface px-4 text-sm font-medium text-ink hover:bg-board md:min-h-9">Keep it</MorphingDialogClose>
                <MorphingDialogClose data-undo-yes aria-label="Yes, undo it" onClick={onConfirmUndo} className="static inline-flex min-h-11 cursor-pointer items-center justify-center rounded-lg border border-primary bg-primary px-4 text-sm font-medium text-primary-foreground shadow-[var(--elev-primary)] hover:opacity-92 active:scale-[0.97] md:min-h-9">Yes, undo it</MorphingDialogClose>
              </div>
            </div>
          </MorphingDialogContent>
        </MorphingDialogContainer>
      </MorphingDialog>
    </div>
  );
});
