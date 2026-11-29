//! Ship intent + approval surface. The user states an outcome in plain words;
//! the agent composes a concrete proposal; the only user actions are Approve,
//! Reject and Ask for changes. Safety guarantees are locked, read-only facts.
//! No setup forms, no key entry, no user-driven checklists live here.

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { AlertTriangle, Check, Clock3, Lock, ShieldCheck, Sparkles, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";
import { call, projUrl, type ProjectReadiness } from "./api";
import type { Ship } from "./useShip";

export type ShipIntentView = "publish" | "readiness" | "growth";

const GUARANTEES = [
  "PRIVATE visibility",
  "isForSale=false",
  "spend_approved=false",
  "public promotion disabled",
] as const;

const CHIPS: Record<ShipIntentView, readonly string[]> = {
  publish: [
    "Prepare a private staging release",
    "Draft store metadata without publishing",
    "Check rollout readiness",
  ],
  readiness: [
    "Check rollout readiness",
    "Summarize blockers and telemetry",
    "Verify private clean-room checks",
  ],
  growth: [
    "Draft a no-spend ads campaign",
    "Model reach with spend off",
    "Draft patch notes and a rollback snapshot",
  ],
};

const VIEW_LABEL: Record<ShipIntentView, string> = {
  publish: "Publish & manage",
  readiness: "Readiness",
  growth: "Growth & ads",
};

const PENDING = "Pending owner 30s Studio PRIVATE mint + Open Cloud key";

type Proposal = {
  id: string;
  title: string;
  summary: string;
  actions: string[];
  toolId: string;
  intent: string;
};

type AcquireReply = {
  ok: boolean;
  request_id?: string;
  state?: string;
  require_approval?: boolean;
  artifacts?: unknown;
  error?: string;
};

type Outcome = {
  kind: "approved" | "rejected";
  dryRunStatus: string;
  paths: string[];
  blockers: string[];
  requestId: string;
  acquireState: string;
  requireApproval: boolean;
  error: string;
};

function safeId(text: string, fallback: string): string {
  const s = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40);
  return s || fallback;
}

/** Local, deterministic composition: the agent turns an outcome into exact, reversible actions. */
function composeProposal(intent: string, view: ShipIntentView): Proposal {
  const text = intent.toLowerCase();
  const id = safeId(intent, "intent") + "-" + Date.now().toString(36).slice(-4);
  if (/ads|campaign|creative|roas|cpi|promot|spend/.test(text)) {
    return {
      id,
      intent,
      toolId: "no-spend-ads",
      title: "No-spend ads campaign draft",
      summary:
        "I will prepare campaign copy, creative notes and a reach estimate as local drafts. Nothing is submitted to an ads platform and no budget is enabled.",
      actions: [
        "Read the project manifest and current place state",
        "Write campaign and creative drafts under this project",
        "Record a dry-run receipt with spend and promotion locked off",
        "Leave the experience PRIVATE and all products off sale",
      ],
    };
  }
  if (view === "readiness" || /readiness|blocker|verdict|telemetry|check|clean.room/.test(text)) {
    return {
      id,
      intent,
      toolId: "rollout-readiness",
      title: "Rollout readiness report",
      summary:
        "I will read the existing readiness verdicts, blockers and telemetry and write a local summary. I will not change files, prices or visibility.",
      actions: [
        "Read readiness verdicts, open blockers and telemetry",
        "Write a local readiness report under this project",
        "Record a dry-run receipt with no live publish or spend",
      ],
    };
  }
  return {
    id,
    intent,
    toolId: "staging-release",
    title: "Private staging release draft",
    summary:
      "I will assemble a PRIVATE staging build and its release notes as versioned local artifacts. Publishing, sales, spend and public promotion stay switched off.",
    actions: [
      "Read the project manifest and current place state",
      "Build a PRIVATE staging draft with all products off sale",
      "Write versioned dry-run artifacts under this project",
      "Leave publishing, spend and public promotion untouched",
    ],
  };
}

