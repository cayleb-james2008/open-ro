import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Check, ExternalLink, Maximize2, SlidersHorizontal, Sparkles, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";
import { DiscordSetupCard } from "./DiscordSetupCard";

export type TuningControlSpec =
  | {
      kind: "slider";
      id: string;
      label: string;
      min: number;
      max: number;
      step?: number;
      value: number;
      unit?: string;
    }
  | {
      kind: "toggle";
      id: string;
      label: string;
      value: boolean;
    }
  | {
      kind: "select";
      id: string;
      label: string;
      value: string;
      options: string[];
    };

export type TuningPanelBlock = {
  type: "tuning_panel";
  title: string;
  subtitle?: string;
  applyLabel?: string;
  controls: TuningControlSpec[];
};

export type ChoiceCardsBlock = {
  type: "choice_cards";
  title: string;
  choices: Array<{
    id: string;
    title: string;
    description?: string;
    badge?: string;
    prompt: string;
  }>;
};

export type HtmlWidgetBlock = {
  type: "html_widget";
  title?: string;
  height?: number;
  html: string;
};

export type DiscordSetupBlock = { type: "discord_setup" };

export type GenerativeUiBlock =
  | DiscordSetupBlock
  | TuningPanelBlock
  | ChoiceCardsBlock
  | HtmlWidgetBlock;

const FENCE_RE = /```openro-ui\s*([\s\S]*?)```/gi;

export function stripGenerativeUiBlocks(text: string): string {
  return String(text || "").replace(FENCE_RE, "").trim();
}

export function parseGenerativeUiBlocks(text: string): GenerativeUiBlock[] {
  const out: GenerativeUiBlock[] = [];
  const src = String(text || "");
  for (const m of src.matchAll(FENCE_RE)) {
    const raw = (m[1] || "").trim();
    if (!raw) continue;
    try {
      const parsed = JSON.parse(raw) as unknown;
      const list = Array.isArray(parsed) ? parsed : [parsed];
      for (const item of list) {
        if (!item || typeof item !== "object") continue;
        const kind = (item as { type?: unknown }).type;
        if (
          kind === "tuning_panel" ||
          kind === "choice_cards" ||
          kind === "html_widget" ||
          kind === "discord_setup"
        ) {
          out.push(item as GenerativeUiBlock);
        }
      }
    } catch {
      // Ignore malformed block cleanly
    }
  }
  return out;
}

