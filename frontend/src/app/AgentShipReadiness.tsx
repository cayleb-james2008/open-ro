import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, Lock, PackageCheck, RefreshCw, ShieldCheck, Wrench } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";
import { SegmentedControl, SegmentedControlItem } from "@/components/ui/segmented-control";
import { TelemetryGateStrip } from "@/components/telemetry/TelemetryGateStrip";
import { LiveOpsGrowthPanel } from "./LiveOpsGrowthPanel";
import { GrowthPanel } from "./GrowthPanel";
import { call, projUrl, type ProjectReadiness } from "./ship/api";
import type { Ship } from "./ship/useShip";

type ShipSection = "readiness" | "dropoff" | "thumbnails" | "growth";

const SAFETY_LOCKS = [
  "Private: only you can see it",
  "Not for sale",
  "No money spent without your OK",
  "Not shared publicly",
] as const;

export function AgentShipReadiness({
  projectId,
  ship,
  onAskSwarm,
}: {
  projectId: string | null;
  ship: Ship;
  onAskSwarm: (prompt: string) => void;
}) {
  const [readiness, setReadiness] = useState<ProjectReadiness | null>(null);
  const [section, setSection] = useState<ShipSection>("readiness");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [customIntent, setCustomIntent] = useState("");

  const loadReadiness = useCallback(async () => {
    if (!projectId) {
      setReadiness(null);
      setError("");
      return;
    }
    setLoading(true);
    try {
      const r = await call<{ readiness?: ProjectReadiness } & Partial<ProjectReadiness>>(projUrl(projectId, "/readiness"));
      if (!r.ok) {
        setError(r.error || "Could not inspect release readiness.");
      } else {
        setError("");
        const next = (r.readiness ?? r) as ProjectReadiness;
        setReadiness(next);
      }
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadReadiness();
  }, [loadReadiness]);

  const blockers = readiness?.blockers ?? [];
  const checks = readiness?.checks ?? [];
  const ready = Boolean(readiness?.ready_to_publish) && blockers.length === 0;

  const submitCustom = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = customIntent.trim();
    if (!trimmed) return;
    setCustomIntent("");
    onAskSwarm(trimmed);
  };

  return (
    <div data-ship data-ship-readiness className="flex min-h-0 flex-1 flex-col gap-2.5 overflow-y-auto p-1">
      <section className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="size-4 text-blue" strokeWidth={1.75} aria-hidden />
            <h2 className="font-heading text-ui font-medium text-ink">Release Readiness</h2>
          </div>
          <div className="flex items-center gap-1.5">
            <Pill className={ready ? "bg-pill-active-bg text-pill-active-fg" : "bg-pill-warn-bg text-pill-warn-fg"}>
              {loading ? "Checking…" : ready ? "Ready (Private)" : `${blockers.length || "Check"} blocker${blockers.length === 1 ? "" : "s"}`}
            </Pill>
            <Button
              type="button"
              variant="outline"
              size="xs"
              disabled={loading}
              onClick={() => void loadReadiness()}
              aria-label="Refresh readiness"
              className="gap-1 bg-surface max-md:min-h-11"
            >
              <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>Refresh</span>
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5" aria-label="Safety guarantees">
          {SAFETY_LOCKS.map((g) => (
            <Pill key={g} className="gap-1 bg-pill-inactive-bg text-pill-inactive-fg">
              <Lock className="size-3" strokeWidth={1.75} aria-hidden />
              <span>{g}</span>
            </Pill>
          ))}
        </div>

        <TelemetryGateStrip passed={checks.length} blocked={blockers.length} locks={SAFETY_LOCKS.length} />

        <p className="text-xs text-ink-2">
          {ship.cloud?.has_key
            ? "Creator Cloud connected (private staging only; public publishing and paid promos stay locked)."
            : "Private mode: the team runs checks and builds a private package for you."}
        </p>
      </section>

      <SegmentedControl aria-label="Ship section" size="sm" className="w-fit max-w-full flex-none overflow-x-auto">
        {(
          [
            ["readiness", "Readiness"],
            ["dropoff", "Where Players Leave"],
            ["thumbnails", "Store Thumbnails"],
            ["growth", "Growth"],
          ] as const
        ).map(([id, label]) => (
          <SegmentedControlItem
            key={id}
            data-checked={section === id ? "" : undefined}
            aria-pressed={section === id}
            onClick={() => setSection(id)}
            className="shrink-0 text-xs max-md:!h-11"
          >
            {label}
          </SegmentedControlItem>
        ))}
      </SegmentedControl>

      {section === "growth" ? (
        <GrowthPanel />
      ) : section !== "readiness" ? (
        <LiveOpsGrowthPanel
          projectId={projectId}
          view={section}
          onAskSwarm={onAskSwarm}
        />
      ) : (
        <>
          <section className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
        <h3 className="text-xs font-medium text-ink-3">Quick requests</h3>
        <div className="flex flex-wrap gap-1.5">
          <Button
            type="button"
            variant="default"
            size="xs"
            onClick={() =>
              onAskSwarm("Run full QA checks (luau_check, sandbox_playtest, gate checks, and verify all scripts).")
            }
            className="gap-1.5 max-md:min-h-11"
          >
            <Wrench className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Ask the team to run QA</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="xs"
            onClick={() =>
              onAskSwarm("Run publish_guard and monetization_audit to resolve all blockers while keeping place PRIVATE.")
            }
            className="gap-1.5 bg-surface max-md:min-h-11"
          >
            <ShieldCheck className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Ask the team to check it is safe to publish</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="xs"
            onClick={() =>
              onAskSwarm("Prepare a verified PRIVATE release package (.rbxlx build + AssetIds/ProductIds codegen, zero public spend).")
            }
            className="gap-1.5 bg-surface max-md:min-h-11"
          >
            <PackageCheck className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Ask the team to prepare private package</span>
          </Button>
        </div>

        <form onSubmit={submitCustom} className="flex flex-wrap items-center gap-1.5 pt-1">
          <Input
            value={customIntent}
            onChange={(e) => setCustomIntent(e.target.value)}
            aria-label="Ask swarm about release readiness"
            placeholder="Ask the team to check economy, fix a gate, or stage…"
            className="h-8 min-w-0 flex-1 border-ink-3 bg-surface text-xs max-md:min-h-11"
          />
          <Button type="submit" variant="secondary" size="xs" disabled={!customIntent.trim()} className="max-md:min-h-11">
            Send to the team
          </Button>
        </form>
      </section>

      {error && (
        <div role="alert" className="rounded-card border border-unread/30 bg-pill-pro-bg px-3 py-2 text-xs text-pill-pro-fg">
          {error}
        </div>
      )}

      {blockers.length > 0 && (
        <section className="flex flex-col gap-1.5 rounded-card border border-hairline bg-surface p-3">
          <h3 className="text-xs font-medium text-ink-3">Blockers</h3>
          <ul className="flex flex-col gap-1">
            {blockers.map((b, idx) => (
              <li key={b.id || idx} className="flex items-start justify-between gap-2 text-xs text-ink">
                <span>
                  {b.label}
                  {b.detail ? ` — ${b.detail}` : ""}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  onClick={() => onAskSwarm(`Fix this release readiness blocker: ${b.label}${b.detail ? ` (${b.detail})` : ""}`)}
                  className="shrink-0 text-blue max-md:min-h-11"
                >
                  Ask the team to fix
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {checks.length > 0 && (
        <section className="flex flex-col gap-1.5 rounded-card border border-hairline bg-surface p-3">
          <h3 className="text-xs font-medium text-ink-3">Verified checks</h3>
          <ul className="flex flex-col gap-1">
            {checks.map((c, idx) => (
              <li key={c.id || idx} className="flex items-center justify-between gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 text-ink">
                  <Check
                    className={`size-3.5 ${c.ok ? "text-success-foreground" : "text-icon"}`}
                    strokeWidth={2}
                    aria-hidden
                  />
                  <span>{c.label}</span>
                </span>
                {c.detail && <span className="truncate font-mono text-ink-3">{c.detail}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
        </>
      )}
    </div>
  );
}