/** Pull every file path out of a backend receipt without assuming one exact schema. */
function collectPaths(receipt: unknown): string[] {
  const found: string[] = [];
  const walk = (value: unknown) => {
    if (typeof value === "string") {
      if (value.includes("/") || value.includes("\\")) found.push(value);
      return;
    }
    if (Array.isArray(value)) {
      value.forEach(walk);
      return;
    }
    if (value && typeof value === "object") {
      for (const [key, val] of Object.entries(value as Record<string, unknown>)) {
        if ((key === "path" || key === "file" || key === "artifact") && typeof val === "string") {
          found.push(val);
        } else {
          walk(val);
        }
      }
    }
  };
  walk(receipt);
  return Array.from(new Set(found));
}

function blockersOf(receipt: unknown): string[] {
  if (!receipt || typeof receipt !== "object") return [];
  const raw = (receipt as Record<string, unknown>).blockers;
  if (!Array.isArray(raw)) return [];
  return raw.filter((b): b is string => typeof b === "string");
}

function statusOf(receipt: Record<string, unknown>): string {
  const value = receipt.state ?? receipt.status ?? receipt.dry_run_status ?? receipt.mode;
  if (typeof value === "string" && value.trim()) return value;
  return receipt.ok === false ? "not accepted" : "dry-run completed";
}

