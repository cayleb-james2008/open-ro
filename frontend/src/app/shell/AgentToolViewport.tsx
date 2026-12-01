import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  type WheelEvent as ReactWheelEvent,
} from "react";
import { Box, Image as ImageIcon, Monitor, MonitorPlay, Play, Plug, Square } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pill, PillIndicator } from "@/components/kibo-ui/pill";
import { SoberPanel } from "../SoberPanel";
import { useAutoCropFrame } from "./useAutoCropFrame";
import type { SwarmBoardSnapshot } from "../SwarmBoard";
import type {
  StudioActionEvent,
  StudioCuaEvent,
  StudioEmbedStatus,
  StudioKeyboardInputPayload,
  StudioMouseInputPayload,
} from "../data";

export type AgentToolId = "sober" | "studio" | "blender";

const TOOLS: ReadonlyArray<{ id: AgentToolId; label: string }> = [
  { id: "sober", label: "Sober" },
  { id: "studio", label: "Roblox Studio" },
  { id: "blender", label: "Blender" },
];

type BlenderStatus = {
  ok?: boolean;
  available?: boolean;
  blender_detected?: boolean;
  blender_version?: string | null;
};

type ForgeStatusSnap = {
  stage?: string;
  sheet?: string | null;
  hero_input?: string | null;
  mesh?: string | null;
  polished?: string | null;
  qc?: { passed?: boolean; model?: { triangles?: number } } | null;
  parity?: {
    parity_compare?: string | null;
    compare_path?: string | null;
    artifacts?: { comparison?: string | null } | null;
  } | null;
};

export function toolLabel(tool: AgentToolId): string {
  if (tool === "studio") return "Roblox Studio (Vinegar)";
  if (tool === "blender") return "Blender";
  return "the Roblox client (Sober)";
}

/** Auto-pick the tool an agent is using from its latest board step, brief, or role. */
export function detectAgentTool(snapshot: SwarmBoardSnapshot | null, member: string | null): AgentToolId {
  if (!member) return "sober";
  // Real activity wins: the viewport's tool prop is derived from this function in App.
  const activity = snapshot?.activity.find((a) => a.agent_id === member);
  if (activity?.current_tool) {
    const toolText = (activity.current_tool + " " + activity.target_path_or_arg + " " + activity.last_action_summary).toLowerCase();
    if (/blender|forge|mesh|turntable|glb|sculpt/.test(toolText)) return "blender";
    if (/studio|vinegar|luau|\.lua|mcp|workspace|script/.test(toolText)) return "studio";
    if (/sober|playtest|client/.test(toolText)) return "sober";
  }
  const posts = [...(snapshot?.posts ?? [])].reverse().filter((p) => p.author === member);
  const brief = snapshot?.briefs.find((b) => b.owner === member);
  const rosterMember = snapshot?.roster.find((m) => m.name === member);
  const haystack = [posts[0]?.text ?? "", brief?.title ?? "", rosterMember?.role ?? ""]
    .join(" ")
    .toLowerCase();

  if (/blender|mesh|turntable|glb|sculpt|forge|3d|model/.test(haystack)) return "blender";
  if (/vinegar|roblox studio|studio|workspace|luau|\.lua|script|sync|cua|mcp/.test(haystack)) return "studio";
  if (/sober|playtest|client/.test(haystack)) return "sober";

  const role = (rosterMember?.role ?? "").toLowerCase();
  if (/designer|artist/.test(role)) return "blender";
  if (/builder|coder/.test(role)) return "studio";
  return "sober";
}

