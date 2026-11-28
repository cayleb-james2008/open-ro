import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import {
  Check,
  ClipboardCopy,
  Image as ImageIcon,
  Layers3,
  ScanFace,
  Sparkles,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pill, PillIndicator } from "@/components/kibo-ui/pill";
import { call, projUrl } from "./ship/api";

type Mode = "character_sheet" | "prop_tool_sheet";
type Busy = "" | "reference" | "sheet" | "mesh" | "polish" | "qc" | "approve" | "reject" | "manifest";

type Qc = {
  passed?: boolean;
  model?: { triangles?: number };
  defects?: unknown[];
};

type Status = {
  stage?: string;
  mode?: string;
  next?: string[];
  sheet?: string | null;
  mesh?: string | null;
  polished?: string | null;
  qc?: Qc | null;
};

type ForgeResponse = {
  ok?: boolean;
  error?: string;
  stage?: string;
  prompt?: string;
  sheet_path?: string | null;
  prompt_path?: string;
  sha256?: string;
  generate_request?: { path: string; body: Record<string, unknown> } | null;
  provider?: string;
  provider_version?: string;
  mesh?: string;
  polished?: string;
  audit?: string;
  contact_sheet?: string | null;
  audit_data?: Record<string, unknown>;
  qc?: Qc | null;
  path?: string;
  manifest?: Record<string, unknown>;
};

const STAGE_LABELS: Record<string, string> = {
  idle: "Idle",
  sheet: "Sheet ready",
  image_to_3d: "Mesh generated",
  blender_polish: "Polished",
  qc: "Awaiting QC",
  approved: "Approved",
  rejected: "Rejected — rework",
};

