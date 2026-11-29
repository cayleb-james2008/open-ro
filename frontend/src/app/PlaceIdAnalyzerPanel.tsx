import { useId, useState, type ChangeEvent, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";

export type PlaceResolution = {
  placeId: string;
  universeId: string | null;
  name: string;
  creator?: string | null;
  genre?: string | null;
};

export type TasteBlueprintSummary = {
  headline: string;
  signals: readonly string[];
  confidence?: "low" | "medium" | "high";
};

export type ReferenceThumbnail = {
  path: string;
  label?: string;
};

export type PlaceIdAnalyzerPanelProps = {
  /** Already-resolved data. This component never fetches. */
  resolution?: PlaceResolution | null;
  blueprint?: TasteBlueprintSummary | null;
  thumbnails?: readonly ReferenceThumbnail[];
  /** Resolution error supplied by the owner; shown only after it exists. */
  error?: string | null;
  busy?: boolean;
  onAnalyze?: (rawValue: string) => void;
};

function extractPlaceId(raw: string): string | null {
  const value = raw.trim();
  if (/^\d{6,15}$/.test(value)) return value;
  const fromUrl = value.match(/(?:place|games?)\/(\d{6,15})(?:[/?#]|$)/i)
    ?? value.match(/\/(\d{6,15})(?:[/?#]|$)/);
  return fromUrl?.[1] ?? null;
}

/** Props-driven Place ID / Roblox URL analyzer view with plain empty and error states. */
export function PlaceIdAnalyzerPanel({
  resolution = null,
  blueprint = null,
  thumbnails = [],
  error = null,
  busy = false,
  onAnalyze,
}: PlaceIdAnalyzerPanelProps) {
  const baseId = useId();
  const [raw, setRaw] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const inputId = baseId + "-place";
  const helpId = baseId + "-help";
  const errorId = baseId + "-error";
  const shownError = localError ?? error;

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const placeId = extractPlaceId(raw);
    if (!placeId) {
      setLocalError("Use a Roblox game link or a numeric Place ID, then try again.");
      return;
    }
    setLocalError(null);
    onAnalyze?.(placeId);
  };

  return (
    <section
      data-testid="v148-place-id-analyzer"
      data-v148="place-id-analyzer"
      aria-labelledby={baseId + "-title"}
      className="card-stock @container flex min-w-0 flex-col gap-3 p-3"
    >
      <div>
        <h2 id={baseId + "-title"} className="font-heading text-ui font-medium text-ink">
          Find a game
        </h2>
        <p className="mt-1 text-xs leading-4 text-ink-3">
          Paste a Roblox game link or just its Place ID. Details come from the data provided to this view.
        </p>
      </div>

      <form onSubmit={submit} aria-labelledby={baseId + "-title"} className="flex min-w-0 flex-col gap-2">
        <label htmlFor={inputId} className="text-xs font-medium text-ink-2">
          Roblox game link or Place ID
        </label>
        <div className="flex min-w-0 flex-wrap gap-2">
          <Input
            id={inputId}
            name="place"
            value={raw}
            onChange={(event: ChangeEvent<HTMLInputElement>) => {
              setRaw(event.target.value);
              if (localError) setLocalError(null);
            }}
            inputMode="url"
            autoComplete="off"
            autoCorrect="off"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="https://roblox.com/games/12345678 or 12345678"
            aria-describedby={shownError ? helpId + " " + errorId : helpId}
            aria-invalid={shownError ? true : false}
            className="min-h-11 min-w-0 flex-1"
          />
          <Button type="submit" disabled={busy} className="min-h-11">
            {busy ? "Looking up…" : "Resolve place"}
          </Button>
        </div>
        <p id={helpId} className="text-xs leading-4 text-ink-3">
          Example: a games/ link or a number with 6 to 15 digits.
        </p>
        {shownError ? (
          <p id={errorId} role="alert" className="text-xs leading-4 text-destructive-foreground">
            {shownError}
          </p>
        ) : null}
      </form>

      {resolution ? (
        <div className="flex min-w-0 flex-col gap-3 border-t border-hairline pt-3">
          <dl className="grid min-w-0 gap-x-4 gap-y-2 @min-[520px]:grid-cols-2">
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Game</dt>
              <dd className="min-w-0 break-words text-sm text-ink">{resolution.name}</dd>
            </div>
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Place ID</dt>
              <dd className="min-w-0 break-all font-mono text-sm tabular-nums text-ink">{resolution.placeId}</dd>
            </div>
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Universe ID</dt>
              <dd className="min-w-0 break-all font-mono text-sm tabular-nums text-ink">
                {resolution.universeId ?? "Not reported"}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Creator</dt>
              <dd className="min-w-0 break-words text-sm text-ink">{resolution.creator || "Not reported"}</dd>
            </div>
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-2">Genre</dt>
              <dd className="min-w-0 break-words text-sm text-ink">{resolution.genre || "Not reported"}</dd>
            </div>
          </dl>

          {blueprint ? (
            <div className="min-w-0">
              <h3 className="text-xs font-medium text-ink-2">Taste blueprint</h3>
              <p className="mt-1 text-sm text-ink">{blueprint.headline}</p>
              {blueprint.confidence ? (
                <p className="mt-1 text-xs text-ink-3">Confidence: {blueprint.confidence}</p>
              ) : null}
              {blueprint.signals.length ? (
                <ul aria-label="Taste signals" className="mt-2 flex flex-wrap gap-1.5">
                  {blueprint.signals.map((signal) => (
                    <Pill key={signal} className="bg-tag-design-bg text-tag-design-fg">{signal}</Pill>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}

          <div className="min-w-0">
            <h3 className="text-xs font-medium text-ink-2">Local reference thumbnails</h3>
            {thumbnails.length ? (
              <ul aria-label="Local reference thumbnail paths" className="mt-1 flex min-w-0 flex-col gap-1">
                {thumbnails.map((thumb, index) => (
                  <li key={thumb.path + "-" + index} className="min-w-0 text-xs leading-4 text-ink-2">
                    {thumb.label ? <span className="text-ink">{thumb.label}: </span> : null}
                    <code className="break-all font-mono tabular-nums">{thumb.path}</code>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-xs leading-4 text-ink-3">No local thumbnails for this place yet.</p>
            )}
            <p className="mt-1 text-xs leading-4 text-ink-3">Paths only. Nothing is loaded from the network.</p>
          </div>
        </div>
      ) : (
        <p className="border-t border-hairline pt-3 text-xs leading-5 text-ink-3">
          No game selected yet. Resolve a place above to see its details, taste signals, and local thumbnails.
        </p>
      )}
    </section>
  );
}
