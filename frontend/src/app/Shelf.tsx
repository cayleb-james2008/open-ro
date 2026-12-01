import { memo, useEffect, useMemo, useState } from "react";
import * as Popover from "@radix-ui/react-popover";
import { toast } from "sonner";
import {
  Archive,
  AtSign,
  Box,
  Check,
  ChevronDown,
  Copy,
  FileCode,
  FileDiff,
  FolderTree,
  FolderUp,
  Layers,
  Monitor,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
  User,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { SlidingNumber } from "@/components/ui/sliding-number";
import { Pill, PillIndicator, PillStatus } from "@/components/kibo-ui/pill";
import type { PartPreset, Place, PlaceDiff, PlaceInstance, WorkspaceMode } from "./data";
import { analyzePlaceLuau, type LuauDiagnostic } from "./luauAudit";
import type { WorkspaceMeshEntry, WorkspaceScriptEntry } from "./ship/api";

type KindInfo = { label: string; service: string; Icon: typeof FileCode; cls: string };

const SERVICE_ORDER = [
  "Workspace",
  "ServerScriptService",
  "ReplicatedStorage",
  "StarterGui",
  "StarterPlayer",
  "ServerStorage",
  "Lighting",
  "SoundService",
] as const;

const KINDS: Record<string, KindInfo> = {
  Workspace: { label: "part", service: "Workspace", Icon: Box, cls: "bg-tag-mint-bg text-tag-mint-fg" },
  ServerScriptService: { label: "server", service: "ServerScriptService", Icon: FileCode, cls: "bg-tag-sky-bg text-tag-sky-fg" },
  ReplicatedStorage: { label: "shared", service: "ReplicatedStorage", Icon: Layers, cls: "bg-tag-ops-bg text-tag-ops-fg" },
  StarterGui: { label: "gui", service: "StarterGui", Icon: Monitor, cls: "bg-tag-design-bg text-tag-design-fg" },
  StarterPlayer: { label: "player", service: "StarterPlayer", Icon: User, cls: "bg-tag-research-bg text-tag-research-fg" },
  ServerStorage: { label: "storage", service: "ServerStorage", Icon: Archive, cls: "bg-tag-neutral-bg text-tag-neutral-fg" },
  Lighting: { label: "lighting", service: "Lighting", Icon: Layers, cls: "bg-tag-dev-bg text-tag-dev-fg" },
  SoundService: { label: "audio", service: "SoundService", Icon: Layers, cls: "bg-tag-research-bg text-tag-research-fg" },
};

const FALLBACK_KIND: KindInfo = { label: "item", service: "Workspace", Icon: Box, cls: "bg-board text-ink-2" };

export type ExplorerEntry = {
  path: string;
  name: string;
  service: string;
  kind: KindInfo;
  metaChip?: string;
  isScript: boolean;
  instance?: PlaceInstance;
  diagnostics: LuauDiagnostic[];
};

function parsePath(
  path: string,
  isScript = false,
  servicePathHint?: string,
): { name: string; service: string; kind: KindInfo } {
  if (path === "Lighting") {
    return { name: "Lighting", service: "Lighting", kind: KINDS.Lighting };
  }
  if (path.includes("/") || /\.luau?$/i.test(path)) {
    const fileName = path.split("/").pop() || path;
    const hintedService = servicePathHint ? servicePathHint.split(".")[0] : "";
    const inferredService = hintedService && KINDS[hintedService]
      ? hintedService
      : /^src\/server\//i.test(path)
        ? "ServerScriptService"
        : /^src\/client\//i.test(path)
          ? "StarterPlayer"
          : /^src\/shared\//i.test(path)
            ? "ReplicatedStorage"
            : /^src\/(gui|ui)\//i.test(path)
              ? "StarterGui"
              : "ProjectFiles";
    const baseKind = KINDS[inferredService] ?? FALLBACK_KIND;
    return {
      name: fileName,
      service: inferredService,
      kind: isScript ? { ...baseKind, Icon: FileCode, label: "script" } : baseKind,
    };
  }
  const segs = path.split(".");
  const service = segs[0] || "Workspace";
  const rawLast = segs[segs.length - 1] || path;
  const kind = KINDS[service] ?? FALLBACK_KIND;
  if (isScript && service === "Workspace") {
    return { name: rawLast, service, kind: { ...kind, Icon: FileCode, label: "script" } };
  }
  return { name: rawLast, service, kind };
}

function projectFolderOf(path: string): string {
  const norm = path.replace(/\\/g, "/").replace(/^\/+/, "");
  const parts = norm.split("/");
  if (parts.length <= 1) return "root";
  if (parts.length === 2) return `${parts[0]}/`;
  return `${parts[0]}/${parts[1]}/`;
}

export function buildGameSummary(gameName: string, builtTitles: string[], place: Place | null | "error"): string {
  const scripts = place && place !== "error" ? Object.keys(place.scripts || {}) : [];
  const parts = place && place !== "error" ? Object.keys(place.instances || {}) : [];
  const total = scripts.length + parts.length;
  if (!builtTitles.length && total === 0) return "";
  const titlePart = builtTitles.length ? builtTitles.join(", ") : (gameName || "Custom Studio place");
  return `My Roblox game has ${titlePart}, ${total} ${total === 1 ? "piece" : "pieces"} in all (${parts.length} Workspace ${parts.length === 1 ? "part" : "parts"}, ${scripts.length} Luau ${scripts.length === 1 ? "script" : "scripts"}), built and playtested with OpenRO.`;
}

type ExplorerKindFilter = "all" | "scripts" | "parts" | "issues";

function formatPropSize(val: unknown): string | null {
  if (!Array.isArray(val) || val.length < 3) return null;
  const nums = val.slice(0, 3).map((n) => Number(n));
  if (nums.some((n) => !Number.isFinite(n))) return null;
  return nums.map((n) => (Number.isInteger(n) ? String(n) : n.toFixed(1))).join("×");
}

function formatColorHex(val: unknown): string | null {
  if (typeof val === "string" && /^#?[0-9a-f]{6}$/i.test(val.trim())) {
    const s = val.trim();
    return s.startsWith("#") ? s : `#${s}`;
  }
  if (Array.isArray(val) && val.length >= 3) {
    const rgb = val.slice(0, 3).map((n) => Number(n));
    if (rgb.some((n) => !Number.isFinite(n))) return null;
    const scale = rgb.every((n) => n >= 0 && n <= 1) ? 255 : 1;
    const hex = rgb.map((n) => Math.max(0, Math.min(255, Math.round(n * scale))).toString(16).padStart(2, "0")).join("");
    return `#${hex}`;
  }
  return null;
}

export const LeftExplorerTree = memo(function LeftExplorerTree({
  place,
  error,
  selectedPath,
  selectedScriptPath,
  contextPaths = [],
  studioSelection = [],
  buildDiff,
  serverDiagnostics,
  syncing = false,
  projectMode = false,
  projectName,
  scriptMeta,
  projectMeshes = [],
  hasLighting = false,
  onSelectPart,
  onOpenPartProps,
  onOpenScript,
  onAttachContext,
  onRefreshPlace,
  onSelectLighting,
  onSelectMesh,
  onImportModel,
  onCreateScript,
  onCreatePart,
  onDuplicatePart,
  onDeletePart,
  onAskAboutPath,
  onClearSelection,
  filter,
  onFilterChange,
}: {
  place: Place | null | "error";
  error: boolean;
  selectedPath?: string | null;
  selectedScriptPath?: string | null;
  contextPaths?: string[];
  studioSelection?: string[];
  buildDiff?: PlaceDiff | null;
  serverDiagnostics?: LuauDiagnostic[];
  syncing?: boolean;
  projectMode?: boolean;
  projectName?: string | null;
  scriptMeta?: Record<string, WorkspaceScriptEntry>;
  projectMeshes?: WorkspaceMeshEntry[];
  hasLighting?: boolean;
  onSelectPart: (path: string) => void;
  onOpenPartProps?: (path: string) => void;
  onOpenScript: (path: string) => void;
  onAttachContext: (path: string) => void;
  onRefreshPlace?: () => void;
  onSelectLighting?: () => void;
  onSelectMesh?: (mesh: WorkspaceMeshEntry) => void;
  onImportModel?: () => void;
  onCreateScript?: (name: string, target: "server" | "client" | "shared") => void;
  onCreatePart?: (preset: PartPreset) => void;
  onDuplicatePart?: (path: string) => void;
  onDeletePart?: (path: string) => void;
  onAskAboutPath?: (path: string, suggestedPrompt?: string) => void;
  onClearSelection?: () => void;
  filter?: string;
  onFilterChange?: (value: string) => void;
}) {
  const [localQuery, setLocalQuery] = useState("");
  const query = filter ?? localQuery;
  const setQuery = onFilterChange ?? setLocalQuery;
  const [treeView, setTreeView] = useState<"services" | "files">("services");
  const [kindFilter, setKindFilter] = useState<ExplorerKindFilter>("all");
  const [createOpen, setCreateOpen] = useState(false);
  const [newScriptName, setNewScriptName] = useState("");
  const [newScriptTarget, setNewScriptTarget] = useState<"server" | "client" | "shared">("server");
  const [dismissedPath, setDismissedPath] = useState<string | null>(null);
  const q = query.trim().toLowerCase();

  const inspectedPath = selectedPath || selectedScriptPath || null;
  useEffect(() => {
    setDismissedPath(null);
  }, [inspectedPath]);

  const diagnostics = useMemo(() => {
    if (!place || place === "error") return [] as LuauDiagnostic[];
    const local = analyzePlaceLuau(place);
    if (!serverDiagnostics || serverDiagnostics.length === 0) return local;
    const seen = new Set(local.map((d) => `${d.path}:${d.line}:${d.code}`));
    const merged = [...local];
    for (const sd of serverDiagnostics) {
      const k = `${sd.path}:${sd.line}:${sd.code}`;
      if (!seen.has(k)) merged.push(sd);
    }
    return merged;
  }, [place, serverDiagnostics]);

  const diagByPath = useMemo(() => {
    const m = new Map<string, LuauDiagnostic[]>();
    for (const d of diagnostics) {
      const list = m.get(d.path) || [];
      list.push(d);
      m.set(d.path, list);
    }
    return m;
  }, [diagnostics]);

  const { allEntries, groups, total, scriptCount, partCount, errCount, warnCount, issueFileCount } = useMemo(() => {
    if (!place || place === "error") {
      return {
        allEntries: [] as ExplorerEntry[],
        groups: [] as Array<{ service: string; entries: ExplorerEntry[] }>,
        total: 0,
        scriptCount: 0,
        partCount: 0,
        errCount: 0,
        warnCount: 0,
        issueFileCount: 0,
      };
    }

    const all: ExplorerEntry[] = [];
    for (const [p, inst] of Object.entries(place.instances || {})) {
      const { name, service, kind } = parsePath(p, false);
      all.push({
        path: p,
        name,
        service,
        kind,
        metaChip: inst?.class_name || "Part",
        isScript: false,
        instance: inst,
        diagnostics: diagByPath.get(p) || [],
      });
    }
    if (projectMode && hasLighting && !("Lighting" in (place.instances || {}))) {
      all.push({
        path: "Lighting",
        name: "Scene Lighting",
        service: "Lighting",
        kind: KINDS.Lighting,
        metaChip: "Scene",
        isScript: false,
        diagnostics: [],
      });
    }
    for (const [p, src] of Object.entries(place.scripts || {})) {
      const meta = scriptMeta?.[p];
      const { name, service, kind } = parsePath(p, true, meta?.service_path);
      const lineCount = meta?.lines ?? (src ? src.trim().split("\n").length : 0);
      all.push({
        path: p,
        name,
        service,
        kind,
        metaChip: `${Math.max(1, lineCount)}L`,
        isScript: true,
        diagnostics: diagByPath.get(p) || [],
      });
    }

    const filtered = all.filter((e) => {
      if (kindFilter === "scripts" && !e.isScript) return false;
      if (kindFilter === "parts" && e.isScript) return false;
      if (kindFilter === "issues" && e.diagnostics.length === 0) return false;
      if (q && !`${e.name} ${e.path} ${e.service} ${e.metaChip ?? ""}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const bucket = new Map<string, ExplorerEntry[]>();
    for (const entry of filtered) {
      const list = bucket.get(entry.service) || [];
      list.push(entry);
      bucket.set(entry.service, list);
    }

    const orderedServices = [
      ...SERVICE_ORDER.filter((s) => bucket.has(s)),
      ...[...bucket.keys()].filter((s) => !(SERVICE_ORDER as readonly string[]).includes(s)).sort(),
    ];

    const grouped = orderedServices.map((service) => ({
      service,
      entries: (bucket.get(service) || []).sort((a, b) => {
        if (a.isScript !== b.isScript) return a.isScript ? -1 : 1;
        return a.name.localeCompare(b.name);
      }),
    }));

    return {
      allEntries: all,
      groups: grouped,
      total: all.length,
      scriptCount: Object.keys(place.scripts || {}).length,
      partCount: Object.keys(place.instances || {}).length,
      errCount: diagnostics.filter((d) => d.severity === "error").length,
      warnCount: diagnostics.filter((d) => d.severity === "warning").length,
      issueFileCount: all.filter((e) => e.diagnostics.length > 0).length,
    };
  }, [diagByPath, diagnostics, hasLighting, kindFilter, place, projectMode, q, scriptMeta]);

  const activeEntry = useMemo(() => {
    if (!inspectedPath || inspectedPath === dismissedPath) return null;
    return allEntries.find((e) => e.path === inspectedPath) ?? null;
  }, [allEntries, dismissedPath, inspectedPath]);

  const fileGroups = useMemo(() => {
    if (!projectMode || !place || place === "error") return [];
    const buckets = new Map<string, Array<{ path: string; label: string; badge: string; kind: "script" | "scene" | "mesh" | "model"; mesh?: WorkspaceMeshEntry; focusPath?: string; hasIssue?: boolean }>>();
    const add = (folder: string, item: { path: string; label: string; badge: string; kind: "script" | "scene" | "mesh" | "model"; mesh?: WorkspaceMeshEntry; focusPath?: string; hasIssue?: boolean }) => {
      const list = buckets.get(folder) || [];
      list.push(item);
      buckets.set(folder, list);
    };
    if (kindFilter !== "parts") {
      for (const [relPath, src] of Object.entries(place.scripts || {})) {
        const diags = diagByPath.get(relPath) || [];
        if (kindFilter === "issues" && diags.length === 0) continue;
        const label = relPath.split("/").pop() || relPath;
        if (q && !`${relPath} ${label}`.toLowerCase().includes(q)) continue;
        const lines = scriptMeta?.[relPath]?.lines ?? (src ? src.trim().split("\n").length : 0);
        add(projectFolderOf(relPath), { path: relPath, label, badge: `${Math.max(1, lines)}L`, kind: "script", hasIssue: diags.length > 0 });
      }
    }
    if (kindFilter !== "scripts" && kindFilter !== "issues") {
      const sceneCount = Object.keys(place.instances || {}).length;
      if (!q || "scene/workspace.model.json lighting".includes(q)) {
        add("scene/", { path: "scene/workspace.model.json", label: "workspace.model.json", badge: `${sceneCount} parts`, kind: "scene" });
      }
      const modelBuckets = new Map<string, { count: number; firstPath: string }>();
      for (const [dmPath, inst] of Object.entries(place.instances || {})) {
        const sf = inst?.source_file;
        if (typeof sf === "string" && /^scene\/models\/.+\.model\.json$/i.test(sf)) {
          const cur = modelBuckets.get(sf) || { count: 0, firstPath: dmPath };
          cur.count += 1;
          modelBuckets.set(sf, cur);
        }
      }
      for (const [modelPath, info] of modelBuckets.entries()) {
        const label = modelPath.split("/").pop() || modelPath;
        if (q && !`${modelPath} ${label}`.toLowerCase().includes(q)) continue;
        add("scene/models/", {
          path: modelPath,
          label,
          badge: `${info.count} node${info.count === 1 ? "" : "s"}`,
          kind: "model",
          focusPath: info.firstPath,
        });
      }
      for (const mesh of projectMeshes) {
        const meshPath = mesh.obj_path || `assets/meshes/${mesh.name}`;
        if (q && !`${meshPath} ${mesh.name}`.toLowerCase().includes(q)) continue;
        add("assets/meshes/", {
          path: meshPath,
          label: mesh.name,
          badge: mesh.tris ? `${mesh.tris} tris` : "OBJ",
          kind: "mesh",
          mesh,
        });
      }
    }
    return [...buckets.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([folder, items]) => ({
        folder,
        items: items.sort((a, b) => a.label.localeCompare(b.label)),
      }));
  }, [diagByPath, kindFilter, place, projectMeshes, projectMode, q, scriptMeta]);

  const diffTotal = buildDiff ? buildDiff.added.length + buildDiff.modified.length + buildDiff.removed.length : 0;

  const submitNewScript = (e: React.FormEvent) => {
    e.preventDefault();
    if (!onCreateScript) return;
    onCreateScript(newScriptName || "NewScript", newScriptTarget);
    setNewScriptName("");
    setCreateOpen(false);
  };

  return (
    <section
      aria-label="Project Explorer"
      data-explorer-tree
      className="flex min-h-0 flex-1 flex-col gap-2"
    >
      {/* Count + Diagnostics Filter + Quick-Create + Sync */}
      <div className="flex items-center justify-between gap-1.5 px-0.5">
        <div className="inline-flex min-w-0 items-center gap-1.5 text-xs text-ink-2">
          <FolderTree className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
          <span className="font-mono font-medium tabular-nums text-ink">
            <SlidingNumber value={total} />
          </span>
          <span className="truncate">{total === 1 ? "item" : "items"}</span>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {scriptCount > 0 && (
            errCount > 0 || warnCount > 0 ? (
              <button
                type="button"
                aria-pressed={kindFilter === "issues"}
                onClick={() => setKindFilter((k) => (k === "issues" ? "all" : "issues"))}
                className={`inline-flex cursor-pointer items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium outline-none active:translate-y-px motion-reduce:active:translate-y-0 disabled:pointer-events-none disabled:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus ${
                  errCount > 0 ? "bg-pill-pro-bg text-pill-pro-fg" : "bg-pill-warn-bg text-pill-warn-fg"
                } ${kindFilter === "issues" ? "ring-1 ring-focus" : ""}`}
              >
                <span className="font-mono tabular-nums">{errCount > 0 ? errCount : warnCount}</span>
                <span>{errCount > 0 ? "err" : "warn"}</span>
              </button>
            ) : (
              <Pill className="bg-pill-active-bg px-1.5 py-0 text-xs text-pill-active-fg">
                <ShieldCheck className="size-3" strokeWidth={1.5} aria-hidden />
                <span>Clean</span>
              </Pill>
            )
          )}

          {(onCreateScript || onCreatePart || onImportModel) && (
            <Popover.Root open={createOpen} onOpenChange={setCreateOpen}>
              <Popover.Trigger asChild>
                <Button
                  variant="ghost"
                  size="icon-xs"
                  data-explorer-create
                  aria-label="New script or part"
                  className="size-7 text-ink-2 hover:text-ink max-md:size-11"
                >
                  <Plus className="size-3.5" strokeWidth={1.75} aria-hidden />
                </Button>
              </Popover.Trigger>
              <Popover.Portal>
                <Popover.Content sideOffset={6} align="end" className="z-50 flex w-64 flex-col gap-2.5 rounded-dialog border border-hairline bg-surface p-3 text-ink shadow-lift">
                  {onCreateScript && (
                    <form onSubmit={submitNewScript} className="flex flex-col gap-2">
                      <span className="text-xs font-medium text-ink">New Luau script</span>
                      <input
                        type="text"
                        value={newScriptName}
                        onChange={(e) => setNewScriptName(e.target.value)}
                        placeholder="CoinSpinner"
                        aria-label="New script name"
                        className="h-8 rounded-md border border-hairline bg-board/40 px-2 text-xs text-ink outline-none focus-visible:border-focus"
                      />
                      <div className="grid grid-cols-3 gap-1" role="group" aria-label="Script runtime location">
                        {(["server", "client", "shared"] as const).map((t) => (
                          <Button
                            key={t}
                            type="button"
                            size="xs"
                            variant={newScriptTarget === t ? "secondary" : "ghost"}
                            onClick={() => setNewScriptTarget(t)}
                            className="h-7 capitalize text-xs"
                          >
                            {t}
                          </Button>
                        ))}
                      </div>
                      <Button type="submit" size="xs" variant="default" className="w-full max-md:min-h-11">
                        <FileCode className="size-3.5" strokeWidth={1.5} aria-hidden />
                        Create script
                      </Button>
                    </form>
                  )}

                  {onCreatePart && (
                    <div className="flex flex-col gap-1.5 border-t border-hairline pt-2">
                      <span className="text-xs font-medium text-ink-2">Add Workspace part</span>
                      <div className="grid grid-cols-2 gap-1">
                        {([
                          ["block", "Block"],
                          ["spawn", "Spawn"],
                          ["jump_pad", "Jump Pad"],
                          ["kill_brick", "Kill Brick"],
                        ] as const).map(([preset, label]) => (
                          <Button
                            key={preset}
                            size="xs"
                            variant="outline"
                            onClick={() => {
                              onCreatePart(preset);
                              setCreateOpen(false);
                            }}
                            className="justify-start gap-1.5 text-xs max-md:min-h-11"
                          >
                            <Box className="size-3 text-icon" strokeWidth={1.5} aria-hidden />
                            {label}
                          </Button>
                        ))}
                      </div>
                    </div>
                  )}

                  {onImportModel && (
                    <div className="border-t border-hairline pt-2">
                      <Button
                        size="xs"
                        variant="ghost"
                        data-explorer-import-model
                        onClick={() => {
                          setCreateOpen(false);
                          onImportModel();
                        }}
                        aria-label="Import prefab model"
                        className="w-full justify-start gap-1.5 text-xs max-md:min-h-11"
                      >
                        <FolderUp className="size-3.5 text-icon" strokeWidth={1.5} aria-hidden />
                        Import model (.rbxmx)…
                      </Button>
                    </div>
                  )}
                </Popover.Content>
              </Popover.Portal>
            </Popover.Root>
          )}

          {onRefreshPlace && (
            <Button
              variant="ghost"
              size="icon-xs"
              disabled={syncing}
              onClick={onRefreshPlace}
              aria-label="Sync Explorer from Studio"
              className="size-7 text-ink-2 hover:text-ink max-md:size-11"
            >
              <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
            </Button>
          )}
        </div>
      </div>

      {/* Filter input */}
      <InputGroup className="bg-board/50">
        <InputGroupAddon align="inline-start" className="ps-2">
          <Search className="size-3.5 text-icon" strokeWidth={1.5} aria-hidden />
        </InputGroupAddon>
        <InputGroupInput
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Filter files"
          placeholder="Filter files…"
          className="[&_input]:max-md:!min-h-11 [&_input]:md:!h-8 [&_input]:text-xs"
        />
        {query && (
          <InputGroupAddon align="inline-end" className="has-[>button]:me-0 pe-1">
            <Button
              variant="ghost"
              size="icon-xs"
              onClick={() => setQuery("")}
              aria-label="Clear Explorer filter"
              className="size-6 max-md:size-11"
            >
              <X className="size-3.5" strokeWidth={1.5} aria-hidden />
            </Button>
          </InputGroupAddon>
        )}
      </InputGroup>

      {/* Quick Kind Filters */}
      {total > 0 && (
        <div className="flex flex-wrap items-center gap-1" data-explorer-filters>
          {(
            [
              { id: "all" as const, label: "All", count: null },
              { id: "scripts" as const, label: "Scripts", count: scriptCount },
              { id: "parts" as const, label: "Parts", count: partCount },
              ...(issueFileCount > 0 ? [{ id: "issues" as const, label: "Issues", count: issueFileCount }] : []),
            ]
          ).map((f) => {
            const active = kindFilter === f.id;
            return (
              <button
                key={f.id}
                type="button"
                aria-pressed={active}
                onClick={() => setKindFilter(f.id)}
                className={`inline-flex cursor-pointer items-center gap-1 rounded-chip px-2 py-0.5 text-xs transition active:translate-y-px motion-reduce:transition-none motion-reduce:active:translate-y-0 disabled:pointer-events-none disabled:text-ink-3 focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-9 ${
                  active ? "bg-surface font-medium text-ink shadow-xs" : "text-ink-2 hover:bg-surface/60 hover:text-ink"
                }`}
              >
                <span>{f.label}</span>
                {f.count !== null && (
                  <span className="font-mono text-xs tabular-nums text-ink-3">{f.count}</span>
                )}
              </button>
            );
          })}
        </div>
      )}

      {/* Active Rojo Project Strip & Services/Files Toggle */}
      {projectMode && (
        <div className="flex items-center justify-between gap-1.5 rounded-card border border-hairline bg-board/50 px-2 py-1 text-xs">
          <span className="min-w-0 truncate font-medium text-ink" title={projectName || "Rojo Project"}>
            {projectName || "Rojo Project"}
          </span>
          <div className="inline-flex shrink-0 items-center gap-0.5 rounded-sm bg-surface p-0.5">
            <Button
              variant={treeView === "services" ? "secondary" : "ghost"}
              size="xs"
              aria-pressed={treeView === "services"}
              onClick={() => setTreeView("services")}
              className="h-6 px-1.5 text-xs max-md:min-h-11"
            >
              Services
            </Button>
            <Button
              variant={treeView === "files" ? "secondary" : "ghost"}
              size="xs"
              aria-pressed={treeView === "files"}
              onClick={() => setTreeView("files")}
              className="h-6 px-1.5 text-xs max-md:min-h-11"
            >
              Files
            </Button>
          </div>
        </div>
      )}

      {/* Studio Live Selection Quick Attach Strip */}
      {studioSelection.length > 0 && (
        <div className="flex items-center justify-between gap-1.5 rounded-card border border-blue/35 bg-blue-soft/45 px-2 py-1.5 text-xs">
          <span className="min-w-0 truncate text-xs text-ink">
            Studio sel: <span className="font-mono">{studioSelection[0].split(".").pop()}</span>
            {studioSelection.length > 1 ? ` +${studioSelection.length - 1}` : ""}
          </span>
          <Button
            variant="ghost"
            size="xs"
            onClick={() => onAttachContext(studioSelection[0])}
            aria-label={`Attach live Studio selection ${studioSelection[0]} to Chat`}
            className="h-6 shrink-0 px-1.5 font-mono text-xs max-md:min-h-11 max-md:min-w-11"
          >
            +@
          </Button>
        </div>
      )}

      {/* Expandable Latest Build Diff */}
      {buildDiff && diffTotal > 0 && (
        <details className="ag-disclosure rounded-card border border-hairline bg-board/45 px-2 py-1">
          <summary className="flex min-h-7 cursor-pointer items-center gap-1.5 text-xs outline-none focus-visible:outline-2 focus-visible:outline-focus max-md:min-h-11">
            <ChevronDown className="ag-chevron size-3.5 shrink-0 text-ink-3" strokeWidth={1.75} aria-hidden />
            <FileDiff className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
            <span className="truncate font-medium text-ink">Changes</span>
            <span className="ms-auto flex items-center gap-1">
              {buildDiff.added.length > 0 && (
                <span className="rounded-chip bg-pill-active-bg px-1 font-mono text-xs tabular-nums text-pill-active-fg">
                  +{buildDiff.added.length}
                </span>
              )}
              {buildDiff.modified.length > 0 && (
                <span className="rounded-chip bg-pill-warn-bg px-1 font-mono text-xs tabular-nums text-pill-warn-fg">
                  ~{buildDiff.modified.length}
                </span>
              )}
              {buildDiff.removed.length > 0 && (
                <span className="rounded-chip bg-pill-pro-bg px-1 font-mono text-xs tabular-nums text-pill-pro-fg">
                  -{buildDiff.removed.length}
                </span>
              )}
            </span>
          </summary>
          <ul className="mt-1.5 flex max-h-28 flex-col gap-0.5 overflow-y-auto border-t border-hairline pt-1.5 font-mono text-xs">
            {buildDiff.added.slice(0, 12).map((it) => (
              <li key={`a:${it.path}`} className="truncate text-pill-active-fg">
                + {it.path}
              </li>
            ))}
            {buildDiff.modified.slice(0, 12).map((it) => (
              <li key={`m:${it.path}`} className="truncate text-pill-warn-fg">
                ~ {it.path}
              </li>
            ))}
            {buildDiff.removed.slice(0, 12).map((it) => (
              <li key={`r:${it.path}`} className="truncate text-pill-pro-fg">
                - {it.path}
              </li>
            ))}
          </ul>
        </details>
      )}

      {/* DataModel Service Tree */}
      <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pr-0.5">
        {error ? (
          <div className="flex flex-col items-start gap-2 rounded-card border border-hairline bg-board p-2.5 text-xs text-pill-pro-fg">
            <span>Could not read Studio DataModel.</span>
            {onRefreshPlace && (
              <Button variant="outline" size="xs" onClick={onRefreshPlace} className="bg-surface max-md:min-h-11">
                <RefreshCw className="size-3" strokeWidth={1.5} aria-hidden />
                Retry sync
              </Button>
            )}
          </div>
        ) : !place ? (
          <div className="grid gap-1.5" aria-label="Loading Studio Explorer">
            <span className="h-8 rounded-sm bg-board" />
            <span className="h-8 rounded-sm bg-board" />
            <span className="h-8 rounded-sm bg-board" />
          </div>
        ) : projectMode && treeView === "files" ? (
          fileGroups.length === 0 ? (
            <div className="flex flex-col items-start gap-1.5 rounded-card border border-hairline bg-board/60 p-2.5 text-xs text-ink-2">
              <span>{q ? `No files match "${query}".` : "No files match this filter."}</span>
              {(q || kindFilter !== "all") && (
                <Button size="xs" variant="outline" onClick={() => { setQuery(""); setKindFilter("all"); }} className="max-md:min-h-11">
                  Reset filters
                </Button>
              )}
            </div>
          ) : (
            fileGroups.map((grp) => (
              <details key={grp.folder} open className="ag-disclosure flex flex-col gap-0.5">
                <summary className="flex cursor-pointer items-center gap-1 rounded-sm px-1 py-0.5 text-xs text-ink-2 outline-none transition hover:bg-board/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus">
                  <ChevronDown className="ag-chevron size-3 shrink-0 text-ink-3" strokeWidth={1.75} aria-hidden />
                  <span className="min-w-0 flex-1 truncate font-medium text-ink-2">{grp.folder}</span>
                  <span className="font-mono text-xs tabular-nums text-ink-3">{grp.items.length}</span>
                </summary>
                <ul className="flex flex-col gap-0.5 pl-1">
                  {grp.items.slice(0, 80).map((item) => {
                    const isActive =
                      item.kind === "script"
                        ? selectedScriptPath === item.path || selectedPath === item.path
                        : item.kind === "scene" && selectedPath === "Lighting";
                    const attached = contextPaths.includes(item.path);
                    const Icon = item.kind === "script" ? FileCode : item.kind === "scene" ? Layers : Box;
                    return (
                      <li
                        key={item.path}
                        data-explorer-file={item.path}
                        className={`group flex min-w-0 items-center gap-1 rounded-sm pr-0.5 transition-[background-color] duration-(--dur-press) ease-(--ease-house) ${
                          isActive ? "bg-blue-soft/75" : "hover:bg-surface/70"
                        }`}
                      >
                        <Button
                          variant="ghost"
                          size="xs"
                          onClick={() => {
                            if (item.kind === "script") onOpenScript(item.path);
                            else if (item.kind === "scene") {
                              if (onSelectLighting) onSelectLighting();
                              else onSelectPart("Lighting");
                            } else if (item.kind === "model" && item.focusPath) {
                              onSelectPart(item.focusPath);
                            } else if (item.mesh) {
                              onSelectMesh?.(item.mesh);
                            }
                          }}
                          aria-label={`Open ${item.path}`}
                          className={`h-7 min-w-0 flex-1 justify-start gap-1.5 truncate rounded-sm px-1.5 font-normal max-md:min-h-11 ${
                            isActive ? "font-medium text-ink" : "text-ink-2 hover:text-ink"
                          }`}
                        >
                          <Icon className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                          <span className="min-w-0 flex-1 truncate text-left text-xs">{item.label}</span>
                          {item.hasIssue && <span className="rounded-chip bg-pill-pro-bg px-1 text-xs text-pill-pro-fg">err</span>}
                          <span className="shrink-0 font-mono text-xs text-ink-3">{item.badge}</span>
                        </Button>
                        <Button
                          variant={attached ? "default" : "ghost"}
                          size="icon-xs"
                          aria-pressed={attached}
                          aria-label={`${attached ? "Remove" : "Attach"} ${item.path} context`}
                          onClick={() => onAttachContext(item.path)}
                          className={`size-6 shrink-0 max-md:size-11 max-md:opacity-100 ${
                            attached
                              ? "opacity-100"
                              : "text-ink-3 opacity-0 hover:text-ink group-hover:opacity-100 group-focus-within:opacity-100"
                          }`}
                        >
                          {attached ? (
                            <Check className="size-3" strokeWidth={2} aria-hidden />
                          ) : (
                            <AtSign className="size-3" strokeWidth={1.5} aria-hidden />
                          )}
                        </Button>
                      </li>
                    );
                  })}
                </ul>
              </details>
            ))
          )
        ) : total === 0 ? (
          <div className="flex flex-col gap-2 rounded-card border border-hairline bg-board/60 p-3 text-xs leading-relaxed text-ink-2">
            <span>Nothing in this place yet. Create a script or prompt the agent.</span>
          </div>
        ) : groups.length === 0 ? (
          <div className="flex flex-col items-start gap-1.5 rounded-card border border-hairline bg-board/60 p-2.5 text-xs text-ink-2">
            <span>{q ? `No items match "${query}".` : "No items match this filter."}</span>
            <Button size="xs" variant="outline" onClick={() => { setQuery(""); setKindFilter("all"); }} className="max-md:min-h-11">
              Reset filters
            </Button>
          </div>
        ) : (
          groups.map((grp) => {
            const hasGrpErrors = grp.entries.some((e) => e.diagnostics.some((d) => d.severity === "error"));
            return (
              <details key={grp.service} open className="ag-disclosure flex flex-col gap-0.5">
                <summary className="flex cursor-pointer items-center gap-1 rounded-sm px-1 py-0.5 text-xs text-ink-2 outline-none transition hover:bg-board/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus">
                  <ChevronDown className="ag-chevron size-3 shrink-0 text-ink-3" strokeWidth={1.75} aria-hidden />
                  <span className="min-w-0 flex-1 truncate font-medium text-ink-2">{grp.service}</span>
                  {hasGrpErrors && <span className="rounded-chip bg-pill-pro-bg px-1 text-xs text-pill-pro-fg">err</span>}
                  <span className="font-mono text-xs tabular-nums text-ink-3">{grp.entries.length}</span>
                </summary>

                <ul className="flex flex-col gap-0.5 pl-1">
                  {grp.entries.slice(0, 80).map((entry) => {
                    const isActive = entry.isScript
                      ? selectedScriptPath === entry.path || selectedPath === entry.path
                      : selectedPath === entry.path;
                    const attached = contextPaths.includes(entry.path);
                    const errN = entry.diagnostics.filter((d) => d.severity === "error").length;
                    const Icon = entry.kind.Icon;
                    return (
                      <li
                        key={entry.path}
                        data-explorer-path={entry.path}
                        className={`group flex min-w-0 items-center gap-1 rounded-sm pr-0.5 transition-[background-color] duration-(--dur-press) ease-(--ease-house) ${
                          isActive ? "bg-blue-soft/75" : "hover:bg-surface/70"
                        }`}
                      >
                        <Button
                          variant="ghost"
                          size="xs"
                          onClick={() => {
                            if (entry.isScript) onOpenScript(entry.path);
                            else if (entry.path === "Lighting" && onSelectLighting) onSelectLighting();
                            else onSelectPart(entry.path);
                          }}
                          aria-label={`${entry.isScript ? "Open script" : "Select part"} ${entry.path}`}
                          className={`h-7 min-w-0 flex-1 justify-start gap-1.5 truncate rounded-sm px-1.5 font-normal max-md:min-h-11 ${
                            isActive ? "font-medium text-ink" : "text-ink-2 hover:text-ink"
                          }`}
                        >
                          <Icon className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                          <span className="min-w-0 flex-1 truncate text-left text-xs">{entry.name}</span>
                          {errN > 0 ? (
                            <span className="shrink-0 rounded-chip bg-pill-pro-bg px-1 font-mono text-xs text-pill-pro-fg">
                              {errN}
                            </span>
                          ) : entry.metaChip ? (
                            <span className="shrink-0 font-mono text-xs text-ink-3">{entry.metaChip}</span>
                          ) : null}
                        </Button>

                        <Button
                          variant={attached ? "default" : "ghost"}
                          size="icon-xs"
                          aria-pressed={attached}
                          aria-label={`${attached ? "Remove" : "Attach"} ${entry.path} context`}
                          onClick={() => onAttachContext(entry.path)}
                          className={`size-6 shrink-0 max-md:size-11 max-md:opacity-100 ${
                            attached
                              ? "opacity-100"
                              : "text-ink-3 opacity-0 hover:text-ink group-hover:opacity-100 group-focus-within:opacity-100"
                          }`}
                        >
                          {attached ? (
                            <Check className="size-3" strokeWidth={2} aria-hidden />
                          ) : (
                            <AtSign className="size-3" strokeWidth={1.5} aria-hidden />
                          )}
                        </Button>
                      </li>
                    );
                  })}
                </ul>
              </details>
            );
          })
        )}
      </div>

      {/* Selected Item Inspector & Quick Actions Dock */}
      {activeEntry && (
        <div
          data-explorer-inspector
          aria-label="Selected Explorer item"
          className="flex flex-none flex-col gap-1.5 border-t border-hairline bg-surface/85 px-2 pt-2 pb-1.5 text-xs"
        >
          <div className="flex items-center gap-1.5">
            <activeEntry.kind.Icon className="size-3.5 shrink-0 text-blue" strokeWidth={1.5} aria-hidden />
            <span className="min-w-0 flex-1 truncate font-medium text-ink" title={activeEntry.path}>
              {activeEntry.name}
            </span>
            <Button
              variant="ghost"
              size="icon-xs"
              aria-label="Close selection details"
              onClick={() => {
                setDismissedPath(activeEntry.path);
                onClearSelection?.();
              }}
              className="size-6 shrink-0 text-ink-3 hover:text-ink max-md:size-11"
            >
              <X className="size-3.5" strokeWidth={1.5} aria-hidden />
            </Button>
          </div>

          {activeEntry.isScript && place && place !== "error" ? (
            <>
              <p className="truncate font-mono text-xs text-ink-3" title={activeEntry.path}>
                {activeEntry.path}
              </p>
              {activeEntry.diagnostics.length > 0 && (
                <div className="flex flex-col gap-0.5 text-xs text-pill-pro-fg">
                  {activeEntry.diagnostics.slice(0, 2).map((d, i) => (
                    <p key={i} className="truncate">
                      Line <span className="font-mono tabular-nums">{d.line}</span>: {d.message}
                    </p>
                  ))}
                </div>
              )}
              {place.scripts?.[activeEntry.path] && (
                <pre className="max-h-14 overflow-hidden whitespace-pre-wrap break-all rounded-sm bg-board/70 px-2 py-1 font-mono text-xs text-ink-2">
                  {place.scripts[activeEntry.path]
                    .split("\n")
                    .filter((l) => l.trim().length > 0)
                    .slice(0, 3)
                    .join("\n")}
                </pre>
              )}
              <div className="flex flex-wrap items-center gap-1 pt-0.5">
                <Button size="xs" variant="outline" onClick={() => onOpenScript(activeEntry.path)} className="h-7 px-2 text-xs max-md:min-h-11">
                  Edit
                </Button>
                {onAskAboutPath && (
                  <Button
                    size="xs"
                    variant="outline"
                    onClick={() =>
                      onAskAboutPath(
                        activeEntry.path,
                        activeEntry.diagnostics.some((d) => d.severity === "error")
                          ? `Fix the Luau errors in @${activeEntry.path}`
                          : undefined,
                      )
                    }
                    className="h-7 gap-1 px-2 text-xs max-md:min-h-11"
                  >
                    <AtSign className="size-3 text-blue" strokeWidth={1.5} aria-hidden />
                    Ask AI
                  </Button>
                )}
                <Button
                  size="icon-xs"
                  variant="ghost"
                  aria-label={`Copy path ${activeEntry.path}`}
                  onClick={() => {
                    void navigator.clipboard?.writeText(activeEntry.path);
                    toast.success("Copied path");
                  }}
                  className="ms-auto size-7 text-ink-2 hover:text-ink max-md:size-11"
                >
                  <Copy className="size-3.5" strokeWidth={1.5} aria-hidden />
                </Button>
              </div>
            </>
          ) : (
            (() => {
              const props = activeEntry.instance?.properties || {};
              const colorHex = formatColorHex(props.Color ?? props.Color3);
              const sizeStr = formatPropSize(props.Size);
              const material = typeof props.Material === "string" ? props.Material : null;
              const isWorkspacePart = activeEntry.path.startsWith("Workspace.");
              return (
                <>
                  <div className="flex flex-wrap items-center gap-1.5 text-xs text-ink-2">
                    {colorHex && (
                      <span
                        aria-hidden
                        className="size-3 shrink-0 rounded-sm border border-hairline"
                        style={{ backgroundColor: colorHex }}
                      />
                    )}
                    <span>{activeEntry.instance?.class_name || "Instance"}</span>
                    {material && <span>{material}</span>}
                    {sizeStr && <span className="font-mono tabular-nums text-ink-3">{sizeStr}</span>}
                    {props.Anchored === true && <span className="text-ink-3">Anchored</span>}
                  </div>
                  <div className="flex flex-wrap items-center gap-1 pt-0.5">
                    <Button size="xs" variant="outline" onClick={() => (onOpenPartProps ?? onSelectPart)(activeEntry.path)} className="h-7 px-2 text-xs max-md:min-h-11">
                      Props
                    </Button>
                    {onAskAboutPath && (
                      <Button
                        size="xs"
                        variant="outline"
                        onClick={() => onAskAboutPath(activeEntry.path)}
                        className="h-7 gap-1 px-2 text-xs max-md:min-h-11"
                      >
                        <AtSign className="size-3 text-blue" strokeWidth={1.5} aria-hidden />
                        Ask AI
                      </Button>
                    )}
                    {isWorkspacePart && onDuplicatePart && (
                      <Button
                        size="icon-xs"
                        variant="ghost"
                        aria-label="Duplicate selected part"
                        onClick={() => onDuplicatePart(activeEntry.path)}
                        className="ms-auto size-7 text-ink-2 hover:text-ink max-md:size-11"
                      >
                        <Copy className="size-3.5" strokeWidth={1.5} aria-hidden />
                      </Button>
                    )}
                    {isWorkspacePart && onDeletePart && (
                      <Button
                        size="icon-xs"
                        variant="ghost"
                        aria-label="Delete selected part"
                        onClick={() => onDeletePart(activeEntry.path)}
                        className={`${onDuplicatePart ? "" : "ms-auto "}size-7 text-pill-pro-fg hover:bg-pill-pro-bg max-md:size-11`}
                      >
                        <Trash2 className="size-3.5" strokeWidth={1.5} aria-hidden />
                      </Button>
                    )}
                  </div>
                </>
              );
            })()
          )}
        </div>
      )}
    </section>
  );
});

export function StudioChip({
  connected,
  workspaceMode = "studio_mcp",
}: {
  connected: boolean;
  workspaceMode?: WorkspaceMode;
}) {
  const label = !connected
    ? "Offline"
    : workspaceMode === "plugin"
      ? "Plugin Live"
      : workspaceMode === "local_place"
        ? "Local Place"
        : workspaceMode === "browser_place"
          ? "Browser Place"
          : "Studio Live";
  return (
    <Pill
      className={`px-2 py-0.5 text-xs font-medium ${
        connected ? "bg-pill-active-bg text-pill-active-fg" : "bg-pill-pro-bg text-pill-pro-fg"
      }`}
    >
      <PillStatus className="border-transparent">
        <PillIndicator variant={connected ? "success" : "error"} />
        <span>{label}</span>
      </PillStatus>
    </Pill>
  );
}
