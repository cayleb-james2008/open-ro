import { useCallback, useEffect, useRef, useState } from "react";
import {
  Camera,
  FileText,
  MonitorPlay,
  Play,
  ScrollText,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pill, PillIndicator } from "@/components/kibo-ui/pill";
import { useAutoCropFrame } from "./shell/useAutoCropFrame";

type SoberPids = {
  child?: number | null;
  xvfb?: number | null;
  sober?: number | null;
};

type SoberStatus = {
  running: boolean;
  audio_mode: string;
  muted: boolean;
  display: string;
  private_display: boolean;
  pids: SoberPids;
  started_at?: string | null;
  last_screenshot?: string | null;
};

type SoberLogs = {
  fatal_luau_errors: string[];
  asset_load_errors: string[];
  hydration: { stats: string; props_hydrated: number; placeholder_kept: number };
  client_errors: string[];
  raw_tail: string;
};

const EMPTY_LOGS: SoberLogs = {
  fatal_luau_errors: [],
  asset_load_errors: [],
  hydration: { stats: "", props_hydrated: 0, placeholder_kept: 0 },
  client_errors: [],
  raw_tail: "",
};

/**
 * Sober panel: a first-class headless/embedded Roblox client for agent runs.
 *
 * The run happens on a private Xvfb display owned by OpenRO and is muted by
 * default, so nothing ever appears over the owner's desktop and nothing is
 * audible. The viewport below is the captured frame of that private display,
 * rendered inside this app window.
 */
