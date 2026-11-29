import { useCallback, useEffect, useRef, useState } from "react";
import { RefreshCw, ShieldCheck, Store } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";
import { call, projUrl } from "./ship/api";

type Status = "pass" | "warn" | "block" | "unknown";

type Check = {
  id: string;
  label: string;
  status: Status;
  evidence: string[];
};

type Dimension = {
  key: string;
  name: string;
  score: number;
  status: Status;
  earned: number;
  denominator: number;
  passed: number;
  evidence: string[];
  checks: Check[];
};

type StoreBrief = {
  title_variants?: string[];
  short_description?: string;
  manual_steps?: string[];
};

type Report = {
  score: number;
  grade: string;
  status: Status;
  ready: boolean;
  earned: number;
  denominator: number;
  dimensions: Dimension[];
  consistency: Check[];
  store?: StoreBrief;
};

type NextAction = {
  rank: number;
  dimension: string;
  action_id: string;
  title: string;
  reason: string;
  hint: string;
  priority: number;
};

type ActionsResponse = {
  ok: boolean;
  count: number;
  actions: NextAction[];
  consistency: Check[];
};

function tone(status: Status): string {
  switch (status) {
    case "pass":
      return "bg-pill-active-bg text-pill-active-fg";
    case "warn":
      return "bg-pill-warn-bg text-pill-warn-fg";
    case "block":
      return "bg-pill-pro-bg text-pill-pro-fg";
    default:
      return "bg-board text-ink-2";
  }
}

function ringTone(status: Status): string {
  switch (status) {
    case "pass":
      return "text-pill-active-fg";
    case "warn":
      return "text-pill-warn-fg";
    case "block":
      return "text-pill-pro-fg";
    default:
      return "text-ink-3";
  }
}

