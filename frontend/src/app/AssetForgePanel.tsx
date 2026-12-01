import { useCallback, useEffect, useRef, useState, type ChangeEvent, type CSSProperties } from "react";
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
type Busy = "" | "reference" | "sheet" | "mesh" | "polish" | "qc" | "parity" | "approve" | "reject" | "manifest" | "pipeline" | "autoproduce";
type PipelineStep = "sheet" | "validate" | "mesh" | "parity";
type PipelineState = Record<PipelineStep, "idle" | "running" | "done" | "failed">;
const PIPELINE_STEPS: { id: PipelineStep; label: string }[] = [
  { id: "sheet", label: "Sheet" },
  { id: "validate", label: "Validate" },
  { id: "mesh", label: "3D" },
  { id: "parity", label: "Parity" },
];

type Qc = {
  passed?: boolean;
  model?: { triangles?: number };
  defects?: unknown[];
};

type ParityScores = {
  front_iou?: number | null;
  side_iou?: number | null;
  front?: number | null;
  side?: number | null;
  mean_colour_correlation?: number | null;
  curvature?: { axis_aligned_face_ratio?: number | null } | null;
};

/** Parity gate result. Field names are permissive on purpose: an older server simply reads as unverified. */
type Parity = {
  verdict?: string | boolean | null;
  passed?: boolean | null;
  approved?: boolean | null;
  result?: string | boolean | null;
  front_iou?: number | null;
  side_iou?: number | null;
  scores?: ParityScores | null;
  measurements?: ParityScores | null;
  reasons?: unknown[] | null;
  anti_sticker_box?: boolean | string | null;
  anti_sticker_box_passed?: boolean | null;
  no_sticker_box?: boolean | string | null;
  parity_compare?: string | null;
  compare_path?: string | null;
  compare?: string | null;
  image?: string | null;
  path?: string | null;
  // openro-parity-gate/v1 (asset_forge_parity.py) canonical shape.
  pass?: boolean | null;
  reason_codes?: string[] | null;
  thresholds?: {
    iou_min?: number | null;
    min_front_iou?: number | null;
    axis_aligned_face_ratio_max?: number | null;
    max_axis_aligned_face_ratio?: number | null;
    histogram_correlation_min?: number | null;
    min_colour_correlation?: number | null;
  } | null;
  metrics?: {
    front_silhouette_iou?: number | null;
    side_silhouette_iou?: number | null;
    axis_aligned_face_ratio?: number | null;
    texture_histogram_correlation?: { front?: number | null; mean?: number | null } | null;
  } | null;
  artifacts?: { comparison?: string | null } | null;
};

type ParityVerdict = "APPROVED" | "REJECTED" | "NOT VERIFIED";

/** Reframed-sheet identity the Rust side writes as `sheetProvenance` (an object, or null). Every field is optional. */
type SheetProvenance = {
  schema?: string | null;
  generator?: string | null;
  artSourceSha256?: string | null;
};

/** Plain parity word. "passed" only for exactly true, "failed" only for exactly false, otherwise "not run". */
function receiptParityWord(passed: unknown): "passed" | "failed" | "not run" {
  return passed === true ? "passed" : passed === false ? "failed" : "not run";
}

/** Plain upload word. "no upload" only for exactly false; a missing value is never read as "no upload". */
function receiptUploadWord(uploaded: unknown): "uploaded" | "no upload" | "upload not reported" {
  return uploaded === true ? "uploaded" : uploaded === false ? "no upload" : "upload not reported";
}