export function ShipIntentPanel({
  projectId,
  view,
  ship,
}: {
  projectId: string;
  view: ShipIntentView;
  ship: Ship;
}) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [intent, setIntent] = useState("");
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [busy, setBusy] = useState<"" | "approve">("");
  const [error, setError] = useState("");

  const pendingOwner =
    !ship.cloud?.has_key || !ship.active?.universeId || !ship.active?.placeId;

  function compose(e?: FormEvent) {
    e?.preventDefault();
    const text = intent.trim();
    if (!text || busy) return;
    setError("");
    setOutcome(null);
    setProposal(composeProposal(text, view));
  }

  async function approve() {
    if (!proposal || busy) return;
    setBusy("approve");
    setError("");
    const at = new Date().toISOString();
    const requestId = "req-" + safeId(proposal.id, "request") + "-" + Date.now().toString(36).slice(-5);

    const dryRun = await call<Record<string, unknown>>(
      projUrl(projectId, "/ship/dry-run-artifacts"),
      {
        version: "1.50.0",
        actor: "owner",
        at,
        notes: proposal.intent + " | locked: " + GUARANTEES.join(", "),
      },
    );
    if (!dryRun.ok) {
      setBusy("");
      setOutcome(null);
      setError(dryRun.error || "The dry-run endpoint did not accept this proposal.");
      return;
    }

    const acquire = await call<AcquireReply>(projUrl(projectId, "/tool-acquire"), {
      tool_id: proposal.toolId,
      actor: "owner",
      at,
      decision: "build",
      reason: "Owner approved proposal " + proposal.id + " — local draft only, nothing installed or spent",
      request_id: requestId,
    });
    setBusy("");
    const base: Outcome = {
      kind: "approved",
      dryRunStatus: statusOf(dryRun),
      paths: collectPaths(dryRun),
      blockers: blockersOf(dryRun),
      requestId,
      acquireState: "",
      requireApproval: false,
      error: "",
    };
    if (!acquire.ok) {
      setOutcome({
        ...base,
        error: acquire.error || "The tool-acquire endpoint did not accept this decision.",
      });
      return;
    }
    setOutcome({
      ...base,
      paths: Array.from(new Set([...base.paths, ...collectPaths(acquire.artifacts)])),
      acquireState: acquire.state ?? "recorded",
      requireApproval: acquire.require_approval === true,
      requestId: acquire.request_id || requestId,
    });
  }

  function reject() {
    setOutcome({
      kind: "rejected",
      dryRunStatus: "not run",
      paths: [],
      blockers: [],
      requestId: "",
      acquireState: "",
      requireApproval: false,
      error: "",
    });
    setProposal(null);
    setError("");
  }

  function askForChanges() {
    setIntent(proposal ? proposal.intent + " — " : intent);
    setProposal(null);
    setOutcome(null);
    setError("");
    if (typeof window !== "undefined") window.requestAnimationFrame(() => inputRef.current?.focus());
  }

  return (
    <section aria-label="Ship intent" className="flex flex-col gap-3" data-ship-intent>
      <div className="card-stock flex flex-col gap-3 p-4" data-ship-intent-card>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex min-w-0 flex-col gap-1">
            <h2 className="font-heading text-ui font-medium text-ink">What do you want to ship?</h2>
            <p className="text-xs leading-5 text-ink-2">
              {VIEW_LABEL[view]}. Describe the outcome; the agent drafts the exact files and guarantees. You only
              approve, reject or ask for changes.
            </p>
          </div>
          <Pill className="bg-tag-ops-bg px-2 py-0.5 text-xs text-tag-ops-fg" data-ship-intent-view={view}>
            <ShieldCheck className="size-3" strokeWidth={1.5} aria-hidden />
            <span>No live spend</span>
          </Pill>
        </div>

        {view === "growth" && (
          <div
            role="note"
            className="flex flex-wrap items-center gap-2 rounded-sm border border-pill-warn-fg/30 bg-pill-warn-bg px-3 py-2 text-sm font-medium text-pill-warn-fg"
            data-ship-spend-lock
          >
            <Lock className="size-4 shrink-0" strokeWidth={1.5} aria-hidden />
            <span>SPEND LOCKED — drafts and estimates only. Live ads need a separate owner approval.</span>
          </div>
        )}

        <form onSubmit={(e) => compose(e)} className="flex flex-col gap-2" data-ship-intent-form>
          <label htmlFor={inputId} className="text-xs font-medium text-ink-2">
            Your request
          </label>
          <input
            id={inputId}
            ref={inputRef}
            value={intent}
            onChange={(e) => {
              setIntent(e.target.value);
              if (error) setError("");
            }}
            placeholder="e.g. prepare a private staging release"
            className="min-w-0 rounded-lg border border-hairline bg-board/50 px-3 py-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
            data-ship-intent-input
          />
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="submit"
              size="sm"
              variant="default"
              disabled={!intent.trim() || busy !== ""}
              className="max-md:min-h-11"
              data-ship-intent-compose
            >
              <Sparkles className="size-3.5" strokeWidth={1.5} aria-hidden />
              Draft proposal
            </Button>
            <span className="text-xs text-ink-3">or pick an intent</span>
          </div>
        </form>

        <div className="flex flex-wrap gap-1.5" data-ship-intent-chips>
          {CHIPS[view].map((chip) => (
            <button
              key={chip}
              type="button"
              onClick={() => {
                setIntent(chip);
                setError("");
              }}
              className="min-h-9 rounded-full border border-hairline bg-board/40 px-3 py-1 text-left text-xs text-ink-2 outline-none hover:bg-board focus-visible:ring-2 focus-visible:ring-focus max-md:min-h-11"
            >
              {chip}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <p
          role="alert"
          className="card-stock rounded-sm px-3 py-2 text-sm text-pill-pro-fg"
          data-ship-intent-error
        >
          {error}
        </p>
      )}

      {proposal && (
        <div
          className="card-stock flex flex-col gap-3 p-4"
          data-ship-proposal
          data-proposal-id={proposal.id}
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="flex min-w-0 flex-col gap-1">
              <h3 className="font-heading text-ui font-medium text-ink">{proposal.title}</h3>
              <p className="text-sm leading-6 text-ink-2">{proposal.summary}</p>
            </div>
            {outcome?.kind === "approved" && (
              <Pill
                className="bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
                data-ship-proposal-decision="approved"
              >
                <Check className="size-3" strokeWidth={2} aria-hidden />
                Approved
              </Pill>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <span className="text-xs font-medium text-ink-2">What the agent will do</span>
            <ul className="flex flex-col gap-1" data-ship-proposal-actions>
              {proposal.actions.map((action) => (
                <li key={action} className="text-sm leading-5 text-ink">
                  <span className="mr-2 text-ink-3" aria-hidden>
                    ·
                  </span>
                  {action}
                </li>
              ))}
            </ul>
          </div>

          <div className="flex flex-col gap-1.5">
            <span className="text-xs font-medium text-ink-2">Locked guarantees — not editable</span>
            <div className="flex flex-wrap gap-1.5" data-ship-proposal-guarantees>
              {GUARANTEES.map((g) => (
                <Pill
                  key={g}
                  className="bg-tag-ops-bg px-2 py-0.5 text-xs text-tag-ops-fg"
                  data-ship-guarantee={g}
                >
                  <Lock className="size-3 shrink-0" strokeWidth={1.5} aria-hidden />
                  <span>{g}</span>
                </Pill>
              ))}
            </div>
          </div>

          {pendingOwner && (
            <p
              role="status"
              className="flex flex-wrap items-center gap-2 rounded-sm border border-hairline bg-pill-warn-bg px-3 py-2 text-sm text-pill-warn-fg"
              data-ship-pending
            >
              <Clock3 className="size-4 shrink-0" strokeWidth={1.5} aria-hidden />
              <span>{PENDING}</span>
            </p>
          )}

          {!outcome && (
            <div className="flex flex-wrap gap-2 border-t border-hairline pt-3">
              <Button
                type="button"
                size="sm"
                variant="default"
                loading={busy === "approve"}
                disabled={busy !== ""}
                onClick={() => void approve()}
                className="max-md:min-h-11"
                data-ship-intent-approve
              >
                <Check className="size-3.5" strokeWidth={1.75} aria-hidden />
                Approve
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy !== ""}
                onClick={reject}
                className="max-md:min-h-11"
                data-ship-intent-reject
              >
                <X className="size-3.5" strokeWidth={1.5} aria-hidden />
                Reject
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy !== ""}
                onClick={askForChanges}
                className="max-md:min-h-11"
                data-ship-intent-change
              >
                Ask for changes
              </Button>
            </div>
          )}
        </div>
      )}

      {outcome && (
        <EvidencePanel outcome={outcome} view={view} />
      )}

      {view === "readiness" && <ShipReadinessEvidence projectId={projectId} />}
    </section>
  );
}