export function AgentToolViewport({
  tool,
  onSelectTool,
  projectId,
  embedStatus,
  hasLiveFrame,
  frameSeq,
  subscribeFrameSeq,
  cuaEvents,
  studioActions,
  onAttachStudio,
  onLaunchStudio,
  onStopStudio,
  onOpenAssetForge,
  onSendMouseInput,
  onSendKeyboardInput,
}: {
  tool: AgentToolId;
  onSelectTool: (tool: AgentToolId) => void;
  projectId?: string | null;
  embedStatus: StudioEmbedStatus;
  hasLiveFrame: boolean;
  frameSeq: number;
  subscribeFrameSeq: (cb: (seq: number) => void) => () => void;
  cuaEvents: StudioCuaEvent[];
  studioActions: StudioActionEvent[];
  onAttachStudio: () => void;
  onLaunchStudio: () => void;
  onStopStudio: () => void;
  onOpenAssetForge: () => void;
  onSendMouseInput?: (payload: StudioMouseInputPayload) => Promise<void> | void;
  onSendKeyboardInput?: (payload: StudioKeyboardInputPayload) => Promise<void> | void;
}) {
  const baseId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const viewportBoxRef = useRef<HTMLDivElement>(null);
  const studioImgRef = useRef<HTMLImageElement>(null);
  const draggingRef = useRef(false);
  const lastMoveSentRef = useRef(0);
  const [liveSeq, setLiveSeq] = useState(frameSeq);
  const [mjpegFailed, setMjpegFailed] = useState(false);
  const [frameFailed, setFrameFailed] = useState(false);
  const [keyboardActive, setKeyboardActive] = useState(false);
  const [blenderStatus, setBlenderStatus] = useState<BlenderStatus | null>(null);
  const [forgeStatus, setForgeStatus] = useState<ForgeStatusSnap | null>(null);
  const [blenderStamp, setBlenderStamp] = useState(0);

  useEffect(() => {
    setLiveSeq(frameSeq);
  }, [frameSeq]);

  useEffect(() => {
    return subscribeFrameSeq((nextSeq) => {
      setLiveSeq(nextSeq);
      setFrameFailed(false);
    });
  }, [subscribeFrameSeq]);

  useEffect(() => {
    if (embedStatus.running) setMjpegFailed(false);
  }, [embedStatus.running]);

  useEffect(() => {
    if (tool !== "blender") return;
    let alive = true;
    const poll = async () => {
      try {
        const br = await fetch("/api/tools/blender/status", { cache: "no-store" });
        if (br.ok) {
          const bdata = (await br.json()) as BlenderStatus;
          if (alive) setBlenderStatus(bdata);
        }
      } catch {
        /* keep last known Blender status */
      }
      if (projectId) {
        try {
          const fr = await fetch(`/api/projects/${encodeURIComponent(projectId)}/assets/forge/status`, {
            cache: "no-store",
          });
          if (fr.ok) {
            const fdata = (await fr.json()) as ForgeStatusSnap;
            if (alive) {
              setForgeStatus(fdata);
              setBlenderStamp(Date.now());
            }
          }
        } catch {
          /* keep last known forge snapshot */
        }
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 4000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [tool, projectId]);

  const onTabKeyDown = (e: ReactKeyboardEvent<HTMLButtonElement>, idx: number) => {
    let nextIdx: number | null = null;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % TOOLS.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + TOOLS.length) % TOOLS.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = TOOLS.length - 1;
    if (nextIdx === null) return;
    e.preventDefault();
    const target = TOOLS[nextIdx];
    onSelectTool(target.id);
    const btn = tabRefs.current[nextIdx];
    btn?.focus();
    btn?.scrollIntoView({ block: "nearest", inline: "nearest" });
  };

  const latestCuaFrameUrl = [...cuaEvents].reverse().find((ev) => Boolean(ev.frame_url))?.frame_url ?? null;
  const studioLive = embedStatus.running || embedStatus.mcp_connected;
  const showStudioMjpeg = embedStatus.running && !mjpegFailed;
  const showStudioSeq = studioLive && !showStudioMjpeg && (hasLiveFrame || liveSeq > 0) && !frameFailed;
  const showStudioCuaFrame = studioLive && Boolean(latestCuaFrameUrl);
  const hasStudioVisual = showStudioMjpeg || showStudioSeq || (showStudioCuaFrame && Boolean(latestCuaFrameUrl));
  const recentStudioActions = studioActions.slice(-4).reverse();

  const {
    crop: studioCrop,
    naturalSize: studioNaturalSize,
    sample: sampleStudioFrame,
  } = useAutoCropFrame(
    studioImgRef,
    tool === "studio" && hasStudioVisual,
    `${liveSeq}:${embedStatus.running}:${latestCuaFrameUrl ?? ""}`,
  );
  const rawStudioCropAspect =
    ((studioNaturalSize.w || embedStatus.width || 1440) * studioCrop.w) /
    Math.max(1, (studioNaturalSize.h || embedStatus.height || 900) * studioCrop.h);
  const studioCropAspect = Number.isFinite(rawStudioCropAspect)
    ? Math.max(0.5, Math.min(3.0, rawStudioCropAspect))
    : 16 / 10;

  const computeStudioCoords = (clientX: number, clientY: number) => {
    const targetEl = studioImgRef.current ?? viewportBoxRef.current;
    const frameWidth = embedStatus.width || 1440;
    const frameHeight = embedStatus.height || 900;
    if (!targetEl) {
      return { x: 0, y: 0, norm_x: 0, norm_y: 0, width: frameWidth, height: frameHeight };
    }
    const rect = targetEl.getBoundingClientRect();
    const normX = Math.max(0, Math.min(1, (clientX - rect.left) / Math.max(1, rect.width)));
    const normY = Math.max(0, Math.min(1, (clientY - rect.top) / Math.max(1, rect.height)));
    return {
      x: Math.round(normX * frameWidth),
      y: Math.round(normY * frameHeight),
      norm_x: Number(normX.toFixed(4)),
      norm_y: Number(normY.toFixed(4)),
      width: frameWidth,
      height: frameHeight,
    };
  };

  const buttonName = (b: number): "left" | "middle" | "right" =>
    b === 2 ? "right" : b === 1 ? "middle" : "left";

  const sendStudioMouse = (
    action: StudioMouseInputPayload["action"],
    clientX: number,
    clientY: number,
    btn: number,
    deltaY?: number,
  ) => {
    if (!onSendMouseInput || !hasStudioVisual) return;
    const coords = computeStudioCoords(clientX, clientY);
    void onSendMouseInput({
      action,
      ...coords,
      normalized: true,
      button: buttonName(btn),
      ...(typeof deltaY === "number" ? { delta_y: deltaY } : {}),
    });
  };

  const handleViewportPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!hasStudioVisual) return;
    e.currentTarget.focus();
    setKeyboardActive(true);
    draggingRef.current = true;
    sendStudioMouse(e.button === 2 ? "right_click" : "click", e.clientX, e.clientY, e.button);
  };

  const handleViewportPointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!draggingRef.current || !hasStudioVisual) return;
    const now = performance.now();
    if (now - lastMoveSentRef.current < 90) return;
    lastMoveSentRef.current = now;
    sendStudioMouse("drag", e.clientX, e.clientY, e.buttons === 2 ? 2 : 0);
  };

  const handleViewportPointerUp = () => {
    draggingRef.current = false;
  };

  const handleViewportDoubleClick = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (!hasStudioVisual) return;
    sendStudioMouse("double_click", e.clientX, e.clientY, e.button);
  };

  const handleViewportWheel = (e: ReactWheelEvent<HTMLDivElement>) => {
    if (!hasStudioVisual) return;
    const now = performance.now();
    if (now - lastMoveSentRef.current < 80) return;
    lastMoveSentRef.current = now;
    sendStudioMouse("wheel", e.clientX, e.clientY, 0, Math.round(e.deltaY));
  };

  const handleViewportKeyDown = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    if (!hasStudioVisual || !onSendKeyboardInput) return;
    if (e.key === "Escape") {
      e.preventDefault();
      draggingRef.current = false;
      setKeyboardActive(false);
      e.currentTarget.blur();
      return;
    }
    if (e.key === "Shift" || e.key === "Control" || e.key === "Alt" || e.key === "Meta") {
      return;
    }
    e.preventDefault();
    void onSendKeyboardInput({
      action: "press",
      key: e.key,
      code: e.code,
      text: e.key.length === 1 ? e.key : undefined,
      modifiers: { ctrl: e.ctrlKey, shift: e.shiftKey, alt: e.altKey, meta: e.metaKey },
    });
  };

  const blenderPreviewPath =
    forgeStatus?.parity?.artifacts?.comparison ||
    forgeStatus?.parity?.parity_compare ||
    forgeStatus?.parity?.compare_path ||
    forgeStatus?.sheet ||
    forgeStatus?.hero_input ||
    null;
  const blenderAvailable = Boolean(blenderStatus?.available || blenderStatus?.blender_detected);
  const forgeActive = Boolean(forgeStatus?.stage && forgeStatus.stage !== "idle");

  return (
    <div className="flex flex-none flex-col" data-agent-tool={tool}>
      <div
        role="tablist"
        aria-label="Agent tool live view"
        className="flex flex-none items-center gap-3 overflow-x-auto border-b border-hairline px-3"
      >
        {TOOLS.map((t, idx) => {
          const selected = tool === t.id;
          const isLive = (t.id === "studio" && embedStatus.running) || (t.id === "blender" && forgeActive);
          return (
            <button
              key={t.id}
              ref={(el) => {
                tabRefs.current[idx] = el;
              }}
              type="button"
              role="tab"
              id={`${baseId}-tab-${t.id}`}
              aria-selected={selected}
              tabIndex={selected ? 0 : -1}
              onClick={() => onSelectTool(t.id)}
              onKeyDown={(e) => onTabKeyDown(e, idx)}
              className={
                "relative -mb-px inline-flex h-10 flex-none items-center gap-1.5 border-b-2 px-0.5 text-xs font-medium transition active:translate-y-px motion-reduce:transition-none motion-reduce:active:translate-y-0 disabled:pointer-events-none disabled:text-ink-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus max-md:min-h-11 " +
                (selected ? "border-blue text-ink" : "border-transparent text-ink-2 hover:text-ink")
              }
            >
              <span>{t.label}</span>
              {isLive && (
                <span className="inline-flex items-center gap-1 text-ink-2">
                  <span className="h-2 w-0.5 rounded-sm bg-dot-green" aria-hidden />
                  <span className="sr-only">(active)</span>
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        id={`${baseId}-panel-${tool}`}
        aria-labelledby={`${baseId}-tab-${tool}`}
        data-agent-tool-panel={tool}
        className="flex flex-none flex-col p-2.5"
      >
        {tool === "sober" ? (
          <SoberPanel projectId={projectId} />
        ) : tool === "studio" ? (
          <div className="flex flex-none flex-col gap-2 bg-surface">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-hairline bg-board/55 px-2.5 py-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <Pill
                  className={
                    "px-2 py-0.5 text-xs font-medium " +
                    (embedStatus.running
                      ? "bg-pill-active-bg text-pill-active-fg"
                      : embedStatus.mcp_connected
                        ? "bg-tag-sky-bg text-tag-sky-fg"
                        : "bg-surface text-ink-2")
                  }
                >
                  <PillIndicator
                    variant={embedStatus.running ? "success" : "info"}
                    pulse={embedStatus.running}
                  />
                  <span>
                    {embedStatus.running
                      ? "Running"
                      : embedStatus.mcp_connected
                        ? "Connected"
                        : "Idle"}
                  </span>
                </Pill>
                <Badge className="border-transparent bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-2">
                  {embedStatus.vinegar_installed ? "Vinegar" : "Studio"}
                </Badge>
                <Badge className="border-transparent bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-2">
                  {embedStatus.play_mode}
                </Badge>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {embedStatus.running ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    onClick={onStopStudio}
                    aria-label="Stop Roblox Studio"
                    className="bg-surface max-md:min-h-11"
                  >
                    <Square className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Stop</span>
                  </Button>
                ) : (
                  <>
                    <Button
                      type="button"
                      variant="outline"
                      size="xs"
                      onClick={onAttachStudio}
                      aria-label="Attach to Roblox Studio"
                      className="bg-surface max-md:min-h-11"
                    >
                      <Plug className="size-3.5" strokeWidth={1.5} aria-hidden />
                      <span>Attach</span>
                    </Button>
                    <Button
                      type="button"
                      variant="default"
                      size="xs"
                      onClick={onLaunchStudio}
                      aria-label="Launch Roblox Studio"
                      className="max-md:min-h-11"
                    >
                      <Play className="size-3.5" strokeWidth={1.5} aria-hidden />
                      <span>Launch</span>
                    </Button>
                  </>
                )}
              </div>
            </div>

            <div
              ref={viewportBoxRef}
              tabIndex={hasStudioVisual && onSendMouseInput ? 0 : -1}
              role={hasStudioVisual && onSendMouseInput ? "application" : undefined}
              aria-label={hasStudioVisual && onSendMouseInput ? "Interactive Roblox Studio viewport" : undefined}
              onPointerDown={handleViewportPointerDown}
              onPointerMove={handleViewportPointerMove}
              onPointerUp={handleViewportPointerUp}
              onPointerCancel={handleViewportPointerUp}
              onDoubleClick={handleViewportDoubleClick}
              onWheel={handleViewportWheel}
              onBlur={() => {
                draggingRef.current = false;
                setKeyboardActive(false);
              }}
              onContextMenu={(e) => {
                if (hasStudioVisual && onSendMouseInput) e.preventDefault();
              }}
              onKeyDown={handleViewportKeyDown}
              className={
                "flex w-full shrink-0 flex-col items-center justify-center overflow-hidden rounded-card border focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus " +
                (hasStudioVisual ? "p-0 " : "min-h-[240px] bg-board/35 p-2.5 ") +
                (keyboardActive ? "border-blue " : "border-hairline ") +
                (hasStudioVisual && onSendMouseInput ? "cursor-pointer" : "")
              }
            >
              {hasStudioVisual ? (
                <div
                  className="relative w-full shrink-0 overflow-hidden"
                  style={{
                    aspectRatio: String(studioCropAspect),
                    maxWidth: `calc(460px * ${studioCropAspect})`,
                  }}
                >
                  {showStudioMjpeg ? (
                    <img
                      ref={studioImgRef}
                      src={embedStatus.stream_url || "/api/studio/stream.mjpg"}
                      alt="Live Roblox Studio viewport stream"
                      draggable={false}
                      onLoad={sampleStudioFrame}
                      onError={() => setMjpegFailed(true)}
                      className="absolute max-w-none select-none"
                      style={{
                        width: `${100 / studioCrop.w}%`,
                        height: `${100 / studioCrop.h}%`,
                        left: `${(-studioCrop.x / studioCrop.w) * 100}%`,
                        top: `${(-studioCrop.y / studioCrop.h) * 100}%`,
                      }}
                    />
                  ) : showStudioSeq ? (
                    <img
                      ref={studioImgRef}
                      src={`/api/studio/frame?seq=${liveSeq}`}
                      alt="Latest Roblox Studio frame"
                      draggable={false}
                      onLoad={sampleStudioFrame}
                      onError={() => setFrameFailed(true)}
                      className="absolute max-w-none select-none"
                      style={{
                        width: `${100 / studioCrop.w}%`,
                        height: `${100 / studioCrop.h}%`,
                        left: `${(-studioCrop.x / studioCrop.w) * 100}%`,
                        top: `${(-studioCrop.y / studioCrop.h) * 100}%`,
                      }}
                    />
                  ) : (
                    <img
                      ref={studioImgRef}
                      src={latestCuaFrameUrl ?? ""}
                      alt="Latest Roblox Studio agent screenshot"
                      draggable={false}
                      onLoad={sampleStudioFrame}
                      className="absolute max-w-none select-none"
                      style={{
                        width: `${100 / studioCrop.w}%`,
                        height: `${100 / studioCrop.h}%`,
                        left: `${(-studioCrop.x / studioCrop.w) * 100}%`,
                        top: `${(-studioCrop.y / studioCrop.h) * 100}%`,
                      }}
                    />
                  )}
                </div>
              ) : (
                <div className="flex max-w-sm flex-col items-center gap-2 p-6 text-center">
                  <span className="grid size-11 place-items-center rounded-sm border border-hairline bg-surface text-icon">
                    <Monitor className="size-5" strokeWidth={1.5} aria-hidden />
                  </span>
                  <h3 className="text-sm font-medium text-ink">No live Studio frame yet</h3>
                  <p className="text-xs leading-relaxed text-ink-2">
                    When an agent opens Roblox Studio or Vinegar or captures a frame, its live view
                    streams right here.
                  </p>
                </div>
              )}
            </div>

            {hasStudioVisual && onSendMouseInput && (
              <p className="px-1 text-xs text-ink-2">
                Click inside the viewport to interact or type (Esc releases keyboard).
              </p>
            )}

            {recentStudioActions.length > 0 && (
              <ul aria-label="Recent Studio mutations" className="flex flex-col gap-1 rounded-card border border-hairline bg-surface px-2.5 py-2">
                {recentStudioActions.map((a) => (
                  <li key={a.seq} className="flex min-w-0 items-baseline justify-between gap-2 text-xs">
                    <span className="truncate text-ink">{a.summary}</span>
                    <span className="shrink-0 font-mono text-ink-3">{a.path}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <div className="flex min-h-0 flex-col gap-2 bg-surface">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-hairline bg-board/55 px-2.5 py-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <Pill
                  className={
                    "px-2 py-0.5 text-xs font-medium " +
                    (blenderAvailable ? "bg-pill-active-bg text-pill-active-fg" : "bg-surface text-ink-2")
                  }
                >
                  <PillIndicator variant={blenderAvailable ? "success" : "info"} pulse={forgeActive} />
                  <span>
                    {blenderStatus?.blender_version
                      ? `Blender ${blenderStatus.blender_version}`
                      : blenderAvailable
                        ? "Blender ready"
                        : "Blender not found"}
                  </span>
                </Pill>
                <Badge className="border-transparent bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-2">
                  {forgeStatus?.stage || "idle"}
                </Badge>
              </div>
              <Button
                type="button"
                variant="outline"
                size="xs"
                onClick={onOpenAssetForge}
                className="bg-surface max-md:min-h-11"
              >
                <ImageIcon className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>Open Assets</span>
              </Button>
            </div>

            <div
              className={
                "flex flex-col items-center justify-center overflow-hidden rounded-card border border-hairline " +
                (projectId && blenderPreviewPath ? "p-0" : "min-h-[200px] bg-board/35 p-2.5")
              }
            >
              {projectId && blenderPreviewPath ? (
                <img
                  src={`/api/projects/${encodeURIComponent(projectId)}/preview?path=${encodeURIComponent(blenderPreviewPath)}&t=${blenderStamp}`}
                  alt="Latest Blender and Asset Forge preview"
                  draggable={false}
                  className="max-h-[520px] w-full select-none object-contain"
                />
              ) : (
                <div className="flex max-w-sm flex-col items-center gap-2 p-6 text-center">
                  <span className="grid size-11 place-items-center rounded-sm border border-hairline bg-surface text-icon">
                    <Box className="size-5" strokeWidth={1.5} aria-hidden />
                  </span>
                  <h3 className="text-sm font-medium text-ink">
                    {blenderAvailable ? "No Blender render yet" : "Blender not detected"}
                  </h3>
                  <p className="text-xs leading-relaxed text-ink-2">
                    {blenderAvailable
                      ? "Blender meshes, turntables, and Asset Forge sheets stream here as agents build 3D assets."
                      : "Install Blender to inspect real-time 3D meshes, turntable contact sheets, and Asset Forge renders here."}
                  </p>
                </div>
              )}
            </div>

            {(forgeStatus?.polished || forgeStatus?.mesh) && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-hairline bg-surface px-2.5 py-2 text-xs">
                <span className="inline-flex min-w-0 items-center gap-1.5 font-mono text-ink">
                  <MonitorPlay className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                  <span className="truncate">{forgeStatus.polished || forgeStatus.mesh}</span>
                </span>
                {typeof forgeStatus.qc?.model?.triangles === "number" && (
                  <span className="text-ink-2">
                    <span className="font-mono tabular-nums text-ink">{forgeStatus.qc.model.triangles}</span> tris
                  </span>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
