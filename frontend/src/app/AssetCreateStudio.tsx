import { useState, type FormEvent } from "react";
import { Box, Flame, Image as ImageIcon, RotateCcw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";
import { SegmentedControl, SegmentedControlItem } from "@/components/ui/segmented-control";
import { call, projUrl } from "./ship/api";

type CreateKind = "models" | "vfx" | "icons" | "thumbnails";

const EFFECT_PRESETS = [
  { id: "crimson_katana_slash", label: "Katana Slash" },
  { id: "ice_ground_slam", label: "Ice Slam" },
  { id: "abyssal_tide_aura", label: "Abyssal Aura" },
  { id: "steel_gunshot", label: "Steel Gunshot" },
  { id: "cosmic_egg_hatch", label: "Egg Hatch" },
  { id: "lightning_dash", label: "Lightning Dash" },
  { id: "holy_heal_ring", label: "Heal Ring" },
] as const;

const FLIPBOOK_PRESETS = [
  { id: "slash_arc", label: "Slash Arc" },
  { id: "aura_flames", label: "Aura Flames" },
  { id: "magic_circle", label: "Magic Circle" },
  { id: "lightning_burst", label: "Lightning Burst" },
  { id: "impact_starburst", label: "Impact Starburst" },
  { id: "egg_hatch_burst", label: "Egg Hatch Burst" },
] as const;

const ICON_GLYPHS = [
  "sword", "coin", "gem", "egg", "star", "crown", "shield", "heart", "trophy", "pet",
  "bolt", "lock", "chest", "bag", "shop", "potion", "wing", "fire", "skull", "gear",
] as const;

const ICON_PALETTES = [
  "gold", "ruby", "emerald", "sapphire", "violet", "amber", "obsidian",
] as const;

type CreatedEntry = {
  id: string;
  kind: string;
  label: string;
  path: string;
  summary: string;
};

export function AssetCreateStudio({
  projectId,
  onCreated,
  onAskSwarm,
}: {
  projectId: string | null;
  onCreated: () => void;
  onAskSwarm: (prompt: string) => void;
}) {
  const [kind, setKind] = useState<CreateKind>("vfx");
  const [modelMode, setModelMode] = useState<"tripo" | "blender">("tripo");
  const [modelPrompt, setModelPrompt] = useState("");
  const [vfxMode, setVfxMode] = useState<"effect" | "flipbook">("effect");
  const [effectPreset, setEffectPreset] = useState<string>("crimson_katana_slash");
  const [flipPreset, setFlipPreset] = useState<string>("slash_arc");
  const [vfxName, setVfxName] = useState("crimson_slash");
  const [vfxDesc, setVfxDesc] = useState("");
  const [primaryColor, setPrimaryColor] = useState("#EF4444");
  const [secondaryColor, setSecondaryColor] = useState("#FCA5A5");
  const [glyph, setGlyph] = useState<string>("coin");
  const [palette, setPalette] = useState<string>("gold");
  const [iconName, setIconName] = useState("");
  const [lastIconPath, setLastIconPath] = useState<string | null>(null);
  const [thumbPrompt, setThumbPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<CreatedEntry[]>([]);

  if (!projectId) {
    return (
      <div className="rounded-card border border-hairline bg-board/50 px-4 py-6 text-center text-sm text-ink-2">
        Open or create a project to generate 3D models, Luau VFX, glossy icons, and thumbnails.
      </div>
    );
  }

  const handleModelSubmit = (e: FormEvent) => {
    e.preventDefault();
    const desc = modelPrompt.trim();
    if (!desc) return;
    const prefix =
      modelMode === "tripo"
        ? "Drive Tripo Agentic Canvas (adapter_invoke tripo-agentic-canvas-cli / POST /api/tripo/canvas / asset_forge_autoproduce builder=\"tripo_canvas\" -> Roblox .mesh v2.00 + parity): "
        : "Generate a free Roblox-stylized 3D model using Blender MCP + Blender modeling skills (1u = 1 stud, Y=0 ground pivot, -Z forward, satin stylized PBR roughness 0.62-0.85, exported .glb/.mesh + AssetIds; consult canonical R6 3D meshes & character reference images in assets/r6_reference/ for character wearables or sizing): ";
    onAskSwarm(`${prefix}${desc}`);
    setModelPrompt("");
  };

  const handleGenerateVfx = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      const endpoint = vfxMode === "effect" ? "/vfx/effect" : "/vfx/flipbook";
      const preset = vfxMode === "effect" ? effectPreset : flipPreset;
      const body =
        vfxMode === "effect"
          ? {
              name: vfxName.trim() || preset,
              preset,
              description: vfxDesc.trim() || undefined,
              primary_color: primaryColor,
              secondary_color: secondaryColor,
              scale: 1.2,
              duration_s: 1.0,
            }
          : {
              name: vfxName.trim() || preset,
              preset,
              primary_color: primaryColor,
              secondary_color: secondaryColor,
              fps: 24,
              mode: "OneShot",
            };
      const r = await call<{ path?: string; image_path?: string; preview_summary?: string }>(
        projUrl(projectId, endpoint),
        body,
      );
      if (!r.ok) {
        toast.error(r.error || "Could not generate VFX.");
        return;
      }
      const outPath = r.path || r.image_path || "src/shared/vfx/";
      toast.success(`Created ${outPath}`);
      setHistory((prev) => [
        {
          id: `${Date.now()}`,
          kind: vfxMode === "effect" ? "Luau VFX" : "4×4 Flipbook",
          label: vfxName.trim() || preset,
          path: outPath,
          summary: r.preview_summary || `${preset} ready in ${outPath}`,
        },
        ...prev.slice(0, 5),
      ]);
      onCreated();
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateIcon = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const r = await call<{ path?: string }>(projUrl(projectId, "/library/import"), {
        source: "icons",
        glyph,
        palette,
        name: iconName.trim() || `${glyph}_${palette}`,
        size: 256,
      });
      if (!r.ok) {
        toast.error(r.error || "Could not generate glossy icon.");
        return;
      }
      const rel = r.path || "";
      setLastIconPath(rel);
      toast.success(`Generated glossy icon ${rel}`);
      setHistory((prev) => [
        {
          id: `${Date.now()}`,
          kind: "Glossy Icon",
          label: `${glyph} (${palette})`,
          path: rel,
          summary: `256×256 PNG bound to AssetIds.icons`,
        },
        ...prev.slice(0, 5),
      ]);
      onCreated();
    } finally {
      setBusy(false);
    }
  };

  const handleThumbSubmit = (e: FormEvent) => {
    e.preventDefault();
    const desc = thumbPrompt.trim() || "High-contrast action thumbnail showcasing the core game hook";
    onAskSwarm(`Design a store thumbnail image under art/thumbnails/ for this game: ${desc}`);
    setThumbPrompt("");
  };

  return (
    <div data-create-studio className="flex flex-col gap-2.5">
      <div className="rounded-card border border-hairline bg-surface p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-heading text-ui font-medium text-ink">Create Studio</h3>
            <p className="text-xs text-ink-2">
              Tripo Agentic Canvas, Free Roblox-stylized Blender MCP, Luau VFX, flipbooks, and glossy icons.
            </p>
          </div>
          <SegmentedControl aria-label="Create category" size="sm" className="w-fit flex-none">
            {(
              [
                ["vfx", "VFX"],
                ["icons", "Glossy Icons"],
                ["models", "3D Models"],
                ["thumbnails", "Thumbnails"],
              ] as const
            ).map(([id, label]) => (
              <SegmentedControlItem
                key={id}
                data-checked={kind === id ? "" : undefined}
                aria-pressed={kind === id}
                onClick={() => setKind(id)}
                className="text-xs max-md:!h-11"
              >
                {label}
              </SegmentedControlItem>
            ))}
          </SegmentedControl>
        </div>
      </div>

      {kind === "vfx" && (
        <form onSubmit={handleGenerateVfx} className="flex flex-col gap-2.5 rounded-card border border-hairline bg-surface p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-ink-2">Engine</span>
            <SegmentedControl aria-label="VFX engine mode" size="sm" className="w-fit flex-none">
              <SegmentedControlItem
                data-checked={vfxMode === "effect" ? "" : undefined}
                aria-pressed={vfxMode === "effect"}
                onClick={() => setVfxMode("effect")}
                className="text-xs max-md:!h-11"
              >
                Effect Engine (Luau)
              </SegmentedControlItem>
              <SegmentedControlItem
                data-checked={vfxMode === "flipbook" ? "" : undefined}
                aria-pressed={vfxMode === "flipbook"}
                onClick={() => setVfxMode("flipbook")}
                className="text-xs max-md:!h-11"
              >
                Flipbook (4×4 Sheet)
              </SegmentedControlItem>
            </SegmentedControl>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <label className="flex flex-col gap-1 text-xs text-ink-2">
              <span>Preset</span>
              <select
                value={vfxMode === "effect" ? effectPreset : flipPreset}
                onChange={(e) =>
                  vfxMode === "effect" ? setEffectPreset(e.target.value) : setFlipPreset(e.target.value)
                }
                className="h-9 rounded-lg border border-[var(--field-border)] bg-surface px-2.5 text-sm text-ink"
              >
                {(vfxMode === "effect" ? EFFECT_PRESETS : FLIPBOOK_PRESETS).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-ink-2">
              <span>Asset name</span>
              <Input
                value={vfxName}
                onChange={(e) => setVfxName(e.target.value)}
                placeholder="crimson_slash"
                className="h-9 text-sm"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-1.5 text-xs text-ink-2">
              <span>Primary</span>
              <input
                type="color"
                value={primaryColor}
                onChange={(e) => setPrimaryColor(e.target.value)}
                aria-label="Primary VFX color"
                className="h-8 w-10 cursor-pointer rounded border border-hairline bg-surface p-0.5"
              />
            </label>
            <label className="inline-flex items-center gap-1.5 text-xs text-ink-2">
              <span>Secondary</span>
              <input
                type="color"
                value={secondaryColor}
                onChange={(e) => setSecondaryColor(e.target.value)}
                aria-label="Secondary VFX color"
                className="h-8 w-10 cursor-pointer rounded border border-hairline bg-surface p-0.5"
              />
            </label>
          </div>

          {vfxMode === "effect" && (
            <Input
              value={vfxDesc}
              onChange={(e) => setVfxDesc(e.target.value)}
              aria-label="Describe the VFX effect"
              placeholder="Optional description, e.g. A crimson katana slash with sparks…"
              className="h-9 text-sm"
            />
          )}

          <div className="flex justify-end">
            <Button type="submit" variant="default" size="sm" loading={busy} className="gap-1.5 max-md:min-h-11">
              <Flame className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>{vfxMode === "effect" ? "Generate Luau VFX" : "Generate 4×4 Flipbook"}</span>
            </Button>
          </div>
        </form>
      )}

      {kind === "icons" && (
        <div className="flex flex-col gap-2.5 rounded-card border border-hairline bg-surface p-3">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <label className="flex flex-col gap-1 text-xs text-ink-2">
              <span>Glyph</span>
              <select
                value={glyph}
                onChange={(e) => setGlyph(e.target.value)}
                className="h-9 rounded-lg border border-[var(--field-border)] bg-surface px-2.5 text-sm text-ink"
              >
                {ICON_GLYPHS.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-ink-2">
              <span>Palette</span>
              <select
                value={palette}
                onChange={(e) => setPalette(e.target.value)}
                className="h-9 rounded-lg border border-[var(--field-border)] bg-surface px-2.5 text-sm text-ink"
              >
                {ICON_PALETTES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-ink-2">
              <span>File name (optional)</span>
              <Input
                value={iconName}
                onChange={(e) => setIconName(e.target.value)}
                placeholder={`${glyph}_${palette}`}
                className="h-9 text-sm"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            {lastIconPath ? (
              <div className="flex items-center gap-2">
                <img
                  src={projUrl(projectId, `/preview?path=${encodeURIComponent(lastIconPath)}`)}
                  alt={lastIconPath}
                  className="size-12 rounded-sm border border-hairline bg-board object-contain"
                />
                <span className="font-mono text-xs text-ink-2">{lastIconPath}</span>
              </div>
            ) : (
              <span className="text-xs text-ink-3">Saves 256×256 RGBA PNG to art/ui/icons/</span>
            )}
            <Button
              type="button"
              variant="default"
              size="sm"
              loading={busy}
              onClick={() => void handleGenerateIcon()}
              className="gap-1.5 max-md:min-h-11"
            >
              <Sparkles className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>Generate glossy icon</span>
            </Button>
          </div>
        </div>
      )}

      {kind === "models" && (
        <form onSubmit={handleModelSubmit} className="flex flex-col gap-2.5 rounded-card border border-hairline bg-surface p-3" data-model-studio>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-ink-2">3D generation</span>
            <SegmentedControl aria-label="3D generation lane" size="sm" className="w-fit flex-none">
              <SegmentedControlItem
                data-checked={modelMode === "tripo" ? "" : undefined}
                aria-pressed={modelMode === "tripo"}
                onClick={() => setModelMode("tripo")}
                className="text-xs max-md:!h-11"
              >
                Tripo Agentic Canvas
              </SegmentedControlItem>
              <SegmentedControlItem
                data-checked={modelMode === "blender" ? "" : undefined}
                aria-pressed={modelMode === "blender"}
                onClick={() => setModelMode("blender")}
                className="text-xs max-md:!h-11"
              >
                Blender MCP (Free)
              </SegmentedControlItem>
            </SegmentedControl>
          </div>
          <p className="text-xs text-ink-2">
            {modelMode === "tripo"
              ? "Drives your Tripo Agentic Canvas project workflow via CLI/API tools & shared headless Camoufox (or Tripo OpenAPI v3 in Settings) -> Roblox .mesh v2.00 + PBR."
              : "Free Roblox-stylized Blender MCP & modeling skills (1u = 1 stud, satin PBR) paired with canonical R6 3D meshes & character reference images."}
          </p>
          <Input
            name="model_prompt"
            value={modelPrompt}
            onChange={(e) => setModelPrompt(e.target.value)}
            aria-label="Describe the 3D model"
            placeholder="e.g. Stylized cyber samurai helmet or R6 anime katana cloak"
            className="h-9 text-sm"
          />
          <div className="flex justify-end">
            <Button type="submit" variant="default" size="sm" disabled={!modelPrompt.trim()} className="gap-1.5 max-md:min-h-11">
              <Box className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>Send to agent</span>
            </Button>
          </div>
        </form>
      )}

      {kind === "thumbnails" && (
        <form onSubmit={handleThumbSubmit} className="flex flex-col gap-2.5 rounded-card border border-hairline bg-surface p-3">
          <p className="text-xs text-ink-2">
            Ask the swarm to generate store thumbnails under art/thumbnails/, then approve & queue them in Ship &gt; Store Thumbnails.
          </p>
          <Input
            value={thumbPrompt}
            onChange={(e) => setThumbPrompt(e.target.value)}
            aria-label="Describe the store thumbnail"
            placeholder="e.g. Hero holding glowing katana facing boss dragon, 1 IN 10,000 banner"
            className="h-9 text-sm"
          />
          <div className="flex justify-end">
            <Button type="submit" variant="default" size="sm" className="gap-1.5 max-md:min-h-11">
              <ImageIcon className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>Ask swarm to design thumbnail</span>
            </Button>
          </div>
        </form>
      )}

      {history.length > 0 && (
        <div className="flex flex-col gap-1.5 rounded-card border border-hairline bg-surface p-3">
          <h4 className="text-xs font-medium text-ink-3">Recent creations</h4>
          <ul className="flex flex-col gap-1.5">
            {history.map((h) => (
              <li key={h.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-hairline bg-board px-2.5 py-2 text-xs">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <Pill className="bg-pill-active-bg text-pill-active-fg">{h.kind}</Pill>
                    <span className="font-medium text-ink">{h.label}</span>
                  </div>
                  <p className="mt-0.5 truncate font-mono text-ink-3">{h.path}</p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  onClick={() => onAskSwarm(`Refine ${h.path} (${h.summary}) — improve visual polish and verify syntax.`)}
                  className="gap-1 text-ink-2 hover:text-ink max-md:min-h-11"
                >
                  <RotateCcw className="size-3.5" strokeWidth={1.5} aria-hidden />
                  <span>Send back for changes</span>
                </Button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