/** Read-only evidence: exact backend paths, dry-run state, blockers and the acquire receipt. */
function EvidencePanel({ outcome, view }: { outcome: Outcome; view: ShipIntentView }) {
  return (
    <section
      aria-label="Ship evidence"
      className="card-stock flex flex-col gap-2 p-4"
      data-ship-intent-evidence
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-heading text-ui font-medium text-ink">Evidence</h3>
        <Pill
          className={
            outcome.kind === "approved"
              ? "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
              : "bg-pill-warn-bg px-2 py-0.5 text-xs text-pill-warn-fg"
          }
          data-ship-evidence-kind={outcome.kind}
        >
          {outcome.kind === "approved" ? "Approved" : "Rejected — nothing written"}
        </Pill>
      </div>

      {outcome.kind === "rejected" ? (
        <p role="status" className="text-sm text-ink-2">
          No files were written and no request was sent. Describe a different outcome when you are ready.
        </p>
      ) : (
        <>
          <p className="text-sm text-ink-2" data-ship-dry-run-status>
            Dry-run status: <span className="font-mono font-medium text-ink">{outcome.dryRunStatus}</span>
          </p>

          <div className="flex flex-col gap-1">
            <span className="text-xs font-medium text-ink-2">Artifacts saved locally</span>
            <ul className="flex flex-col gap-1" data-ship-evidence-files>
              {(outcome.paths.length ? outcome.paths : ["No artifact paths returned by the server"]).map(
                (path) => (
                  <li
                    key={path}
                    className="break-all rounded-sm bg-board/40 px-2 py-1 font-mono text-xs text-ink-2"
                  >
                    {path}
                  </li>
                ),
              )}
            </ul>
          </div>

          {outcome.acquireState && (
            <div className="flex flex-wrap items-center gap-2 text-xs text-ink-2" data-ship-acquire-receipt>
              <Pill className="bg-track px-2 py-0.5 font-mono text-ink-2">
                request {outcome.requestId}
              </Pill>
              <Pill className="bg-track px-2 py-0.5 font-mono text-ink-2">
                state {outcome.acquireState}
              </Pill>
              {outcome.requireApproval && (
                <Pill className="bg-pill-warn-bg px-2 py-0.5 text-pill-warn-fg">
                  Draft ready — installing it still needs owner approval
                </Pill>
              )}
            </div>
          )}

          {outcome.blockers.length > 0 && (
            <ul className="flex flex-col gap-1" data-ship-evidence-blockers>
              {outcome.blockers.map((blocker) => (
                <li
                  key={blocker}
                  className="flex items-start gap-2 rounded-sm bg-pill-warn-bg px-2 py-1 text-xs text-pill-warn-fg"
                >
                  <AlertTriangle className="mt-0.5 size-3 shrink-0" strokeWidth={1.5} aria-hidden />
                  <span>{blocker}</span>
                </li>
              ))}
            </ul>
          )}

          {outcome.error && (
            <p role="alert" className="rounded-sm bg-pill-pro-bg px-3 py-2 text-sm text-pill-pro-fg" data-ship-evidence-error>
              {outcome.error}
            </p>
          )}

          {view !== "growth" && (
            <p className="text-xs text-ink-3">
              Visibility stays PRIVATE, for-sale stays off, spend stays off and public promotion stays disabled.
            </p>
          )}
        </>
      )}
    </section>
  );
}

