import { useCallback, useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, Image as ImageIcon, Play, Plus, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";
import { call, projUrl, type AssetFile } from "./ship/api";

type DropoffRow = {
  zone?: string;
  step?: string;
  label?: string;
  count: number;
  pct: number;
};

type AttentionItem = {
  id: string;
  severity: string;
  title: string;
  detail: string;
  likely_causes?: string[];
  suggested_fix?: string;
  swarm_prompt?: string;
};

type TelemetrySummaryResponse = {
  dau_sample?: number;
  total_events?: number;
  error_count?: number;
  where_players_leave?: {
    sample_sessions?: number;
    early_read?: boolean;
    median_first_session_mins?: number;
    first_session_by_zone?: DropoffRow[];
    by_tutorial_step?: DropoffRow[];
    session_length_buckets?: DropoffRow[];
  };
  brought_to_attention?: AttentionItem[];
};

type AnalyticsResponse = {
  configured?: boolean;
  source?: string;
  message?: string;
};

type ThumbnailSlot = {
  slot: number;
  id: string;
  label: string;
  path?: string | null;
  views_7d: number;
  ctr_pct: number;
};

type ApprovedThumbnail = {
  id: string;
  path: string;
  label: string;
  approved_at: string;
};

type ThumbnailStateResponse = {
  state?: {
    enabled: boolean;
    game_is_private: boolean;
    min_views_per_slot: number;
    min_gap_pct: number;
    active_slots: ThumbnailSlot[];
    approved_queue: ApprovedThumbnail[];
  };
  evaluation?: {
    action: string;
    reason: string;
    can_swap: boolean;
  };
};

function BarList({
  title,
  rows,
  labelKey,
}: {
  title: string;
  rows: DropoffRow[];
  labelKey: "zone" | "step" | "label";
}) {
  return (
    <section className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
      <h4 className="text-xs font-medium text-ink-3">{title}</h4>
      {rows.length === 0 ? (
        <p className="text-xs text-ink-3">No session data recorded yet.</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {rows.slice(0, 7).map((r, idx) => {
            const label = r[labelKey] || "unknown";
            const pct = Math.max(0, Math.min(100, Number(r.pct) || 0));
            return (
              <li key={`${label}-${idx}`} className="flex flex-col gap-1 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-medium text-ink">{label}</span>
                  <span className="shrink-0 font-mono text-ink-2 tabular-nums">
                    {pct.toFixed(1)}% · {r.count}
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-track">
                  <div className="h-full rounded-full bg-blue" style={{ width: `${pct}%` }} />
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export function LiveOpsGrowthPanel({
  projectId,
  view,
  onAskSwarm,
}: {
  projectId: string | null;
  view: "dropoff" | "thumbnails";
  onAskSwarm: (prompt: string) => void;
}) {
  const [summary, setSummary] = useState<TelemetrySummaryResponse | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [thumbData, setThumbData] = useState<ThumbnailStateResponse | null>(null);
  const [projectImages, setProjectImages] = useState<AssetFile[]>([]);
  const [selectedThumbPath, setSelectedThumbPath] = useState("");
  const [minViewsInput, setMinViewsInput] = useState("3000");
  const [busy, setBusy] = useState(false);

  const loadDropoff = useCallback(async () => {
    if (!projectId) return;
    setBusy(true);
    try {
      const [s, a] = await Promise.all([
        call<TelemetrySummaryResponse>(projUrl(projectId, "/liveops/telemetry/summary")),
        call<AnalyticsResponse>(projUrl(projectId, "/liveops/analytics")),
      ]);
      if (s.ok) setSummary(s);
      if (a.ok) setAnalytics(a);
    } finally {
      setBusy(false);
    }
  }, [projectId]);

  const loadThumbnails = useCallback(async () => {
    if (!projectId) return;
    setBusy(true);
    try {
      const [t, f] = await Promise.all([
        call<ThumbnailStateResponse>(projUrl(projectId, "/liveops/thumbnails")),
        call<{ files?: AssetFile[] }>(projUrl(projectId, "/assets")),
      ]);
      if (t.ok) {
        setThumbData(t);
        if (t.state?.min_views_per_slot) {
          setMinViewsInput(String(t.state.min_views_per_slot));
        }
      }
      if (f.ok && Array.isArray(f.files)) {
        const imgs = f.files.filter((x) => /\.(png|jpe?g|webp)$/i.test(x.path));
        setProjectImages(imgs);
        if (!selectedThumbPath && imgs.length > 0) {
          setSelectedThumbPath(imgs[0].path);
        }
      }
    } finally {
      setBusy(false);
    }
  }, [projectId, selectedThumbPath]);

  useEffect(() => {
    if (!projectId) return;
    if (view === "dropoff") void loadDropoff();
    else void loadThumbnails();
  }, [projectId, view, loadDropoff, loadThumbnails]);

  if (!projectId) {
    return (
      <div className="rounded-card border border-hairline bg-board/50 px-4 py-6 text-center text-sm text-ink-2">
        Open or create a project to view LiveOps drop-off diagnostics and Store Thumbnail Autopilot.
      </div>
    );
  }

  if (view === "dropoff") {
    const w = summary?.where_players_leave;
    const attn = summary?.brought_to_attention ?? [];
    const installTelemetry = async () => {
      setBusy(true);
      try {
        const r = await call(projUrl(projectId, "/liveops/telemetry/codegen"), {
          mode: "opencloud_datastore",
          store_name: "OpenRO_LiveTelemetry",
          flush_interval_secs: 60,
        });
        if (!r.ok) {
          toast.error(r.error || "Could not install telemetry scripts.");
          return;
        }
        toast.success("Installed LiveTelemetry.luau with session drop-off tracking.");
        void loadDropoff();
      } finally {
        setBusy(false);
      }
    };

    return (
      <div data-liveops-dropoff className="flex flex-col gap-2.5">
        <section className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-hairline bg-surface p-3">
          <div>
            <h3 className="font-heading text-ui font-medium text-ink">Where Players Leave</h3>
            <p className="text-xs text-ink-2">
              {w?.early_read
                ? `Early read (${w?.sample_sessions ?? 0} sessions < 500 threshold)`
                : `${w?.sample_sessions ?? 0} tracked first sessions`}
              {analytics?.message ? ` · ${analytics.message}` : ""}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button type="button" variant="outline" size="xs" loading={busy} onClick={() => void loadDropoff()} className="gap-1 bg-surface max-md:min-h-11">
              <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>Refresh</span>
            </Button>
            <Button type="button" variant="default" size="xs" loading={busy} onClick={() => void installTelemetry()} className="gap-1 max-md:min-h-11">
              <Activity className="size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
              <span>Install Drop-Off Telemetry</span>
            </Button>
          </div>
        </section>

        <div className="grid grid-cols-3 gap-2">
          <div className="rounded-card border border-hairline bg-surface p-2.5">
            <p className="text-xs text-ink-3">Players sampled</p>
            <p className="mt-0.5 font-mono text-base font-medium text-ink tabular-nums">
              {summary?.dau_sample ?? 0}
            </p>
          </div>
          <div className="rounded-card border border-hairline bg-surface p-2.5">
            <p className="text-xs text-ink-3">Median 1st session</p>
            <p className="mt-0.5 font-mono text-base font-medium text-ink tabular-nums">
              {(w?.median_first_session_mins ?? 0).toFixed(1)} min
            </p>
          </div>
          <div className="rounded-card border border-hairline bg-surface p-2.5">
            <p className="text-xs text-ink-3">Server errors</p>
            <p className="mt-0.5 font-mono text-base font-medium text-ink tabular-nums">
              {summary?.error_count ?? 0}
            </p>
          </div>
        </div>

        {attn.length > 0 && (
          <section className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
            <h4 className="text-xs font-medium text-ink-3">Brought to your attention</h4>
            <ul className="flex flex-col gap-2">
              {attn.map((item) => (
                <li key={item.id} className="flex flex-col gap-1.5 rounded-md border border-hairline bg-board p-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-medium text-ink">
                      <AlertTriangle className="size-3.5 shrink-0 text-warn" strokeWidth={1.75} aria-hidden />
                      <span>{item.title}</span>
                    </span>
                    {item.swarm_prompt && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="xs"
                        onClick={() => onAskSwarm(item.swarm_prompt || item.title)}
                        className="shrink-0 text-blue max-md:min-h-11"
                      >
                        Ask the team to fix
                      </Button>
                    )}
                  </div>
                  <p className="text-ink-2">{item.detail}</p>
                  {item.suggested_fix && <p className="text-ink-3">Suggested fix: {item.suggested_fix}</p>}
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <BarList title="Last place before leaving" rows={w?.first_session_by_zone ?? []} labelKey="zone" />
          <BarList title="Tutorial step when they left" rows={w?.by_tutorial_step ?? []} labelKey="step" />
        </div>
        <BarList title="How long the first session lasted" rows={w?.session_length_buckets ?? []} labelKey="label" />
      </div>
    );
  }

  const st = thumbData?.state;
  const ev = thumbData?.evaluation;

  const toggleEnabled = async () => {
    if (!st) return;
    setBusy(true);
    try {
      const r = await call<ThumbnailStateResponse>(projUrl(projectId, "/liveops/thumbnails/config"), {
        enabled: !st.enabled,
        min_views_per_slot: Number(minViewsInput) || 3000,
      });
      if (!r.ok) {
        toast.error(r.error || "Could not update Thumbnail Autopilot.");
        return;
      }
      setThumbData(r);
      toast.success(!st.enabled ? "Thumbnail Autopilot armed (fail-closed)." : "Thumbnail Autopilot paused.");
    } finally {
      setBusy(false);
    }
  };

  const queueSelected = async () => {
    if (!selectedThumbPath) return;
    setBusy(true);
    try {
      const r = await call<ThumbnailStateResponse>(projUrl(projectId, "/liveops/thumbnails/queue"), {
        action: "add",
        path: selectedThumbPath,
        approved: true,
        label: selectedThumbPath.split("/").pop() || selectedThumbPath,
      });
      if (!r.ok) {
        toast.error(r.error || "Could not queue thumbnail.");
        return;
      }
      setThumbData(r);
      toast.success(`Approved & queued ${selectedThumbPath}`);
    } finally {
      setBusy(false);
    }
  };

  const removeQueued = async (id: string) => {
    setBusy(true);
    try {
      const r = await call<ThumbnailStateResponse>(projUrl(projectId, "/liveops/thumbnails/queue"), {
        action: "remove",
        id,
      });
      if (r.ok) setThumbData(r);
    } finally {
      setBusy(false);
    }
  };

  const runEvaluation = async () => {
    setBusy(true);
    try {
      const r = await call<ThumbnailStateResponse>(projUrl(projectId, "/liveops/thumbnails/evaluate"), {
        apply: false,
      });
      if (!r.ok) {
        toast.error(r.error || "Evaluation failed.");
        return;
      }
      setThumbData(r);
      toast.info(r.evaluation?.reason || "Evaluation complete.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div data-liveops-thumbnails className="flex flex-col gap-2.5">
      <section className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-heading text-ui font-medium text-ink">Store Thumbnail Autopilot</h3>
            <p className="text-xs text-ink-2">
              Fail-closed: only swaps from owner-approved images once every slot clears the view floor.
            </p>
          </div>
          <Pill className={ev?.can_swap ? "bg-pill-active-bg text-pill-active-fg" : "bg-pill-warn-bg text-pill-warn-fg"}>
            {ev?.action || "paused"}
          </Pill>
        </div>

        <div className="rounded-md border border-hairline bg-board px-2.5 py-2 text-xs text-ink-2">
          {ev?.reason || "No evaluation yet."}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-1.5 text-xs text-ink-2">
            <span>Min weekly views/slot</span>
            <Input
              type="number"
              min={1000}
              max={100000}
              value={minViewsInput}
              onChange={(e) => setMinViewsInput(e.target.value)}
              className="h-8 w-24 font-mono text-xs"
            />
          </label>
          <Button type="button" variant={st?.enabled ? "secondary" : "default"} size="xs" loading={busy} onClick={() => void toggleEnabled()} className="gap-1 max-md:min-h-11">
            <CheckCircle2 className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>{st?.enabled ? "Pause autopilot" : "Arm autopilot"}</span>
          </Button>
          <Button type="button" variant="outline" size="xs" loading={busy} onClick={() => void runEvaluation()} className="gap-1 bg-surface max-md:min-h-11">
            <Play className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Run evaluation</span>
          </Button>
        </div>
      </section>

      <section className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
        <h4 className="text-xs font-medium text-ink-3">Active slots ({st?.active_slots?.length ?? 0}/5)</h4>
        {(st?.active_slots?.length ?? 0) === 0 ? (
          <p className="text-xs text-ink-3">
            No public store thumbnail slots synced yet. Set universeId and publish publicly to track live CTR.
          </p>
        ) : (
          <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {st?.active_slots.map((slot) => (
              <li key={slot.id} className="flex items-center justify-between gap-2 rounded-md border border-hairline bg-board p-2 text-xs">
                <span className="truncate font-medium text-ink">
                  #{slot.slot} {slot.label}
                </span>
                <span className="shrink-0 font-mono text-ink-2 tabular-nums">
                  {slot.views_7d} views · {slot.ctr_pct.toFixed(2)}% CTR
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-xs font-medium text-ink-3">
            Next in line ({st?.approved_queue?.length ?? 0} approved)
          </h4>
          {projectImages.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <select
                value={selectedThumbPath}
                onChange={(e) => setSelectedThumbPath(e.target.value)}
                aria-label="Choose project image to approve and queue"
                className="h-8 max-w-52 rounded-md border border-[var(--field-border)] bg-surface px-2 text-xs text-ink"
              >
                {projectImages.map((img) => (
                  <option key={img.path} value={img.path}>
                    {img.path}
                  </option>
                ))}
              </select>
              <Button type="button" variant="outline" size="xs" loading={busy} onClick={() => void queueSelected()} className="gap-1 bg-surface max-md:min-h-11">
                <Plus className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>Approve & queue</span>
              </Button>
            </div>
          )}
        </div>

        {(st?.approved_queue?.length ?? 0) === 0 ? (
          <p className="text-xs text-ink-3">
            No approved replacement thumbnails queued yet. Generate or add a thumbnail image, then approve it above.
          </p>
        ) : (
          <ul className="flex flex-col gap-1.5">
            {st?.approved_queue.map((q) => (
              <li key={q.id} className="flex items-center justify-between gap-2 rounded-md border border-hairline bg-board px-2.5 py-2 text-xs">
                <div className="flex min-w-0 items-center gap-2">
                  <ImageIcon className="size-4 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                  <span className="truncate font-mono text-ink">{q.path}</span>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  aria-label={`Remove ${q.path} from queue`}
                  onClick={() => void removeQueued(q.id)}
                  className="text-ink-2 hover:text-ink max-md:min-h-11"
                >
                  <Trash2 className="size-3.5" strokeWidth={1.5} aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