export function SoberPanel({ projectId }: { projectId?: string | null }) {
  const [status, setStatus] = useState<SoberStatus | null>(null);
  const [logs, setLogs] = useState<SoberLogs>(EMPTY_LOGS);
  const [busy, setBusy] = useState(false);
  const [frame, setFrame] = useState<string | null>(null);
  const [frameStamp, setFrameStamp] = useState(0);
  const [logOpen, setLogOpen] = useState(false);
  const aliveRef = useRef(true);
  const soberImgRef = useRef<HTMLImageElement>(null);
  const { crop: soberCrop, naturalSize: soberNaturalSize, sample: sampleSoberFrame } = useAutoCropFrame(
    soberImgRef,
    Boolean(frame),
    frameStamp,
  );
  const soberCropAspect =
    ((soberNaturalSize.w || 1440) * soberCrop.w) /
    Math.max(1, (soberNaturalSize.h || 900) * soberCrop.h);

  const slug = projectId ?? "";

  const refreshStatus = useCallback(async () => {
    if (!slug) return;
    try {
      const r = await fetch(`/api/projects/${encodeURIComponent(slug)}/playtest/sober/status`, {
        cache: "no-store",
      });
      if (!r.ok) return;
      const data = (await r.json()) as SoberStatus;
      if (aliveRef.current) setStatus(data);
    } catch {
      /* the panel stays on the last known state */
    }
  }, [slug]);

  const refreshLogs = useCallback(async () => {
    if (!slug) return;
    try {
      const r = await fetch(`/api/projects/${encodeURIComponent(slug)}/playtest/sober/logs`, {
        cache: "no-store",
      });
      if (!r.ok) return;
      const data = (await r.json()) as SoberLogs;
      if (aliveRef.current) setLogs({ ...EMPTY_LOGS, ...data });
    } catch {
      /* keep the last known log */
    }
  }, [slug]);

  const grabFrame = useCallback(async () => {
    if (!slug) return;
    try {
      const r = await fetch(`/api/projects/${encodeURIComponent(slug)}/playtest/sober/screenshot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const data = (await r.json()) as { ok?: boolean; error?: string; width?: number; height?: number };
      if (!r.ok || data.ok === false) return;
      if (aliveRef.current) {
        setFrameStamp(Date.now());
        setFrame(
          `/api/projects/${encodeURIComponent(slug)}/preview?path=ops%2Fsober%2Fframe.png&t=${Date.now()}`,
        );
      }
    } catch {
      /* a frame that could not be captured keeps the last one */
    }
  }, [slug]);

  const start = useCallback(async () => {
    if (!slug || busy) return;
    setBusy(true);
    try {
      const r = await fetch(`/api/projects/${encodeURIComponent(slug)}/playtest/sober/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data = (await r.json()) as { error?: string; muted?: boolean };
      if (!r.ok) {
        toast.error(data.error || "Could not start the Sober run.");
        return;
      }
      toast.success(data.muted === false ? "Sober started (audible)." : "Sober started (muted).");
      await refreshStatus();
    } catch {
      toast.error("Could not reach the Sober runner.");
    } finally {
      setBusy(false);
    }
  }, [slug, busy, refreshStatus]);

  const stop = useCallback(async () => {
    if (!slug || busy) return;
    setBusy(true);
    try {
      const r = await fetch(`/api/projects/${encodeURIComponent(slug)}/playtest/sober/stop`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const data = (await r.json()) as { all_gone?: boolean; error?: string };
      if (!r.ok) {
        toast.error(data.error || "Could not stop the Sober run.");
        return;
      }
      if (data.all_gone) toast.success("Sober stopped. Every tracked process is gone.");
      else toast.warning("Sober stopped, but a process could not be confirmed gone.");
      setFrame(null);
      await refreshStatus();
    } catch {
      toast.error("Could not reach the Sober runner.");
    } finally {
      setBusy(false);
    }
  }, [slug, busy, refreshStatus]);

  useEffect(() => {
    aliveRef.current = true;
    void refreshStatus();
    return () => {
      aliveRef.current = false;
    };
  }, [refreshStatus, refreshLogs]);

  // Poll while a run is live: status, a fresh frame, and the log tail.
  useEffect(() => {
    if (!status?.running) return;
    const timer = window.setInterval(() => {
      void refreshStatus();
      void grabFrame();
      void refreshLogs();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [status?.running, refreshStatus, grabFrame, refreshLogs]);

  const running = status?.running === true;
  const muted = status?.muted !== false;
  const errorCount =
    logs.fatal_luau_errors.length + logs.asset_load_errors.length + logs.client_errors.length;

  return (
    <div data-sober-panel className="flex h-full min-h-0 flex-col gap-2 bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-hairline bg-board/55 px-2.5 py-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <Pill
            className={`px-2 py-0.5 text-xs font-medium ${
              running ? "bg-pill-active-bg text-pill-active-fg" : "bg-surface text-ink-2"
            }`}
          >
            <PillIndicator variant={running ? "success" : "info"} pulse={running} />
            <span>{running ? "Running" : "Stopped"}</span>
          </Pill>
          <Badge className="border-transparent bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-2">
            {status?.display ?? ":99"}
          </Badge>
          <Badge className="border-transparent bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-2">
            {muted ? "Muted" : "Audible"}
          </Badge>
          {status?.private_display && (
            <Badge className="border-transparent bg-tag-sky-bg px-1.5 py-0.5 text-xs text-tag-sky-fg">
              Private display
            </Badge>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {running ? (
            <Button
              variant="outline"
              size="xs"
              disabled={busy}
              onClick={() => void stop()}
              aria-label="Stop Sober run"
              className="bg-surface max-md:min-h-11"
            >
              <Square className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>{busy ? "Stopping…" : "Stop"}</span>
            </Button>
          ) : (
            <Button
              variant="default"
              size="xs"
              disabled={busy || !slug}
              onClick={() => void start()}
              aria-label="Start Sober run"
              className="max-md:min-h-11"
            >
              <Play className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>{busy ? "Starting…" : "Start"}</span>
            </Button>
          )}
          <Button
            variant="ghost"
            size="xs"
            disabled={!running}
            onClick={() => void grabFrame()}
            aria-label="Capture Sober frame"
            className="text-ink-2 hover:text-ink max-md:min-h-11"
          >
            <Camera className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Frame</span>
          </Button>
          <Button
            variant="ghost"
            size="xs"
            onClick={() => {
              if (!logOpen) void refreshLogs();
              setLogOpen((v) => !v);
            }}
            aria-label="Toggle Sober logs"
            className="text-ink-2 hover:text-ink max-md:min-h-11"
          >
            <ScrollText className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Logs</span>
          </Button>
        </div>
      </div>

      {!slug && (
        <div className="rounded-card border border-hairline bg-surface px-3 py-2 text-xs text-ink-2">
          Open a project to start a Sober run. The run stays muted and inside OpenRO.
        </div>
      )}

      <div
        className={
          "flex w-full shrink-0 flex-col items-center justify-center overflow-hidden rounded-card border border-hairline " +
          (frame ? "p-0" : "flex-1 min-h-0 bg-board/35 p-2.5")
        }
      >
        {frame ? (
          <div
            className="relative w-full shrink-0 overflow-hidden"
            style={{
              aspectRatio: String(soberCropAspect),
              maxWidth: `calc(460px * ${soberCropAspect})`,
            }}
          >
            <img
              ref={soberImgRef}
              src={frame}
              alt="Live Sober viewport captured from the private display"
              draggable={false}
              onLoad={sampleSoberFrame}
              className="absolute max-w-none select-none"
              style={{
                width: `${100 / soberCrop.w}%`,
                height: `${100 / soberCrop.h}%`,
                left: `${(-soberCrop.x / soberCrop.w) * 100}%`,
                top: `${(-soberCrop.y / soberCrop.h) * 100}%`,
              }}
            />
          </div>
        ) : (
          <div
            data-sober-viewport-empty
            className="flex max-w-sm flex-col items-center gap-2 p-6 text-center"
          >
            <span className="grid size-11 place-items-center rounded-sm border border-hairline bg-surface text-icon">
              <MonitorPlay className="size-5" strokeWidth={1.5} aria-hidden />
            </span>
            <h3 className="text-sm font-medium text-ink">No Sober frame yet</h3>
            <p className="text-xs leading-relaxed text-ink-2">
              Start a run to capture the private display here. Nothing opens over your desktop and
              the audio stays muted.
            </p>
          </div>
        )}
      </div>

      {logOpen && (
        <div
          data-sober-logs
          className="flex max-h-56 min-h-0 flex-col gap-1.5 overflow-y-auto rounded-card border border-hairline bg-surface px-2.5 py-2"
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge
              className={
                logs.fatal_luau_errors.length > 0
                  ? "border-transparent bg-pill-pro-bg px-1.5 py-0.5 text-xs text-pill-pro-fg"
                  : "border-transparent bg-surface px-1.5 py-0.5 text-xs text-ink-2"
              }
            >
              <FileText className="size-3" strokeWidth={1.5} aria-hidden />
              <span className="font-mono tabular-nums">{logs.fatal_luau_errors.length}</span> fatal
            </Badge>
            <Badge className="border-transparent bg-surface px-1.5 py-0.5 text-xs text-ink-2">
              <span className="font-mono tabular-nums">{logs.asset_load_errors.length}</span> asset
            </Badge>
            <Badge className="border-transparent bg-surface px-1.5 py-0.5 text-xs text-ink-2">
              <span className="font-mono tabular-nums">{logs.client_errors.length}</span> client
            </Badge>
            <Badge className="border-transparent bg-surface px-1.5 py-0.5 text-xs text-ink-2">
              <span className="font-mono tabular-nums">{logs.hydration.props_hydrated}</span> props hydrated
            </Badge>
            <Badge className="border-transparent bg-surface px-1.5 py-0.5 text-xs text-ink-2">
              <span className="font-mono tabular-nums">{logs.hydration.placeholder_kept}</span> placeholders kept
            </Badge>
            <span className="ml-auto inline-flex items-center gap-1 text-xs text-ink-2">
              {muted ? (
                <VolumeX className="size-3" strokeWidth={1.5} aria-hidden />
              ) : (
                <Volume2 className="size-3" strokeWidth={1.5} aria-hidden />
              )}
              {errorCount === 0 ? "no errors" : `${errorCount} issue(s)`}
            </span>
          </div>
          <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-sm border border-hairline bg-board/50 p-2 font-mono text-xs text-ink-2">
            {logs.raw_tail || "No Sober log yet."}
          </pre>
        </div>
      )}
    </div>
  );
}
