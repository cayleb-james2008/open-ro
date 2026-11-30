import { useId } from "react";

export type BlueprintComponent = {
  id: string;
  kind: string;
  parameters?: Record<string, string | number | boolean>;
  luau_spec?: string;
  new_ip?: boolean;
};

export type ComponentBlueprint = {
  schema?: string;
  source?: string;
  provenance?: {
    method?: string;
    ripped_assets?: number;
    ripped_code?: number;
    notes?: string;
  };
  core_loops?: readonly string[];
  state_machines?: readonly string[];
  ui_taxonomy?: readonly string[];
  motion_vfx?: readonly string[];
  economy_curves?: readonly string[];
  components?: readonly BlueprintComponent[];
};

export type ReferenceBlueprintPanelProps = {
  /** Already-generated data. This view never fetches or generates anything. */
  blueprint?: ComponentBlueprint | null;
};

const FAMILY_LABELS = [
  ["core_loops", "Core loops"],
  ["state_machines", "States"],
  ["ui_taxonomy", "Screens"],
  ["motion_vfx", "Motion and effects"],
  ["economy_curves", "Economy"],
] as const;

function methodLabel(method: string | undefined): string {
  return method === "clean_room_observation" ? "Observed behavior" : (method ?? "Not reported");
}

function parameterText(parameters: Record<string, string | number | boolean> | undefined): string {
  if (!parameters) return "No parameters";
  const entries = Object.entries(parameters);
  if (!entries.length) return "No parameters";
  return entries.map(([key, value]) => key + ": " + String(value)).join(", ");
}

/** Props-only summary of an original component blueprint. No API calls. */
export function ReferenceBlueprintPanel({ blueprint = null }: ReferenceBlueprintPanelProps) {
  const titleId = useId() + "-blueprint-title";
  const components = blueprint?.components ?? [];
  const provenance = blueprint?.provenance;
  const families = FAMILY_LABELS.map(([key, label]) => ({
    key,
    label,
    count: blueprint?.[key]?.length ?? 0,
  })).filter((family) => family.count > 0);

  return (
    <article
      data-blueprint-panel
      aria-labelledby={titleId}
      className="card-stock @container flex min-w-0 flex-col gap-3 p-3"
    >
      <h2 id={titleId} className="font-heading text-ui font-medium text-ink">
        Component blueprint
      </h2>

      {!blueprint ? (
        <p className="text-xs leading-4 text-ink-3">
          No blueprint yet. Observe a reference game to see original component specs here.
        </p>
      ) : (
        <>
          <dl className="grid min-w-0 gap-x-4 gap-y-2 @min-[520px]:grid-cols-2">
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Source</dt>
              <dd className="min-w-0 break-all font-mono text-sm tabular-nums text-ink">
                {blueprint.source ?? "Not reported"}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Method</dt>
              <dd className="min-w-0 break-words text-sm text-ink">{methodLabel(provenance?.method)}</dd>
            </div>
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Copied assets</dt>
              <dd className="text-sm tabular-nums text-ink">{provenance?.ripped_assets ?? 0}</dd>
            </div>
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Copied code</dt>
              <dd className="text-sm tabular-nums text-ink">{provenance?.ripped_code ?? 0}</dd>
            </div>
          </dl>

          {provenance?.notes ? (
            <p className="min-w-0 break-words text-xs leading-4 text-ink-2">{provenance.notes}</p>
          ) : null}

          {families.length ? (
            <p className="text-xs leading-4 text-ink-3">
              {families.map((family) => family.count + " " + family.label.toLowerCase()).join(" · ")}
            </p>
          ) : null}

          <div className="min-w-0 border-t border-hairline pt-3">
            <h3 className="text-xs font-medium text-ink-2">Components</h3>
            {components.length ? (
              <ul aria-label="Blueprint components" className="mt-2 flex min-w-0 flex-col gap-2">
                {components.map((component) => (
                  <li
                    key={component.id}
                    data-blueprint-component
                    className="flex min-w-0 flex-col gap-1 rounded-md border border-hairline p-2"
                  >
                    <p className="min-w-0 break-words text-sm font-medium text-ink">
                      {component.kind} <span className="font-mono text-xs text-ink-3">({component.id})</span>
                    </p>
                    <p className="min-w-0 break-words text-xs leading-4 text-ink-3">
                      {parameterText(component.parameters)}
                    </p>
                    {component.luau_spec ? (
                      <details className="min-w-0">
                        <summary className="min-h-11 cursor-pointer text-xs text-ink-2">
                          View component spec
                        </summary>
                        <pre className="mt-1 max-h-64 min-w-0 overflow-auto rounded bg-surface p-2 text-xs leading-4 text-ink">
                          <code>{component.luau_spec}</code>
                        </pre>
                      </details>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-xs leading-4 text-ink-3">No components in this blueprint.</p>
            )}
          </div>
        </>
      )}
    </article>
  );
}