/** Asset Forge: reference-blended turnaround sheet -> image-to-3D -> Blender polish. */
export function AssetForgePanel({ projectId }: { projectId?: string | null }) {
  const slug = projectId ?? "";
  const [mode, setMode] = useState<Mode>("character_sheet");
  const [assetKey, setAssetKey] = useState("default");
  const [reference, setReference] = useState("");
  const [subject, setSubject] = useState("");
  const [rig, setRig] = useState<"R6" | "R15">("R15");
  const [baseSheet, setBaseSheet] = useState("");
  const [dimensions, setDimensions] = useState({ width: "2", depth: "1", height: "3" });
  const [styleTokens, setStyleTokens] = useState("chunky, arcade");
  const [sheetPath, setSheetPath] = useState("");
  const [status, setStatus] = useState<Status | null>(null);
  const [prompt, setPrompt] = useState("");
  const [generateRequest, setGenerateRequest] = useState<ForgeResponse["generate_request"]>(null);
  const [mesh, setMesh] = useState("");
  const [polished, setPolished] = useState("");
  const [contactSheet, setContactSheet] = useState("");
  const [audit, setAudit] = useState<Record<string, unknown> | null>(null);
  const [qc, setQc] = useState<Qc | null>(null);
  const [manifest, setManifest] = useState("");
  const [busy, setBusy] = useState<Busy>("");
  const [message, setMessage] = useState("");
  const aliveRef = useRef(true);

  const act = useCallback(
    async <T extends object>(action: string, body: Record<string, unknown>, timeoutMs = 120000): Promise<T | null> => {
      if (!slug) {
        toast.error("Open a project first.");
        return null;
      }
      const r = await call<T>(projUrl(slug, "/assets/forge/" + action), { ...body, asset: assetKey }, {
        method: "POST",
        timeoutMs,
      });
      if (!r.ok) {
        const text = r.error || "Asset Forge request failed.";
        setMessage(text);
        toast.error(text);
        return null;
      }
      return r as unknown as T;
    },
    [slug, assetKey],
  );

  const refresh = useCallback(async () => {
    if (!slug) return;
    const r = await act<Status>("status", {}, 20000);
    if (r && aliveRef.current) setStatus(r);
  }, [act, slug]);

  useEffect(() => {
    aliveRef.current = true;
    void refresh();
    return () => {
      aliveRef.current = false;
    };
  }, [refresh]);

  const preview = (path?: string | null) =>
    path && slug
      ? projUrl(slug, "/preview?path=" + encodeURIComponent(path) + "&t=" + Date.now())
      : null;

  const uploadReference = async (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = "";
    if (!file) return;
    if (file.size > 8 * 1024 * 1024) {
      toast.error("Reference image must be 8 MB or smaller.");
      return;
    }
    setBusy("reference");
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (let i = 0; i < bytes.length; i += 0x8000) {
        binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      }
      const r = await act<ForgeResponse>("reference", {
        filename: file.name,
        data_base64: btoa(binary),
      });
      if (r?.path) {
        setReference(r.path);
        setMessage("Reference saved inside this project: " + r.path);
        toast.success("Reference saved inside this project.");
      }
    } catch {
      toast.error("Could not read that image.");
    } finally {
      setBusy("");
    }
  };

  const generateSheet = async () => {
    setBusy("sheet");
    const tokens =
      mode === "character_sheet"
        ? { subject, rig, base_sheet: baseSheet || undefined }
        : {
            subject,
            dimensions: {
              width: Number(dimensions.width) || 0,
              depth: Number(dimensions.depth) || 0,
              height: Number(dimensions.height) || 0,
              unit: "studs",
            },
            style_tokens: styleTokens,
          };
    const r = await act<ForgeResponse>("sheet", {
      mode,
      tokens,
      reference: reference || undefined,
      sheet_path: sheetPath || undefined,
    });
    if (r) {
      setPrompt(r.prompt || "");
      setGenerateRequest(r.generate_request || null);
      if (r.sheet_path) setSheetPath(r.sheet_path);
      setMessage(
        r.sheet_path
          ? "Sheet recorded from the supplied image."
          : "Prompt assembled. Create the image in Art Studio, then paste its project path below.",
      );
      await refresh();
    }
    setBusy("");
  };

  const convertToMesh = async () => {
    setBusy("mesh");
    const r = await act<ForgeResponse>("mesh", { sheet_path: sheetPath || undefined }, 300000);
    if (r) {
      setMesh(r.mesh || "");
      setMessage("Mesh generated with " + (r.provider || "local provider") + ".");
      await refresh();
    }
    setBusy("");
  };

  const polish = async () => {
    setBusy("polish");
    const r = await act<ForgeResponse>("polish", { resolution: 256 }, 360000);
    if (r) {
      setPolished(r.polished || "");
      setContactSheet(r.contact_sheet || "");
      setAudit(r.audit_data || null);
      setMessage("Blender polish finished. Run QC before approving.");
      await refresh();
    }
    setBusy("");
  };

  const runQc = async () => {
    setBusy("qc");
    const r = await act<ForgeResponse>("qc", {}, 60000);
    if (r) {
      setQc(r.qc || null);
      setMessage(r.qc?.passed ? "QC passed. You can approve this asset." : "QC found issues. See the defect list.");
      await refresh();
    }
    setBusy("");
  };

  const decide = async (action: "approve" | "reject") => {
    setBusy(action);
    const r = await act<ForgeResponse>(action, action === "reject" ? { reason: "Rejected in Asset Forge QC" } : {}, 60000);
    if (r) {
      setMessage(action === "approve" ? "Asset approved." : "Asset rejected. You can rework the sheet.");
      await refresh();
    }
    setBusy("");
  };

  const loadManifest = async () => {
    setBusy("manifest");
    const r = await act<ForgeResponse>("manifest", {}, 60000);
    if (r?.manifest) {
      setManifest(JSON.stringify(r.manifest, null, 2));
      setMessage("Provenance manifest loaded.");
    }
    setBusy("");
  };

  const copyPrompt = async () => {
    if (!prompt) return;
    try {
      await navigator.clipboard.writeText(prompt);
      toast.success("Prompt copied.");
    } catch {
      toast.error("Clipboard is unavailable here.");
    }
  };

  const stage = status?.stage || "idle";
  const stageTone =
    stage === "approved"
      ? "bg-pill-active-bg text-pill-active-fg"
      : stage === "rejected"
        ? "bg-pill-pro-bg text-pill-pro-fg"
        : stage === "idle"
          ? "bg-surface text-ink-2"
          : "bg-tag-sky-bg text-tag-sky-fg";
  const next = status?.next || [];
  const can = (name: string) => next.includes(name);

  return (
    <div data-asset-forge-panel className="flex h-full min-h-0 flex-col gap-2 bg-surface text-sm text-ink">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-hairline bg-board/55 px-2.5 py-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <Pill className={"px-2 py-0.5 text-sm font-medium " + stageTone}>
            <PillIndicator variant={stage === "approved" ? "success" : stage === "rejected" ? "error" : "info"} pulse={busy !== ""} />
            <span>{STAGE_LABELS[stage] || stage}</span>
          </Pill>
          <Badge className="border-transparent bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-2">{assetKey}</Badge>
          {status?.qc && (
            <Badge className="border-transparent bg-surface px-1.5 py-0.5 text-xs text-ink-2">
              QC {status.qc.passed ? "passed" : "issues"}
            </Badge>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button variant="outline" size="xs" onClick={() => void loadManifest()} disabled={busy !== ""} aria-label="Load provenance manifest" className="max-md:min-h-11">
            <ClipboardCopy className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Manifest</span>
          </Button>
          <Button variant="ghost" size="xs" onClick={() => void refresh()} disabled={busy !== ""} aria-label="Refresh Asset Forge status" className="text-ink-2 hover:text-ink max-md:min-h-11">
            <Layers3 className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>Refresh</span>
          </Button>
        </div>
      </div>

      {!slug && (
        <div className="rounded-card border border-hairline bg-surface px-3 py-2 text-sm text-ink-2">
          Open a project to assemble a sheet and convert it into a Roblox-safe mesh.
        </div>
      )}

      <div className="grid min-h-0 flex-1 gap-2 overflow-y-auto lg:grid-cols-[minmax(260px,0.9fr)_minmax(320px,1.4fr)]">
        <div className="flex flex-col gap-2">
          <fieldset className="flex flex-col gap-2 rounded-card border border-hairline bg-board/35 p-2.5">
            <legend className="px-1 text-sm font-medium text-ink">1. Source</legend>
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Sheet mode">
              <Button
                type="button"
                variant={mode === "character_sheet" ? "secondary" : "ghost"}
                size="xs"
                aria-pressed={mode === "character_sheet"}
                onClick={() => setMode("character_sheet")}
                className="max-md:min-h-11"
              >
                <ScanFace className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>Character</span>
              </Button>
              <Button
                type="button"
                variant={mode === "prop_tool_sheet" ? "secondary" : "ghost"}
                size="xs"
                aria-pressed={mode === "prop_tool_sheet"}
                onClick={() => setMode("prop_tool_sheet")}
                className="max-md:min-h-11"
              >
                <BoxIcon />
                <span>Prop / tool</span>
              </Button>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="forge-asset-key" className="text-sm text-ink-2">Asset key</label>
              <input
                id="forge-asset-key"
                value={assetKey}
                onChange={(e) => setAssetKey(e.target.value.replace(/[^a-zA-Z0-9_-]/g, ""))}
                autoComplete="off"
                spellCheck={false}
                className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="forge-reference" className="text-sm text-ink-2">Reference path or short note</label>
              <input
                id="forge-reference"
                value={reference}
                onChange={(e) => setReference(e.target.value)}
                placeholder="art/references/my-ref.png"
                aria-describedby="forge-reference-help"
                className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
              />
              <p id="forge-reference-help" className="text-xs leading-relaxed text-ink-2">
                Project-relative image path, or a plain description. Never paste keys here.
              </p>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="forge-upload" className="text-sm text-ink-2">Upload a reference image</label>
              <input
                id="forge-upload"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(ev) => void uploadReference(ev)}
                disabled={busy !== ""}
                className="min-h-11 rounded-sm border border-hairline bg-surface px-2 py-1.5 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
              />
              <p className="text-xs text-ink-2">Saved inside this project under art/forge/…/refs/.</p>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="forge-subject" className="text-sm text-ink-2">Subject</label>
              <input
                id="forge-subject"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder={mode === "character_sheet" ? "original stylized character" : "chunky toy prop"}
                className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
              />
            </div>

            {mode === "character_sheet" ? (
              <div className="flex flex-col gap-2">
                <div className="flex flex-col gap-1">
                  <label htmlFor="forge-rig" className="text-sm text-ink-2">Base rig</label>
                  <select
                    id="forge-rig"
                    value={rig}
                    onChange={(e) => setRig(e.target.value === "R6" ? "R6" : "R15")}
                    className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
                  >
                    <option value="R15">R15 — standard avatar</option>
                    <option value="R6">R6 — blocky avatar</option>
                  </select>
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor="forge-base-sheet" className="text-sm text-ink-2">Base turnaround sheet (optional)</label>
                  <input
                    id="forge-base-sheet"
                    value={baseSheet}
                    onChange={(e) => setBaseSheet(e.target.value)}
                    placeholder="art/forge/base/r6-turnaround.png"
                    className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
                  />
                </div>
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                <div className="grid grid-cols-3 gap-1.5">
                  {(["width", "depth", "height"] as const).map((key) => (
                    <div className="flex flex-col gap-1" key={key}>
                      <label htmlFor={"forge-" + key} className="text-sm capitalize text-ink-2">{key}</label>
                      <input
                        id={"forge-" + key}
                        type="text"
                        inputMode="decimal"
                        value={dimensions[key]}
                        onChange={(e) => setDimensions((d) => ({ ...d, [key]: e.target.value }))}
                        className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
                      />
                    </div>
                  ))}
                </div>
                <p className="text-xs text-ink-2">Roblox studs. Style tokens come from this project's taste.dna.json.</p>
                <div className="flex flex-col gap-1">
                  <label htmlFor="forge-style" className="text-sm text-ink-2">Extra style tokens</label>
                  <input
                    id="forge-style"
                    value={styleTokens}
                    onChange={(e) => setStyleTokens(e.target.value)}
                    className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
                  />
                </div>
              </div>
            )}

            <div className="flex flex-col gap-1">
              <label htmlFor="forge-sheet-path" className="text-sm text-ink-2">Generated sheet path</label>
              <input
                id="forge-sheet-path"
                value={sheetPath}
                onChange={(e) => setSheetPath(e.target.value)}
                placeholder="art/forge/default/sheet.png"
                className="min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
              />
            </div>

            <Button
              type="button"
              variant="default"
              size="xs"
              onClick={() => void generateSheet()}
              disabled={busy !== "" || !slug || (stage !== "idle" && stage !== "rejected")}
              aria-label="Generate sheet prompt"
              className="max-md:min-h-11"
            >
              <Sparkles className="size-3.5" strokeWidth={1.5} aria-hidden />
              <span>{busy === "sheet" ? "Assembling…" : "Generate Sheet"}</span>
            </Button>
          </fieldset>
        </div>

        <div className="flex min-w-0 flex-col gap-2">
          <fieldset className="flex flex-col gap-2 rounded-card border border-hairline bg-board/35 p-2.5">
            <legend className="px-1 text-sm font-medium text-ink">2. Sheet & prompt</legend>
            <div className="aspect-[3/1] w-full overflow-hidden rounded-sm border border-hairline bg-board/50">
              {preview(sheetPath) ? (
                <img src={preview(sheetPath) || undefined} alt="Orthographic turnaround sheet preview" className="size-full object-contain" />
              ) : (
                <div className="flex size-full flex-col items-center justify-center gap-1 text-center text-sm text-ink-2">
                  <ImageIcon className="size-5" strokeWidth={1.5} aria-hidden />
                  <span>No sheet yet. Assemble a prompt, create the image, then paste its path.</span>
                </div>
              )}
            </div>
            {generateRequest && (
              <p className="text-xs text-ink-2">
                Use the assembled prompt with Art Studio (provider: {String(generateRequest.body.provider || "chatgpt")}). No credentials are stored here.
              </p>
            )}
            {prompt && (
              <div className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm text-ink-2">Assembled prompt</span>
                  <Button type="button" variant="ghost" size="xs" onClick={() => void copyPrompt()} aria-label="Copy assembled prompt" className="max-md:min-h-11">
                    <ClipboardCopy className="size-3.5" strokeWidth={1.5} aria-hidden />
                    <span>Copy</span>
                  </Button>
                </div>
                <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-sm border border-hairline bg-surface p-2 text-xs leading-relaxed text-ink-2">{prompt}</pre>
              </div>
            )}
          </fieldset>

          <fieldset className="flex flex-col gap-2 rounded-card border border-hairline bg-board/35 p-2.5">
            <legend className="px-1 text-sm font-medium text-ink">3. Mesh & Blender polish</legend>
            <div className="flex flex-wrap gap-1.5">
              <Button type="button" variant="default" size="xs" onClick={() => void convertToMesh()} disabled={busy !== "" || !can("image_to_3d")} aria-label="Convert sheet to mesh" className="max-md:min-h-11">
                <Layers3 className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{busy === "mesh" ? "Converting…" : "Convert to Mesh"}</span>
              </Button>
              <Button type="button" variant="outline" size="xs" onClick={() => void polish()} disabled={busy !== "" || !can("blender_polish")} aria-label="Polish mesh with Blender" className="max-md:min-h-11">
                <Sparkles className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{busy === "polish" ? "Polishing…" : "Polish"}</span>
              </Button>
              <Button type="button" variant="outline" size="xs" onClick={() => void runQc()} disabled={busy !== "" || !can("qc")} aria-label="Run geometry QC" className="max-md:min-h-11">
                <ScanFace className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{busy === "qc" ? "Checking…" : "Run QC"}</span>
              </Button>
            </div>
            <div className="grid gap-1 text-xs text-ink-2 sm:grid-cols-3">
              <span>Sheet: {sheetPath || "—"}</span>
              <span>Mesh: {mesh || "—"}</span>
              <span>Polished: {polished || "—"}</span>
            </div>
            <div className="aspect-square w-full max-w-md overflow-hidden rounded-sm border border-hairline bg-board/50">
              {preview(contactSheet) ? (
                <img src={preview(contactSheet) || undefined} alt="Eight-angle Blender turntable contact sheet" className="size-full object-contain" />
              ) : (
                <div className="flex size-full items-center justify-center p-4 text-center text-sm text-ink-2">
                  Polish the mesh to render the 8-angle turntable here.
                </div>
              )}
            </div>
            {audit && (
              <p className="text-xs text-ink-2">
                {String(audit.triangles_before ?? "?")} → {String(audit.triangles_after ?? "?")} triangles · ground {String(audit.ground_axis ?? "Y")}=0 · textures preserved: {String(audit.textures_preserved ?? false)}
              </p>
            )}
            {qc && (
              <div className="rounded-sm border border-hairline bg-surface p-2 text-xs text-ink-2">
                <span>QC: {qc.passed ? "passed" : "issues"} </span>
                <span>· {String(qc.model?.triangles ?? 0)} triangles </span>
                <span>· {Array.isArray(qc.defects) ? qc.defects.length : 0} defect(s)</span>
              </div>
            )}
          </fieldset>

          <fieldset className="flex flex-col gap-2 rounded-card border border-hairline bg-board/35 p-2.5">
            <legend className="px-1 text-sm font-medium text-ink">4. QC decision & provenance</legend>
            <div className="flex flex-wrap gap-1.5">
              <Button type="button" variant="default" size="xs" onClick={() => void decide("approve")} disabled={busy !== "" || !can("approved")} aria-label="Approve asset" className="max-md:min-h-11">
                <Check className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{busy === "approve" ? "Approving…" : "Approve"}</span>
              </Button>
              <Button type="button" variant="outline" size="xs" onClick={() => void decide("reject")} disabled={busy !== "" || !can("rejected")} aria-label="Reject asset for rework" className="max-md:min-h-11">
                <X className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{busy === "reject" ? "Rejecting…" : "Reject"}</span>
              </Button>
            </div>
            <details className="rounded-sm border border-hairline bg-surface">
              <summary className="cursor-pointer px-2 py-1.5 text-sm text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus">
                Provenance manifest
              </summary>
              <pre className="max-h-56 overflow-auto whitespace-pre-wrap break-words border-t border-hairline p-2 text-xs text-ink-2">
                {manifest || "Load the manifest to see input/output hashes, prompt, provider, timestamps and stage outcomes."}
              </pre>
            </details>
          </fieldset>

          <p role="status" aria-live="polite" className="rounded-card border border-hairline bg-surface px-2.5 py-2 text-sm text-ink-2">
            {message || "The pipeline keeps every stage explicit. Illegal jumps are refused, never silently skipped."}
          </p>
        </div>
      </div>
    </div>
  );
}

function BoxIcon() {
  return (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden focusable="false">
      <path d="M12 2 3 7v10l9 5 9-5V7l-9-5Z" />
      <path d="m3 7 9 5 9-5M12 12v10" />
    </svg>
  );
}