function TuningPanelCard({
  block,
  onAction,
}: {
  block: TuningPanelBlock;
  onAction?: (prompt: string) => void;
}) {
  const [values, setValues] = useState<Record<string, number | boolean | string>>(() => {
    const init: Record<string, number | boolean | string> = {};
    for (const c of block.controls) init[c.id] = c.value;
    return init;
  });

  return (
    <div className="flex flex-col gap-2.5 rounded-card border border-hairline bg-surface p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <SlidersHorizontal className="size-3.5 text-blue" strokeWidth={1.5} aria-hidden />
            <span className="truncate text-sm font-medium text-ink">{block.title}</span>
          </div>
          {block.subtitle && <p className="text-xs text-ink-2">{block.subtitle}</p>}
        </div>
      </div>

      <div className="grid gap-2">
        {block.controls.map((c) => {
          const cur = values[c.id];
          if (c.kind === "slider") {
            return (
              <label key={c.id} className="flex flex-col gap-1 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-ink-2">{c.label}</span>
                  <span className="font-mono tabular-nums text-ink">
                    {String(cur)}
                    {c.unit ? ` ${c.unit}` : ""}
                  </span>
                </div>
                <input
                  type="range"
                  min={c.min}
                  max={c.max}
                  step={c.step ?? 1}
                  value={Number(cur)}
                  onChange={(e) => setValues((v) => ({ ...v, [c.id]: Number(e.target.value) }))}
                  className="accent-blue"
                />
              </label>
            );
          }
          if (c.kind === "toggle") {
            const on = Boolean(cur);
            return (
              <div key={c.id} className="flex items-center justify-between text-xs">
                <span className="text-ink-2">{c.label}</span>
                <Button
                  type="button"
                  variant={on ? "default" : "outline"}
                  size="xs"
                  onClick={() => setValues((v) => ({ ...v, [c.id]: !on }))}
                  className="min-w-14"
                >
                  {on ? "On" : "Off"}
                </Button>
              </div>
            );
          }
          return (
            <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="text-ink-2">{c.label}</span>
              <div className="flex flex-wrap gap-1">
                {c.options.map((opt) => (
                  <Button
                    key={opt}
                    type="button"
                    variant={cur === opt ? "default" : "outline"}
                    size="xs"
                    onClick={() => setValues((v) => ({ ...v, [c.id]: opt }))}
                  >
                    {opt}
                  </Button>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {onAction && (
        <Button
          type="button"
          variant="default"
          size="xs"
          className="w-fit gap-1"
          onClick={() =>
            onAction(`Apply these settings for ${block.title}: ${JSON.stringify(values)}`)
          }
        >
          <Check className="size-3" strokeWidth={1.5} aria-hidden />
          <span>{block.applyLabel || "Apply Changes"}</span>
        </Button>
      )}
    </div>
  );
}

function ChoiceCardsRow({
  block,
  onAction,
}: {
  block: ChoiceCardsBlock;
  onAction?: (prompt: string) => void;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-card border border-hairline bg-surface p-3">
      <div className="text-xs font-medium text-ink-2">{block.title}</div>
      <div className="grid gap-2 sm:grid-cols-2">
        {block.choices.map((ch) => (
          <button
            key={ch.id}
            type="button"
            onClick={() => onAction?.(ch.prompt)}
            className="flex cursor-pointer flex-col items-start gap-1 rounded-lg border border-hairline bg-board p-2.5 text-left transition hover:border-blue hover:bg-surface"
          >
            <div className="flex w-full items-center justify-between gap-2">
              <span className="text-xs font-medium text-ink">{ch.title}</span>
              {ch.badge && (
                <Pill className="bg-surface px-1.5 py-0 text-[11px] text-blue">{ch.badge}</Pill>
              )}
            </div>
            {ch.description && <p className="text-xs text-ink-2">{ch.description}</p>}
          </button>
        ))}
      </div>
    </div>
  );
}

function SandboxedHtmlWidget({
  block,
  onAction,
}: {
  block: HtmlWidgetBlock;
  onAction?: (prompt: string) => void;
}) {
  const widgetId = useId();
  const [height, setHeight] = useState(() => Math.min(480, Math.max(140, block.height ?? 260)));

  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (!e.data || typeof e.data !== "object") return;
      const msg = e.data as { kind?: string; widgetId?: string; height?: number; prompt?: string };
      if (msg.widgetId !== widgetId) return;
      if (msg.kind === "openro:widget-height" && typeof msg.height === "number") {
        setHeight(Math.min(540, Math.max(120, Math.round(msg.height))));
      } else if (msg.kind === "openro:action" && typeof msg.prompt === "string" && onAction) {
        onAction(msg.prompt);
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [widgetId, onAction]);

  const srcDoc = useMemo(() => {
    const cs = typeof window !== "undefined" ? getComputedStyle(document.documentElement) : null;
    const tok = (name: string, fallback: string) => cs?.getPropertyValue(name).trim() || fallback;
    const varsCss = `
      :root {
        --background: ${tok("--canvas", "#0f1117")};
        --card: ${tok("--surface", "#161922")};
        --foreground: ${tok("--ink", "#f1f3f9")};
        --muted-foreground: ${tok("--ink-2", "#9aa3b5")};
        --primary: ${tok("--blue", "#3b82f6")};
        --border: ${tok("--hairline", "#2a2f3d")};
        --card-border: ${tok("--hairline", "#2a2f3d")};
      }
    `;
    const bridge = `
      <script>
        (function(){
          const WIDGET_ID = ${JSON.stringify(widgetId)};
          window.openroAction = function(prompt) {
            window.parent.postMessage({ kind: 'openro:action', widgetId: WIDGET_ID, prompt: String(prompt || '') }, '*');
          };
          const notify = () => {
            const h = Math.max(document.documentElement.scrollHeight, document.body.scrollHeight);
            window.parent.postMessage({ kind: 'openro:widget-height', widgetId: WIDGET_ID, height: h }, '*');
          };
          window.addEventListener('load', notify);
          new ResizeObserver(notify).observe(document.body);
        })();
      <\/script>
    `;
    return `<!doctype html><html><head><meta charset="utf-8"><style>${varsCss}html,body{margin:0;padding:8px;background:var(--background);color:var(--foreground);font:13px/1.45 system-ui,-apple-system,sans-serif;}</style></head><body>${block.html}${bridge}</body></html>`;
  }, [block.html, widgetId]);

  return (
    <div className="overflow-hidden rounded-card border border-hairline bg-surface">
      {block.title && (
        <div className="flex items-center justify-between border-b border-hairline px-3 py-1.5 text-xs font-medium text-ink-2">
          <span>{block.title}</span>
          <ExternalLink className="size-3 text-ink-3" strokeWidth={1.5} aria-hidden />
        </div>
      )}
      <iframe
        title={block.title || "Interactive OpenRO Widget"}
        sandbox="allow-scripts"
        srcDoc={srcDoc}
        style={{ height }}
        className="w-full border-0 bg-canvas"
      />
    </div>
  );
}

export function GenerativeUiRenderer({
  text,
  blocks: directBlocks,
  onAction,
}: {
  text?: string;
  blocks?: GenerativeUiBlock[];
  onAction?: (prompt: string) => void;
}) {
  const blocks = useMemo(() => {
    const parsed = text ? parseGenerativeUiBlocks(text) : [];
    return directBlocks && directBlocks.length > 0 ? [...directBlocks, ...parsed] : parsed;
  }, [text, directBlocks]);

  if (blocks.length === 0) return null;

  return (
    <div className="flex flex-col gap-2" data-generative-ui>
      {blocks.map((block, idx) => {
        if (block.type === "discord_setup") return <DiscordSetupCard key={`discord-${idx}`} />;
        if (block.type === "tuning_panel") {
          return <TuningPanelCard key={`${block.title}-${idx}`} block={block} onAction={onAction} />;
        }
        if (block.type === "choice_cards") {
          return <ChoiceCardsRow key={`${block.title}-${idx}`} block={block} onAction={onAction} />;
        }
        return <SandboxedHtmlWidget key={`widget-${idx}`} block={block} onAction={onAction} />;
      })}
    </div>
  );
}
