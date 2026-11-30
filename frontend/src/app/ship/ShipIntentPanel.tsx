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

/** Backend proposal reply: the single source of truth for what the agent will do. */
type ProposalReply = {
  id: string;
  title: string;
  summary: string;
  artifacts: string[];
  blockers: string[];
  evidence: string[];
};

/** Backend decide reply: fail-closed approval/rejection receipt. */
type DecisionReply = {
  status: string;
  files: string[];
  evidence: string[];
  spend_approved: boolean;
  promote_public: boolean;
};

type Proposal = ProposalReply & {
  /** The owner's original wording, kept locally so "Ask for changes" can restore it. */
  intent: string;
};

type Outcome = {
  kind: "approved" | "rejected";
  status: string;
  files: string[];
  evidence: string[];
  spendApproved: boolean;
  promotePublic: boolean;
};

/** Defensive read so a malformed reply cannot inject non-strings into the list UI. */
function asStrings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

/** The backend returns exported files as objects (path/bytes/sha256); show their paths. */
function asPaths(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const out: string[] = [];
  for (const item of value) {
    if (typeof item === "string") out.push(item);
    else if (item && typeof item === "object") {
      const rec = item as Record<string, unknown>;
      const path = rec.path ?? rec.file ?? rec.artifact;
      if (typeof path === "string") out.push(path);
    }
  }
  return out;
}

