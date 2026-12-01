import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { Check, Search } from "lucide-react";

import { cn } from "@/components/ui";
import { Button } from "@/components/ui/button";

/**
 * Faithful port of Hermes Desktop's model-picker interaction model, adapted to
 * OpenRO's Sakura Slate tokens. No Hermes branding, no Hermes colors, no new
 * dependencies. Pure presentation: the caller owns the catalog and selection.
 */

export type PickerBadgeTone = "active" | "mint" | "warn" | "pro" | "neutral";
export type PickerBadge = { label: string; tone: PickerBadgeTone; title?: string };

export type PickerRow = {
  /** Stable identity, e.g. "opencode-go:hy4-flash-free" or "effort:high". */
  id: string;
  /** Display text (model id / provider label / effort label). */
  label: string;
  /** Extra fuzzy haystack (provider slug, aliases, help text). */
  searchText?: string;
  /** Small trailing meta (variant tag, count, help). */
  meta?: string;
  badge?: PickerBadge;
  disabled?: boolean;
  /** The row currently in effect — marked with a check and the primary fill. */
  current?: boolean;
};

export type PickerGroup = {
  id: string;
  heading: string;
  /** Mono subheading next to the group name, e.g. "opencode-go · 1". */
  subheading?: string;
  badge?: PickerBadge;
  /** Small note under the heading (provider description / usage line). */
  note?: string;
  rows: readonly PickerRow[];
};

export type PickerSelection = { groupId: string; rowId: string };

export type HermesModelPickerProps = {
  groups: readonly PickerGroup[];
  /** The "current:" line in the header, e.g. "hy4-flash-free · opencode-go". */
  currentLabel: string;
  title?: string;
  searchPlaceholder?: string;
  emptyText?: string;
  footerNote?: ReactNode;
  onSelect: (selection: PickerSelection) => void;
  onCancel: () => void;
};

/* -------------------------------------------------------------------------- */
/* Text helpers ported from @hermes/shared (fold is length-preserving, so      */
/* folded positions index the original label unchanged for highlighting).      */
/* -------------------------------------------------------------------------- */

function searchFold(value: string): string {
  return value.toLowerCase().replace(/[-_.]/g, " ");
}

function foldIncludes(text: string, query: string): boolean {
  const q = searchFold(query).trim();

  return q.length > 0 && searchFold(text).includes(q);
}

interface FuzzyMatch {
  score: number;
  positions: number[];
}

const WORD_BOUNDARY = /[-_/.\s]/;

function isBoundary(target: string, index: number): boolean {
  if (index === 0) return true;
  const prev = target[index - 1];
  if (WORD_BOUNDARY.test(prev)) return true;
  const cur = target[index];

  return prev === prev.toLowerCase() && cur !== cur.toLowerCase() && cur === cur.toUpperCase();
}

function fuzzyScore(target: string, query: string): FuzzyMatch | null {
  if (!query) return { score: 0, positions: [] };
  const lowerTarget = searchFold(target);
  const lowerQuery = searchFold(query);
  const positions: number[] = [];
  let score = 0;
  let prevIndex = -1;
  let searchFrom = 0;

  for (const ch of lowerQuery) {
    const idx = lowerTarget.indexOf(ch, searchFrom);
    if (idx < 0) return null;
    positions.push(idx);
    score += 1;
    if (prevIndex >= 0 && idx === prevIndex + 1) score += 5;
    else if (prevIndex >= 0) score -= Math.min(idx - prevIndex - 1, 3);
    if (isBoundary(target, idx)) score += 3;
    if (idx === 0) score += 5;
    prevIndex = idx;
    searchFrom = idx + 1;
  }

  if (positions.length && positions[0] === 0 && positions[positions.length - 1] === positions.length - 1) {
    score += 8;
  }
  if (lowerTarget === lowerQuery) score += 20;
  score -= lowerTarget.length * 0.01;

  return { score, positions };
}

function fuzzyScoreMulti(target: string, query: string): FuzzyMatch | null {
  const tokens = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!tokens.length) return { score: 0, positions: [] };
  let score = 0;
  const positionSet = new Set<number>();

  for (const token of tokens) {
    const match = fuzzyScore(target, token);
    if (!match) return null;
    score += match.score;
    for (const pos of match.positions) positionSet.add(pos);
  }

  return { score, positions: [...positionSet].sort((a, b) => a - b) };
}

