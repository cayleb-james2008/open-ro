import { useCallback, useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import { Box, Eye, ExternalLink, Image as ImageIcon, Package, Plus, Search, Shapes, ShieldCheck, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";
import { SegmentedControl, SegmentedControlItem } from "@/components/ui/segmented-control";
import { call, prettyBytes, projUrl } from "./ship/api";

export type LibrarySourceFilter = "all" | "local" | "polyfork" | "creator_store" | "icons" | "cc0_packs";

export type LibraryItem = {
  id: string;
  source: string;
  title: string;
  kind?: string;
  license?: string;
  attribution?: string;
  free?: boolean;
  triangles?: number;
  bytes?: number;
  kit?: string;
  has_rig?: boolean;
  has_ik?: boolean;
  has_vfx?: boolean;
  has_scripts?: boolean;
  script_count?: number;
  vote_pct?: number;
  preview_url?: string | null;
  page_url?: string | null;
  url?: string | null;
  path?: string | null;
  glyph?: string | null;
  palette_name?: string | null;
  palette?: string[];
  stud_bounds?: number[] | null;
  tags?: string[];
  summary?: string;
  safe_note?: string;
  asset_count?: number;
};

type PacksSummary = {
  local_count?: number;
  polyfork_models?: number;
  polyfork_kits?: number;
  glossy_icons?: number;
  cc0_pack_count?: number;
  cc0_asset_count?: number;
};

function resolvePreviewSrc(projectId: string | null, item: LibraryItem): string | null {
  const raw = item.preview_url;
  if (!raw) return null;
  if (raw.startsWith("https://")) return raw;
  if (projectId && raw.startsWith("preview?path=")) {
    return projUrl(projectId, `/${raw}`);
  }
  return null;
}

export function FreeAssetLibrary({
  projectId,
  onImported,
  onAskSwarm,
}: {
  projectId: string | null;
  onImported: () => void;
  onAskSwarm: (prompt: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [sourceFilter, setSourceFilter] = useState<LibrarySourceFilter>("all");
  const [items, setItems] = useState<LibraryItem[]>([]);
  const [warnings, setWarnings] = useState<Array<{ source: string; warning: string }>>([]);
  const [packs, setPacks] = useState<PacksSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [brokenThumbs, setBrokenThumbs] = useState<Record<string, boolean>>({});
  const [inspected, setInspected] = useState<LibraryItem | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pressedOutsideRef = useRef(false);
  const inspectTitleId = useId();

  const loadPacks = useCallback(async () => {
    if (!projectId) return;
    const r = await call<PacksSummary>(projUrl(projectId, "/library/packs"));
    if (r.ok) setPacks(r);
  }, [projectId]);

  const runSearch = useCallback(
    async (qText: string, src: LibrarySourceFilter) => {
      if (!projectId) return;
      setLoading(true);
      setBrokenThumbs({});
      try {
        const sources =
          src === "all"
            ? ["local", "polyfork", "creator_store", "icons", "cc0_packs"]
            : [src];
        const r = await call<{
          items?: LibraryItem[];
          warnings?: Array<{ source: string; warning: string }>;
        }>(projUrl(projectId, "/library/search"), {
          query: qText.trim(),
          sources,
          limit: 18,
        });
        if (!r.ok) {
          toast.error(r.error || "Library search failed.");
          return;
        }
        setItems(Array.isArray(r.items) ? r.items : []);
        setWarnings(Array.isArray(r.warnings) ? r.warnings : []);
      } finally {
        setLoading(false);
      }
    },
    [projectId],
  );

  useEffect(() => {
    if (!projectId) {
      setItems([]);
      setPacks(null);
      return;
    }
    void loadPacks();
    void runSearch("", sourceFilter);
  }, [projectId, loadPacks, runSearch, sourceFilter]);

  const onSubmitSearch = (e: FormEvent) => {
    e.preventDefault();
    void runSearch(query, sourceFilter);
  };

  const handleImport = async (item: LibraryItem) => {
    if (!projectId || busyId) return;
    if (item.source === "cc0_packs") {
      onAskSwarm(
        `Source assets from free ${item.license || "CC0"} pack "${item.title}" (${item.url || ""}) or find matching Polyfork/Creator Store models for this game.`,
      );
      return;
    }
    setBusyId(`${item.source}:${item.id}`);
    try {
      const payload: Record<string, unknown> = {
        source: item.source,
        asset_id: item.id,
        name: item.title,
      };
      if (item.source === "icons") {
        payload.glyph = item.glyph || "star";
        payload.palette = item.palette_name || "gold";
      }
      if (item.source === "creator_store") {
        payload.strip_scripts = true;
      }
      const r = await call<{
        status?: string;
        mesh_path?: string;
        path?: string;
        note?: string;
      }>(projUrl(projectId, "/library/import"), payload);
      if (!r.ok) {
        toast.error(r.error || `Could not add ${item.title}.`);
        return;
      }
      if (r.status === "queued_for_studio") {
        toast.success(`Queued ${item.title} (scripts stripped) — connect Studio plugin or copy Luau snippet.`);
      } else {
        toast.success(`Added ${item.title} (${r.mesh_path || r.path || "ready"})`);
      }
      onImported();
    } finally {
      setBusyId(null);
    }
  };

  const openInspect = (item: LibraryItem) => {
    setInspected(item);
    const dlg = dialogRef.current;
    if (dlg && !dlg.open) {
      dlg.showModal();
    }
  };

  const closeInspect = () => {
    const dlg = dialogRef.current;
    if (dlg?.open) dlg.close();
  };

  const summaryLine = useMemo(() => {
    if (!packs) return "Free Polyfork CC BY 4.0 kits, Roblox Creator Store models, glossy UI icons & CC0 packs";
    const totalApprox =
      (packs.local_count ?? 0) +
      (packs.polyfork_models ?? 0) +
      (packs.glossy_icons ?? 0) +
      (packs.cc0_asset_count ?? 0);
    return `${totalApprox.toLocaleString()} indexed free assets + live Roblox Creator Store · ${packs.local_count ?? 0} local`;
  }, [packs]);

  if (!projectId) {
    return (
      <div className="rounded-card border border-hairline bg-board/50 px-4 py-6 text-center text-sm text-ink-2">
        Open or create a project to browse and import free 3D kits, Roblox Creator Store models, and glossy icons.
      </div>
    );
  }

  return (
    <div data-free-library className="flex flex-col gap-2.5">
      <div className="rounded-card border border-hairline bg-surface p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <h3 className="font-heading text-ui font-medium text-ink">Free Asset Library</h3>
            <p className="text-xs text-ink-2">{summaryLine}</p>
          </div>
          <Pill className="gap-1 bg-pill-active-bg text-pill-active-fg">
            <ShieldCheck className="size-3.5" strokeWidth={1.75} aria-hidden />
            <span>Scripts stripped</span>
          </Pill>
        </div>

        <form onSubmit={onSubmitSearch} className="mt-2.5 flex flex-wrap items-center gap-1.5">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search free asset library"
            placeholder="Search sword, lucky block, water jug, coin, dragon…"
            className="h-9 min-w-0 flex-1 border-ink-3 bg-surface text-sm max-md:min-h-11"
          />
          <Button type="submit" variant="default" size="sm" loading={loading} className="gap-1.5 max-md:min-h-11">
            <Search className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Search</span>
          </Button>
        </form>

        <div className="mt-2.5 overflow-x-auto pb-0.5">
          <SegmentedControl aria-label="Filter library sources" size="sm" className="w-fit flex-none">
            {(
              [
                ["all", "All"],
                ["local", "Local"],
                ["polyfork", "Polyfork"],
                ["creator_store", "Creator Store"],
                ["icons", "Icons"],
                ["cc0_packs", "CC0 Packs"],
              ] as const
            ).map(([id, label]) => (
              <SegmentedControlItem
                key={id}
                data-checked={sourceFilter === id ? "" : undefined}
                aria-pressed={sourceFilter === id}
                onClick={() => setSourceFilter(id)}
                className="text-xs max-md:!h-11"
              >
                {label}
              </SegmentedControlItem>
            ))}
          </SegmentedControl>
        </div>
      </div>

      {warnings.length > 0 && (
        <div className="rounded-card border border-hairline bg-board px-3 py-2 text-xs text-ink-2">
          {warnings.map((w) => `${w.source}: ${w.warning}`).join(" · ")}
        </div>
      )}

      {!loading && items.length === 0 ? (
        <div className="rounded-card border border-hairline bg-board/50 px-4 py-6 text-center text-sm text-ink-2">
          No matching assets found. Try another keyword or switch sources.
        </div>
      ) : (
        <ul className="grid grid-cols-1 gap-2.5 sm:grid-cols-2" aria-label="Free library results">
          {items.map((item, idx) => {
            const key = `${item.source}:${item.id}`;
            const thumb = !brokenThumbs[key] ? resolvePreviewSrc(projectId, item) : null;
            const isBusy = busyId === key;
            const boundsText =
              Array.isArray(item.stud_bounds) && item.stud_bounds.length === 3
                ? `${item.stud_bounds[0]}×${item.stud_bounds[1]}×${item.stud_bounds[2]} st`
                : null;
            return (
              <li
                key={key}
                data-library-card={key}
                className="flex flex-col justify-between gap-2 rounded-card border border-hairline bg-surface p-2.5"
              >
                <div className="flex items-start gap-2.5">
                  <div className="flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-sm border border-hairline bg-board">
                    {thumb ? (
                      <img
                        src={thumb}
                        alt={item.title}
                        loading={idx === 0 ? undefined : "lazy"}
                        onError={() => setBrokenThumbs((prev) => ({ ...prev, [key]: true }))}
                        className="h-full w-full object-contain"
                      />
                    ) : item.source === "icons" ? (
                      <Shapes className="size-6 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                    ) : item.source === "cc0_packs" ? (
                      <Package className="size-6 text-icon" strokeWidth={1.5} aria-hidden />
                    ) : item.kind === "ui" ? (
                      <ImageIcon className="size-6 text-icon" strokeWidth={1.5} aria-hidden />
                    ) : (
                      <Box className="size-6 text-icon" strokeWidth={1.5} aria-hidden />
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <Pill className="bg-pill-inactive-bg text-pill-inactive-fg">
                        {item.license || item.source}
                      </Pill>
                      {typeof item.triangles === "number" && item.triangles > 0 ? (
                        <span className="font-mono text-xs text-ink-3 tabular-nums">
                          {item.triangles.toLocaleString()} tris
                        </span>
                      ) : typeof item.bytes === "number" && item.bytes > 0 ? (
                        <span className="font-mono text-xs text-ink-3 tabular-nums">
                          {prettyBytes(item.bytes)}
                        </span>
                      ) : typeof item.asset_count === "number" ? (
                        <span className="font-mono text-xs text-ink-3 tabular-nums">
                          {item.asset_count} items
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1 truncate text-sm font-medium text-ink" title={item.title}>
                      {item.title}
                    </p>
                    <p className="truncate text-xs text-ink-2">
                      {item.attribution || item.source}
                      {boundsText ? ` · ${boundsText}` : ""}
                    </p>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      {item.has_rig && <Pill className="bg-pill-active-bg text-pill-active-fg">Rigged</Pill>}
                      {item.has_vfx && <Pill className="bg-pill-warn-bg text-pill-warn-fg">VFX</Pill>}
                      {typeof item.script_count === "number" && item.script_count > 0 && (
                        <span className="text-xs text-ink-3">
                          {item.script_count} script{item.script_count === 1 ? "" : "s"} stripped
                        </span>
                      )}
                      {Array.isArray(item.palette) && item.palette.length > 0 && (
                        <span className="inline-flex items-center gap-1" aria-label="Color palette">
                          {item.palette.slice(0, 4).map((hex) => (
                            <span
                              key={hex}
                              className="inline-block size-3 shrink-0 rounded-[3px] border border-hairline"
                              style={{ backgroundColor: hex }}
                              title={hex}
                            />
                          ))}
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5 border-t border-hairline pt-2">
                  <Button
                    type="button"
                    variant="default"
                    size="xs"
                    loading={isBusy}
                    onClick={() => void handleImport(item)}
                    className="gap-1 max-md:min-h-11"
                  >
                    <Plus className="size-3.5" strokeWidth={1.75} aria-hidden />
                    <span>{item.source === "cc0_packs" ? "Ask the team to source" : "Add to project"}</span>
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    onClick={() => openInspect(item)}
                    className="ms-auto gap-1 bg-surface max-md:min-h-11"
                  >
                    <Eye className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Inspect</span>
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <dialog
        ref={dialogRef}
        aria-labelledby={inspectTitleId}
        onClose={() => setInspected(null)}
        onPointerDown={(e) => {
          const dlg = dialogRef.current;
          if (!dlg) return;
          const r = dlg.getBoundingClientRect();
          pressedOutsideRef.current =
            e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
        }}
        onPointerUp={(e) => {
          const dlg = dialogRef.current;
          if (!dlg || !pressedOutsideRef.current) return;
          const r = dlg.getBoundingClientRect();
          const outside =
            e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
          if (outside) dlg.close();
        }}
        className="m-auto w-[min(92vw,32rem)] rounded-card border border-hairline bg-surface p-4 text-ink shadow-[var(--elev-floating)]"
      >
        {inspected && (
          <div className="flex flex-col gap-3">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <h1 id={inspectTitleId} className="font-heading text-base font-medium text-ink">
                  {inspected.title}
                </h1>
                <p className="text-xs text-ink-2">
                  {inspected.attribution || inspected.source} · {inspected.license || "Free"}
                </p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Close asset details"
                onClick={closeInspect}
              >
                <X className="size-4" strokeWidth={1.75} aria-hidden />
              </Button>
            </div>

            {resolvePreviewSrc(projectId, inspected) && (
              <div className="flex h-44 items-center justify-center overflow-hidden rounded-sm border border-hairline bg-board p-2">
                <img
                  src={resolvePreviewSrc(projectId, inspected) || ""}
                  alt={inspected.title}
                  className="h-full w-full object-contain"
                />
              </div>
            )}

            {inspected.summary && <p className="text-sm text-ink-2">{inspected.summary}</p>}
            {inspected.safe_note && (
              <p className="rounded-md border border-hairline bg-board px-2.5 py-1.5 text-xs text-ink-2">
                {inspected.safe_note}
              </p>
            )}

            {Array.isArray(inspected.tags) && inspected.tags.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {inspected.tags.map((t) => (
                  <Pill key={t} className="bg-pill-inactive-bg text-pill-inactive-fg">
                    {t}
                  </Pill>
                ))}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-hairline pt-2.5">
              {(inspected.page_url || inspected.url) && (
                <a
                  href={(inspected.page_url || inspected.url) ?? "#"}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-hairline bg-surface px-3 text-xs font-medium text-ink hover:bg-board"
                >
                  <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden />
                  <span>Open source page</span>
                </a>
              )}
              <Button
                type="button"
                variant="default"
                size="sm"
                onClick={() => {
                  const target = inspected;
                  closeInspect();
                  void handleImport(target);
                }}
                className="gap-1.5 max-md:min-h-11"
              >
                <Plus className="size-3.5" strokeWidth={1.75} aria-hidden />
                <span>Add to project</span>
              </Button>
            </div>
          </div>
        )}
      </dialog>
    </div>
  );
}
