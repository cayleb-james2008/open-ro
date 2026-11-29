import { useId } from "react";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";

export type LiveOpsIntakeItem = {
  id: string;
  title: string;
  source: string;
  severity: "low" | "medium" | "high";
};

export type LiveOpsGrade = {
  id: string;
  label: string;
  state: "pending" | "graded" | "failed";
  note?: string;
};

export type LiveOpsPatchStep = {
  id: string;
  title: string;
  owner: string;
  status: "planned" | "staged" | "applied" | "skipped";
};

export type LiveOpsPublishStage = {
  id: string;
  label: string;
  status: "queued" | "staged" | "private" | "blocked";
};

export type LiveOpsRollbackEntry = {
  id: string;
  target: string;
  action: string;
  status: "ready" | "used";
};

export type LiveOpsPanelV148Props = {
  intake?: readonly LiveOpsIntakeItem[];
  grades?: readonly LiveOpsGrade[];
  patchPlan?: readonly LiveOpsPatchStep[];
  stages?: readonly LiveOpsPublishStage[];
  rollback?: readonly LiveOpsRollbackEntry[];
};

const DEFAULT_STAGES: readonly LiveOpsPublishStage[] = [
  { id: "intake", label: "Intake", status: "staged" },
  { id: "grade", label: "Grade", status: "staged" },
  { id: "patch", label: "Patch plan", status: "staged" },
  { id: "private", label: "Staged PRIVATE publish", status: "queued" },
  { id: "rollback", label: "Rollback manifest", status: "queued" },
];

/**
 * Read-only LiveOps workflow view. It renders intake, grades, a patch plan, private
 * staging and a rollback manifest. It exposes no promotion callback and never writes
 * game visibility or sale state.
 */
export function LiveOpsPanelV148({
  intake = [],
  grades = [],
  patchPlan = [],
  stages = DEFAULT_STAGES,
  rollback = [],
}: LiveOpsPanelV148Props) {
  const baseId = useId();
  const noticeId = baseId + "-promotion-notice";
  const activeIndex = Math.max(0, stages.findIndex((stage) => stage.status === "queued" || stage.status === "blocked"));

  return (
    <section
      data-testid="v148-live-ops"
      data-v148="live-ops"
      aria-labelledby={baseId + "-title"}
      className="card-stock @container flex min-w-0 flex-col gap-3 p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h2 id={baseId + "-title"} className="font-heading text-ui font-medium text-ink">
            Live operations
          </h2>
          <p className="mt-1 text-xs leading-4 text-ink-3">
            From intake to a staged private publish, with a rollback plan at every step.
          </p>
        </div>
        <Pill className="bg-tag-ops-bg text-tag-ops-fg">Private staging</Pill>
      </div>

      <ol aria-label="Live operations workflow" className="flex min-w-0 flex-col gap-1.5">
        {stages.map((stage, index) => (
          <li
            key={stage.id}
            aria-current={index === activeIndex ? "step" : undefined}
            className="flex min-w-0 flex-wrap items-center justify-between gap-2 rounded-lg border border-hairline bg-board px-2.5 py-2"
          >
            <span className="min-w-0 break-words text-sm text-ink">
              <span className="font-mono tabular-nums text-ink-3">{index + 1}.</span> {stage.label}
            </span>
            <Pill className="bg-pill-inactive-bg text-pill-inactive-fg">{stage.status}</Pill>
          </li>
        ))}
      </ol>

      <div className="grid min-w-0 gap-3 @min-[520px]:grid-cols-2">
        <div className="min-w-0">
          <h3 className="text-xs font-medium text-ink-2">Intake</h3>
          {intake.length ? (
            <ul aria-label="Live operations intake" className="mt-1 flex min-w-0 flex-col gap-1">
              {intake.map((item) => (
                <li key={item.id} className="min-w-0 text-xs leading-4 text-ink-2">
                  <span className="text-ink">{item.title}</span> from {item.source} ({item.severity})
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-xs leading-4 text-ink-3">No incoming reports.</p>
          )}
        </div>
        <div className="min-w-0">
          <h3 className="text-xs font-medium text-ink-2">Grade</h3>
          {grades.length ? (
            <ul aria-label="Live operations grades" className="mt-1 flex min-w-0 flex-col gap-1">
              {grades.map((grade) => (
                <li key={grade.id} className="min-w-0 text-xs leading-4 text-ink-2">
                  <span className="text-ink">{grade.label}</span>: {grade.state}
                  {grade.note ? " — " + grade.note : ""}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-xs leading-4 text-ink-3">Nothing graded yet.</p>
          )}
        </div>
      </div>

      <div className="min-w-0 border-t border-hairline pt-3">
        <h3 className="text-xs font-medium text-ink-2">Patch plan</h3>
        {patchPlan.length ? (
          <ul aria-label="Patch plan" className="mt-1 flex min-w-0 flex-col gap-1">
            {patchPlan.map((step) => (
              <li key={step.id} className="flex min-w-0 flex-wrap items-center justify-between gap-2 text-xs leading-4">
                <span className="min-w-0 break-words text-ink">{step.title}</span>
                <span className="text-ink-3">{step.owner} · {step.status}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-xs leading-4 text-ink-3">No patch steps planned.</p>
        )}
      </div>

      <div className="min-w-0 border-t border-hairline pt-3">
        <h3 className="text-xs font-medium text-ink-2">Rollback manifest</h3>
        {rollback.length ? (
          <ul aria-label="Rollback manifest" className="mt-1 flex min-w-0 flex-col gap-1">
            {rollback.map((entry) => (
              <li key={entry.id} className="min-w-0 text-xs leading-4 text-ink-2">
                <code className="font-mono tabular-nums">{entry.target}</code>: {entry.action} ({entry.status})
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-xs leading-4 text-ink-3">No rollback entries recorded.</p>
        )}
      </div>

      <div className="flex min-w-0 flex-wrap items-center gap-2 border-t border-hairline pt-3">
        <Button
          data-testid="v148-liveops-public-promote"
          disabled
          aria-describedby={noticeId}
          className="min-h-11"
        >
          Promote to Public
        </Button>
        <p id={noticeId} role="note" className="min-w-0 text-xs leading-4 text-ink-2">
          Private staging only — public promotion requires explicit owner approval
        </p>
      </div>
    </section>
  );
}