function fuzzyRank<T>(items: readonly T[], query: string, toText: (item: T) => string): Array<{ item: T; positions: number[] }> {
  const trimmed = query.trim();
  if (!trimmed) return items.map((item) => ({ item, positions: [] }));
  const ranked: Array<{ item: T; positions: number[]; score: number; index: number }> = [];

  items.forEach((item, index) => {
    const match = fuzzyScoreMulti(toText(item), trimmed);
    if (match) ranked.push({ item, positions: match.positions, score: match.score, index });
  });

  ranked.sort((a, b) => b.score - a.score || a.index - b.index);

  return ranked.map(({ item, positions }) => ({ item, positions }));
}

/* -------------------------------------------------------------------------- */

const BADGE_TONE: Record<PickerBadgeTone, string> = {
  active: "bg-pill-active-bg text-pill-active-fg",
  mint: "bg-pill-active-bg text-pill-active-fg",
  warn: "bg-pill-warn-bg text-pill-warn-fg",
  pro: "bg-pill-pro-bg text-pill-pro-fg",
  neutral: "bg-board text-ink-2",
};

function PickerBadge({ badge, onCurrent }: { badge: PickerBadge; onCurrent: boolean }) {
  return (
    <span
      title={badge.title}
      className={cn(
        "inline-flex shrink-0 items-center rounded-chip px-1.5 py-0.5 text-xs font-medium normal-case tracking-normal",
        onCurrent ? "bg-surface text-blue" : BADGE_TONE[badge.tone],
      )}
    >
      {badge.label}
    </span>
  );
}

/** Highlight folded-substring matches in the original text (fold is 1:1). */
function Highlight({ text, positions }: { text: string; positions: readonly number[] }) {
  if (!positions.length) return <>{text}</>;
  const marked = new Set(positions);
  const parts: Array<{ text: string; on: boolean }> = [];

  for (let i = 0; i < text.length; i += 1) {
    const on = marked.has(i);
    const last = parts[parts.length - 1];
    if (last && last.on === on) last.text += text[i];
    else parts.push({ text: text[i], on });
  }

  return (
    <>
      {parts.map((part, i) =>
        part.on ? (
          <mark key={i} className="rounded-[2px] bg-blue-soft text-blue">
            {part.text}
          </mark>
        ) : (
          <span key={i}>{part.text}</span>
        ),
      )}
    </>
  );
}

function substringPositions(text: string, query: string): number[] {
  const q = searchFold(query).trim();
  if (!q) return [];
  const idx = searchFold(text).indexOf(q);

  return idx < 0 ? [] : Array.from({ length: q.length }, (_, i) => idx + i);
}

type VisibleRow = { group: PickerGroup; row: PickerRow; positions: number[] };

