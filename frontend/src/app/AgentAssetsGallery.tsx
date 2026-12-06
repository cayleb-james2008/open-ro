import { useCallback, useEffect, useMemo, useState } from "react";
import { Box, Check, FolderSearch, Image as ImageIcon, Music, RefreshCw, RotateCcw, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/kibo-ui/pill";
import { SegmentedControl, SegmentedControlItem } from "@/components/ui/segmented-control";
import { IllosMonitoring } from "@/components/illos/monitoring";
import { FreeAssetLibrary, type LibraryItem } from "./FreeAssetLibrary";
import { AssetCreateStudio } from "./AssetCreateStudio";
import { GenerativeUiRenderer, type CharacterShowcaseBlock } from "./GenerativeUiRenderer";
import { call, prettyBytes, projUrl, type AssetFile } from "./ship/api";

type GalleryMode = "yours" | "r6" | "library" | "create";
type GalleryFilter = "all" | "art" | "3d" | "audio";

type InstalledR6Kit = {
  id: string;
  displayName: string;
  partCount: number;
  parts: string[];
  grade?: string | null;
  score?: number | null;
  defectCount?: number | null;
  tris?: number | null;
  previews?: {
    studioFrontBack?: string;
    turnaround?: string;
    showcase?: string;
  };
};

function isImagePath(p: string): boolean {
  return /\.(png|jpe?g|webp|gif)$/i.test(p);
}

function assetKind(f: AssetFile): Exclude<GalleryFilter, "all"> {
  const p = f.path.toLowerCase();
  const k = (f.kind || "").toLowerCase();
  if (/\.(wav|ogg|mp3|flac)$/i.test(p) || k.includes("audio") || k.includes("sound")) return "audio";
  if (/\.(obj|fbx|glb|gltf|rbxm|rbxmx|mesh)$/i.test(p) || k.includes("mesh") || k.includes("model") || p.includes("/polished/")) {
    return "3d";
  }
  return "art";
}

function assetStatus(f: AssetFile): { label: string; cls: string } {
  const state = (f.locked?.state || "").toLowerCase();
  if (/(reject|declin|deny|denied|fail|moderat|block)/.test(state)) {
    return { label: "Rejected", cls: "bg-pill-pro-bg text-pill-pro-fg" };
  }
  if (/(approv|complete|done|ok|pass|accept)/.test(state)) {
    return { label: "Approved", cls: "bg-pill-active-bg text-pill-active-fg" };
  }
  if (f.authorised && f.locked && !f.stale) {
    return { label: "Approved", cls: "bg-pill-active-bg text-pill-active-fg" };
  }
  if (f.authorised) {
    return { label: f.stale ? "Stale" : "Approved", cls: f.stale ? "bg-pill-warn-bg text-pill-warn-fg" : "bg-pill-active-bg text-pill-active-fg" };
  }
  return { label: "Pending", cls: "bg-pill-inactive-bg text-pill-inactive-fg" };
}

export function AgentAssetsGallery({
  projectId,
  onAskSwarm,
}: {
  projectId: string | null;
  onAskSwarm: (prompt: string) => void;
}) {
  const [files, setFiles] = useState<AssetFile[] | null>(null);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<GalleryMode>("yours");
  const [filter, setFilter] = useState<GalleryFilter>("all");
  const [busyPath, setBusyPath] = useState<string | null>(null);
  const [indexing, setIndexing] = useState(false);
  const [localMeta, setLocalMeta] = useState<Record<string, LibraryItem>>({});
  const [brokenImgs, setBrokenImgs] = useState<Record<string, boolean>>({});
  const [r6Kits, setR6Kits] = useState<InstalledR6Kit[]>([]);
  const [buildingKitId, setBuildingKitId] = useState<string | null>(null);
  const [kitManifests, setKitManifests] = useState<Record<string, CharacterShowcaseBlock>>({});

  const loadR6Kits = useCallback(async () => {
    const r = await call<{ kits?: InstalledR6Kit[] }>("/api/studio/r6-kits");
    if (r.ok && Array.isArray(r.kits)) {
      setR6Kits(r.kits);
    }
  }, []);

  const buildR6Kit = async (kitId: string) => {
    if (buildingKitId) return;
    setBuildingKitId(kitId);
    try {
      const r = await call<{ generativeUi?: CharacterShowcaseBlock; error?: string }>(
        "/api/studio/r6-character",
        { kitId },
      );
      if (!r.ok || !r.generativeUi) {
        toast.error(r.error || `Could not build R6 character '${kitId}'.`);
        return;
      }
      setKitManifests((prev) => ({ ...prev, [kitId]: r.generativeUi! }));
      await loadR6Kits();
      toast.success(`Rendered modular R6 character '${r.generativeUi.title}'`);
    } finally {
      setBuildingKitId(null);
    }
  };

  const load = useCallback(async () => {
    if (!projectId) {
      setFiles([]);
      setError("");
      return;
    }
    const r = await call<{ files?: AssetFile[] }>(projUrl(projectId, "/assets"));
    if (!r.ok) {
      setError(r.error || "Could not load project assets.");
      setFiles((prev) => prev ?? []);
      return;
    }
    setError("");
    setFiles(Array.isArray(r.files) ? r.files : []);
  }, [projectId]);

  useEffect(() => {
    setFiles(null);
    setBrokenImgs({});
    void load();
    void loadR6Kits();
  }, [load, loadR6Kits]);

  const list = files ?? [];
  const shown = useMemo(() => {
    if (filter === "all") return list;
    return list.filter((f) => assetKind(f) === filter);
  }, [filter, list]);

  const counts = useMemo(() => {
    const c = { art: 0, "3d": 0, audio: 0, approved: 0 };
    for (const f of list) {
      c[assetKind(f)] += 1;
      if (f.authorised) c.approved += 1;
    }
    return c;
  }, [list]);

  const setApproval = async (path: string, approve: boolean) => {
    if (!projectId || busyPath) return;
    setBusyPath(path);
    try {
      const r = await call(projUrl(projectId, "/assets/authorise"), {
        paths: [path],
        revoke: !approve,
      });
      if (!r.ok) {
        toast.error(r.error || "Could not update asset approval.");
        return;
      }
      toast.success(approve ? `Approved ${path}` : `Rejected ${path}`);
      await load();
    } finally {
      setBusyPath(null);
    }
  };

  const indexLocal = async () => {
    if (!projectId || indexing) return;
    setIndexing(true);
    try {
      const r = await call<{ count?: number; items?: LibraryItem[] }>(
        projUrl(projectId, "/library/index-local"),
        {},
      );
      if (!r.ok) {
        toast.error(r.error || "Could not index local project assets.");
        return;
      }
      const next: Record<string, LibraryItem> = {};
      for (const item of Array.isArray(r.items) ? r.items : []) {
        if (item.path) next[item.path] = item;
      }
      setLocalMeta(next);
      toast.success(`Indexed ${r.count ?? Object.keys(next).length} local project assets.`);
    } finally {
      setIndexing(false);
    }
  };

  return (
    <div data-assets-gallery className="flex min-h-0 flex-1 flex-col gap-2.5 overflow-y-auto p-1">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-hairline bg-surface px-3 py-2.5">
        <div className="min-w-0">
          <h2 className="font-heading text-ui font-medium text-ink">Asset Gallery</h2>
          <p className="text-xs text-ink-2">
            {files === null
              ? "Loading assets…"
              : `${list.length} files (${counts.art} art · ${counts["3d"]} 3D · ${counts.audio} audio) · ${counts.approved} approved`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            type="button"
            variant="outline"
            size="xs"
            loading={indexing}
            disabled={!projectId}
            onClick={() => void indexLocal()}
            className="gap-1 bg-surface max-md:min-h-11"
          >
            <FolderSearch className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Index local</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="xs"
            onClick={() => void load()}
            aria-label="Refresh assets"
            className="gap-1 bg-surface max-md:min-h-11"
          >
            <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Refresh</span>
          </Button>
          <Button
            type="button"
            variant="default"
            size="xs"
            onClick={() => onAskSwarm("Generate missing hero art, 3D meshes, and UI sheets and verify parity.")}
            className="gap-1 max-md:min-h-11"
          >
            <RotateCcw className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Generate missing assets</span>
          </Button>
        </div>
      </div>

      <SegmentedControl aria-label="Asset workspace mode" size="sm" className="w-fit flex-none">
        {(
          [
            ["yours", `Your Assets (${list.length})`],
            ["r6", `R6 Characters (${r6Kits.length})`],
            ["library", "Free Library"],
            ["create", "Create"],
          ] as const
        ).map(([id, label]) => (
          <SegmentedControlItem
            key={id}
            data-checked={mode === id ? "" : undefined}
            aria-pressed={mode === id}
            onClick={() => setMode(id)}
            className="text-xs max-md:!h-11"
          >
            {label}
          </SegmentedControlItem>
        ))}
      </SegmentedControl>

      {mode === "r6" ? (
        <div className="flex flex-col gap-3" data-r6-characters-gallery>
          {r6Kits.length === 0 ? (
            <div className="rounded-card border border-hairline bg-board/50 px-4 py-6 text-center text-sm text-ink-2">
              No modular R6 kits installed yet. Ask OpenRO in chat to design one from the canonical R6 mannequin reference.
            </div>
          ) : (
            r6Kits.map((kit) => {
              const liveCard = kitManifests[kit.id];
              const cardBlock: CharacterShowcaseBlock = liveCard ?? {
                type: "character_showcase",
                kitId: kit.id,
                title: kit.displayName,
                grade: kit.grade ?? null,
                score: kit.score ?? null,
                defectCount: kit.defectCount ?? null,
                tris: kit.tris ?? null,
                previews: kit.previews,
                slots: kit.parts.map((p) => ({ id: p })),
              };
              const busy = buildingKitId === kit.id;
              return (
                <div key={kit.id} className="flex flex-col gap-1.5">
                  <div className="flex items-center justify-end">
                    <Button
                      type="button"
                      variant="outline"
                      size="xs"
                      disabled={Boolean(buildingKitId)}
                      onClick={() => void buildR6Kit(kit.id)}
                      className="gap-1"
                    >
                      <RotateCcw className={`size-3 ${busy ? "animate-spin" : ""}`} strokeWidth={1.5} aria-hidden />
                      <span>{busy ? "Rendering R6 in Blender..." : "Build & Refresh Preview"}</span>
                    </Button>
                  </div>
                  <GenerativeUiRenderer blocks={[cardBlock]} onAction={onAskSwarm} />
                </div>
              );
            })
          )}
        </div>
      ) : mode === "library" ? (
        <FreeAssetLibrary
          projectId={projectId}
          onImported={() => void load()}
          onAskSwarm={onAskSwarm}
        />
      ) : mode === "create" ? (
        <AssetCreateStudio
          projectId={projectId}
          onCreated={() => void load()}
          onAskSwarm={onAskSwarm}
        />
      ) : (
        <>
          <SegmentedControl aria-label="Filter asset gallery" size="sm" className="w-fit flex-none">
        {(
          [
            ["all", `All (${list.length})`],
            ["art", `Art (${counts.art})`],
            ["3d", `3D (${counts["3d"]})`],
            ["audio", `Audio (${counts.audio})`],
          ] as const
        ).map(([id, label]) => (
          <SegmentedControlItem
            key={id}
            data-checked={filter === id ? "" : undefined}
            aria-pressed={filter === id}
            onClick={() => setFilter(id)}
            className="text-xs max-md:!h-11"
          >
            {label}
          </SegmentedControlItem>
        ))}
      </SegmentedControl>

      {error && (
        <div role="alert" className="rounded-card border border-unread/30 bg-pill-pro-bg px-3 py-2 text-xs text-pill-pro-fg">
          {error}
        </div>
      )}

      {!projectId ? (
        <div className="rounded-card border border-hairline bg-board/50 px-4 py-6 text-center text-sm text-ink-2">
          Open or create a project to review generated art, 3D meshes, and audio.
        </div>
      ) : files !== null && shown.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-card border border-hairline bg-board/50 px-4 py-6 text-center">
          <IllosMonitoring className="mx-auto w-44 max-w-full" />
          <p className="text-sm text-ink-2">No assets in this view yet.</p>
          <Button
            type="button"
            variant="outline"
            size="xs"
            onClick={() => onAskSwarm("Create the first hero egg art sheet, 3D mesh, and HUD icons.")}
            className="bg-surface max-md:min-h-11"
          >
            Ask swarm to generate assets
          </Button>
        </div>
      ) : (
        <ul className="grid grid-cols-1 gap-2.5 sm:grid-cols-2" aria-label="Project assets">
          {shown.map((f, idx) => {
            const kind = assetKind(f);
            const status = assetStatus(f);
            const showThumb = isImagePath(f.path) && !brokenImgs[f.path] && Boolean(projectId);
            const isBusy = busyPath === f.path;
            return (
              <li
                key={f.path}
                data-asset-card={f.path}
                className="flex flex-col justify-between gap-2 rounded-card border border-hairline bg-surface p-2.5"
              >
                <div className="flex items-start gap-2.5">
                  <div className="flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-sm border border-hairline bg-board">
                    {showThumb ? (
                      <img
                        src={projUrl(projectId, `/preview?path=${encodeURIComponent(f.path)}`)}
                        alt={f.path}
                        loading={idx === 0 ? undefined : "lazy"}
                        onError={() => setBrokenImgs((prev) => ({ ...prev, [f.path]: true }))}
                        className="h-full w-full object-contain"
                      />
                    ) : kind === "3d" ? (
                      <Box className="size-6 text-icon" strokeWidth={1.5} aria-hidden />
                    ) : kind === "audio" ? (
                      <Music className="size-6 text-icon" strokeWidth={1.5} aria-hidden />
                    ) : (
                      <ImageIcon className="size-6 text-icon" strokeWidth={1.5} aria-hidden />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <Pill className={status.cls}>{status.label}</Pill>
                      <span className="font-mono text-xs text-ink-3 tabular-nums">{prettyBytes(f.bytes)}</span>
                    </div>
                    <p className="mt-1 truncate font-mono text-xs text-ink" title={f.path}>
                      {f.path}
                    </p>
                    <p className="mt-0.5 text-xs text-ink-3">
                      {kind}
                      {localMeta[f.path]?.stud_bounds && localMeta[f.path]!.stud_bounds!.length === 3
                        ? ` · ${localMeta[f.path]!.stud_bounds![0]}×${localMeta[f.path]!.stud_bounds![1]}×${localMeta[f.path]!.stud_bounds![2]} st`
                        : ""}
                      {typeof localMeta[f.path]?.triangles === "number" && (localMeta[f.path]!.triangles ?? 0) > 0
                        ? ` · ${localMeta[f.path]!.triangles} tris`
                        : ""}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5 border-t border-hairline pt-2">
                  <Button
                    type="button"
                    variant={f.authorised ? "secondary" : "default"}
                    size="xs"
                    disabled={isBusy}
                    aria-label={`Approve ${f.path}`}
                    onClick={() => void setApproval(f.path, true)}
                    className="gap-1 max-md:min-h-11"
                  >
                    <Check className="size-3.5" strokeWidth={1.75} aria-hidden />
                    <span>Approve</span>
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    disabled={isBusy}
                    aria-label={`Reject ${f.path}`}
                    onClick={() => void setApproval(f.path, false)}
                    className="gap-1 bg-surface max-md:min-h-11"
                  >
                    <X className="size-3.5" strokeWidth={1.75} aria-hidden />
                    <span>Reject</span>
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="xs"
                    onClick={() =>
                      onAskSwarm(`Regenerate ${f.path} cleanly so it passes visual craft and parity checks.`)
                    }
                    className="ms-auto gap-1 text-ink-2 hover:text-ink max-md:min-h-11"
                  >
                    <RotateCcw className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Ask swarm to regenerate</span>
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
        </>
      )}
    </div>
  );
}