/** One honest view of the five readiness dimensions, ranked next steps, and store chips. */
export function E2EDashboardPanel({ projectId }: { projectId?: string | null }) {
  const [report, setReport] = useState<Report | null>(null);
  const [actions, setActions] = useState<NextAction[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const aliveRef = useRef(true);
  const slug = projectId ?? "";

  const load = useCallback(async () => {
    if (!slug) return;
    setBusy(true);
    setError("");
    try {
      const [statusRes, actionsRes] = await Promise.all([
        call<Report>(projUrl(slug, "/e2e/status")),
        call<ActionsResponse>(projUrl(slug, "/e2e/next-actions")),
      ]);
      if (!aliveRef.current) return;
      if (statusRes.ok && Array.isArray(statusRes.dimensions)) {
        setReport(statusRes as Report);
      } else {
        setError(statusRes.error || "Could not compute readiness.");
      }
      if (actionsRes.ok && Array.isArray(actionsRes.actions)) {
        setActions(actionsRes.actions);
      }
    } catch {
      if (aliveRef.current) setError("Could not reach the readiness engine.");
    } finally {
      if (aliveRef.current) setBusy(false);
    }
  }, [slug]);

  useEffect(() => {
    aliveRef.current = true;
    void load();
    return () => {
      aliveRef.current = false;
    };
  }, [load]);

  const dimensions = report?.dimensions ?? [];
  const consistency = report?.consistency ?? [];
  const brief = report?.store;

  return (
    <section
      data-e2e-dashboard
      aria-labelledby="e2e-heading"
      className="flex h-full min-h-0 flex-col gap-3 overflow-y-auto bg-surface p-3 text-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h2 id="e2e-heading" className="font-heading text-ui font-medium text-ink">
            Ship Readiness
          </h2>
          {report && (
            <Pill className={"px-2 py-0.5 text-xs " + tone(report.status)}>
              <ShieldCheck className="size-3" strokeWidth={1.5} aria-hidden />
              <span className="font-mono tabular-nums">
                {report.score}/100, {report.grade}
              </span>
            </Pill>
          )}
        </div>
        <Button
          variant="outline"
          size="icon-xs"
          aria-label="Refresh readiness"
          loading={busy}
          disabled={!slug || busy}
          onClick={() => void load()}
        >
          <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
        </Button>
      </div>

      <p className="text-sm text-ink-2" aria-live="polite">
        {error
          ? error
          : !slug
            ? "Open a project to see its readiness."
            : report
              ? report.earned + "/" + report.denominator + " fixed points. Unknown evidence never counts as a pass."
              : "Computing the five readiness dimensions…"}
      </p>

      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3" data-e2e-dimensions>
        {dimensions.map((d) => (
          <article
            key={d.key}
            data-e2e-dimension={d.key}
            className="card-stock flex min-w-0 flex-col gap-1.5 p-3"
          >
            <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-medium text-ink">{d.name}</h3>
              <Badge variant="outline" className={"shrink-0 text-xs " + tone(d.status)}>
                {d.status}
              </Badge>
            </div>
            <div className="flex min-w-0 items-center gap-2">
              <progress
                value={d.score}
                max={100}
                aria-label={d.name + " readiness score"}
                aria-valuetext={d.score + " of 100, " + d.status}
                className={"h-1.5 w-full min-w-0 flex-1 accent-current " + ringTone(d.status)}
              />
              <span aria-hidden className="font-mono text-sm tabular-nums text-ink">
                {d.score}
              </span>
            </div>
            <p className="text-xs text-ink-2">
              {d.earned}/{d.denominator} points, {d.passed}/5 verified
            </p>
            {d.evidence.length > 0 ? (
              <ul className="flex flex-col gap-0.5 break-words text-xs text-ink-2">
                {d.evidence.slice(0, 3).map((e, idx) => (
                  <li key={d.key + "-" + idx} className="list-inside list-disc break-words">
                    {e}
                  </li>
                ))}
                {d.evidence.length > 3 && <li>+{d.evidence.length - 3} more</li>}
              </ul>
            ) : (
              <p className="text-xs text-ink-2">
                No evidence yet. Missing checks are unknown, not passes.
              </p>
            )}
          </article>
        ))}
      </div>

      <section aria-labelledby="e2e-actions-heading" className="card-stock min-w-0 p-3">
        <h3 id="e2e-actions-heading" className="text-sm font-medium text-ink">
          Next actions ({actions.length})
        </h3>
        {actions.length === 0 ? (
          <p className="mt-1 text-sm text-ink-2">
            {report ? "Every rubric check is verified." : "No actions yet."}
          </p>
        ) : (
          <ol className="mt-1 flex flex-col gap-1.5" data-e2e-actions>
            {actions.slice(0, 12).map((a) => (
              <li key={a.action_id} className="flex min-w-0 flex-wrap items-start gap-2">
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-board font-mono text-xs text-ink-2">
                  {a.rank}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-ink">{a.title}</div>
                  <div className="break-words text-sm text-ink-2">{a.hint}</div>
                  <div className="font-mono text-xs text-ink-3">{a.reason}</div>
                </div>
              </li>
            ))}
            {actions.length > 12 && (
              <li className="text-sm text-ink-2">+{actions.length - 12} more actions</li>
            )}
          </ol>
        )}
      </section>

      <section aria-labelledby="e2e-store-heading" className="card-stock min-w-0 p-3">
        <h3 id="e2e-store-heading" className="flex items-center gap-1.5 text-sm font-medium text-ink">
          <Store className="size-3.5" strokeWidth={1.5} aria-hidden />
          Store &amp; product consistency
        </h3>
        {consistency.length > 0 ? (
          <ul className="mt-2 flex flex-wrap gap-1.5" data-e2e-consistency>
            {consistency.map((c) => (
              <li key={c.id}>
                <Badge variant="outline" className={"text-xs " + tone(c.status)}>
                  {c.label}: {c.status}
                </Badge>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-sm text-ink-2">No product metadata supplied.</p>
        )}
        {brief && (
          <div className="mt-2 flex flex-col gap-1 text-sm text-ink-2">
            <p className="break-words">
              <span className="font-medium text-ink">Titles: </span>
              {brief.title_variants?.join(", ") || "none generated"}
            </p>
            <p className="break-words">{brief.short_description}</p>
            <p className="text-xs">
              Manual in Creator Dashboard: {brief.manual_steps?.join("; ") || "icon, thumbnails, policy, questionnaire"}
            </p>
          </div>
        )}
      </section>
    </section>
  );
}