function proposalUrl(projectId: string, id: string, decision: "approve" | "reject"): string {
  return projUrl(projectId, `/ship/intents/${encodeURIComponent(id)}/${decision}`);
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
  const [busy, setBusy] = useState<"" | "compose" | "approve" | "reject">("");
  const [error, setError] = useState("");

  const pendingOwner =
    !ship.cloud?.has_key || !ship.active?.universeId || !ship.active?.placeId;

  async function compose(e?: FormEvent) {
    e?.preventDefault();
    const text = intent.trim();
    if (!text || busy) return;
    setError("");
    setOutcome(null);
    setProposal(null);
    setBusy("compose");
    const reply = await call<ProposalReply>(projUrl(projectId, "/ship/intents"), {
      intent: text,
      view,
      actor: "owner",
      at: new Date().toISOString(),
    });
    setBusy("");
    if (!reply.ok || !reply.id) {
      setError(reply.error || "The Ship service did not accept this request.");
      return;
    }
    setProposal({
      id: reply.id,
      intent: text,
      title: reply.title ?? text,
      summary: reply.summary ?? "",
      artifacts: asStrings(reply.artifacts),
      blockers: asStrings(reply.blockers),
      evidence: asStrings(reply.evidence),
    });
  }

  async function approve() {
    if (!proposal || busy) return;
    setBusy("approve");
    setError("");
    const reply = await call<DecisionReply>(proposalUrl(projectId, proposal.id, "approve"), {
      actor: "owner",
      at: new Date().toISOString(),
    });
    setBusy("");
    if (!reply.ok) {
      setError(reply.error || "The Ship service did not accept this approval.");
      return;
    }
    setOutcome({
      kind: "approved",
      status: reply.status ?? "approved",
      files: asPaths(reply.files),
      evidence: asStrings(reply.evidence),
      spendApproved: reply.spend_approved === true,
      promotePublic: reply.promote_public === true,
    });
  }

  async function reject() {
    if (!proposal || busy) return;
    setBusy("reject");
    setError("");
    const reply = await call<DecisionReply>(proposalUrl(projectId, proposal.id, "reject"), {
      actor: "owner",
      at: new Date().toISOString(),
    });
    setBusy("");
    if (!reply.ok) {
      setError(reply.error || "The Ship service did not accept this rejection.");
      return;
    }
    setOutcome({
      kind: "rejected",
      status: reply.status ?? "rejected",
      files: asPaths(reply.files),
      evidence: asStrings(reply.evidence),
      spendApproved: reply.spend_approved === true,
      promotePublic: reply.promote_public === true,
    });
    setProposal(null);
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

        <form onSubmit={(e) => void compose(e)} className="flex flex-col gap-2" data-ship-intent-form>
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
              loading={busy === "compose"}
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

      {busy === "compose" && (
        <p role="status" className="flex items-center gap-2 text-sm text-ink-2" data-ship-compose-busy>
          <Sparkles className="size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
          <span>Agent is composing a proposal…</span>
        </p>
      )}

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

          <Pill className="self-start bg-track px-2 py-0.5 font-mono text-xs text-ink-2" data-ship-proposal-id-pill>
            id {proposal.id}
          </Pill>

          <div className="flex flex-col gap-1">
            <span className="text-xs font-medium text-ink-2">Planned artifacts — local drafts only</span>
            <ul className="flex flex-col gap-1" data-ship-proposal-actions data-ship-proposal-artifacts>
              {proposal.artifacts.map((artifact) => (
                <li key={artifact} className="text-sm leading-5 text-ink">
                  <span className="mr-2 text-ink-3" aria-hidden>
                    ·
                  </span>
                  {artifact}
                </li>
              ))}
            </ul>
          </div>

          {proposal.blockers.length > 0 && (
            <div className="flex flex-col gap-1">
              <span className="text-xs font-medium text-ink-2">Blockers</span>
              <ul className="flex flex-col gap-1" data-ship-proposal-blockers>
                {proposal.blockers.map((blocker) => (
                  <li
                    key={blocker}
                    className="flex items-start gap-2 rounded-sm bg-pill-warn-bg px-2 py-1 text-xs text-pill-warn-fg"
                  >
                    <AlertTriangle className="mt-0.5 size-3 shrink-0" strokeWidth={1.5} aria-hidden />
                    <span>{blocker}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="flex flex-col gap-1">
            <span className="text-xs font-medium text-ink-2">Evidence</span>
            <ul className="flex flex-col gap-1" data-ship-proposal-evidence>
              {proposal.evidence.map((item) => (
                <li key={item} className="text-xs leading-5 text-ink-2">
                  <span className="mr-2 text-ink-3" aria-hidden>
                    ·
                  </span>
                  {item}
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
                data-ship-approve
              >
                <Check className="size-3.5" strokeWidth={1.75} aria-hidden />
                Approve
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                loading={busy === "reject"}
                disabled={busy !== ""}
                onClick={() => void reject()}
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

/** Read-only evidence: backend decision status, exact artifact paths, receipt evidence and locked safety facts. */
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

      <p className="text-sm text-ink-2" data-ship-decision-status data-ship-dry-run-status>
        Decision status: <span className="font-mono font-medium text-ink">{outcome.status}</span>
      </p>

      <div className="flex flex-col gap-1">
        <span className="text-xs font-medium text-ink-2">Artifacts saved locally</span>
        <ul className="flex flex-col gap-1" data-ship-evidence-files data-ship-artifacts>
          {(outcome.files.length ? outcome.files : ["No files were written"]).map((path) => (
            <li
              key={path}
              className="break-all rounded-sm bg-board/40 px-2 py-1 font-mono text-xs text-ink-2"
            >
              {path}
            </li>
          ))}
        </ul>
      </div>

      <div className="flex flex-col gap-1">
        <span className="text-xs font-medium text-ink-2">Receipt evidence</span>
        <ul className="flex flex-col gap-1" data-ship-evidence-receipt>
          {outcome.evidence.map((line) => (
            <li key={line} className="text-xs leading-5 text-ink-2">
              <span className="mr-2 text-ink-3" aria-hidden>
                ·
              </span>
              {line}
            </li>
          ))}
        </ul>
      </div>

      <div className="flex flex-wrap items-center gap-1.5" data-ship-locked-facts>
        <Pill
          className="bg-tag-ops-bg px-2 py-0.5 font-mono text-xs text-tag-ops-fg"
          data-ship-lock-spend
        >
          <Lock className="size-3" strokeWidth={1.5} aria-hidden />
          spend_approved={String(outcome.spendApproved)}
        </Pill>
        <Pill
          className="bg-tag-ops-bg px-2 py-0.5 font-mono text-xs text-tag-ops-fg"
          data-ship-lock-promote
        >
          <Lock className="size-3" strokeWidth={1.5} aria-hidden />
          promote_public={String(outcome.promotePublic)}
        </Pill>
      </div>

      {outcome.kind === "rejected" && (
        <p role="status" className="text-sm text-ink-2">
          No files were written and no spend was approved. Describe a different outcome when you are ready.
        </p>
      )}

      {view !== "growth" && (
        <p className="text-xs text-ink-3">
          Visibility stays PRIVATE, for-sale stays off, spend stays off and public promotion stays disabled.
        </p>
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