/** Read-only readiness verdicts, blockers and telemetry. No setup wizard, no mutation buttons. */
export function ShipReadinessEvidence({ projectId }: { projectId: string }) {
  const [data, setData] = useState<ProjectReadiness | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setLoading(true);
    void call<ProjectReadiness>(projUrl(projectId, "/readiness")).then((r) => {
      if (!live) return;
      setLoading(false);
      if (!r.ok) {
        setError(r.error || "Could not read readiness evidence.");
        return;
      }
      setError("");
      setData(r as ProjectReadiness);
    });
    return () => {
      live = false;
    };
  }, [projectId]);

  return (
    <section aria-label="Readiness evidence" className="card-stock flex flex-col gap-2 p-4" data-ship-readiness-evidence>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-heading text-ui font-medium text-ink">Readiness evidence</h3>
        {data && (
          <Pill
            className={
              data.ready_to_publish
                ? "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg"
                : "bg-pill-warn-bg px-2 py-0.5 text-xs text-pill-warn-fg"
            }
            data-ship-readiness-verdict
          >
            {data.ready_to_publish ? "Ready" : "Not ready"}
            <span className="font-mono">{data.score_pct}%</span>
          </Pill>
        )}
      </div>
      {loading && <p className="text-sm text-ink-2">Reading verdicts…</p>}
      {error && (
        <p role="alert" className="rounded-sm bg-pill-pro-bg px-3 py-2 text-sm text-pill-pro-fg">
          {error}
        </p>
      )}
      {data && (
        <>
          <ul className="flex flex-col gap-1" data-ship-readiness-checks>
            {(data.checks ?? []).map((check) => (
              <li key={check.id} className="flex flex-wrap items-baseline gap-2 text-sm">
                <span className={check.ok ? "text-pill-active-fg" : "text-pill-warn-fg"}>
                  {check.ok ? "Pass" : "Blocker"}
                </span>
                <span className="text-ink">{check.label}</span>
                <span className="text-xs text-ink-3">{check.detail}</span>
              </li>
            ))}
          </ul>
          {(data.blockers?.length ?? 0) > 0 && (
            <ul className="flex flex-col gap-1" data-ship-readiness-blockers>
              {data.blockers!.map((blocker) => (
                <li key={blocker.id} className="text-sm text-pill-warn-fg">
                  {blocker.label} — {blocker.detail}
                </li>
              ))}
            </ul>
          )}
          {data.playtest_summary && (
            <p className="text-xs text-ink-2" data-ship-readiness-telemetry>
              Telemetry: {data.playtest_summary.verification_tier ?? "unverified"} · move{" "}
              {data.playtest_summary.move} · act {data.playtest_summary.act} · hud{" "}
              {data.playtest_summary.hud}
            </p>
          )}
        </>
      )}
    </section>
  );
}