/** A value the Rust side writes as a string, or null. Anything else counts as absent. */
function textOrNull(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

/** The first 12 characters of a hash. The full value stays in a title attribute. */
function shortHash(value: string): string {
  return value.slice(0, 12);
}

type AutoproduceReceipt = {
  ok?: boolean;
  action?: string;
  asset?: string;
  mode?: string;
  builder?: string;
  sheetPath?: string | null;
  sheetSha256?: string | null;
  sheetValidation?: Record<string, unknown> | null;
  meshPath?: string | null;
  meshSha256?: string | null;
  parity?: Parity | null;
  parityPassed?: boolean | null;
  uploaded?: boolean | null;
  sheetProvenance?: SheetProvenance | null;
  errors?: string[];
  elapsedMs?: number;
};

type Status = {
  stage?: string;
  mode?: string;
  next?: string[];
  sheet?: string | null;
  mesh?: string | null;
  polished?: string | null;
  qc?: Qc | null;
  parity?: Parity | null;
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
  parity?: Parity | null;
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

function score(value: unknown): number | null {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value === "string" && value.trim() !== "") {
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

function parityScores(p: Parity | null) {
  const m = p?.metrics ?? null;
  const s = p?.scores ?? null;
  const measurements = p?.measurements ?? null;
  return {
    front: score(m?.front_silhouette_iou) ?? score(p?.front_iou) ?? score(s?.front_iou) ?? score(s?.front) ?? score(measurements?.front_iou),
    side: score(m?.side_silhouette_iou) ?? score(p?.side_iou) ?? score(s?.side_iou) ?? score(s?.side) ?? score(measurements?.side_iou),
  };
}

function parityAxisRatio(p: Parity | null): number | null {
  return score(p?.metrics?.axis_aligned_face_ratio)
    ?? score(p?.measurements?.curvature?.axis_aligned_face_ratio);
}
function parityAxisMax(p: Parity | null): number | null {
  return score(p?.thresholds?.axis_aligned_face_ratio_max)
    ?? score(p?.thresholds?.max_axis_aligned_face_ratio) ?? 0.65;
}
function parityIouMin(p: Parity | null): number | null {
  return score(p?.thresholds?.iou_min) ?? score(p?.thresholds?.min_front_iou) ?? 0.72;
}
function parityCorrelation(p: Parity | null): number | null {
  const c = p?.metrics?.texture_histogram_correlation ?? null;
  return score(c?.mean) ?? score(c?.front) ?? score(p?.measurements?.mean_colour_correlation);
}
function parityCorrMin(p: Parity | null): number | null {
  return score(p?.thresholds?.histogram_correlation_min)
    ?? score(p?.thresholds?.min_colour_correlation) ?? 0.45;
}
function parityReasons(p: Parity | null): string[] {
  const codes = Array.isArray(p?.reason_codes) ? p.reason_codes : [];
  const legacy = Array.isArray(p?.reasons) ? p.reasons.map(String) : [];
  return [...codes, ...legacy].filter((r): r is string => typeof r === "string" && r.trim().length > 0);
}

function antiStickerBox(p: Parity | null): boolean | null {
  if (!p) return null;
  const raw = p.anti_sticker_box_passed ?? p.anti_sticker_box ?? p.no_sticker_box;
  if (typeof raw === "boolean") return raw;
  if (typeof raw === "string") {
    const s = raw.trim().toLowerCase();
    if (["pass", "passed", "ok", "true", "yes", "clear", "clean"].includes(s)) return true;
    if (["fail", "failed", "false", "no", "present", "violation"].includes(s)) return false;
  }
  const reasonText = parityReasons(p).join(" ").toUpperCase();
  if (/STICKER|BOX_GEOMETRY|BLOCKOUT_BUILDER/.test(reasonText)) return false;
  const axis = parityAxisRatio(p);
  const max = parityAxisMax(p);
  if (axis !== null && max !== null) return axis <= max;
  return null;
}

function parityVerdict(p: Parity | null): ParityVerdict {
  if (!p) return "NOT VERIFIED";
  const raw = p.pass ?? p.verdict ?? p.passed ?? p.approved ?? p.result;
  let verdict: ParityVerdict = "NOT VERIFIED";
  if (raw === true) verdict = "APPROVED";
  else if (raw === false) verdict = "REJECTED";
  else if (typeof raw === "string") {
    const s = raw.trim().toUpperCase();
    if (s === "APPROVED" || s === "PASS" || s === "PASSED" || s === "OK") verdict = "APPROVED";
    else if (s === "REJECTED" || s === "FAIL" || s === "FAILED" || s === "BLOCKED") verdict = "REJECTED";
  }
  if (verdict === "APPROVED" && (antiStickerBox(p) === false || parityReasons(p).length > 0)) return "REJECTED";
  return verdict;
}

function parityComparePath(p: Parity | null, assetKey: string): string | null {
  if (!p) return null;
  let found = "";
  for (const key of ["parity_compare", "compare_path", "compare", "image"] as const) {
    const value = p[key];
    if (typeof value === "string" && value.trim() !== "") { found = value.trim(); break; }
  }
  if (!found) {
    const artifact = typeof p.artifacts?.comparison === "string" ? p.artifacts.comparison.trim() : "";
    if (artifact) found = artifact;
  }
  if (!found) {
    const fallback = typeof p.path === "string" ? p.path.trim() : "";
    if (!/parity/i.test(fallback) || !/\.png$/i.test(fallback)) return null;
    found = fallback;
  }
  return found.includes("/") || !assetKey ? found : "art/forge/" + assetKey + "/parity/" + found;
}

function scoreText(value: number | null): string {
  return value === null ? "—" : String(value);
}

const metricTone = (value: number | null, min: number | null) =>
  value === null || min === null ? "text-ink-2" : value >= min ? "text-pill-active-fg" : "text-pill-pro-fg";
const axisTone = (value: number | null, max: number | null) =>
  value === null || max === null ? "text-ink-2" : value <= max ? "text-pill-active-fg" : "text-pill-pro-fg";
const trimTextStyle = { textBox: "trim-both cap alphabetic" } as unknown as CSSProperties;
const contrastOnApproved = { color: "contrast-color(var(--color-pill-active-bg))" } as CSSProperties;
const contrastOnRejected = { color: "contrast-color(var(--color-pill-pro-bg))" } as CSSProperties;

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
  const [parity, setParity] = useState<Parity | null>(null);
  const [parityError, setParityError] = useState("");
  const [manifest, setManifest] = useState("");
  const [busy, setBusy] = useState<Busy>("");
  const [message, setMessage] = useState("");
  const [pipeline, setPipeline] = useState<PipelineState>({ sheet: "idle", validate: "idle", mesh: "idle", parity: "idle" });
  const [pipelineError, setPipelineError] = useState("");
  const [autoproduceReceipt, setAutoproduceReceipt] = useState<AutoproduceReceipt | null>(null);
  const [autoproduceSeed, setAutoproduceSeed] = useState("42");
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
    if (r && aliveRef.current) {
      setStatus(r);
      if (r.parity) setParity(r.parity);
    }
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

  const sheetTokens = useCallback((): Record<string, unknown> =>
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
        },
  [mode, subject, rig, baseSheet, dimensions, styleTokens]);

  const generateSheet = async () => {
    setBusy("sheet");
    const tokens = sheetTokens();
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

  const fetchParity = useCallback(async (sheet?: string): Promise<boolean> => {
    if (!slug) return false;
    setParityError("");
    try {
      const r = await call<{ parity?: Parity | null }>(
        projUrl(slug, "/assets/forge/parity_gate"),
        { asset: assetKey, ...(sheet ? { sheet_path: sheet } : {}) },
        { method: "POST", timeoutMs: 120000 },
      );
      if (!aliveRef.current) return false;
      if (!r.ok) {
        setParity(null);
        setParityError(r.httpStatus === 404
          ? "This OpenRO build does not expose forge/parity_gate yet."
          : r.error || "The parity gate could not be evaluated.");
        setMessage("Parity gate unavailable. No scores were reported.");
        return false;
      }
      const result = r.parity ?? (r as unknown as Parity);
      if (!result || typeof result !== "object") {
        setParity(null);
        setParityError("The parity gate returned no result. No scores were reported.");
        setMessage("Parity gate returned no result.");
        return false;
      }
      setParity(result);
      setMessage("Parity gate finished: " + parityVerdict(result).toLowerCase() + ".");
      return true;
    } catch {
      if (!aliveRef.current) return false;
      setParity(null);
      setParityError("Could not reach the parity gate. No scores were reported.");
      setMessage("Could not reach the parity gate.");
      return false;
    }
  }, [slug, assetKey]);

  const runParityGate = async () => {
    setBusy("parity");
    await fetchParity();
    if (aliveRef.current) setBusy("");
  };

  const runFullPipeline = async () => {
    if (!slug || busy !== "") return;
    setBusy("pipeline");
    setPipelineError("");
    setPipeline({ sheet: "idle", validate: "idle", mesh: "idle", parity: "idle" });
    const mark = (id: PipelineStep, state: "running" | "done" | "failed") =>
      setPipeline((p) => ({ ...p, [id]: state }));
    const stop = (id: PipelineStep, text: string) => {
      mark(id, "failed");
      setPipelineError(text);
      setMessage(text);
      if (aliveRef.current) setBusy("");
    };
    try {
      // 1. Deterministic local DRAFT sheet (labelled, never an AI render).
      mark("sheet", "running");
      const sheetResult = await act<ForgeResponse>("sheet", {
        mode,
        tokens: sheetTokens(),
        reference: reference || undefined,
        draft: true,
      }, 60000);
      if (!sheetResult?.sheet_path) {
        stop("sheet", "The draft sheet was not recorded. No further step ran.");
        return;
      }
      setSheetPath(sheetResult.sheet_path);
      setPrompt(sheetResult.prompt || "");
      setGenerateRequest(sheetResult.generate_request || null);
      mark("sheet", "done");

      // 2. The unmodified strict validator. call() reports body ok:false as a
      // failure, so read the passed field directly to surface the exact reasons.
      mark("validate", "running");
      const validation = await call<{ passed?: boolean; reasons?: unknown[]; error?: string }>(
        projUrl(slug, "/assets/forge/sheet_validate"),
        { asset: assetKey, sheet_path: sheetResult.sheet_path },
        { method: "POST", timeoutMs: 120000 },
      );
      if (!aliveRef.current) return;
      if (validation.httpStatus !== 200 || validation.passed !== true) {
        const reasons = Array.isArray(validation.reasons)
          ? validation.reasons.map(String).join("; ") : "";
        const text = reasons
          ? "Draft sheet failed the strict validator: " + reasons
          : validation.error || "Draft sheet failed the strict validator. No 3D work was started.";
        toast.error(text);
        stop("validate", text);
        return;
      }
      mark("validate", "done");

      // 3. Local ROCm generation. Fails closed with the exact capability error
      // when the verified stack is absent; no mesh or score is fabricated.
      mark("mesh", "running");
      const meshResult = await act<ForgeResponse>("sota3d", {
        generate: true,
        sheet_path: sheetResult.sheet_path,
      }, 300000);
      if (!meshResult) {
        stop("mesh", "3D generation was refused. No mesh or parity score was produced.");
        return;
      }
      if (meshResult.mesh) setMesh(meshResult.mesh);
      mark("mesh", "done");

      // 4. The existing parity_gate path runs the unmodified parity script.
      mark("parity", "running");
      const parityOk = await fetchParity(sheetResult.sheet_path);
      mark("parity", parityOk ? "done" : "failed");
      if (!parityOk) setPipelineError("The parity gate did not report scores. No result was fabricated.");
      await refresh();
    } finally {
      if (aliveRef.current) setBusy("");
    }
  };

  const autoproduce = async () => {
    if (!slug || busy !== "") return;
    setBusy("autoproduce");
    setAutoproduceReceipt(null);
    setMessage("");
    try {
      const body = {
        asset: assetKey,
        mode: mode === "prop_tool_sheet" ? "prop" : "character",
        subject: subject || undefined,
        reference: reference || undefined,
        style: mode === "prop_tool_sheet" ? styleTokens : undefined,
        seed: Number(autoproduceSeed) || 42,
      };
      const r = await call<AutoproduceReceipt>(
        projUrl(slug, "/assets/forge/autoproduce"),
        body,
        { method: "POST", timeoutMs: 900000 },
      );
      if (!aliveRef.current) return;
      if (!r.ok) {
        const text = r.error || "Autoproduce failed.";
        toast.error(text);
        setMessage(text);
        return;
      }
      setAutoproduceReceipt(r);
      setMessage(
        "Autoproduce finished. Parity " + receiptParityWord(r.parityPassed) +
          (r.uploaded === false ? "; nothing was uploaded." : "."),
      );
      if (r.sheetPath) setSheetPath(r.sheetPath);
      if (r.parity) setParity(r.parity);
      await refresh();
    } catch {
      if (!aliveRef.current) return;
      const text = "Could not reach the local autoproduce pipeline.";
      toast.error(text);
      setMessage(text);
    } finally {
      if (aliveRef.current) setBusy("");
    }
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
  const asb = antiStickerBox(parity);
  const axisRatio = parityAxisRatio(parity);
  const axisMax = parityAxisMax(parity);
  const scores = parityScores(parity);
  const iouMin = parityIouMin(parity);
  const correlation = parityCorrelation(parity);
  const corrMin = parityCorrMin(parity);
  const reasons = parityReasons(parity);
  const compareUrl = preview(parityComparePath(parity, assetKey));
  const verdict = parityVerdict(parity);
  const receiptProv = autoproduceReceipt?.sheetProvenance ?? null;
  const receiptParity = receiptParityWord(autoproduceReceipt?.parityPassed);
  const receiptUpload = receiptUploadWord(autoproduceReceipt?.uploaded);
  const receiptSheetSha = textOrNull(autoproduceReceipt?.sheetSha256);
  const receiptMeshSha = textOrNull(autoproduceReceipt?.meshSha256);
  const provSchema = textOrNull(receiptProv?.schema);
  const provGenerator = textOrNull(receiptProv?.generator);
  const provArtSha = textOrNull(receiptProv?.artSourceSha256);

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

      <fieldset className="flex flex-col gap-2 rounded-card border border-hairline bg-board/35 px-2.5 py-2">
        <legend className="px-1 text-sm font-medium text-ink">Full Forge pipeline</legend>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button type="button" variant="default" size="xs" onClick={() => void runFullPipeline()}
            disabled={busy !== "" || !slug || (stage !== "idle" && stage !== "rejected" && stage !== "sheet")}
            aria-label="Run full Forge pipeline" className="max-md:min-h-11">
            <Sparkles className="size-3.5" strokeWidth={1.5} aria-hidden />
            <span>{busy === "pipeline" ? "Running pipeline…" : "Run full Forge pipeline"}</span>
          </Button>
          {PIPELINE_STEPS.map((s, i) => (
            <span key={s.id} className="flex items-center gap-1.5">
              {i > 0 && <span aria-hidden className="text-ink-2">→</span>}
              <Badge data-pipeline-step={s.id} data-state={pipeline[s.id]}
                className={"border-transparent px-2 py-0.5 font-mono text-xs " +
                  (pipeline[s.id] === "done" ? "bg-pill-active-bg text-pill-active-fg"
                    : pipeline[s.id] === "failed" ? "bg-pill-pro-bg text-pill-pro-fg"
                    : pipeline[s.id] === "running" ? "bg-tag-sky-bg text-tag-sky-fg"
                    : "bg-surface text-ink-2")}>
                {s.label}
              </Badge>
            </span>
          ))}
        </div>
        <p className="text-xs leading-relaxed text-ink-2">
          Draft sheet (deterministic, labelled DRAFT) → unmodified strict validator → local ROCm generation only when capability is verified → unmodified parity gate. A failed step stops the pipeline; no score is shown unless the gate reports it.
        </p>
        {pipelineError && (
          <p role="alert" className="text-xs leading-relaxed text-pill-pro-fg">{pipelineError}</p>
        )}
      </fieldset>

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
                    <option value="R15">R15: standard avatar</option>
                    <option value="R6">R6: blocky avatar</option>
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
                <p className="text-xs text-ink-2">Roblox studs. Style tokens come from this project’s taste.dna.json.</p>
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
            {sheetPath.includes("draft-sheet.png") && (
              <Badge className="w-fit border-transparent bg-tag-sky-bg px-1.5 py-0.5 text-xs text-tag-sky-fg">
                DRAFT sheet: deterministic placeholder, validated before any 3D work
              </Badge>
            )}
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
                {String(audit.triangles_before ?? "?")} → {String(audit.triangles_after ?? "?")} triangles, ground {String(audit.ground_axis ?? "Y")}=0, textures preserved: {String(audit.textures_preserved ?? false)}
              </p>
            )}
            {qc && (
              <div className="rounded-sm border border-hairline bg-surface p-2 text-xs text-ink-2">
                <span>QC: {qc.passed ? "passed" : "issues"}, </span>
                <span>{String(qc.model?.triangles ?? 0)} triangles, </span>
                <span>{Array.isArray(qc.defects) ? qc.defects.length : 0} defect(s)</span>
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

          <fieldset className="flex flex-col gap-2 rounded-card border border-hairline bg-board/35 p-2.5">
            <legend className="px-1 text-sm font-medium text-ink">5. Reference parity gate</legend>
            <div className="flex flex-wrap items-center gap-1.5">
              <Button type="button" variant="outline" size="xs" onClick={() => void runParityGate()}
                disabled={busy !== "" || !slug} aria-label="Run parity gate" className="max-md:min-h-11">
                <ScanFace className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{busy === "parity" ? "Checking…" : "Run parity gate"}</span>
              </Button>
              <Badge className="border-transparent bg-surface px-1.5 py-0.5 text-xs text-ink-2">Gate-owned verdict</Badge>
            </div>

            {!parity ? (
              <div className="flex flex-col gap-1 rounded-sm border border-hairline bg-surface px-3 py-2 text-sm text-ink-2"
                role={busy === "parity" ? "status" : undefined}>
                <p className="flex items-center gap-1.5">
                  <ImageIcon className="size-4 shrink-0" strokeWidth={1.5} aria-hidden />
                  <span>{busy === "parity" ? "Checking parity gate…" : parityError || "No parity result yet for this asset."}</span>
                </p>
                <p className="text-xs leading-relaxed">
                  Expected action: run <code className="font-mono text-ink">forge/parity_gate</code> after Blender polish.
                  No scores are shown until the gate reports them.
                </p>
              </div>
            ) : (
              <article data-parity-result aria-labelledby="forge-parity-title"
                className="flex flex-col gap-2 rounded-sm border border-hairline bg-surface p-2.5">
                <header className="flex flex-wrap items-center gap-1.5">
                  <h3 id="forge-parity-title" className="text-sm font-medium text-ink">Parity result</h3>
                  <Badge data-parity-verdict={verdict}
                    className={"border-transparent px-2 py-0.5 font-mono text-xs font-semibold " +
                      (verdict === "APPROVED" ? "bg-pill-active-bg text-pill-active-fg"
                        : verdict === "REJECTED" ? "bg-pill-pro-bg text-pill-pro-fg" : "bg-surface text-ink-2")}
                    style={verdict === "APPROVED" ? contrastOnApproved : verdict === "REJECTED" ? contrastOnRejected : undefined}>
                    {verdict === "APPROVED" ? <Check className="size-3.5" strokeWidth={2} aria-hidden />
                      : verdict === "REJECTED" ? <X className="size-3.5" strokeWidth={2} aria-hidden />
                        : <ScanFace className="size-3.5" strokeWidth={1.5} aria-hidden />}
                    <span style={trimTextStyle}>{verdict}</span>
                  </Badge>
                  <Badge className="border-hairline bg-surface px-2 py-0.5 text-xs text-ink-2">
                    {asb === true ? <Check className="size-3.5" strokeWidth={2} aria-hidden />
                      : asb === false ? <X className="size-3.5" strokeWidth={2} aria-hidden />
                        : <ScanFace className="size-3.5" strokeWidth={1.5} aria-hidden />}
                    <span style={trimTextStyle}
                      className={asb === null ? "text-ink-2" : asb ? "text-pill-active-fg" : "text-pill-pro-fg"}>
                      Anti-Sticker-Box {asb === null ? "UNKNOWN" : asb ? "PASS" : "FAIL"}
                    </span>
                  </Badge>
                </header>

                <div className={"forge-parity " + (compareUrl ? "has-image" : "")}>
                  <div className="flex flex-col justify-center gap-1.5 rounded-sm border border-hairline bg-surface p-2 text-xs text-ink-2">
                    <span className="font-medium text-ink">Reference vs 3D turntable</span>
                    <dl className="grid gap-1">
                      <div className="flex flex-wrap items-baseline justify-between gap-1">
                        <dt>Front Silhouette IoU <span className="font-mono">(≥ {iouMin})</span></dt>
                        <dd className={"font-mono tabular-nums " + metricTone(scores.front, iouMin)} style={trimTextStyle}>
                          {scoreText(scores.front)}
                          {scores.front === null ? null : <span className="ml-1 text-xs">{scores.front >= (iouMin ?? 0) ? "PASS" : "FAIL"}</span>}
                        </dd>
                      </div>
                      <div className="flex flex-wrap items-baseline justify-between gap-1">
                        <dt>Side Silhouette IoU <span className="font-mono">(≥ {iouMin})</span></dt>
                        <dd className={"font-mono tabular-nums " + metricTone(scores.side, iouMin)} style={trimTextStyle}>
                          {scoreText(scores.side)}
                          {scores.side === null ? null : <span className="ml-1 text-xs">{scores.side >= (iouMin ?? 0) ? "PASS" : "FAIL"}</span>}
                        </dd>
                      </div>
                      <div className="flex flex-wrap items-baseline justify-between gap-1">
                        <dt>axis_aligned_face_ratio <span className="font-mono">(≤ {axisMax})</span></dt>
                        <dd className={"font-mono tabular-nums " + axisTone(axisRatio, axisMax)} style={trimTextStyle}>
                          {scoreText(axisRatio)}
                          {axisRatio === null ? null : <span className="ml-1 text-xs">{axisRatio <= (axisMax ?? 1) ? "PASS" : "FAIL"}</span>}
                        </dd>
                      </div>
                      <div className="flex flex-wrap items-baseline justify-between gap-1">
                        <dt>Texture / color correlation <span className="font-mono">(≥ {corrMin})</span></dt>
                        <dd className={"font-mono tabular-nums " + metricTone(correlation, corrMin)} style={trimTextStyle}>
                          {scoreText(correlation)}
                          {correlation === null ? null : <span className="ml-1 text-xs">{correlation >= (corrMin ?? 0) ? "PASS" : "FAIL"}</span>}
                        </dd>
                      </div>
                    </dl>
                  </div>
                  {compareUrl ? (
                    <figure className="flex flex-col gap-1">
                      <img src={compareUrl}
                        alt="Parity comparison: the top row shows isolated reference Front, Side and Back views; the bottom row shows 3D GLB turntable renders."
                        className="block aspect-[3/2] w-full rounded-sm border border-hairline bg-board/50 object-contain"
                        loading="lazy" />
                      <figcaption className="text-xs leading-relaxed text-ink-2">
                        Top: isolated reference Front / Side / Back. Bottom: 3D GLB turntable renders.
                      </figcaption>
                    </figure>
                  ) : (
                    <div className="flex min-h-24 flex-col items-center justify-center gap-1 rounded-sm border border-hairline bg-board/50 p-3 text-center text-xs text-ink-2">
                      <ImageIcon className="size-5" strokeWidth={1.5} aria-hidden />
                      <span>parity_compare.png is missing from this result.</span>
                      <span>Run the parity gate to produce the comparison image.</span>
                    </div>
                  )}
                </div>

                {verdict === "REJECTED" && reasons.length > 0 && (
                  <footer className="flex flex-col gap-1 border-t border-hairline pt-2">
                    <span className="text-xs font-medium text-ink">Deterministic reason codes</span>
                    <ul className="flex flex-wrap gap-1" aria-label="Parity rejection reason codes">
                      {reasons.map((code, i) => (
                        <li key={code + "-" + i}
                          className="rounded-sm border border-hairline bg-board/50 px-1.5 py-0.5 font-mono text-xs text-pill-pro-fg">
                          {code}
                        </li>
                      ))}
                    </ul>
                  </footer>
                )}
              </article>
            )}
          </fieldset>

          <fieldset className="flex flex-col gap-2 rounded-card border border-hairline bg-board/35 p-2.5">
            <legend className="px-1 text-sm font-medium text-ink">6. Autoproduce 3D asset</legend>
            <style>{`
              .forge-autoprogress { animation: forge-autopulse 1.2s ease-in-out infinite; }
              @media (prefers-reduced-motion: reduce) {
                .forge-autoprogress { animation-duration: 6s; }
              }
              @keyframes forge-autopulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.55; } }
            `}</style>
            <div className="flex flex-wrap items-center gap-1.5">
              <Button type="button" variant="default" size="xs" onClick={() => void autoproduce()}
                disabled={busy !== "" || !slug} aria-label="Autoproduce 3D asset" className="max-md:min-h-11 active:translate-y-px motion-reduce:active:translate-y-0 disabled:pointer-events-none disabled:text-ink-3">
                <Sparkles className="size-3.5" strokeWidth={1.5} aria-hidden />
                <span>{busy === "autoproduce" ? "Autoproducing…" : "Autoproduce 3D asset"}</span>
              </Button>
              <label htmlFor="forge-autoproduce-seed" className="text-sm text-ink-2">Seed</label>
              <input id="forge-autoproduce-seed" type="number" inputMode="numeric" value={autoproduceSeed}
                onChange={(e) => setAutoproduceSeed(e.target.value)} disabled={busy !== ""}
                className="w-20 min-h-11 rounded-sm border border-hairline bg-surface px-2 text-sm text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus" />
            </div>
            {busy === "autoproduce" && (
              <progress className="forge-autoprogress h-1.5 w-full" aria-label="Autoproducing 3D asset" />
            )}
            {autoproduceReceipt && (
              <div data-autoproduce-receipt className="flex flex-col gap-1 rounded-sm border border-hairline bg-surface p-2 text-xs text-ink-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge data-parity-state={receiptParity}
                    className={"px-2 py-0.5 text-xs " + (receiptParity === "passed"
                      ? "border-transparent bg-pill-active-bg text-pill-active-fg"
                      : receiptParity === "failed"
                        ? "border-transparent bg-pill-pro-bg text-pill-pro-fg"
                        : "border-hairline bg-surface")}>
                    Parity {receiptParity}
                  </Badge>
                  <Badge data-upload-state={receiptUpload} className="border-hairline bg-surface px-2 py-0.5 text-xs">
                    {receiptUpload}
                  </Badge>
                </div>
                <span className="break-words">Sheet: {autoproduceReceipt.sheetPath || "—"}</span>
                <span>Builder: {autoproduceReceipt.builder || "—"}</span>
                {(receiptSheetSha || receiptMeshSha) && (
                  <div className="flex flex-wrap gap-x-3 gap-y-0.5">
                    {receiptSheetSha && (
                      <span>Sheet sha256 <code className="font-mono text-ink" title={receiptSheetSha}>{shortHash(receiptSheetSha)}</code></span>
                    )}
                    {receiptMeshSha && (
                      <span>Mesh sha256 <code className="font-mono text-ink" title={receiptMeshSha}>{shortHash(receiptMeshSha)}</code></span>
                    )}
                  </div>
                )}
                {receiptProv && (
                  <div role="group" aria-label="Sheet provenance" className="flex flex-wrap gap-x-3 gap-y-0.5">
                    {provSchema && <span>Schema: {provSchema}</span>}
                    {provGenerator && <span>Generator: {provGenerator}</span>}
                    {provArtSha && (
                      <span>Reframe source sha256 <code className="font-mono text-ink" title={provArtSha}>{shortHash(provArtSha)}</code></span>
                    )}
                  </div>
                )}
                {!!autoproduceReceipt.errors?.length && (
                  <ul aria-label="Autoproduce errors" className="flex flex-col gap-0.5 text-pill-pro-fg">
                    {autoproduceReceipt.errors.map((err, i) => <li key={i}>{err}</li>)}
                  </ul>
                )}
              </div>
            )}
            <p className="text-xs leading-relaxed text-ink-2">
              Renders a real three-view sheet on this machine, validates it, builds a mesh, then runs the unmodified parity gate. Nothing is uploaded.
            </p>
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