export function HermesModelPicker({
  groups,
  currentLabel,
  title = "Switch model",
  searchPlaceholder = "Filter providers and models...",
  emptyText = "No models found.",
  footerNote,
  onSelect,
  onCancel,
}: HermesModelPickerProps) {
  const [search, setSearch] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const baseId = useId();

  const q = search.trim();

  // Empty query: the caller's curated order, verbatim. A query naming a group
  // keeps that group's whole list in order; otherwise rows rank with fuzzyRank.
  const visible = useMemo<VisibleRow[]>(() => {
    if (!q) {
      return groups.flatMap((group) => group.rows.map((row) => ({ group, row, positions: [] as number[] })));
    }

    return groups.flatMap((group) => {
      const groupMatched = foldIncludes(group.heading, q) || foldIncludes(group.subheading ?? "", q);
      if (groupMatched) {
        return group.rows.map((row) => ({ group, row, positions: substringPositions(row.label, q) }));
      }

      return fuzzyRank(group.rows, q, (row) => `${row.label} ${row.searchText ?? ""}`).map(({ item, positions }) => ({
        group,
        row: item,
        positions,
      }));
    });
  }, [groups, q]);

  useEffect(() => {
    setActive(0);
  }, [q]);

  useEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-pk-row="${active}"]`);
    if (el && typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "nearest" });
  }, [active]);

  const select = useCallback(
    (entry: VisibleRow) => {
      if (entry.row.disabled) return;
      onSelect({ groupId: entry.group.id, rowId: entry.row.id });
    },
    [onSelect],
  );

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (visible.length) setActive((i) => Math.min(i + 1, visible.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      const entry = visible[active];
      if (entry) select(entry);
    } else if (event.key === "Escape") {
      event.preventDefault();
      onCancel();
    }
  };

  // One heading per group, with a flat keyboard index preserved across groups.
  const indexed = useMemo(() => visible.map((entry, index) => ({ entry, index })), [visible]);
  const grouped = useMemo(() => {
    const out: Array<{ group: PickerGroup; rows: typeof indexed }> = [];
    for (const item of indexed) {
      let bucket = out.find((b) => b.group.id === item.entry.group.id);
      if (!bucket) {
        bucket = { group: item.entry.group, rows: [] };
        out.push(bucket);
      }
      bucket.rows.push(item);
    }
    return out;
  }, [indexed]);

  return (
    <div data-testid="v148-zengo-model-picker" className="flex max-h-[min(72vh,520px)] min-w-0 flex-col overflow-hidden text-ink">
      <div className="border-b border-hairline px-4 py-3">
        <h2 id={baseId + "-title"} className="font-heading text-ui font-medium text-ink">
          {title}
        </h2>
        <p className="mt-0.5 font-mono text-xs leading-4 text-ink-3">
          current: {currentLabel}
        </p>
      </div>

      <div className="flex items-center gap-2 border-b border-hairline px-3 py-2">
        <Search className="size-4 shrink-0 text-icon" aria-hidden />
        <input
          ref={inputRef}
          autoFocus
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={searchPlaceholder}
          aria-label={searchPlaceholder}
          aria-controls={baseId + "-list"}
          className="min-w-0 flex-1 rounded-sm bg-transparent text-sm text-ink placeholder:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus"
        />
      </div>

      <div
        ref={listRef}
        id={baseId + "-list"}
        role="listbox"
        aria-labelledby={baseId + "-title"}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain py-1"
      >
        {visible.length === 0 && <div className="px-4 py-6 text-sm text-ink-3">{emptyText}</div>}
        {grouped.map(({ group, rows }) => (
          <div key={group.id}>
            <div className="flex items-center gap-2 border-b border-hairline px-3 py-1.5">
              <span className="min-w-0 truncate text-xs font-medium text-ink">{group.heading}</span>
              {group.subheading && (
                <span className="shrink-0 font-mono text-xs font-normal normal-case tracking-normal text-ink-3">
                  {group.subheading}
                </span>
              )}
              {group.badge && <PickerBadge badge={group.badge} onCurrent={false} />}
            </div>
            {group.note && (
              <div className="px-6 pb-1 pt-0.5 text-xs leading-4 text-ink-3">{group.note}</div>
            )}
            {rows.map(({ entry, index }) => {
              const isActive = index === active;
              const isCurrent = entry.row.current === true;

              return (
                <button
                  key={entry.row.id}
                  type="button"
                  role="option"
                  data-pk-id={entry.row.id}
                  aria-selected={isCurrent}
                  data-pk-row={index}
                  disabled={entry.row.disabled}
                  onMouseEnter={() => setActive(index)}
                  onFocus={() => setActive(index)}
                  onClick={() => select(entry)}
                  className={cn(
                    "flex w-full items-center gap-2 py-1.5 pl-6 pr-3 text-left font-mono text-sm text-ink",
                    "hover:bg-board focus-visible:outline-2 focus-visible:outline-focus",
                    isActive && !isCurrent && "bg-board",
                    isCurrent && "bg-blue text-blue-fg",
                    entry.row.disabled && "cursor-not-allowed opacity-50",
                  )}
                >
                  <span className="flex w-4 shrink-0 justify-center" aria-hidden>
                    {isCurrent ? <Check className="size-3.5" strokeWidth={2} /> : null}
                  </span>
                  <span className="min-w-0 flex-1 truncate">
                    <Highlight text={entry.row.label} positions={entry.positions} />
                    {entry.group.id === "effort" && (
                      <input
                        type="radio"
                        name="openro-effort"
                        aria-label={entry.row.label}
                        checked={isCurrent}
                        readOnly
                        className="sr-only"
                      />
                    )}
                  </span>
                  {entry.row.meta && (
                    <span className={cn("shrink-0 text-xs", isCurrent ? "text-blue-fg" : "text-ink-3")}>
                      {entry.row.meta}
                    </span>
                  )}
                  {entry.row.badge && <PickerBadge badge={entry.row.badge} onCurrent={isCurrent} />}
                </button>
              );
            })}
          </div>
        ))}
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-hairline bg-board px-3 py-2">
        <div data-testid="v148-connection-badge" className="min-w-0 text-xs leading-4 text-ink-3">{footerNote}</div>
        <Button size="xs" variant="outline" onClick={onCancel} className="shrink-0">
          Cancel
        </Button>
      </div>
    </div>
  );
}
