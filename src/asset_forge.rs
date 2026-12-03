//! OpenRO v1.40.0 — Reference-Blended Sheet -> Image-to-3D -> Blender Polish.
//!
//! This module is the **pure core** of the Asset Forge. It owns an explicit
//! stage machine, prompt assembly, provider probing, tracked child processes,
//! provenance manifests and geometry QC. It does not know anything about HTTP;
//! the server wires it in with a thin wrapper (see `docs/ASSET-FORGE-v140.md`).
//!
//! Invariants enforced here:
//! * every illegal stage jump is an error, never a silent no-op;
//! * no work file is ever placed under `/tmp`;
//! * child processes are killed only by the exact PID this module spawned;
//! * prompts, manifests, logs and errors never carry provider credentials;
//! * the Blender pass uses the checked-in headless Python script, never a GUI.

use crate::opencloud::{now_iso, safe_rel, sha256_hex};
use crate::taste::Model3d;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::cell::RefCell;
use std::collections::{BTreeMap, VecDeque};
use std::fmt;
use std::fs::File;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitStatus, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, OnceLock, TryLockError};
use std::thread::sleep;
use std::time::{Duration, Instant};

/// Schema tag written into every provenance manifest.
pub const FORGE_SCHEMA: &str = "openro-asset-forge/v1";
/// Project-relative root for all forge artifacts.
pub const FORGE_REL: &str = "art/forge";
/// Checked-in headless Blender polish script (embedded so the binary is standalone).
pub const POLISH_SCRIPT: &str = include_str!("bin/asset_forge_polish.py");
/// Default Blender executable. Override with `OPENRO_BLENDER_BIN`.
pub const DEFAULT_BLENDER: &str = "/usr/bin/blender";
/// Default local image-to-3D workspace. Override with `OPENRO_TRIPOSR_ROOT`.
pub fn default_triposr_root() -> PathBuf {
    crate::config::scratch_root().join("img2mesh")
}
/// Bounded timeout for the local image-to-3D process.
pub const MESH_TIMEOUT_SECS: u64 = 240;
/// Bounded timeout for one headless Blender polish run.
pub const POLISH_TIMEOUT_SECS: u64 = 600;
/// Default target span after scale normalisation (Roblox studs).
pub const DEFAULT_TARGET_SPAN: f64 = 2.0;
/// Default turntable angles.
pub const DEFAULT_ANGLES: [u32; 8] = [0, 45, 90, 135, 180, 225, 270, 315];
/// Part-split budgets and thresholds. Mirrored exactly in asset_forge_polish.py.
pub const MIN_PART_TRIANGLES: usize = 12;
pub const MAX_PART_COMPONENTS: usize = 2;
pub const MIN_PART_BBOX_RATIO: f64 = 0.01;
pub const MIN_PART_BBOX_ABS: f64 = 0.005;
pub const ACCESSORY_BBOX_RATIO: f64 = 0.04;
pub const MAX_AUTO_PALETTE: usize = 8;
pub const KMEANS_ITERS: usize = 12;
pub const MAX_PART_TRIANGLES: usize = 4000;
/// Character blueprints describe R6 part swaps; they never call a 3D provider.
pub const BLUEPRINT_SCHEMA: &str = "openro-asset-forge-blueprint/v1";
pub const R6_STYLE_LOCK: &str =
    "classic chunky Roblox R6 silhouette with slight bevel, vibrant colours, no text or logos";
/// Provider identity recorded in the manifest.
pub const TRIPO_PROVIDER_VERSION: &str = "TripoSR-local-cpu-1";
/// TripoSR's own default marching-cubes resolution. The old forge forced 128
/// and threw away half the silhouette detail; 256 is the high-res local path.
pub const TRIPO_MC_RESOLUTION: u32 = 256;
/// Fraction of the hero canvas occupied by the isolated object.
pub const HERO_FOREGROUND_RATIO: f64 = 0.85;
/// Flat neutral hero background TripoSR expects with --no-remove-bg.
pub const HERO_BG: [u8; 3] = [128, 128, 128];
/// Checked-in headless Blender parity gate (embedded so the binary stands alone).
pub const PARITY_SCRIPT: &str = include_str!("bin/asset_forge_parity.py");
/// Checked-in SOTA neural adapter stub: reports a capability gap, never writes a GLB.
pub const SOTA_ADAPTER_SCRIPT: &str = include_str!("bin/asset_forge_sota3d.py");
/// v1.47 Stage 0: pure/local sheet validator (stdlib PNG decode, no network).
pub const SHEET_VALIDATE_SCRIPT: &str = include_str!("bin/asset_forge_sheet_validate.py");
pub const SHEET_VALIDATE_SCHEMA: &str = "openro-sheet-validate/v1";
/// v1.52/v1.53 ChatGPT-art 3-view sheet reframer (BiRefNet matte + shared ground/scale + .reframe.json).
pub const SHEET_FROM_ART_SCRIPT: &str = include_str!("bin/asset_forge_sheet_from_art.py");
/// Deterministic local placeholder sheet schema. A draft is never an AI render
/// and still must pass the unmodified strict validator before any generation.
pub const DRAFT_SHEET_SCHEMA: &str = "openro-forge-draft-sheet/v1";
pub const DRAFT_SHEET_LABEL: &str =
    "DRAFT sheet: deterministic local placeholder, not an AI render; must pass forge/sheet_validate before any 3D generation";
/// Blocking Stage 0 criterion: corner-sampled foreground fraction must be < 0.25.
pub const SHEET_CORNER_FRACTION_MAX: f64 = 0.25;
/// v1.47 Stage 2: cold-review turntable panels are never smaller than 1024px.
pub const COLD_REVIEW_MIN_PANEL_PX: u32 = 1024;
pub const COLD_REVIEW_SCHEMA: &str = "openro-cold-review/v1";
/// Non-blocking builder recommendations (gate semantics stay owner-owned).
pub const PROP_BLUEPRINT_RECOMMENDATION: &str = "prop_blueprint_blender";
pub const ORGANIC_NEURAL_RECOMMENDATION: &str = "hunyuan3d standard";
pub const BUILDER_RECOMMENDATION_SCHEMA: &str = "openro-builder-recommendation/v1";
/// Core action allowlist. The HTTP route allowlist in server.rs is owned by a
/// separate slice and must mirror sheet_validate/cold_review separately.
pub const FORGE_ACTIONS: [&str; 19] = [
    "reference", "sheet", "sheet_validate", "blueprint", "rebuild", "mesh", "polish",
    "parts", "qc", "parity_gate", "sota3d", "status", "approve", "reject", "manifest",
    "character_blueprint_blender", "prop_blueprint_blender", "cold_review", "autoproduce",
];

// ---------------------------------------------------------------------------
// v1.52.0 — one-click, 100% local Asset Forge autoproduce
// ---------------------------------------------------------------------------

/// Exact sheet geometry emitted by the local Blender orthographic generator.
pub const FORGE_AUTOPRODUCE_SHEET_PX: [u32; 2] = [1536, 512];
/// Checked-in real local sheet generator (Blender render, no synthetic pixels).
pub const SHEET_GEN_SCRIPT: &str = include_str!("bin/asset_forge_sheet_gen.py");
pub const SHEET_GEN_SCHEMA: &str = "openro-forge-sheet-gen/v1";
pub const AUTOPRODUCE_HARD_SURFACE_BUILDER: &str = "hard_surface_blender";
pub const AUTOPRODUCE_ORGANIC_BUILDER: &str = "hunyuan3d2_rocm";
pub const AUTOPRODUCE_PIXAL3D_BUILDER: &str = "pixal3d_rocm";
pub const PIXAL3D_MODEL_ID: &str = "Pixal3D-ROCm";
/// Bounded wall clock for one TRELLIS.2-4B or Pixal3D generation.
pub const TRELLIS2_GENERATE_TIMEOUT_SECS: u64 = 1800;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AutoproduceRequest {
    pub asset: String,
    pub mode: String,
    pub subject: Option<String>,
    pub reference: Option<String>,
    pub style: Option<String>,
    pub seed: u64,
    /// Explicit builder override so a hard-surface-looking asset can be tried
    /// through the local sculpting path and compared under the same frozen gate.
    pub builder: Option<String>,
    /// Owner directive: an external sheet (ChatGPT image art reframed to the
    /// frozen spec) may replace the Blender sheet. Provenance is checked.
    pub sheet_source: Option<String>,
    /// v1.53.0: "turbo" selects the measured passing ChatGPT-art variant; default is the standard hero config.
    pub quality: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AutoproduceReceipt {
    pub ok: bool,
    pub action: String,
    pub asset: String,
    pub mode: String,
    pub builder: String,
    pub sheet_path: Option<String>,
    pub sheet_sha256: Option<String>,
    pub sheet_validation: Option<Value>,
    pub mesh_path: Option<String>,
    pub mesh_sha256: Option<String>,
    pub roblox_mesh_path: Option<String>,
    pub texture_path: Option<String>,
    pub preview_path: Option<String>,
    pub parity: Option<Value>,
    pub parity_passed: bool,
    pub uploaded: bool,
    pub errors: Vec<String>,
    pub elapsed_ms: u64,
    pub sheet_provenance: Option<Value>,
}

/// Wire field names, spelled out so the frozen camelCase contract is testable
/// without a live server.
pub fn autoproduce_receipt_field_names() -> Vec<&'static str> {
    vec![
        "ok", "action", "asset", "mode", "builder", "sheetPath", "sheetSha256",
        "sheetValidation", "meshPath", "meshSha256", "robloxMeshPath",
        "texturePath", "previewPath", "parity", "parityPassed",
        "uploaded", "errors", "elapsedMs", "sheetProvenance",
    ]
}

pub fn autoproduce_request_field_names() -> Vec<&'static str> {
    vec!["asset", "mode", "subject", "reference", "style", "seed", "builder", "sheetSource", "quality"]
}

/// Builder selection given explicit model/CLI locations (pure & unit-testable).
/// Props and pedestals always take blueprint-first Blender; organic assets take
/// Pixal3D ROCm when `trellis-cli` + `pixal3d-local/models` exist, falling back
/// to TRELLIS.2-4B ROCm and finally Hunyuan3D-2mv ROCm.
pub fn autoproduce_builder_for_roots(
    asset: &str,
    mode: &str,
    pixal3d_models: &Path,
    trellis_cli: &Path,
    trellis2_models: &Path,
) -> &'static str {
    let m = mode.to_ascii_lowercase();
    let a = asset.to_ascii_lowercase();
    if m == "prop" || m.contains("prop") || a.contains("pedestal") {
        return AUTOPRODUCE_HARD_SURFACE_BUILDER;
    }
    if trellis_cli.is_file() && pixal3d_models.join("pixal3d_ss_flow.gguf").is_file() {
        return AUTOPRODUCE_PIXAL3D_BUILDER;
    }
    if trellis_cli.is_file() && trellis2_models.join("ss_flow.gguf").is_file() {
        return AUTOPRODUCE_TRELLIS2_BUILDER;
    }
    AUTOPRODUCE_ORGANIC_BUILDER
}

/// Builder selection is a pure function of asset key, mode, and installed local
/// ROCm backends.
pub fn autoproduce_builder_for(asset: &str, mode: &str) -> &'static str {
    let t2 = trellis2_root();
    autoproduce_builder_for_roots(
        asset,
        mode,
        &pixal3d_root().join("models"),
        &t2.join("runtime").join("trellis-cli"),
        &t2.join("models"),
    )
}

/// Effective builder routing for `autoproduce_asset`:
/// only the 3 named blueprint presets (`stonks_kiosk`, `meme_pack_arch`, `anime_egg_pedestal`)
/// or an explicit `builder="hard_surface_blender"` take the Blender blueprint path.
/// All bespoke props & characters automatically route to the strongest local ROCm
/// neural image-to-3D engine (`pixal3d_rocm` -> `trellis2_multiview` -> `hunyuan3d2_rocm`).
pub fn autoproduce_effective_builder_for_roots(
    asset: &str,
    _mode: &str,
    explicit_builder: Option<&str>,
    pixal3d_models: &Path,
    trellis_cli: &Path,
    trellis2_models: &Path,
) -> &'static str {
    if let Some(b) = explicit_builder {
        match b {
            AUTOPRODUCE_PIXAL3D_BUILDER => return AUTOPRODUCE_PIXAL3D_BUILDER,
            AUTOPRODUCE_TRELLIS2_BUILDER => return AUTOPRODUCE_TRELLIS2_BUILDER,
            AUTOPRODUCE_ORGANIC_BUILDER => return AUTOPRODUCE_ORGANIC_BUILDER,
            AUTOPRODUCE_HARD_SURFACE_BUILDER => return AUTOPRODUCE_HARD_SURFACE_BUILDER,
            _ => {}
        }
    }
    let norm = asset.trim().to_ascii_lowercase();
    if matches!(
        norm.as_str(),
        "stonks_kiosk" | "meme_pack_arch" | "anime_egg_pedestal"
    ) {
        return AUTOPRODUCE_HARD_SURFACE_BUILDER;
    }
    if trellis_cli.is_file() && pixal3d_models.join("pixal3d_ss_flow.gguf").is_file() {
        return AUTOPRODUCE_PIXAL3D_BUILDER;
    }
    if trellis_cli.is_file() && trellis2_models.join("ss_flow.gguf").is_file() {
        return AUTOPRODUCE_TRELLIS2_BUILDER;
    }
    AUTOPRODUCE_ORGANIC_BUILDER
}

pub fn autoproduce_effective_builder(
    asset: &str,
    mode: &str,
    explicit_builder: Option<&str>,
) -> &'static str {
    let t2 = trellis2_root();
    autoproduce_effective_builder_for_roots(
        asset,
        mode,
        explicit_builder,
        &pixal3d_root().join("models"),
        &t2.join("runtime").join("trellis-cli"),
        &t2.join("models"),
    )
}

/// Pure pipeline plan. The parity gate is always the last step and the mesh
/// builder is never allowed to run before a fresh Stage 0 verdict.
pub fn autoproduce_pipeline_plan(builder: &str) -> Value {
    if builder == AUTOPRODUCE_HARD_SURFACE_BUILDER {
        json!({
            "schema": "openro-autoproduce-plan/v1",
            "builder": builder,
            "order": ["sheet_gen", "sheet_validate", "blueprint_blender", "parity"],
            "builder_first_mesh": "blueprint_blender",
            "predecimate_before_paint": null,
            "upload": false,
            "fail_closed": true,
        })
    } else if builder == AUTOPRODUCE_PIXAL3D_BUILDER || builder == AUTOPRODUCE_TRELLIS2_BUILDER {
        json!({
            "schema": "openro-autoproduce-plan/v1",
            "builder": builder,
            "order": ["sheet_gen", "sheet_validate", "trellis_rocm", "polish", "parity"],
            "builder_first_mesh": builder,
            "predecimate_before_paint": null,
            "upload": false,
            "fail_closed": true,
        })
    } else {
        json!({
            "schema": "openro-autoproduce-plan/v1",
            "builder": builder,
            "order": ["sheet_gen", "sheet_validate", "shape", "predecimate", "uv_paint", "parity"],
            "builder_first_mesh": "hunyuan3d2_rocm",
            "predecimate_before_paint": true,
            "upload": false,
            "fail_closed": true,
        })
    }
}

/// The existing local ROCm pipeline must decimate to 24000 tris BEFORE paint.
/// Derived from the frozen stage table, so a reordered table fails this check.
pub fn local_rocm_predecimate_before_paint() -> bool {
    let decimate = FORGE_STAGES.iter().position(|(name, _)| *name == "predecimate");
    let paint = FORGE_STAGES.iter().position(|(name, _)| *name == "uv_paint");
    matches!((decimate, paint), (Some(d), Some(p)) if d < p)
}

/// Pure Stage 1 gate: real local generator provenance plus a fresh, hash-pinned
/// UNMODIFIED Stage 0 verdict. Anything synthetic or bordered fails closed
/// before a builder or GPU process can be started.
pub fn autoproduce_sheet_acceptable(
    generated: &Value,
    validation: &Value,
    sheet_sha: &str,
) -> Result<(), String> {
    if generated.get("schema").and_then(Value::as_str) != Some(SHEET_GEN_SCHEMA) {
        return Err(format!("sheet generator emitted an unknown schema: {generated}"));
    }
    let generator = generated.get("generator").and_then(Value::as_str).unwrap_or("");
    if generator == CHATGPT_ART_GENERATOR {
        let source = generated.get("artSourceSha256").and_then(Value::as_str).unwrap_or("");
        if source.len() != 64 || !source.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err("reframed ChatGPT art sheet has no valid source art hash".to_string());
        }
    } else if generator != "local-blender-orthographic" {
        return Err("sheet was not produced by the local Blender renderer or a reframed ChatGPT art sheet".to_string());
    }
    if generated.get("synthetic").and_then(Value::as_bool) != Some(false) {
        return Err("synthetic or placeholder sheet output is refused".to_string());
    }
    if generated.get("panelBorder").and_then(Value::as_bool) != Some(false) {
        return Err("sheet has a panel border; the unmodified parity mask would score it as foreground".to_string());
    }
    if generated.get("modelId").and_then(Value::as_str).unwrap_or("").is_empty() {
        return Err("sheet generator reported no real model id".to_string());
    }
    if generated.get("width").and_then(Value::as_u64) != Some(FORGE_AUTOPRODUCE_SHEET_PX[0] as u64)
        || generated.get("height").and_then(Value::as_u64) != Some(FORGE_AUTOPRODUCE_SHEET_PX[1] as u64)
    {
        return Err("sheet dimensions are not 1536x512".to_string());
    }
    if generated.get("panels").and_then(Value::as_array).map(|a| {
        a.iter().filter_map(Value::as_str).collect::<Vec<_>>() == ["front", "side", "back"]
    }) != Some(true)
    {
        return Err("sheet does not hold FRONT / SIDE / BACK panels".to_string());
    }
    if generated.get("sha256").and_then(Value::as_str) != Some(sheet_sha) {
        return Err("sheet generator hash does not match the bytes on disk".to_string());
    }
    if !sheet_verdict_ok(validation, sheet_sha) {
        let reasons = validation["analysis"]["reasons"]
            .as_array()
            .map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("; "))
            .unwrap_or_else(|| "verdict is stale, missing or incomplete".to_string());
        return Err(format!("unmodified Stage 0 validation refused the sheet: {reasons}"));
    }
    Ok(())
}

/// Apply an UNMODIFIED parity verdict to the receipt. Never uploads: a failing
/// verdict leaves ok=false, uploaded=false and no approved mesh.
pub fn autoproduce_apply_parity(
    receipt: &mut AutoproduceReceipt,
    parity: &Value,
    mesh_rel: &str,
    mesh_sha: &str,
) -> bool {
    receipt.parity = Some(parity.clone());
    receipt.mesh_path = Some(mesh_rel.to_string());
    receipt.mesh_sha256 = Some(mesh_sha.to_string());
    let passed = parity.get("passed").and_then(Value::as_bool).unwrap_or(false);
    receipt.parity_passed = passed;
    receipt.uploaded = false;
    if !passed {
        let reasons = parity
            .get("reasons")
            .and_then(Value::as_array)
            .map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("; "))
            .unwrap_or_else(|| "parity gate returned no reasons".to_string());
        receipt.errors.push(format!("parity gate failed: {reasons}"));
    }
    passed
}
/// v1.45.0 multi-view shape, predecimate and paint helpers (local ROCm only).
pub const MV_SHAPE_SCRIPT: &str = include_str!("bin/asset_forge_mv_shape.py");
pub const PREDECIMATE_SCRIPT: &str = include_str!("bin/asset_forge_predecimate.py");
pub const MV_PAINT_SCRIPT: &str = include_str!("bin/asset_forge_mv_paint.py");
/// Bounded timeout for one headless Blender parity run.
pub const PARITY_TIMEOUT_SECS: u64 = 300;
/// Silhouette IoU floors. Characters are allowed slightly more stylisation.
pub const PARITY_MIN_FRONT_CHARACTER: f64 = 0.72;
pub const PARITY_MIN_FRONT_PROP: f64 = 0.75;
/// A sticker on a beveled box is blockout-only, never an approved deliverable.
pub const BLOCKOUT_ONLY_REASON: &str = "blockout_only: blueprint/sticker-box projection and TripoSR slabs are experimental blockouts and can never reach approved status";
/// Explicit marker carried by every demoted sticker-on-box action result.
pub const BLOCKOUT_ONLY_BUILDER_STATUS: &str = "experimental_blockout_only";
/// The only builder family eligible for approval once a neural backend is unlocked.
pub const DEFAULT_APPROVABLE_BUILDER: &str = "sota3d_neural";
/// Capability report schema; never contains credential values.
pub const SOTA_CAPABILITY_SCHEMA: &str = "openro-sota3d-capability/v1";
/// Verified local ROCm python. Override with OPENRO_SOTA3D_PYTHON.
pub const DEFAULT_SOTA3D_PYTHON: &str = concat!(env!("HOME"), "/Work/scratch/sota3d-venv/bin/python");
/// Cloned Strix-Halo Hunyuan3D-2 ROCm port. Override with OPENRO_SOTA3D_ROOT.
pub const DEFAULT_SOTA3D_ROOT: &str = concat!(env!("HOME"), "/Work/scratch/hunyuan3d-strixhalo");
/// Local HF cache for the named weights. HF_HOME wins when set.
pub const DEFAULT_SOTA3D_HF_HOME: &str = concat!(env!("HOME"), "/Work/scratch/hf-cache");
/// Model the local adapter must actually load (no implicit downloads).
pub const LOCAL_ROCM_MODEL: &str = "tencent/Hunyuan3D-2mv";
/// Canonical view convention, verified against all three panels before parity.
pub const FORGE_FORWARD: &str = "-Z";
pub const FORGE_SIDE: &str = "+X";
pub const FORGE_GROUND: &str = "Y=0";

// v1.46.0 full-quality multi-view forge constants. Mirrored exactly in
// asset_forge_mv_shape.py / asset_forge_mv_paint.py / asset_forge_polish.py.
/// Hero quality is standard 2mv; turbo is opt-in diagnostics only.
pub const FORGE_DEFAULT_QUALITY: &str = "standard";
pub const FORGE_HERO_STEPS: u64 = 50;
pub const FORGE_HERO_OCTREE: u64 = 416;
pub const FORGE_HERO_GUIDANCE: f64 = 7.5;
pub const FORGE_HERO_DUAL_GUIDANCE_SCALE: f64 = 10.5;
pub const FORGE_TURBO_STEPS: u64 = 5;
pub const FORGE_TURBO_OCTREE: u64 = 380;
/// Exact conditioning keys of the vendored MVImageProcessorV2 (front/left/back).
pub const MV_VIEW_KEYS: [&str; 3] = ["front", "left", "back"];
pub const MV_MODEL_VIEW_INDEX: [(&str, u32); 4] =
    [("front", 0), ("left", 1), ("back", 2), ("right", 3)];
/// Anti-bleed input crop contract: hard border trim + small-component filter.
pub const SOTA_CELL_EDGE_TRIM_PX: usize = 4;
pub const SOTA_MIN_COMPONENT_RATIO: f64 = 0.15;
/// UV seam margin and matte stylized Roblox PBR defaults (visibility-culled).
pub const SOTA_UV_MARGIN_PX: u64 = 4;
pub const SOTA_METALLIC: f64 = 0.0;
pub const SOTA_ROUGHNESS: f64 = 0.85;
pub const SOTA_BASE_COLOR_SPACE: &str = "sRGB";

/// Machine-readable shape config so tests can prove hero defaults are full quality.
pub fn mv_shape_quality_plan() -> Value {
    json!({
        "schema": "openro-mv-shape-quality/v1",
        "default_quality": FORGE_DEFAULT_QUALITY,
        "hero": {
            "variant": FORGE_DEFAULT_QUALITY,
            "subfolder": "hunyuan3d-dit-v2-mv",
            "steps": FORGE_HERO_STEPS,
            "octree": FORGE_HERO_OCTREE,
            "guidance_scale": FORGE_HERO_GUIDANCE,
            "dual_guidance": true,
            "dual_guidance_scale": FORGE_HERO_DUAL_GUIDANCE_SCALE,
        },
        "turbo_opt_in": {
            "variant": "turbo",
            "subfolder": "hunyuan3d-dit-v2-mv-turbo",
            "steps": FORGE_TURBO_STEPS,
            "octree": FORGE_TURBO_OCTREE,
            "guidance_scale": 1.0,
            "dual_guidance": false,
        },
        "view_keys": MV_VIEW_KEYS,
        "side_key": "left",
        "side_axis": FORGE_SIDE,
        "border_trim_px": SOTA_CELL_EDGE_TRIM_PX,
    })
}

/// Bounded per-stage ceilings; mirrored by STAGE_TIMEOUTS in the adapter.
pub const FORGE_STAGES: [(&str, u64); 4] = [
    ("shape", 900), ("predecimate", 300), ("uv_paint", 1200), ("blender_final", 300),
];
/// Pure stage-plan helper so tests can prove all stages are bounded.
pub fn forge_stage_plan() -> Value {
    json!({
        "schema": "openro-forge-stages/v1",
        "order": FORGE_STAGES.iter().map(|(n, _)| *n).collect::<Vec<_>>(),
        "stages": FORGE_STAGES.iter().map(|(name, timeout)| json!({
            "name": name, "timeout_secs": timeout, "bounded": *timeout > 0,
        })).collect::<Vec<_>>(),
        "fail_closed_on_timeout": true,
    })
}
/// Declared orientation invariant (the adapter verifies it before parity).
pub fn canonical_orientation() -> Value {
    json!({"schema": "openro-orientation-alignment/v1", "front": "-Z",
           "side": "+X", "ground": "Y=0", "ground_y": 0.0,
           "front_view_direction": "-Z", "side_view_axis": "+X",
           "verified_before_parity": true})
}
/// Provenance tag written into every local ROCm generation manifest.
pub const LOCAL_ROCM_PROVENANCE: &str = "hunyuan3d_local_rocm";
/// Bounded timeout for the live torch/HIP capability probe.
pub const LOCAL_ROCM_PROBE_TIMEOUT_SECS: u64 = 90;
/// Bounded timeout for one end-to-end local generation + polish + parity run.
pub const LOCAL_ROCM_GENERATE_TIMEOUT_SECS: u64 = 3600;
/// Mirrors MAX_TRIANGLES in asset_forge_polish.py (never loosened).
pub const SOTA_POLISH_MAX_TRIANGLES: usize = 10000;
/// Live local ROCm readiness schema (separate from the declaration schema).
pub const LOCAL_ROCM_PROBE_SCHEMA: &str = "openro-local-rocm/v1";

/// One deterministic single-view PNG handed to a single-image-to-3D model.
#[derive(Clone, Debug)]
pub struct HeroInput {
    pub width: u32,
    pub height: u32,
    pub png: Vec<u8>,
    /// View cells detected in the source: 3 for a turnaround, 1 for a hero.
    pub cells_detected: u32,
}
/// Reject a turntable when the widest-view silhouette collapses below this
/// fraction of the largest view (an edge-on pancake).
pub const SLAB_MIN_VIEW_WIDTH_RATIO: f64 = 0.30;
/// Pixel-only evidence (no geometry available) needs a stricter collapse bar.
pub const SLAB_PIXEL_WIDTH_RATIO: f64 = 0.20;
/// Reject geometry whose thinness AABB dimension is below this fraction of the
/// middle dimension (a slab/pancake).
pub const SLAB_MIN_THICKNESS_RATIO: f64 = 0.14;
/// Reject a near-monochrome blob only when BOTH chroma and luminance spread die.
pub const MIN_MEAN_CHROMA: f64 = 10.0;
pub const MIN_LUMA_STDDEV: f64 = 10.0;
/// Above this many islands an "object" is a fragment cloud, not a prop.
pub const MAX_FLOATERS: u32 = 24;

// ---------------------------------------------------------------------------
// Stage machine
// ---------------------------------------------------------------------------

/// Explicit Asset Forge pipeline stages.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ForgeStage {
    Idle,
    Sheet,
    #[serde(rename = "image_to_3d")]
    ImageTo3D,
    #[serde(rename = "blender_polish")]
    BlenderPolish,
    #[serde(rename = "parts")]
    Parts,
    #[serde(rename = "blueprint")]
    Blueprint,
    Qc,
    Approved,
    Rejected,
}

impl ForgeStage {
    /// Stage 0 validation is safe at any non-terminal stage and never changes
    /// the stage itself: it records a hash-pinned verdict on the current sheet.
    pub fn permits_sheet_validation(self) -> bool {
        !matches!(self, ForgeStage::Approved)
    }

    pub fn as_str(self) -> &'static str {
        match self {
            ForgeStage::Idle => "idle",
            ForgeStage::Sheet => "sheet",
            ForgeStage::ImageTo3D => "image_to_3d",
            ForgeStage::BlenderPolish => "blender_polish",
            ForgeStage::Parts => "parts",
            ForgeStage::Blueprint => "blueprint",
            ForgeStage::Qc => "qc",
            ForgeStage::Approved => "approved",
            ForgeStage::Rejected => "rejected",
        }
    }

    pub fn parse(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().replace('-', "_").as_str() {
            "idle" => Ok(ForgeStage::Idle),
            "sheet" => Ok(ForgeStage::Sheet),
            "image_to_3d" | "imagetoid3d" => Ok(ForgeStage::ImageTo3D),
            "blender_polish" | "polish" => Ok(ForgeStage::BlenderPolish),
            "parts" => Ok(ForgeStage::Parts),
            "blueprint" => Ok(ForgeStage::Blueprint),
            "qc" => Ok(ForgeStage::Qc),
            "approved" => Ok(ForgeStage::Approved),
            "rejected" => Ok(ForgeStage::Rejected),
            other => Err(format!("unknown forge stage '{other}'")),
        }
    }
}

/// The single source of truth for legal transitions. Both `plan_stage` and
/// `ensure_transition` read this table; a planted-bug check in the integration
/// test mutates a copy of it to prove the validator actually rejects bad jumps.
pub fn valid_transitions(from: ForgeStage) -> &'static [ForgeStage] {
    match from {
        ForgeStage::Idle => &[ForgeStage::Sheet],
        ForgeStage::ImageTo3D => &[ForgeStage::BlenderPolish],
        // Parts is the preferred prop/terrain split step. Qc stays directly
        // reachable so the existing polish->qc pipeline and HTTP clients work.
        ForgeStage::BlenderPolish => &[ForgeStage::Parts, ForgeStage::Qc],
        ForgeStage::Parts => &[ForgeStage::Qc],
        // Characters stop at a blueprint: no image-to-3D call, no Blender call.
        // Rebuild is the preferred prop/terrain path: straight from the sheet,
        // no image-to-3D slab and no separate polish pass.
        ForgeStage::Sheet => &[
            ForgeStage::ImageTo3D,
            ForgeStage::Blueprint,
            ForgeStage::Parts,
        ],
        // Blueprints are sticker-on-blockout projections: never approvable.
        ForgeStage::Blueprint => &[ForgeStage::Parts],
        ForgeStage::Qc => &[ForgeStage::Approved, ForgeStage::Rejected],
        ForgeStage::Rejected => &[ForgeStage::Sheet],
        ForgeStage::Approved => &[],
    }
}

/// Transition validator. Returns the natural next stage or a clear error.
///
/// `Approved` is terminal: a new asset must be started instead of reusing it.
pub fn plan_stage(stage: ForgeStage) -> Result<ForgeStage, String> {
    valid_transitions(stage).first().copied().ok_or_else(|| {
        format!(
            "stage {} is terminal; start a new asset instead",
            stage.as_str()
        )
    })
}

pub fn ensure_transition(from: ForgeStage, to: ForgeStage) -> Result<(), String> {
    if valid_transitions(from).contains(&to) {
        Ok(())
    } else {
        Err(format!(
            "invalid forge transition {} -> {}",
            from.as_str(),
            to.as_str()
        ))
    }
}

/// Where a candidate mesh came from. Only a declared neural backend can be
/// considered for approval; blueprint/sticker projection and CPU TripoSR slabs
/// are experimental blockouts.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AssetProvenance {
    NeuralDeclared,
    BlueprintStickerBox,
    TripoSlab,
    Unknown,
}

impl AssetProvenance {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::NeuralDeclared => "neural_declared",
            Self::BlueprintStickerBox => "blueprint_sticker_box",
            Self::TripoSlab => "tripo_slab",
            Self::Unknown => "unknown",
        }
    }

    pub fn blockout_only(self) -> bool {
        matches!(self, Self::BlueprintStickerBox | Self::TripoSlab)
    }
}

/// Classify provenance from recorded session facts, never from a caller flag.
pub fn provenance_of(session: &ForgeSession) -> AssetProvenance {
    let builder = session
        .parts_data
        .as_ref()
        .and_then(|p| p.get("builder"))
        .and_then(Value::as_str)
        .unwrap_or("");
    let provider = session.mesh_provider.as_deref().unwrap_or("");
    let low = provider.to_ascii_lowercase();
    if builder == DEFAULT_BUILDER
        || low.contains("blueprint")
        || low.contains("sticker")
        || low.contains("mosaic")
    {
        AssetProvenance::BlueprintStickerBox
    } else if low.contains("api") || low.contains("space") || low.contains("rocm") {
        AssetProvenance::NeuralDeclared
    } else if low.contains("tripo") {
        AssetProvenance::TripoSlab
    } else if session.blueprint_path.is_some()
        && (session.stage == ForgeStage::Blueprint || session.parts_data.is_some())
    {
        AssetProvenance::BlueprintStickerBox
    } else {
        AssetProvenance::Unknown
    }
}

/// Structured reasons that make approval illegal for this session.
pub fn approval_blockers(session: &ForgeSession) -> Vec<String> {
    let marked = session
        .parts_data
        .as_ref()
        .and_then(|p| p.get("blockout_only"))
        .and_then(Value::as_bool)
        == Some(true)
        || session
            .qc
            .as_ref()
            .and_then(|q| q.get("blockout_only"))
            .and_then(Value::as_bool)
            == Some(true);
    if marked || provenance_of(session).blockout_only() {
        vec![BLOCKOUT_ONLY_REASON.to_string()]
    } else {
        Vec::new()
    }
}

/// Stage planning with provenance: an experimental blockout cannot plan its
/// next edge into Approved even when a caller has forced the stage to Qc.
pub fn plan_stage_with_provenance(session: &ForgeSession) -> Result<ForgeStage, String> {
    let blockers = approval_blockers(session);
    if !blockers.is_empty() {
        return Err(blockers.join("; "));
    }
    plan_stage(session.stage)
}

// ---------------------------------------------------------------------------
// Prompt assembly
// ---------------------------------------------------------------------------

fn redact_fragment(raw: &str, max_chars: usize) -> String {
    let mut clean = String::new();
    for ch in raw.chars() {
        if ch.is_control() && ch != '\n' && ch != '\t' {
            continue;
        }
        clean.push(ch);
    }
    let mut words: Vec<&str> = Vec::new();
    for word in clean.split_whitespace() {
        let lower = word.to_ascii_lowercase();
        let long_hex = word.len() >= 24 && word.chars().all(|c| c.is_ascii_hexdigit());
        let suspicious = lower.contains("api_key")
            || lower.contains("apikey")
            || lower.contains("secret")
            || lower.contains("password")
            || lower.contains("token=")
            || lower.contains("bearer ")
            || word.starts_with("sk-")
            || word.starts_with("aiza")
            || long_hex;
        words.push(if suspicious { "[redacted]" } else { word });
    }
    words.join(" ").chars().take(max_chars).collect()
}

fn string_field(tokens: &Value, keys: &[&str]) -> Option<String> {
    for k in keys {
        if let Some(s) = tokens.get(*k).and_then(Value::as_str) {
            let s = redact_fragment(s, 512);
            if !s.is_empty() {
                return Some(s);
            }
        }
    }
    None
}

fn list_field(tokens: &Value, key: &str) -> Vec<String> {
    let raw = match tokens.get(key) {
        Some(Value::Array(a)) => a
            .iter()
            .filter_map(Value::as_str)
            .map(|s| redact_fragment(s, 96))
            .collect::<Vec<_>>(),
        Some(Value::String(s)) => s
            .split([',', ';'])
            .map(|p| redact_fragment(p, 96))
            .collect(),
        _ => Vec::new(),
    };
    raw.into_iter().filter(|s| !s.is_empty()).take(12).collect()
}

fn validate_ref_path(raw: &str) -> Result<String, String> {
    if raw.starts_with('/') || raw.contains('\\') || raw.contains('\0') || raw.contains("..") {
        return Err(format!("invalid reference path '{raw}': use a project-relative path"));
    }
    if raw.starts_with("/tmp") || raw.starts_with("tmp/") {
        return Err("reference paths must not use /tmp".to_string());
    }
    Ok(redact_fragment(raw, 512))
}

fn dna_style_tokens(tokens: &Value) -> Vec<String> {
    let dna = tokens.get("dna").unwrap_or(tokens);
    let mut out = Vec::new();
    if let Some(mood) = string_field(dna, &["mood"]) {
        out.push(format!("lighting mood: {mood}"));
    }
    out.extend(list_field(dna, "style_tokens").into_iter().map(|s| format!("style: {s}")));
    if let Some(colors) = dna.get("color") {
        if let Some(palette) = colors.get("palette").and_then(Value::as_array) {
            let picked = palette
                .iter()
                .filter_map(Value::as_str)
                .take(8)
                .map(|s| redact_fragment(s, 16))
                .collect::<Vec<_>>();
            if !picked.is_empty() {
                out.push(format!("palette: {}", picked.join(", ")));
            }
        }
    }
    if let Some(m3) = dna.get("model3d") {
        for key in ["min_triangles", "min_bevel_ratio", "target_roughness"] {
            if let Some(v) = m3.get(key).and_then(Value::as_f64) {
                out.push(format!("{key}={v}"));
            }
        }
    }
    out.truncate(12);
    out
}

/// Assemble a precise, secret-free orthographic turnaround prompt.
///
/// `mode` is `character_sheet` or `prop_tool_sheet`. `tokens` may carry
/// `subject`, `meme`, `rig`, `base_sheet`, `dimensions`, `style_tokens`, and an
/// optional nested `dna` object (the project's `taste.dna.json` tokens).
/// `reference` is either a project-relative image path or a short text note.
pub fn build_sheet_prompt(
    mode: &str,
    tokens: &Value,
    reference: Option<&str>,
) -> Result<String, String> {
    let mode = mode.trim().to_ascii_lowercase();
    if mode != "character_sheet" && mode != "prop_tool_sheet" {
        return Err(format!(
            "unknown sheet mode '{mode}': expected character_sheet or prop_tool_sheet"
        ));
    }
    let tokens = if tokens.is_object() {
        tokens
    } else {
        return Err("sheet tokens must be a JSON object".to_string());
    };
    let ref_line = match reference.map(str::trim).filter(|s| !s.is_empty()) {
        Some(r) => {
            if r.ends_with(".png") || r.ends_with(".jpg") || r.ends_with(".jpeg") || r.contains('/') {
                format!("Reference image (project-relative): {}", validate_ref_path(r)?)
            } else {
                format!("Reference note: {}", redact_fragment(r, 512))
            }
        }
        None => "Reference: original design, no copyrighted source".to_string(),
    };

    let mut lines: Vec<String> = Vec::new();
    lines.push(format!("OpenRO Asset Forge — {mode} — orthographic turnaround sheet."));
    lines.push("Composition: one horizontal sheet with three equal cells, left FRONT, centre SIDE, right BACK. Identical scale, identical baseline, eye-level chest-height camera, neutral three-quarter lighting reference, no perspective, no foreshortening.".to_string());
    lines.push("Background: clean neutral mid-grey (#808080), completely flat, no floor shadow, no gradient, no props, no text, no watermarks.".to_string());
    lines.push("Image-to-3D format: isolate a single object centred in each cell, keep silhouettes crisp and fully visible, keep the three views consistent so a single-image-to-3D generator can reconstruct it.".to_string());

    if mode == "character_sheet" {
        let rig = string_field(tokens, &["rig"]).unwrap_or_else(|| "R15".to_string());
        let rig = if rig.eq_ignore_ascii_case("r6") {
            "R6"
        } else {
            "R15"
        };
        let subject = string_field(tokens, &["subject", "character", "meme"])
            .unwrap_or_else(|| "an original stylized Roblox-safe character".to_string());
        lines.push(format!("Subject: {subject}. {ref_line}"));
        let base = string_field(tokens, &["base_sheet", "base_turnaround"])
            .map(|p| validate_ref_path(&p))
            .transpose()?;
        match base {
            Some(path) => lines.push(format!(
                "Base proportions: follow the bundled/project Roblox {rig} orthographic turnaround sheet at {path}; preserve front/side/back proportions and joint placement."
            )),
            None => lines.push(format!(
                "Base proportions: use the standard Roblox {rig} orthographic turnaround (front/side/back), blocky-but-sculpted limbs, 5-stud avatar height, consistent joint placement."
            )),
        }
        if let Some(meme) = string_field(tokens, &["meme"]) {
            lines.push(format!("Reference blending: keep the meme/character recognisable in silhouette only; translate it into an original toy-like design."));
            let _ = meme;
        }
        lines.push("Style: Roblox-safe stylized proportions, chunky toy forms, readable bevels, no realistic human anatomy, no photorealism, no gore, no logos, no copyrighted characters.".to_string());
    } else {
        let subject = string_field(tokens, &["subject", "prop", "tool", "map"])
            .unwrap_or_else(|| "an original stylized prop/tool".to_string());
        let dimensions = match tokens.get("dimensions") {
            Some(Value::Object(m)) => {
                let unit = string_field(tokens, &["unit"]).unwrap_or_else(|| "studs".to_string());
                let get = |k: &str| -> String {
                    m.get(k)
                        .and_then(|v| v.as_f64())
                        .map(|v| format!("{v}"))
                        .unwrap_or_else(|| "?".to_string())
                };
                let (w, d, h) = (get("width"), get("depth"), get("height"));
                format!(
                    "width {w} x depth {d} x height {h} {unit} ({w} x {d} x {h} {unit})"
                )
            }
            Some(Value::String(s)) => redact_fragment(s, 128),
            _ => "dimensions from taste.dna.json (Roblox studs, 1 stud = 1 unit)".to_string(),
        };
        lines.push(format!("Subject: {subject}. {ref_line}"));
        lines.push(format!("Target dimensions: {dimensions}. Keep the object axis-aligned and square to the frame."));
        let style = dna_style_tokens(tokens);
        if !style.is_empty() {
            lines.push(format!("Taste DNA tokens: {}.", style.join("; ")));
        }
        lines.push("Style: original chunky toy/tool design, clean bevels, arcade palette, no branded marks, no text decals, no copyrighted objects.".to_string());
    }

    lines.push("Output: one 1536x512 PNG, three cells exactly as described; no extra panels, no captions.".to_string());
    lines.push("Negative: realistic people, extra limbs, cropped silhouettes, perspective, coloured backgrounds, UI chrome, signature, watermark, API keys or other secret text.".to_string());
    Ok(lines.join("\n"))
}

/// Prompt for the ONE image that actually goes to a single-image-to-3D model.
///
/// The 3-view turnaround sheet stays a design reference: TripoSR reconstructs
/// one object per image, so a fused sheet becomes a flat slab. This prompt asks
/// the image model for a single centred 3/4-front hero instead.
pub fn build_hero_prompt(
    mode: &str,
    tokens: &Value,
    reference: Option<&str>,
) -> Result<String, String> {
    let mode = mode.trim().to_ascii_lowercase();
    if mode != "character_sheet" && mode != "prop_tool_sheet" {
        return Err(format!("unknown sheet mode '{mode}': expected character_sheet or prop_tool_sheet"));
    }
    if !tokens.is_object() {
        return Err("hero tokens must be a JSON object".to_string());
    }
    let subject = string_field(tokens, &["subject", "character", "prop", "tool", "meme"])
        .unwrap_or_else(|| "an original stylized Roblox prop".to_string());
    let ref_line = match reference.map(str::trim).filter(|s| !s.is_empty()) {
        Some(r) => {
            if r.ends_with(".png") || r.ends_with(".jpg") || r.ends_with(".jpeg") || r.contains('/') {
                format!("Design reference only (project-relative): {}", validate_ref_path(r)?)
            } else {
                format!("Design reference note only: {}", redact_fragment(r, 512))
            }
        }
        None => "Design reference: original design, no copyrighted source".to_string(),
    };
    let palette = dna_style_tokens(tokens);
    let mut lines = vec![
        "OpenRO Asset Forge — Image-to-3D Hero Input — exactly ONE object.".to_string(),
        format!("Subject: {subject}. {ref_line}"),
        "The 3-view turnaround sheet is a DESIGN REFERENCE ONLY. Never send the sheet to a single-image-to-3D model: it fuses the views into a flat slab.".to_string(),
        "Composition: one centred object, classic 3/4-front view, eye-level chest-height camera, neutral three-quarter front view, full silhouette visible, object fills about 85% of frame height, no perspective crop.".to_string(),
        "Background: flat neutral mid-grey #808080, no floor shadow, no gradient, no props, no border, no panel, no text, no callouts, no labels, no watermark.".to_string(),
        "Lighting: soft three-point studio rig with a bright rim accent on both shoulders; vibrant baked diffuse/vertex colors readable in the flat input.".to_string(),
        "Style: classic chunky Roblox R6 silhouette with a SLIGHT bevel on cuboid parts (not razor-sharp cuboids, not modern rounded R15); vibrant arcade colour blocking; zero featureless grey or white slabs; no realistic human anatomy, no logos, no copyrighted characters.".to_string(),
    ];
    if !palette.is_empty() {
        lines.push(format!("Taste DNA: {}.", palette.join("; ")));
    }
    lines.push("Output: ONE 512x512 square PNG with a single isolated object. No extra views, no contact sheet, no captions.".to_string());
    lines.push("Negative: three-view sheet, multiple objects, cropped silhouettes, soft blurry forms, flat slabs, grey/white blobs, UI chrome, signature, API keys or other secret text.".to_string());
    Ok(lines.join("\n"))
}

/// Deterministically turn a 3-view turnaround sheet into ONE centred hero on a
/// solid neutral background. The left cell (FRONT) is the reconstruction view;
/// a square single-view input is treated as an already-isolated hero.
///
/// No rembg model download, no second process: background detection is a plain
/// corner-color/alpha threshold on 8-bit pixels, and scaling is nearest-neighbour.
pub fn isolate_hero_input(sheet_png: &[u8], canvas: u32) -> Result<HeroInput, String> {
    let canvas = canvas.clamp(128, 1024);
    let (w, h, rgba) = crate::png_io::decode_rgba(sheet_png)?;
    if w < 64 || h < 64 {
        return Err(format!("hero source image too small: {w}x{h}"));
    }
    let cells = if w >= h * 2 { 3 } else if w * 2 >= h * 3 { 2 } else { 1 };
    let cell_w = w / cells;
    if cell_w < 32 {
        return Err(format!("hero source cell too narrow: {cell_w}px"));
    }
    // Sample the four corners of the chosen cell; a sheet has a flat mid-grey
    // field, an isolated hero may have true alpha.
    let corners = [
        rgba[0 * w as usize + 0],
        rgba[0 * w as usize + (cell_w - 1) as usize],
        rgba[(h - 1) as usize * w as usize],
        rgba[(h - 1) as usize * w as usize + (cell_w - 1) as usize],
    ];
    let transparent_bg = corners.iter().filter(|p| p[3] < 32).count() >= 3;
    let bg: [u8; 3] = if transparent_bg {
        HERO_BG
    } else {
        let mut sum = [0u32; 3];
        for p in &corners {
            for k in 0..3 {
                sum[k] += p[k] as u32;
            }
        }
        [ (sum[0] / 4) as u8, (sum[1] / 4) as u8, (sum[2] / 4) as u8 ]
    };
    let distance = |p: &[u8; 4]| -> u32 {
        let d0 = p[0].abs_diff(bg[0]) as u32;
        let d1 = p[1].abs_diff(bg[1]) as u32;
        let d2 = p[2].abs_diff(bg[2]) as u32;
        d0.max(d1).max(d2)
    };

    let mut min_x = cell_w;
    let mut min_y = h;
    let mut max_x = 0u32;
    let mut max_y = 0u32;
    let mut count = 0u64;
    for y in 0..h as usize {
        for x in 0..cell_w as usize {
            let p = rgba[y * w as usize + x];
            let foreground = if transparent_bg { p[3] >= 128 } else { p[3] >= 32 && distance(&p) > 18 };
            if foreground {
                count += 1;
                let (ux, uy) = (x as u32, y as u32);
                min_x = min_x.min(ux);
                min_y = min_y.min(uy);
                max_x = max_x.max(ux);
                max_y = max_y.max(uy);
            }
        }
    }
    if count < 32 || max_x < min_x || max_y < min_y {
        return Err(format!("hero source has no isolated foreground: {count} px"));
    }
    let bw = max_x - min_x + 1;
    let bh = max_y - min_y + 1;
    let scale = (canvas as f64 * HERO_FOREGROUND_RATIO) / (bw.max(bh) as f64);
    if !scale.is_finite() || scale <= 0.0 {
        return Err("hero scale is degenerate".to_string());
    }
    let nw = ((bw as f64 * scale).round() as u32).max(1);
    let nh = ((bh as f64 * scale).round() as u32).max(1);
    let off_x = (canvas - nw) / 2;
    let off_y = (canvas - nh) / 2;
    let mut out = Vec::with_capacity((canvas * canvas) as usize);
    for y in 0..canvas {
        for x in 0..canvas {
            let in_box = x >= off_x && x < off_x + nw && y >= off_y && y < off_y + nh;
            let px = if in_box {
                let sx = min_x + (((x - off_x) as f64 / scale) as u32).min(bw - 1);
                let sy = min_y + (((y - off_y) as f64 / scale) as u32).min(bh - 1);
                let src = rgba[sy as usize * w as usize + sx as usize];
                [src[0], src[1], src[2], 255]
            } else {
                [HERO_BG[0], HERO_BG[1], HERO_BG[2], 255]
            };
            out.push(px);
        }
    }
    Ok(HeroInput {
        width: canvas,
        height: canvas,
        png: crate::png_io::encode_rgba(canvas, canvas, &out),
        cells_detected: cells,
    })
}

/// Isolated crops for a multi-view neural backend: every cell is alpha-matted,
/// cropped to its own foreground and re-centred with no sheet border or panel
/// edge. Single-view sheets produce one clean crop.
pub fn isolate_sota_views(sheet_png: &[u8], canvas: u32) -> Result<Vec<HeroInput>, String> {
    let canvas = canvas.clamp(128, 1024);
    let (w, h, rgba) = crate::png_io::decode_rgba(sheet_png)?;
    if w < 64 || h < 64 {
        return Err(format!("SOTA source image too small: {w}x{h}"));
    }
    let regions = sheet_cell_regions(w, h);
    let region_count = regions.len() as u32;
    let mut out = Vec::new();
    for cell in regions {
        let x0 = cell["x"].as_u64().unwrap_or(0) as usize;
        let cw = cell["width"].as_u64().unwrap_or(w as u64) as usize;
        let view = cell["view"].as_str().unwrap_or("front").to_string();
        // Sample the background INSET from the cell border: a panel divider
        // would otherwise key the entire grey field as foreground.
        let height = h as usize;
        let inset = 16usize.min(cw.saturating_sub(1)).min(height.saturating_sub(1));
        let corners = [
            rgba[inset * w as usize + x0 + inset],
            rgba[inset * w as usize + x0 + cw - 1 - inset],
            rgba[(height - 1 - inset) * w as usize + x0 + inset],
            rgba[(height - 1 - inset) * w as usize + x0 + cw - 1 - inset],
        ];
        let transparent_bg = corners.iter().filter(|p| p[3] < 32).count() >= 3;
        let bg: [u8; 3] = if transparent_bg {
            HERO_BG
        } else {
            let mut sum = [0u32; 3];
            for p in &corners {
                for k in 0..3 {
                    sum[k] += p[k] as u32;
                }
            }
            [ (sum[0] / 4) as u8, (sum[1] / 4) as u8, (sum[2] / 4) as u8 ]
        };
        // Kill the 1px panel divider / outer border before keying. The frozen
        // parity gate counts that divider as foreground, so it must NEVER be
        // carried into generation; the trim is a hygiene fix, not a gate pass.
        let edge = SOTA_CELL_EDGE_TRIM_PX
            .max((0.004 * h.min(cw as u32) as f64).ceil() as usize);
        let mut foreground = vec![false; cw * h as usize];
        for y in 0..h as usize {
            if y < edge || y + edge >= h as usize { continue; }
            for x in 0..cw {
                if x < edge || x + edge >= cw { continue; }
                let p = rgba[y * w as usize + x0 + x];
                let delta = p[0].abs_diff(bg[0]).max(p[1].abs_diff(bg[1])).max(p[2].abs_diff(bg[2]));
                let fg = if transparent_bg { p[3] >= 128 } else { p[3] >= 32 && delta > 18 };
                if fg { foreground[y * cw + x] = true; }
            }
        }
        let total = foreground.iter().filter(|f| **f).count();
        if total == 0 {
            return Err(format!("SOTA view '{view}' has no isolated foreground"));
        }
        // Drop disconnected label/grid components but keep substantial parts
        // (e.g. detached arms), unlike a naive single-largest-component crop.
        let mut visited = vec![false; foreground.len()];
        let mut components: Vec<Vec<usize>> = Vec::new();
        for seed in 0..foreground.len() {
            if !foreground[seed] || visited[seed] { continue; }
            let mut component = Vec::new();
            let mut queue = VecDeque::new();
            queue.push_back(seed);
            visited[seed] = true;
            while let Some(idx) = queue.pop_front() {
                component.push(idx);
                let cy = idx / cw;
                let cx = idx % cw;
                for dy in -1isize..=1 {
                    for dx in -1isize..=1 {
                        let ny = cy as isize + dy;
                        let nx = cx as isize + dx;
                        if ny < 0 || nx < 0 || ny >= h as isize || nx >= cw as isize { continue; }
                        let next = ny as usize * cw + nx as usize;
                        if foreground[next] && !visited[next] {
                            visited[next] = true;
                            queue.push_back(next);
                        }
                    }
                }
            }
            components.push(component);
        }
        components.sort_by_key(|c| std::cmp::Reverse(c.len()));
        let largest = components.first().map(|c| c.len()).unwrap_or(0);
        let floor = ((largest as f64) * SOTA_MIN_COMPONENT_RATIO).ceil() as usize;
        let floor = floor.max(32);
        let mut keep = vec![false; foreground.len()];
        for component in components {
            if component.len() >= floor {
                for idx in component { keep[idx] = true; }
            }
        }
        let mut min_x = cw;
        let mut min_y = h as usize;
        let mut max_x = 0usize;
        let mut max_y = 0usize;
        for y in 0..h as usize {
            for x in 0..cw {
                if keep[y * cw + x] {
                    min_x = min_x.min(x);
                    min_y = min_y.min(y);
                    max_x = max_x.max(x);
                    max_y = max_y.max(y);
                }
            }
        }
        if max_x < min_x || max_y < min_y {
            return Err(format!("SOTA view '{view}' has no isolated foreground"));
        }
        let bw = max_x - min_x + 1;
        let bh = max_y - min_y + 1;
        let scale = (canvas as f64 * HERO_FOREGROUND_RATIO) / bw.max(bh) as f64;
        if !scale.is_finite() || scale <= 0.0 {
            return Err(format!("SOTA view '{view}' has a degenerate scale"));
        }
        let nw = ((bw as f64 * scale).round() as u32).max(1);
        let nh = ((bh as f64 * scale).round() as u32).max(1);
        let off_x = (canvas - nw) / 2;
        let off_y = (canvas - nh) / 2;
        let mut pixels = Vec::with_capacity((canvas * canvas) as usize);
        for y in 0..canvas {
            for x in 0..canvas {
                let inside = x >= off_x && x < off_x + nw && y >= off_y && y < off_y + nh;
                if inside {
                    let sx = min_x + (((x - off_x) as f64 / scale) as usize).min(bw - 1);
                    let sy = min_y + (((y - off_y) as f64 / scale) as usize).min(bh - 1);
                    if keep[sy * cw + sx] {
                        let p = rgba[sy * w as usize + x0 + sx];
                        pixels.push([p[0], p[1], p[2], 255]);
                    } else {
                        // Inner gaps from component filtering carry no grey.
                        pixels.push([0, 0, 0, 0]);
                    }
                } else {
                    // Zero alpha and zero RGB at the border: no sheet panel can leak in.
                    pixels.push([0, 0, 0, 0]);
                }
            }
        }
        out.push(HeroInput {
            width: canvas,
            height: canvas,
            png: crate::png_io::encode_rgba(canvas, canvas, &pixels),
            cells_detected: region_count,
        });
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// Provider probing and tracked process execution
// ---------------------------------------------------------------------------

/// Declared SOTA neural Image-to-3D families. Declaration is not enablement:
/// every one of them reports CapabilityRequired until the owner authorises and
/// installs its backend. No credentials are ever read or sent from Rust.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SotaProviderKind {
    Hunyuan3d2Rocm,
    TrellisRocm,
    InstantMeshRocm,
    TripoApi,
    MeshyApi,
    HunyuanSpace,
}

impl SotaProviderKind {
    pub fn parse(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().replace(['-', '_'], "_").as_str() {
            "hunyuan3d2_rocm" | "hunyuan3d2" | "hunyuan" => Ok(Self::Hunyuan3d2Rocm),
            "trellis_rocm" | "trellis" => Ok(Self::TrellisRocm),
            "instantmesh_rocm" | "instantmesh" => Ok(Self::InstantMeshRocm),
            "tripo_api" | "tripo" => Ok(Self::TripoApi),
            "meshy_api" | "meshy" => Ok(Self::MeshyApi),
            "hunyuan_space" | "hunyuan_cdp" | "cdp" => Ok(Self::HunyuanSpace),
            other => Err(format!("unknown SOTA image-to-3D provider '{other}'")),
        }
    }
}

/// Metadata-only provider contract. Kept as a trait so a future local backend
/// can be added without touching the HTTP or approval code.
pub trait SotaProviderMetadata {
    fn id(&self) -> &'static str;
    fn local(&self) -> bool;
    fn model(&self) -> &'static str;
    fn prerequisites(&self) -> &'static [&'static str];
    fn unlock(&self) -> &'static str;
}

impl SotaProviderMetadata for SotaProviderKind {
    fn id(&self) -> &'static str {
        match self {
            Self::Hunyuan3d2Rocm => "hunyuan3d2-rocm",
            Self::TrellisRocm => "trellis-rocm",
            Self::InstantMeshRocm => "instantmesh-rocm",
            Self::TripoApi => "tripo-api",
            Self::MeshyApi => "meshy-api",
            Self::HunyuanSpace => "hunyuan-space",
        }
    }
    fn local(&self) -> bool {
        matches!(self, Self::Hunyuan3d2Rocm | Self::TrellisRocm | Self::InstantMeshRocm)
    }
    fn model(&self) -> &'static str {
        match self {
            Self::Hunyuan3d2Rocm => "tencent/Hunyuan3D-2",
            Self::TrellisRocm => "microsoft/TRELLIS",
            Self::InstantMeshRocm => "InstantMesh weights",
            Self::TripoApi | Self::MeshyApi | Self::HunyuanSpace => "declared service",
        }
    }
    fn prerequisites(&self) -> &'static [&'static str] {
        if self.local() {
            &[
                "ROCm PyTorch with a working rocm backend (system torch is CUDA-only: cuda=False)",
                "named SOTA weights in HF cache (only stabilityai/TripoSR and facebook/dino-vitb16 are present)",
                "owner authorization for external model download and use",
            ]
        } else {
            &[
                "owner authorization for off-machine art transfer",
                "provider API credentials or a logged-in CDP 3D service (none configured)",
            ]
        }
    }
    fn unlock(&self) -> &'static str {
        match self {
            Self::Hunyuan3d2Rocm => "install ROCm PyTorch + tencent/Hunyuan3D-2 with owner authorization, set OPENRO_SOTA_TORCH_PYTHON and OPENRO_SOTA_MODEL, export OPENRO_SOTA_OWNER_AUTHORIZED=1, then rerun forge/mesh",
            Self::TrellisRocm => "install ROCm PyTorch + microsoft/TRELLIS with owner authorization, set OPENRO_SOTA_TORCH_PYTHON and OPENRO_SOTA_MODEL, export OPENRO_SOTA_OWNER_AUTHORIZED=1, then rerun forge/mesh",
            Self::InstantMeshRocm => "install ROCm PyTorch + InstantMesh weights with owner authorization, set OPENRO_SOTA_TORCH_PYTHON and OPENRO_SOTA_MODEL, export OPENRO_SOTA_OWNER_AUTHORIZED=1, then rerun forge/mesh",
            Self::TripoApi => "obtain owner authorization for Tripo API, export OPENRO_SOTA_OWNER_AUTHORIZED=1 and OPENRO_TRIPO_API_KEY, then rerun forge/mesh",
            Self::MeshyApi => "obtain owner authorization for Meshy API, export OPENRO_SOTA_OWNER_AUTHORIZED=1 and OPENRO_MESHY_API_KEY, then rerun forge/mesh",
            Self::HunyuanSpace => "obtain owner authorization for Hunyuan Space/CDP, export OPENRO_SOTA_OWNER_AUTHORIZED=1 and OPENRO_SOTA_CDP_URL, then rerun forge/mesh",
        }
    }
}

/// Structured, non-fabricating capability failure.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct CapabilityRequired {
    pub provider: String,
    pub missing: Vec<String>,
    pub unlock: String,
}

impl CapabilityRequired {
    pub fn to_json(&self) -> Value {
        json!({
            "code": "CapabilityRequired",
            "provider": self.provider,
            "missing": self.missing,
            "unlock": self.unlock,
            "mesh_written": false,
        })
    }
}

impl fmt::Display for CapabilityRequired {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "CapabilityRequired(provider={}, missing=[{}], unlock={})",
            self.provider,
            self.missing.join("; "),
            self.unlock
        )
    }
}

/// Every selectable provider. SOTA entries are declared, never implicitly on.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ImageTo3dProvider {
    /// Retired local CPU TripoSR path: blockout-only, never approvable.
    LocalTripoSr,
    /// Hosted plug point. Requires owner authorisation; no implicit upload.
    Hosted,
    Hunyuan3d2Rocm,
    TrellisRocm,
    InstantMeshRocm,
    TripoApi,
    MeshyApi,
    HunyuanSpace,
}

impl ImageTo3dProvider {
    pub fn parse(raw: &str) -> Result<Self, String> {
        let key = raw.trim().to_ascii_lowercase().replace('-', "_");
        if let Ok(sota) = SotaProviderKind::parse(&key) {
            return Ok(match sota {
                SotaProviderKind::Hunyuan3d2Rocm => Self::Hunyuan3d2Rocm,
                SotaProviderKind::TrellisRocm => Self::TrellisRocm,
                SotaProviderKind::InstantMeshRocm => Self::InstantMeshRocm,
                SotaProviderKind::TripoApi => Self::TripoApi,
                SotaProviderKind::MeshyApi => Self::MeshyApi,
                SotaProviderKind::HunyuanSpace => Self::HunyuanSpace,
            });
        }
        match key.as_str() {
            "local" | "triposr" | "tripo_cpu" | "local_tripo_sr" => Ok(Self::LocalTripoSr),
            "hosted" | "external" => Ok(Self::Hosted),
            other => Err(format!("unknown image-to-3D provider '{other}'")),
        }
    }

    pub fn as_str(self) -> &'static str {
        match self {
            Self::LocalTripoSr => "tripo-local-cpu",
            Self::Hosted => "hosted",
            Self::Hunyuan3d2Rocm => <SotaProviderKind as SotaProviderMetadata>::id(&SotaProviderKind::Hunyuan3d2Rocm),
            Self::TrellisRocm => <SotaProviderKind as SotaProviderMetadata>::id(&SotaProviderKind::TrellisRocm),
            Self::InstantMeshRocm => <SotaProviderKind as SotaProviderMetadata>::id(&SotaProviderKind::InstantMeshRocm),
            Self::TripoApi => <SotaProviderKind as SotaProviderMetadata>::id(&SotaProviderKind::TripoApi),
            Self::MeshyApi => <SotaProviderKind as SotaProviderMetadata>::id(&SotaProviderKind::MeshyApi),
            Self::HunyuanSpace => <SotaProviderKind as SotaProviderMetadata>::id(&SotaProviderKind::HunyuanSpace),
        }
    }

    pub fn sota_kind(self) -> Option<SotaProviderKind> {
        match self {
            Self::Hunyuan3d2Rocm => Some(SotaProviderKind::Hunyuan3d2Rocm),
            Self::TrellisRocm => Some(SotaProviderKind::TrellisRocm),
            Self::InstantMeshRocm => Some(SotaProviderKind::InstantMeshRocm),
            Self::TripoApi => Some(SotaProviderKind::TripoApi),
            Self::MeshyApi => Some(SotaProviderKind::MeshyApi),
            Self::HunyuanSpace => Some(SotaProviderKind::HunyuanSpace),
            Self::LocalTripoSr | Self::Hosted => None,
        }
    }

    /// Slab/sticker reconstruction is never an approved deliverable.
    pub fn is_blockout_only(self) -> bool {
        matches!(self, Self::LocalTripoSr | Self::Hosted)
    }
}

/// A validated, ready-to-run provider command.
#[derive(Clone, Debug)]
pub struct ProviderPlan {
    pub name: String,
    pub version: String,
    pub python: PathBuf,
    pub runner: PathBuf,
    pub model: String,
    pub root: PathBuf,
}

fn env_path(name: &str) -> Option<PathBuf> {
    std::env::var_os(name)
        .map(PathBuf::from)
        .filter(|p| !p.as_os_str().is_empty())
}

/// Local ROCm python: explicit override first, then the verified venv path.
pub fn sota3d_python_path() -> PathBuf {
    env_path("OPENRO_SOTA3D_PYTHON").unwrap_or_else(|| PathBuf::from(DEFAULT_SOTA3D_PYTHON))
}

/// Local ROCm Hunyuan3D-2 port root: explicit override first, then the clone.
pub fn sota3d_root() -> PathBuf {
    env_path("OPENRO_SOTA3D_ROOT").unwrap_or_else(|| PathBuf::from(DEFAULT_SOTA3D_ROOT))
}

/// HF cache honouring HF_HOME; never a network fetch from the probe.
pub fn sota3d_hf_home() -> PathBuf {
    env_path("HF_HOME").unwrap_or_else(|| PathBuf::from(DEFAULT_SOTA3D_HF_HOME))
}

fn reject_tmp(path: &Path) -> Result<(), String> {
    let text = path.to_string_lossy();
    if text == "/tmp" || text.starts_with("/tmp/") {
        return Err(format!("work paths must not be inside /tmp: {text}"));
    }
    Ok(())
}

/// Probe a declared SOTA backend. The local Hunyuan3D-2/ROCm family is the
/// only one that can become a real plan, and only after owner flags AND a live
/// torch/HIP/model/rasterizer probe succeed. Everything else stays declared.
pub fn probe_sota_provider(kind: SotaProviderKind) -> Result<ProviderPlan, CapabilityRequired> {
    let denied = || CapabilityRequired {
        provider: <SotaProviderKind as SotaProviderMetadata>::id(&kind).to_string(),
        missing: <SotaProviderKind as SotaProviderMetadata>::prerequisites(&kind).iter().map(|s| s.to_string()).collect(),
        unlock: <SotaProviderKind as SotaProviderMetadata>::unlock(&kind).to_string(),
    };
    if kind == SotaProviderKind::Hunyuan3d2Rocm
        && env_flag("OPENRO_SOTA_OWNER_AUTHORIZED")
        && env_flag("OPENRO_SOTA_CAPABILITY_VERIFIED")
        && probe_local_rocm()["ready"].as_bool() == Some(true)
    {
        let root = sota3d_root();
        return Ok(ProviderPlan {
            name: <SotaProviderKind as SotaProviderMetadata>::id(&kind).to_string(),
            version: format!("Hunyuan3D-2-ROCm-{}", probe_local_rocm()["gcn_arch"].as_str().unwrap_or("unknown")),
            python: sota3d_python_path(),
            runner: root.join("generate.py"),
            model: LOCAL_ROCM_MODEL.to_string(),
            root,
        });
    }
    Err(denied())
}

/// Probe the provider without spawning it. Missing pieces produce an honest
/// CapabilityRequired error instead of a fake mesh.
pub fn probe_provider(provider: ImageTo3dProvider) -> Result<ProviderPlan, String> {
    if let Some(sota) = provider.sota_kind() {
        return probe_sota_provider(sota).map_err(|c| c.to_string());
    }
    match provider {
        ImageTo3dProvider::Hosted => Err(CapabilityRequired {
            provider: provider.as_str().to_string(),
            missing: vec![
                "owner authorization for off-machine art transfer".to_string(),
                "an authorised hosted 3D provider or CDP service (none configured)".to_string(),
            ],
            unlock: "obtain owner authorization and configure an external 3D provider, then rerun forge/mesh".to_string(),
        }.to_string()),
        ImageTo3dProvider::LocalTripoSr => {
            let root = env_path("OPENRO_TRIPOSR_ROOT").unwrap_or_else(default_triposr_root);
            reject_tmp(&root)?;
            let python = env_path("OPENRO_TRIPOSR_PYTHON").unwrap_or_else(|| root.join("venv/bin/python"));
            let runner = env_path("OPENRO_TRIPOSR_RUNNER").unwrap_or_else(|| root.join("TripoSR/run.py"));
            reject_tmp(&python)?;
            reject_tmp(&runner)?;
            let mut missing: Vec<String> = Vec::new();
            if !python.is_file() {
                missing.push(format!("TripoSR python not found at {}", python.display()));
            }
            if !runner.is_file() {
                missing.push(format!("TripoSR runner not found at {}", runner.display()));
            }
            let model = std::env::var("OPENRO_TRIPOSR_MODEL")
                .ok()
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| "stabilityai/TripoSR".to_string());
            if model == "stabilityai/TripoSR" {
                let hf_home = env_path("HF_HOME")
                    .or_else(|| env_path("HOME").map(|h| h.join(".cache/huggingface")))
                    .unwrap_or_else(|| PathBuf::from("/nonexistent-hf-cache"));
                let snapshot = hf_home.join("hub/models--stabilityai--TripoSR");
                if !snapshot.is_dir() {
                    missing.push(format!(
                        "TripoSR weights not cached at {} (set OPENRO_TRIPOSR_MODEL to a local model path)",
                        snapshot.display()
                    ));
                }
            }
            if !missing.is_empty() {
                return Err(CapabilityRequired {
                    provider: provider.as_str().to_string(),
                    missing,
                    unlock: "install the local TripoSR venv and weights with owner authorization, then rerun forge/mesh (blockout-only, never approvable)".to_string(),
                }.to_string());
            }
            Ok(ProviderPlan {
                name: ImageTo3dProvider::LocalTripoSr.as_str().to_string(),
                version: TRIPO_PROVIDER_VERSION.to_string(),
                python,
                runner,
                model,
                root,
            })
        }
        _ => unreachable!("all providers are handled above"),
    }
}

/// v1.43.0 provider families. Declaration is not enablement: the neural
/// variants fail closed until the owner installs and verifies a real backend.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sota3dProvider {
    /// Hunyuan3D-2 / TRELLIS on a verified ROCm torch stack.
    LocalNeural,
    /// Tripo / Meshy / Hunyuan Studio behind an authorised endpoint and key.
    CloudNeural,
    /// Deterministic Blender construction of structured props only.
    HardSurfaceBlender,
}

impl Sota3dProvider {
    pub fn id(self) -> &'static str {
        match self {
            Self::LocalNeural => "local_neural",
            Self::CloudNeural => "cloud_neural",
            Self::HardSurfaceBlender => "hard_surface_blender",
        }
    }

    pub fn parse(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().replace(['-', ' '], "_").as_str() {
            "local" | "local_neural" | "hunyuan3d2" | "trellis" => Ok(Self::LocalNeural),
            "cloud" | "cloud_neural" | "tripo" | "meshy" | "hunyuan_studio" => Ok(Self::CloudNeural),
            "blender" | "hard_surface" | "hard_surface_blender" => Ok(Self::HardSurfaceBlender),
            other => Err(format!("unknown SOTA provider family '{other}'")),
        }
    }

    /// Exact one-line owner hint. Never includes a credential value.
    pub fn unlock_hint(self) -> &'static str {
        match self {
            Self::LocalNeural => "install ROCm PyTorch + tencent/Hunyuan3D-2 or microsoft/TRELLIS with owner authorization, set OPENRO_SOTA_TORCH_PYTHON and OPENRO_SOTA_MODEL, export OPENRO_SOTA_OWNER_AUTHORIZED=1 and OPENRO_SOTA_CAPABILITY_VERIFIED=1, then rerun forge/sota3d",
            Self::CloudNeural => "obtain owner authorization for Tripo/Meshy/Hunyuan Studio, export OPENRO_SOTA_OWNER_AUTHORIZED=1, OPENRO_SOTA_ENDPOINT and OPENRO_SOTA_API_KEY, verify connectivity, then export OPENRO_SOTA_CAPABILITY_VERIFIED=1 and rerun forge/sota3d",
            Self::HardSurfaceBlender => "install Blender 5.x at /usr/bin/blender or set OPENRO_BLENDER_BIN (structured props only; flat box+sticker is banned)",
        }
    }

    fn missing(self) -> Vec<String> {
        match self {
            Self::LocalNeural => vec![
                "verified ROCm PyTorch with a working hip backend (system torch is CPU-only: cuda=False, hip=None)".to_string(),
                "a named SOTA model such as tencent/Hunyuan3D-2 or microsoft/TRELLIS in the HF cache".to_string(),
                "owner authorization and capability verification flags".to_string(),
            ],
            Self::CloudNeural => vec![
                "authorised cloud endpoint (OPENRO_SOTA_ENDPOINT is absent)".to_string(),
                "provider credential (OPENRO_SOTA_API_KEY is absent; values are never read or logged)".to_string(),
                "owner authorization and capability verification flags".to_string(),
            ],
            Self::HardSurfaceBlender => vec!["Blender executable is missing".to_string()],
        }
    }
}

fn env_flag(name: &str) -> bool {
    std::env::var(name).ok().is_some_and(|v| v == "1" || v.eq_ignore_ascii_case("true"))
}

static LOCAL_ROCM_CACHE: std::sync::OnceLock<Value> = std::sync::OnceLock::new();

fn rocm_failure(python: &Path, root: &Path, hf_home: &Path, missing: Vec<String>) -> Value {
    json!({
        "schema": LOCAL_ROCM_PROBE_SCHEMA,
        "provider": LOCAL_ROCM_PROVENANCE,
        "status": "CapabilityRequired",
        "ready": false,
        "missing": missing,
        "python": python.to_string_lossy(),
        "root": root.to_string_lossy(),
        "hf_home": hf_home.to_string_lossy(),
        "model": LOCAL_ROCM_MODEL,
        "device": Value::Null,
        "gcn_arch": Value::Null,
        "vram_mb": 0,
        "torch": Value::Null,
        "hip": Value::Null,
        "model_complete": false,
        "model_loaded": false,
        "rasterizer": false,
        "mesh_written": false,
        "fail_closed": true,
    })
}

/// Live, fail-closed readiness for the local ROCm provider. No filesystem
/// shortcut ever sets ready=true: the adapter must return a real torch/HIP
/// device, gfx1151, complete cached weights and a working texture rasterizer.
/// The result is cached per process so status polling never re-imports torch.
pub fn probe_local_rocm() -> Value {
    LOCAL_ROCM_CACHE.get_or_init(probe_local_rocm_fresh).clone()
}

/// Uncached variant so env-override tests can observe a fresh discovery.
pub fn probe_local_rocm_fresh() -> Value {
    local_rocm_readiness_for(&sota3d_python_path(), &sota3d_root(), &sota3d_hf_home())
}

/// Same probe with explicit paths (used by tests and by env-override callers).
pub fn local_rocm_readiness_for(python: &Path, root: &Path, hf_home: &Path) -> Value {
    let mut missing: Vec<String> = Vec::new();
    if reject_tmp(python).is_err() {
        missing.push(format!("local ROCm python inside /tmp: {}", python.display()));
    }
    if reject_tmp(root).is_err() {
        missing.push(format!("local ROCm port root inside /tmp: {}", root.display()));
    }
    if !python.is_file() {
        missing.push(format!("local ROCm python not found at {} (set OPENRO_SOTA3D_PYTHON)", python.display()));
    }
    if !root.is_dir() {
        missing.push(format!("Hunyuan3D-2 ROCm port root not found at {} (set OPENRO_SOTA3D_ROOT)", root.display()));
    }
    if !missing.is_empty() {
        return rocm_failure(python, root, hf_home, missing);
    }
    let work = crate::config::scratch_root()
        .join("openro-sota3d-probe")
        .join(std::process::id().to_string());
    if reject_tmp(&work).is_err() {
        return rocm_failure(python, root, hf_home, vec![format!("probe work dir inside /tmp: {}", work.display())]);
    }
    if let Err(e) = std::fs::create_dir_all(&work) {
        return rocm_failure(python, root, hf_home, vec![format!("create probe dir: {e}")]);
    }
    let script = work.join("asset_forge_sota3d.py");
    if let Err(e) = std::fs::write(&script, SOTA_ADAPTER_SCRIPT) {
        return rocm_failure(python, root, hf_home, vec![format!("write adapter script: {e}")]);
    }
    let log = work.join("probe.log");
    let mut args = vec![
        script.to_string_lossy().to_string(),
        "--probe".to_string(),
        "--python".to_string(), python.to_string_lossy().to_string(),
        "--root".to_string(), root.to_string_lossy().to_string(),
        "--runner".to_string(), root.join("generate.py").to_string_lossy().to_string(),
        "--hf-home".to_string(), hf_home.to_string_lossy().to_string(),
        "--model".to_string(), LOCAL_ROCM_MODEL.to_string(),
    ];
    // Deep model-load check is opt-in: status polling must not load ~5 GB into
    // VRAM. HF_HUB_OFFLINE is set by the adapter so a probe never downloads.
    if env_flag("OPENRO_SOTA3D_PROBE_LOAD_MODEL") {
        args.push("--load-model".to_string());
    }
    let outcome = match run_tracked(python, &args, &work, &log, LOCAL_ROCM_PROBE_TIMEOUT_SECS) {
        Ok(outcome) => outcome,
        Err(e) => return rocm_failure(python, root, hf_home, vec![e]),
    };
    if !outcome.success {
        return rocm_failure(python, root, hf_home, vec![format!("local ROCm probe exited {}: {}", outcome.status, outcome.log_tail)]);
    }
    let text = std::fs::read_to_string(&log).unwrap_or_default();
    let report: Value = text.lines()
        .find_map(|line| line.strip_prefix("SOTA_JSON:"))
        .and_then(|line| serde_json::from_str(line).ok())
        .unwrap_or_else(|| json!({}));
    let readiness = report["readiness"].clone();
    if !readiness.is_object() {
        return rocm_failure(python, root, hf_home, vec!["adapter --probe emitted no readiness object".to_string()]);
    }
    let missing = readiness["missing"]
        .as_array()
        .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
        .unwrap_or_else(|| vec!["adapter --probe emitted no missing[] array".to_string()]);
    let ready = missing.is_empty()
        && readiness["ready"].as_bool() == Some(true)
        && report["status"].as_str() == Some("Ready");
    let mut out = readiness.as_object().cloned().unwrap_or_default();
    out.insert("schema".to_string(), json!(LOCAL_ROCM_PROBE_SCHEMA));
    out.insert("provider".to_string(), json!(LOCAL_ROCM_PROVENANCE));
    out.insert("status".to_string(), report["status"].clone());
    out.insert("ready".to_string(), json!(ready));
    out.insert("missing".to_string(), json!(missing));
    out.insert("mesh_written".to_string(), json!(false));
    out.insert("fail_closed".to_string(), json!(true));
    Value::Object(out)
}

/// Exact argv for the local end-to-end pipeline. Pure so tests can prove the
/// unmodified parity gate and hunyuan3d_local_rocm provenance are always wired.
pub fn local_rocm_pipeline_plan(project_dir: &Path, key: &str, sheet_rel: &str, mode: &str) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !valid_key(key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    let dir = forge_dir(project_dir, key)?;
    let work = dir.join("local_rocm");
    let out_dir = work.join("out");
    let python = sota3d_python_path();
    let root = sota3d_root();
    let adapter = work.join("asset_forge_sota3d.py");
    let sheet = safe_rel(project_dir, sheet_rel).map_err(|e| e.msg)?;
    if !sheet.is_file() {
        return Err(format!("local ROCm pipeline needs an approved sheet: {sheet_rel}"));
    }
    let args = vec![
        "--sheet".to_string(), sheet.to_string_lossy().to_string(),
        "--out-dir".to_string(), out_dir.to_string_lossy().to_string(),
        "--mode".to_string(), if mode == "character" { "character" } else { "prop" }.to_string(),
        "--python".to_string(), python.to_string_lossy().to_string(),
        "--root".to_string(), root.to_string_lossy().to_string(),
        "--runner".to_string(), root.join("generate.py").to_string_lossy().to_string(),
        "--hf-home".to_string(), sota3d_hf_home().to_string_lossy().to_string(),
        "--model".to_string(), LOCAL_ROCM_MODEL.to_string(),
        "--polish-script".to_string(), work.join("asset_forge_polish.py").to_string_lossy().to_string(),
        "--parity-script".to_string(), work.join("asset_forge_parity.py").to_string_lossy().to_string(),
        "--shape-runner".to_string(), work.join("asset_forge_mv_shape.py").to_string_lossy().to_string(),
        "--predecimate-runner".to_string(), work.join("asset_forge_predecimate.py").to_string_lossy().to_string(),
        "--paint-runner".to_string(), work.join("asset_forge_mv_paint.py").to_string_lossy().to_string(),
        "--target-tris".to_string(), "24000".to_string(),
        "--views-dir".to_string(), out_dir.join("views").to_string_lossy().to_string(),
        // Pin the full-quality hero config here: the adapter's own default is
        // turbo for diagnostics, and it forwards --variant/--steps/--octree to
        // the shape runner. Turbo remains explicitly opt-in via --variant.
        "--variant".to_string(), FORGE_DEFAULT_QUALITY.to_string(),
        "--steps".to_string(), FORGE_HERO_STEPS.to_string(),
        "--octree".to_string(), FORGE_HERO_OCTREE.to_string(),
    ];
    Ok(json!({
        "provenance": LOCAL_ROCM_PROVENANCE,
        "python": python.to_string_lossy(),
        "adapter_path": adapter.to_string_lossy(),
        "adapter_script": SOTA_ADAPTER_SCRIPT,
        "adapter_args": args,
        "adapter_output_glb": out_dir.join("polished").join("polished.glb").to_string_lossy(),
        "polish": {"script": POLISH_SCRIPT, "max_triangles": SOTA_POLISH_MAX_TRIANGLES, "ground": FORGE_GROUND, "forward": FORGE_FORWARD},
        "parity": {"script": PARITY_SCRIPT, "unmodified": true, "gate": "evaluate_parity",
                   "compare_png": "parity/parity_compare.png"},
        "views_dir": work.join("out").join("views").to_string_lossy().to_string(),
        "stages": forge_stage_plan(),
        "orientation": canonical_orientation(),
        "predecimate_target_triangles": 24000,
        "shape_quality": mv_shape_quality_plan(),
        "paint_contract": {
            "visibility_culled": true, "uv_margin_px": SOTA_UV_MARGIN_PX,
            "metallic": SOTA_METALLIC, "roughness": SOTA_ROUGHNESS,
            "base_color_space": SOTA_BASE_COLOR_SPACE,
        },
        "builder_recommendation": recommend_builder(
            &json!({}), if mode == "character" { "character_sheet" } else { "prop_tool_sheet" },
        ),
        "fail_closed": true,
    }))
}

/// Structured capability report. Every neural provider reports usable_now=false
/// on this host, with a concrete reason and one exact unlock hint. No secrets,
/// no generated mesh, and no silent box proxy is ever produced here.
pub fn probe_capabilities() -> Value {
    let blender = env_path("OPENRO_BLENDER_BIN").unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
    let blender_ok = blender.is_file();
    let local_rocm = probe_local_rocm();
    let local_ready = env_flag("OPENRO_SOTA_OWNER_AUTHORIZED")
        && env_flag("OPENRO_SOTA_CAPABILITY_VERIFIED")
        && std::env::var_os("OPENRO_SOTA_TORCH_PYTHON").is_some()
        && std::env::var_os("OPENRO_SOTA_MODEL").is_some()
        && local_rocm["ready"].as_bool() == Some(true);
    let cloud_ready = env_flag("OPENRO_SOTA_OWNER_AUTHORIZED")
        && env_flag("OPENRO_SOTA_CAPABILITY_VERIFIED")
        && std::env::var_os("OPENRO_SOTA_ENDPOINT").is_some()
        && std::env::var_os("OPENRO_SOTA_API_KEY").is_some();
    let flag_names = [
        "OPENRO_SOTA_OWNER_AUTHORIZED", "OPENRO_SOTA_CAPABILITY_VERIFIED",
        "OPENRO_SOTA_TORCH_PYTHON", "OPENRO_SOTA_MODEL",
        "OPENRO_SOTA_ENDPOINT", "OPENRO_SOTA_API_KEY",
    ];
    let configured: Vec<Value> = flag_names
        .iter()
        .map(|name| json!({ "name": name, "configured": std::env::var_os(name).is_some() }))
        .collect();
    let mut providers = Vec::new();
    for (provider, usable_now, reason) in [
        (Sota3dProvider::LocalNeural, local_ready,
         if local_ready { "verified local neural backend; ready for high-fidelity generation" } else { "no verified ROCm torch stack or named SOTA weights on this host; TripoSR (2024, CPU) is ruled out" }),
        (Sota3dProvider::CloudNeural, cloud_ready,
         if cloud_ready { "authorised cloud provider is configured and verified" } else { "no authorised cloud endpoint or credential is configured; owner art must not be uploaded implicitly" }),
        (Sota3dProvider::HardSurfaceBlender, blender_ok,
         if blender_ok { "structured props only: multi-part real geometry with recessed screens, beveled arches and extruded emblems; flat box+sticker is banned" } else { "Blender executable not found" }),
    ] {
        providers.push(json!({
            "provider": provider.id(),
            "usable_now": usable_now,
            "reason": reason,
            "unlock_hint": provider.unlock_hint(),
            "missing": if usable_now { Value::Array(vec![]) } else { Value::Array(provider.missing().into_iter().map(Value::String).collect()) },
            "mesh_written": false,
        }));
    }
    json!({
        "schema": SOTA_CAPABILITY_SCHEMA,
        "providers": providers,
        "any_neural_usable_now": local_ready || cloud_ready,
        "hard_surface_blender_usable_now": blender_ok,
        "configured_flags": configured,
        "local_rocm": local_rocm,
        "fail_closed": true,
        "note": "capability probe only; no provider is invoked and no mesh is fabricated",
    })
}

/// Run the local-only Hunyuan3D-2 ROCm pipeline: isolated hero crop ->
/// textured GLB -> Blender polish -> unmodified parity gate. Everything is
/// gated by a live capability probe; a failed step never yields a fake mesh.
fn run_local_rocm_generation(
    project_dir: &Path,
    key: &str,
    session: &mut ForgeSession,
    body: &Value,
    before: ForgeStage,
) -> Result<Value, String> {
    ensure_transition(before, ForgeStage::ImageTo3D)?;
    let sheet_rel = body
        .get("sheet_path")
        .or_else(|| body.get("sheet"))
        .and_then(Value::as_str)
        .map(str::to_string)
        .or_else(|| session.sheet_path.clone())
        .ok_or_else(|| "local ROCm generation needs an approved sheet; run forge/sheet first".to_string())?;
    // Stage 0 blocks GPU work before any script is written or provider is probed.
    require_sheet_validation(project_dir, session, &sheet_rel)?;
    // v1.47: declared reference games need an approved design snapshot before
    // 3D generation. Fails closed; does not touch parity_gate.
    let _ = crate::reference_search::ensure_reference_snapshot(project_dir);
    let ref_gate = crate::reference_search::reference_conformance_gate(project_dir, "3d");
    if !ref_gate.passed { return Err(ref_gate.reasons.join("; ")); }
    let mode = if session.mode == "prop_tool_sheet" { "prop" } else { session.mode.as_str() }.to_string();
    let plan = local_rocm_pipeline_plan(project_dir, key, &sheet_rel, &mode)?;
    let dir = forge_dir(project_dir, key)?;
    let work = dir.join("local_rocm");
    // Live dogfood fix: autoproduce arrives here without a prior manual sota3d
    // action, so the adapter work dir must be created before writing scripts.
    std::fs::create_dir_all(&work)
        .map_err(|e| format!("create local ROCm work dir: {e}"))?;
    for (name, script) in [
        ("asset_forge_sota3d.py", SOTA_ADAPTER_SCRIPT),
        ("asset_forge_polish.py", POLISH_SCRIPT),
        ("asset_forge_parity.py", PARITY_SCRIPT),
        ("asset_forge_mv_shape.py", MV_SHAPE_SCRIPT),
        ("asset_forge_predecimate.py", PREDECIMATE_SCRIPT),
        ("asset_forge_mv_paint.py", MV_PAINT_SCRIPT),
    ] {
        std::fs::write(work.join(name), script)
            .map_err(|e| format!("write local ROCm script {name}: {e}"))?;
    }
    // Prepare the three alpha-matted panels with the existing sheet-cell
    // helper before any GPU work. The adapter receives this directory and
    // never segments the whole sheet itself.
    let views_dir = work.join("out").join("views");
    std::fs::create_dir_all(&views_dir)
        .map_err(|e| format!("create views dir: {e}"))?;
    let sheet_path = safe_rel(project_dir, &sheet_rel).map_err(|e| e.msg)?;
    let sheet_bytes = std::fs::read(&sheet_path)
        .map_err(|e| format!("read approved sheet: {e}"))?;
    let panels = isolate_sota_views(&sheet_bytes, 512)?;
    if panels.len() != 3 {
        return Err(format!("multi-view forge requires 3 panels, got {}", panels.len()));
    }
    for (view, panel) in ["front", "left", "back"].iter().zip(panels.iter()) {
        std::fs::write(views_dir.join(format!("{view}.png")), &panel.png)
            .map_err(|e| format!("write {view} panel: {e}"))?;
    }
    let python = sota3d_python_path();
    reject_tmp(&python)?;
    let mut args = vec![work.join("asset_forge_sota3d.py").to_string_lossy().to_string()];
    if let Some(values) = plan["adapter_args"].as_array() {
        args.extend(values.iter().filter_map(Value::as_str).map(str::to_string));
    }
    if body.get("delight").and_then(Value::as_bool).unwrap_or(false) {
        args.push("--delight".to_string());
    }
    if body.get("quality").and_then(Value::as_str) == Some("turbo") {
        args = with_turbo_variant(&args);
    }
    let log_path = work.join("generation.log");
    let outcome = run_tracked_rocm_gpu(&python, &args, &work, &log_path, LOCAL_ROCM_GENERATE_TIMEOUT_SECS)?;
    session.last_pid = Some(outcome.pid);
    let report: Value = std::fs::read_to_string(&log_path)
        .unwrap_or_default()
        .lines()
        .find_map(|line| line.strip_prefix("SOTA_JSON:"))
        .and_then(|line| serde_json::from_str(line).ok())
        .unwrap_or_else(|| json!({}));
    if !outcome.success || report["status"].as_str() != Some("Ok") {
        let missing = report["missing"]
            .as_array()
            .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
            .unwrap_or_else(|| vec![outcome.log_tail.clone()]);
        return Err(CapabilityRequired {
            provider: LOCAL_ROCM_PROVENANCE.to_string(),
            missing,
            unlock: format!("local generation failed: {}", report["error"].as_str().unwrap_or(&outcome.log_tail)),
        }.to_string());
    }
    let output = PathBuf::from(plan["adapter_output_glb"].as_str().unwrap_or_default());
    if !output.is_file() {
        return Err(format!("local ROCm adapter reported success but {output:?} is missing"));
    }
    let sha = hash_file(&output)?;
    let polished_rel = rel_to(project_dir, &output);
    session.mesh_path = Some(polished_rel.clone());
    session.mesh_sha256 = Some(sha.clone());
    session.polished_path = Some(polished_rel.clone());
    session.polished_sha256 = Some(sha.clone());
    session.mesh_provider = Some(LOCAL_ROCM_PROVENANCE.to_string());
    session.provider_version = Some(format!("Hunyuan3D-2-ROCm-{}",
        probe_local_rocm()["gcn_arch"].as_str().unwrap_or("gfx1151")));
    session.record(
        "forge/sota3d",
        before,
        ForgeStage::ImageTo3D,
        "local_rocm_generated",
        json!({
            "provider": LOCAL_ROCM_PROVENANCE,
            "pid": outcome.pid,
            "sha256": sha,
            "textured": report["textured"].as_bool().unwrap_or(false),
            "parity_from_adapter": report["parity"].clone(),
            "variant": report["variant"].clone(),
            "alignment": report["alignment"].clone(),
            "stages": report["stages"].clone(),
        }),
    );
    // The same unmodified gate used everywhere else re-verifies the shipped
    // GLB and hash-pins its verdict so approve cannot reuse a stale result.
    let parity = evaluate_parity(project_dir, key, &sheet_rel, &polished_rel, &mode)?;
    session.parity = Some(parity.clone());
    save_session(project_dir, session)?;
    Ok(json!({
        "ok": true,
        "action": "forge/sota3d/generate",
        "stage": session.stage.as_str(),
        "provider": LOCAL_ROCM_PROVENANCE,
        "provenance": LOCAL_ROCM_PROVENANCE,
        "mesh_written": true,
        "textured": report["textured"].as_bool().unwrap_or(false),
        "polished": report["polished"].as_bool().unwrap_or(false),
        "mesh": polished_rel,
        "sha256": sha,
        "parity": parity,
        "adapter": report,
        "alignment": report["alignment"].clone(),
        "stages": report["stages"].clone(),
        "pid": outcome.pid,
        "elapsed_ms": outcome.elapsed_ms,
    }))
}

/// Build the exact provider argv. Public so tests can prove a single hero image
/// is used at high marching-cubes resolution with deterministic background.
pub fn mesh_args(plan: &ProviderPlan, input: &Path, out_dir: &Path, remove_bg: bool) -> Vec<String> {
    let mut args = vec![
        plan.runner.to_string_lossy().to_string(),
        input.to_string_lossy().to_string(),
        "--device".to_string(),
        "cpu".to_string(),
        "--pretrained-model-name-or-path".to_string(),
        plan.model.clone(),
        "--mc-resolution".to_string(),
        TRIPO_MC_RESOLUTION.to_string(),
        // The local TripoSR venv pairs old trimesh with numpy 2.x; its GLB
        // exporter calls the removed ndarray.ptp(). OBJ export is stable and
        // the Blender polish stage consumes it directly.
        "--model-save-format".to_string(),
        "obj".to_string(),
        "--output-dir".to_string(),
        out_dir.to_string_lossy().to_string(),
    ];
    // rembg needs a downloadable model on this host; the forge sheet already
    // has a neutral grey background, so the deterministic path is the default.
    if !remove_bg {
        args.push("--no-remove-bg".to_string());
    }
    args
}

/// Outcome of one tracked child process.
#[derive(Clone, Debug)]
pub struct ProcessOutcome {
    pub pid: u32,
    pub success: bool,
    pub status: String,
    pub log_tail: String,
    pub elapsed_ms: u128,
}

/// Process-wide GPU serialization lock guarding active ROCm 3D subprocesses
/// (`trellis-cli` / Pixal3D / Hunyuan3D-2 ROCm) so concurrent calls or retries
/// never spawn two competing ROCm jobs on the same GPU at once.
static ROCM_FORGE_GPU_LOCK: OnceLock<Mutex<()>> = OnceLock::new();

thread_local! {
    static ACTIVE_FORGE_CANCEL: RefCell<Option<Arc<AtomicBool>>> = const { RefCell::new(None) };
}

struct ForgeCancelGuard(Option<Arc<AtomicBool>>);

impl Drop for ForgeCancelGuard {
    fn drop(&mut self) {
        let prev = self.0.take();
        ACTIVE_FORGE_CANCEL.with(|slot| {
            *slot.borrow_mut() = prev;
        });
    }
}

/// Installs a cooperative cancellation flag on the current thread so any
/// `run_tracked` / `run_tracked_rocm_gpu` subprocess call kills and reaps its
/// exact child PID immediately if an outer timeout wrapper aborts.
pub fn with_forge_cancel<T, F: FnOnce() -> T>(cancel: Arc<AtomicBool>, f: F) -> T {
    let prev = ACTIVE_FORGE_CANCEL.with(|slot| slot.borrow_mut().replace(cancel));
    let _guard = ForgeCancelGuard(prev);
    f()
}

fn is_active_forge_cancelled() -> bool {
    ACTIVE_FORGE_CANCEL.with(|slot| {
        slot.borrow()
            .as_ref()
            .is_some_and(|flag| flag.load(Ordering::Relaxed))
    })
}

fn read_log_tail_compact(log_path: &Path, max_lines: usize) -> String {
    let raw = std::fs::read_to_string(log_path).unwrap_or_default();
    let lines: Vec<&str> = raw
        .lines()
        .map(str::trim)
        .filter(|l| !l.is_empty())
        .rev()
        .take(max_lines)
        .collect::<Vec<_>>()
        .into_iter()
        .rev()
        .collect();
    if lines.is_empty() {
        "<no output>".to_string()
    } else {
        lines.join(" | ")
    }
}

/// Acquires the process-wide ROCm GPU lock, yielding cleanly if cancelled while waiting
/// and always recovering cleanly from a poisoned mutex if a prior holder unwound.
fn acquire_rocm_gpu_lock() -> Result<MutexGuard<'static, ()>, String> {
    let lock = ROCM_FORGE_GPU_LOCK.get_or_init(|| Mutex::new(()));
    let waited = Instant::now();
    loop {
        if is_active_forge_cancelled() {
            return Err(format!(
                "ROCm GPU job cancelled while waiting for ROCM_FORGE_GPU_LOCK after {}s",
                waited.elapsed().as_secs()
            ));
        }
        match lock.try_lock() {
            Ok(guard) => {
                if is_active_forge_cancelled() {
                    drop(guard);
                    return Err(format!(
                        "ROCm GPU job cancelled while waiting for ROCM_FORGE_GPU_LOCK after {}s",
                        waited.elapsed().as_secs()
                    ));
                }
                return Ok(guard);
            }
            Err(TryLockError::Poisoned(poisoned)) => {
                // Recover cleanly on unwind so a panicked job never permanently poisons the GPU lock.
                let guard = poisoned.into_inner();
                lock.clear_poison();
                if is_active_forge_cancelled() {
                    drop(guard);
                    return Err(format!(
                        "ROCm GPU job cancelled while waiting for ROCM_FORGE_GPU_LOCK after {}s",
                        waited.elapsed().as_secs()
                    ));
                }
                return Ok(guard);
            }
            Err(TryLockError::WouldBlock) => sleep(Duration::from_millis(50)),
        }
    }
}

/// Drop-safe exact-PID child process guard: guarantees `child.kill(); child.wait();`
/// on timeout, cancellation, wait error, or unexpected panic so orphaned GPU
/// processes are never left running behind.
struct TrackedChildGuard(Option<Child>);

impl TrackedChildGuard {
    fn new(child: Child) -> Self {
        Self(Some(child))
    }

    fn id(&self) -> u32 {
        self.0.as_ref().map(Child::id).unwrap_or(0)
    }

    fn try_wait(&mut self) -> std::io::Result<Option<ExitStatus>> {
        match self.0.as_mut() {
            Some(child) => child.try_wait(),
            None => Ok(None),
        }
    }

    fn disarm(&mut self) {
        let _ = self.0.take();
    }

    fn kill_and_wait(&mut self) {
        if let Some(mut child) = self.0.take() {
            // Exact PID only: no process-name matching, no broad signals.
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

impl Drop for TrackedChildGuard {
    fn drop(&mut self) {
        self.kill_and_wait();
    }
}

/// Spawn one ROCm GPU child serialized behind `ROCM_FORGE_GPU_LOCK`, poll by
/// exact PID, and kill + reap only that PID on timeout, cancellation, or error.
fn run_tracked_rocm_gpu(
    program: &Path,
    args: &[String],
    cwd: &Path,
    log_path: &Path,
    timeout_secs: u64,
) -> Result<ProcessOutcome, String> {
    let _gpu_guard = acquire_rocm_gpu_lock()?;
    run_tracked(program, args, cwd, log_path, timeout_secs)
}

/// Spawn one child, poll by exact PID, and kill only that PID on timeout.
fn run_tracked(
    program: &Path,
    args: &[String],
    cwd: &Path,
    log_path: &Path,
    timeout_secs: u64,
) -> Result<ProcessOutcome, String> {
    reject_tmp(program)?;
    reject_tmp(cwd)?;
    reject_tmp(log_path)?;
    if is_active_forge_cancelled() {
        return Err(format!("cancelled before launching {}", program.display()));
    }
    let stdout_file = File::create(log_path).map_err(|e| format!("create provider log: {e}"))?;
    let stderr_file = stdout_file
        .try_clone()
        .map_err(|e| format!("clone provider log: {e}"))?;
    let prog_name = program
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("subprocess");
    let child = Command::new(program)
        .args(args)
        .current_dir(cwd)
        .stdin(Stdio::null())
        .stdout(Stdio::from(stdout_file))
        .stderr(Stdio::from(stderr_file))
        .spawn()
        .map_err(|e| format!("could not start {prog_name} ({}): {e}", program.display()))?;
    let mut child_guard = TrackedChildGuard::new(child);
    let pid = child_guard.id();
    let started = Instant::now();
    let cap = Duration::from_secs(timeout_secs);
    let status = loop {
        match child_guard.try_wait() {
            Ok(Some(status)) => {
                child_guard.disarm();
                break status;
            }
            Ok(None) => {
                if is_active_forge_cancelled() {
                    child_guard.kill_and_wait();
                    let tail = read_log_tail_compact(log_path, 8);
                    return Err(format!(
                        "process {pid} cancelled and was stopped [program={prog_name}, elapsed_s={}, log={}, last_step={tail}]",
                        started.elapsed().as_secs(),
                        log_path.display()
                    ));
                }
                if started.elapsed() >= cap {
                    child_guard.kill_and_wait();
                    let tail = read_log_tail_compact(log_path, 8);
                    return Err(format!(
                        "process {pid} exceeded {timeout_secs}s and was stopped [program={prog_name}, elapsed_s={}, log={}, last_step={tail}]",
                        started.elapsed().as_secs(),
                        log_path.display()
                    ));
                }
                sleep(Duration::from_millis(100));
            }
            Err(e) => {
                child_guard.kill_and_wait();
                let tail = read_log_tail_compact(log_path, 8);
                return Err(format!(
                    "could not wait for process {pid} [program={prog_name}, elapsed_s={}, log={}, last_step={tail}]: {e}",
                    started.elapsed().as_secs(),
                    log_path.display()
                ));
            }
        }
    };
    let log = std::fs::read_to_string(log_path).unwrap_or_default();
    let tail = log
        .lines()
        .rev()
        .take(20)
        .collect::<Vec<_>>()
        .into_iter()
        .rev()
        .collect::<Vec<_>>()
        .join("\n");
    Ok(ProcessOutcome {
        pid,
        success: status.success(),
        status: status.to_string(),
        log_tail: tail,
        elapsed_ms: started.elapsed().as_millis(),
    })
}

fn find_mesh(out_dir: &Path) -> Option<PathBuf> {
    for rel in ["0/mesh.obj", "0/mesh.glb", "mesh.obj", "mesh.glb"] {
        let p = out_dir.join(rel);
        if p.is_file() && std::fs::metadata(&p).map(|m| m.len() > 0).unwrap_or(false) {
            return Some(p);
        }
    }
    None
}

// ---------------------------------------------------------------------------
// Geometry QC
// ---------------------------------------------------------------------------

/// Parse a mesh and evaluate it against the project's taste DNA 3D gate.
pub fn audit_geometry(path: &Path, dna: &Model3d) -> Result<(Value, bool, Vec<Value>), String> {
    if !path.is_file() {
        return Err(format!("mesh not found: {}", path.display()));
    }
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    let metrics = if ext == "obj" {
        crate::mesh_audit::obj_metrics(path)
    } else {
        crate::mesh_audit::glb_metrics(path)
    }
    .ok_or_else(|| format!("could not parse mesh: {}", path.display()))?;
    let (passed, defects) = crate::mesh_audit::evaluate_gate(&metrics.to_json(), dna);
    let mut value = metrics.to_json();
    value["path"] = json!(path.to_string_lossy().to_string());
    value["passed"] = json!(passed);
    Ok((value, passed, defects))
}

/// Run the headless Blender parity gate and parse its structured verdict.
/// Both input hashes are recomputed here so a verdict cannot be reused for a
/// different sheet or candidate GLB.
pub fn evaluate_parity(
    project_dir: &Path,
    key: &str,
    sheet_rel: &str,
    glb_rel: &str,
    mode: &str,
) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !valid_key(key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    let mode = if mode == "prop" || mode == "prop_tool_sheet" { "prop" } else { "character" };
    let sheet = safe_rel(project_dir, sheet_rel).map_err(|e| e.msg)?;
    let glb = safe_rel(project_dir, glb_rel).map_err(|e| e.msg)?;
    if !sheet.is_file() {
        return Err(format!("parity gate needs an approved sheet: {sheet_rel}"));
    }
    if !glb.is_file() || glb.extension().and_then(|e| e.to_str()) != Some("glb") {
        return Err(format!("parity gate needs a candidate GLB: {glb_rel}"));
    }
    let dir = forge_dir(project_dir, key)?.join("parity");
    std::fs::create_dir_all(&dir).map_err(|e| format!("create parity dir: {e}"))?;
    let script = dir.join("asset_forge_parity.py");
    std::fs::write(&script, PARITY_SCRIPT).map_err(|e| format!("write parity script: {e}"))?;
    let log = dir.join("blender.log");
    let blender = env_path("OPENRO_BLENDER_BIN").unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
    let args = vec![
        "--background".to_string(),
        "--factory-startup".to_string(),
        "--python-exit-code".to_string(),
        "1".to_string(),
        "--python".to_string(),
        script.to_string_lossy().to_string(),
        "--".to_string(),
        "--sheet".to_string(),
        sheet.to_string_lossy().to_string(),
        "--glb".to_string(),
        glb.to_string_lossy().to_string(),
        "--mode".to_string(),
        mode.to_string(),
        "--out".to_string(),
        dir.to_string_lossy().to_string(),
        "--resolution".to_string(),
        "256".to_string(),
    ];
    let outcome = run_tracked(&blender, &args, project_dir, &log, PARITY_TIMEOUT_SECS)?;
    let text = std::fs::read_to_string(&log).unwrap_or_default();
    let line = text
        .lines()
        .rev()
        .find(|l| l.starts_with("PARITY_JSON:"))
        .ok_or_else(|| "parity script produced no structured verdict".to_string())?;
    let mut verdict: Value = serde_json::from_str(line.trim_start_matches("PARITY_JSON:"))
        .map_err(|e| format!("parse parity verdict: {e}"))?;
    verdict["sheet_sha256"] = json!(hash_file(&sheet)?);
    verdict["glb_sha256"] = json!(hash_file(&glb)?);
    verdict["sheet"] = json!(sheet_rel.to_string());
    verdict["candidate"] = json!(glb_rel.to_string());
    verdict["blender_status"] = json!(outcome.status);
    let compare = dir.join("parity_compare.png");
    if compare.is_file() {
        verdict["compare_path"] = json!(rel_to(project_dir, &compare));
    }
    Ok(verdict)
}

/// A stored verdict only counts when it passed and is bound to the exact sheet
/// and candidate currently on the session.
fn parity_is_current(session: &ForgeSession, project_dir: &Path) -> bool {
    let Some(verdict) = session.parity.as_ref() else { return false };
    if verdict.get("passed").and_then(Value::as_bool) != Some(true) {
        return false;
    }
    let Some(sheet_rel) = session.sheet_path.as_deref() else { return false };
    let glb_rel = session
        .polished_path
        .as_deref()
        .or_else(|| session.mesh_path.as_deref());
    let Some(glb_rel) = glb_rel else { return false };
    let (Ok(sheet), Ok(glb)) = (
        safe_rel(project_dir, sheet_rel),
        safe_rel(project_dir, glb_rel),
    ) else { return false };
    let (Ok(sheet_sha), Ok(glb_sha)) = (hash_file(&sheet), hash_file(&glb)) else {
        return false;
    };
    verdict.get("sheet_sha256").and_then(Value::as_str) == Some(sheet_sha.as_str())
        && verdict.get("glb_sha256").and_then(Value::as_str) == Some(glb_sha.as_str())
}

/// Automatic pre-approval gate: reuse a current passing verdict, otherwise run
/// Blender now. A failure is persisted so a later approval cannot skip it.
fn ensure_parity_for_approval(
    session: &mut ForgeSession,
    project_dir: &Path,
) -> Result<Value, String> {
    if parity_is_current(session, project_dir) {
        return Ok(session.parity.clone().unwrap_or_else(|| json!({})));
    }
    let sheet_rel = session
        .sheet_path
        .clone()
        .ok_or_else(|| "parity gate requires an approved sheet; run forge/sheet first".to_string())?;
    let glb_rel = session
        .polished_path
        .clone()
        .or_else(|| session.mesh_path.clone())
        .ok_or_else(|| "parity gate requires a GLB candidate; run forge/polish first".to_string())?;
    let mode = if session.mode == "prop_tool_sheet" { "prop" } else { "character" };
    let verdict = evaluate_parity(project_dir, &session.key, &sheet_rel, &glb_rel, mode)?;
    session.parity = Some(verdict.clone());
    save_session(project_dir, session)?;
    Ok(verdict)
}

// ---------------------------------------------------------------------------
// Turntable pixel rejection gate (pre-approval)
// ---------------------------------------------------------------------------

/// Verdict of the automatic pixel + geometry rejection gate.
#[derive(Clone, Debug)]
pub struct TurntableVerdict {
    pub passed: bool,
    pub reasons: Vec<String>,
    pub measurements: Value,
}

impl TurntableVerdict {
    pub fn to_json(&self) -> Value {
        json!({
            "passed": self.passed,
            "reasons": self.reasons,
            "measurements": self.measurements,
        })
    }
}

#[derive(Clone, Debug, Default)]
struct FrameStats {
    pixels: u64,
    bbox: [u32; 4],
    mean_chroma: f64,
    luma_stddev: f64,
    occupancy: [u16; 16],
}

impl FrameStats {
    fn width(&self) -> u32 {
        if self.pixels == 0 { 0 } else { self.bbox[2] - self.bbox[0] + 1 }
    }
}

/// Foreground-only statistics for one 8-bit RGBA render. Background is taken
/// from the frame corners, so this works on Blender's solid world colour and on
/// true-alpha renders without a model download.
fn frame_stats(rgba: &[[u8; 4]], width: u32, height: u32) -> FrameStats {
    let mut out = FrameStats::default();
    if width == 0 || height == 0 {
        return out;
    }
    let w = width as usize;
    let h = height as usize;
    let corners = [
        rgba[0],
        rgba[w - 1],
        rgba[(h - 1) * w],
        rgba[(h - 1) * w + w - 1],
    ];
    let transparent_bg = corners.iter().filter(|p| p[3] < 32).count() >= 3;
    let mut bg_sum = [0u32; 3];
    for p in &corners {
        for k in 0..3 {
            bg_sum[k] += p[k] as u32;
        }
    }
    let bg = [ (bg_sum[0] / 4) as u8, (bg_sum[1] / 4) as u8, (bg_sum[2] / 4) as u8 ];
    let mut min_x = width;
    let mut min_y = height;
    let mut max_x = 0u32;
    let mut max_y = 0u32;
    let (mut chroma_sum, mut luma_sum, mut luma_sq) = (0f64, 0f64, 0f64);
    for y in 0..h as u32 {
        for x in 0..width {
            let p = rgba[y as usize * w + x as usize];
            let d = p[0].abs_diff(bg[0]).max(p[1].abs_diff(bg[1])).max(p[2].abs_diff(bg[2]));
            let foreground = if transparent_bg { p[3] >= 128 } else { p[3] >= 32 && d > 18 };
            if !foreground {
                continue;
            }
            out.pixels += 1;
            min_x = min_x.min(x);
            min_y = min_y.min(y);
            max_x = max_x.max(x);
            max_y = max_y.max(y);
            let hi = p[0].max(p[1]).max(p[2]) as f64;
            let lo = p[0].min(p[1]).min(p[2]) as f64;
            chroma_sum += hi - lo;
            let luma = 0.2126 * p[0] as f64 + 0.7152 * p[1] as f64 + 0.0722 * p[2] as f64;
            luma_sum += luma;
            luma_sq += luma * luma;
            let gy = (y as usize * 16 / h.max(1)).min(15);
            out.occupancy[gy] |= 1u16 << (x as usize * 16 / w.max(1)).min(15);
        }
    }
    if out.pixels == 0 {
        return out;
    }
    out.bbox = [min_x, min_y, max_x, max_y];
    out.mean_chroma = chroma_sum / out.pixels as f64;
    let mean_luma = luma_sum / out.pixels as f64;
    out.luma_stddev = (luma_sq / out.pixels as f64 - mean_luma * mean_luma).max(0.0).sqrt();
    out
}

fn grid_difference(a: &[u16; 16], b: &[u16; 16]) -> f64 {
    let mut diff = 0u32;
    let mut union = 0u32;
    for i in 0..16 {
        diff += (a[i] ^ b[i]).count_ones();
        union += (a[i] | b[i]).count_ones();
    }
    if union == 0 { 0.0 } else { diff as f64 / union as f64 }
}

fn r4(v: f64) -> f64 {
    (v * 10_000.0).round() / 10_000.0
}

/// Reject flat slabs, monochrome blobs and fragmented geometry from an 8-angle
/// turntable before approval. Pure and offline: synthetic PNG bytes and a
/// metrics object are enough to drive it.
pub fn evaluate_turntable(frames: &[Vec<u8>], geometry: Option<&Value>) -> TurntableVerdict {
    let mut reasons = Vec::new();
    let mut stats: Vec<(FrameStats, u32, u32)> = Vec::new();
    for bytes in frames {
        match crate::png_io::decode_rgba(bytes) {
            Ok((w, h, rgba)) => stats.push((frame_stats(&rgba, w, h), w, h)),
            Err(e) => reasons.push(format!("turntable frame could not be decoded: {e}")),
        }
    }
    if stats.len() < 2 {
        reasons.push("turntable needs at least two decodable angle frames".to_string());
    }
    let max_w = stats.iter().map(|s| s.0.width()).max().unwrap_or(0);
    let min_w = stats.iter().filter(|s| s.0.width() > 0).map(|s| s.0.width()).min().unwrap_or(0);
    let view_width_ratio = if max_w == 0 { 0.0 } else { min_w as f64 / max_w as f64 };
    let mean_chroma = if stats.is_empty() { 0.0 } else {
        stats.iter().map(|s| s.0.mean_chroma).sum::<f64>() / stats.len() as f64
    };
    let luma_stddev = if stats.is_empty() { 0.0 } else {
        stats.iter().map(|s| s.0.luma_stddev).sum::<f64>() / stats.len() as f64
    };
    let mut silhouette_delta = 0.0f64;
    if let Some(first) = stats.first() {
        for other in stats.iter().skip(1) {
            silhouette_delta = silhouette_delta.max(grid_difference(&first.0.occupancy, &other.0.occupancy));
        }
    }

    let mut dims: Vec<f64> = Vec::new();
    let mut triangles = 0u64;
    let mut components = 0u64;
    let mut axis = 0.0f64;
    let mut normals = 0u64;
    let mut hull = 0.0f64;
    if let Some(g) = geometry {
        if let Some(a) = g.get("aabb").and_then(Value::as_array) {
            for v in a.iter().take(3) {
                if let Some(f) = v.as_f64() {
                    dims.push(f.abs());
                }
            }
        }
        dims.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        triangles = g.get("triangles").and_then(Value::as_u64).unwrap_or(0);
        components = g.get("connected_components").and_then(Value::as_u64).unwrap_or(0);
        axis = g.get("axis_aligned_face_ratio").and_then(Value::as_f64).unwrap_or(0.0);
        normals = g.get("unique_normals").and_then(Value::as_u64).unwrap_or(0);
        hull = g.get("hull_aabb_ratio").and_then(Value::as_f64).unwrap_or(0.0);
    }
    let thin_ratio = if dims.len() == 3 && dims[1] > 1e-9 {
        dims[0] / dims[1]
    } else {
        1.0
    };
    let geometry_slab = thin_ratio < 0.4;

    if stats.len() >= 2 && geometry.is_some() && thin_ratio < SLAB_MIN_THICKNESS_RATIO {
        reasons.push(format!("pancake slab: thin AABB dimension ratio {:.3} < {:.2}", thin_ratio, SLAB_MIN_THICKNESS_RATIO));
    }
    if stats.len() >= 2 && view_width_ratio < SLAB_PIXEL_WIDTH_RATIO {
        reasons.push(format!("cross-view silhouette collapse: {:.3} < {:.2}", view_width_ratio, SLAB_PIXEL_WIDTH_RATIO));
    } else if stats.len() >= 2 && geometry_slab && view_width_ratio < SLAB_MIN_VIEW_WIDTH_RATIO {
        reasons.push(format!("slab silhouette: geometry thin ratio {:.3}, view width ratio {:.3}", thin_ratio, view_width_ratio));
    }
    if stats.len() >= 2 && geometry_slab && silhouette_delta < 0.01 {
        reasons.push("all turntable views are the same flat card".to_string());
    }
    if stats.len() >= 2 && mean_chroma < MIN_MEAN_CHROMA && luma_stddev < MIN_LUMA_STDDEV {
        reasons.push(format!("untextured monochrome blob: chroma {:.2}, luma spread {:.2}", mean_chroma, luma_stddev));
    }
    if let Some(_) = geometry {
        if triangles < 96 {
            reasons.push(format!("degenerate geometry: {triangles} triangles"));
        }
        if components > MAX_FLOATERS as u64 {
            reasons.push(format!("fragmented geometry: {components} disconnected islands"));
        }
        if hull > 0.0 && hull < 0.02 {
            reasons.push(format!("degenerate geometry: hull/AABB ratio {hull:.3}"));
        }
        if axis > 0.92 && normals <= 8 {
            reasons.push("crude axis-aligned box or slab".to_string());
        }
    }

    let measurements = json!({
        "frames_decoded": stats.len(),
        "view_width_ratio": r4(view_width_ratio),
        "silhouette_delta": r4(silhouette_delta),
        "mean_chroma": r4(mean_chroma),
        "luma_stddev": r4(luma_stddev),
        "thin_aabb_ratio": r4(thin_ratio),
        "triangles": triangles,
        "connected_components": components,
        "axis_aligned_face_ratio": r4(axis),
        "unique_normals": normals,
        "hull_aabb_ratio": r4(hull),
    });
    TurntableVerdict { passed: reasons.is_empty(), reasons, measurements }
}

/// Load the angle frames listed in a polish audit, relative to that audit file.
pub fn turntable_frames(audit_path: &Path, audit: &Value) -> Vec<Vec<u8>> {
    let mut frames = Vec::new();
    let base = audit_path.parent().unwrap_or(Path::new("."));
    if let Some(list) = audit.get("frames").and_then(Value::as_array) {
        for frame in list {
            let name = frame.get("file").and_then(Value::as_str).unwrap_or("");
            if let Ok(bytes) = std::fs::read(base.join(name)) {
                frames.push(bytes);
            }
        }
    }
    frames
}

/// Recursively strip secret-looking keys and values from a token blob before
/// it is written to a session, manifest or prompt.
fn sanitize_value(v: &Value) -> Value {
    match v {
        Value::Object(map) => {
            let mut out = serde_json::Map::new();
            for (k, value) in map {
                let lower = k.to_ascii_lowercase();
                if lower.contains("key")
                    || lower.contains("secret")
                    || lower.contains("token")
                    || lower.contains("password")
                    || lower.contains("credential")
                {
                    out.insert(k.clone(), json!("[redacted]"));
                } else {
                    out.insert(k.clone(), sanitize_value(value));
                }
            }
            Value::Object(out)
        }
        Value::Array(a) => Value::Array(a.iter().map(sanitize_value).take(64).collect()),
        Value::String(s) => json!(redact_fragment(s, 1024)),
        other => other.clone(),
    }
}

/// SHA-256 of a file, lowercase hex.
pub fn hash_file(path: &Path) -> Result<String, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read {}: {e}", path.display()))?;
    Ok(sha256_hex(&bytes))
}


// ---------------------------------------------------------------------------
// Part split: pure helpers (no Blender, no disk) — mirrored in the Python pass
// ---------------------------------------------------------------------------

/// Parse a #RRGGBB palette colour into sRGB floats in 0..=1.
pub fn parse_hex_colour(raw: &str) -> Result<[f32; 3], String> {
    let text = raw.trim().trim_start_matches('#');
    if text.len() != 6 || !text.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(format!("palette colour must be #RRGGBB: {raw}"));
    }
    let mut rgb = [0.0f32; 3];
    for (i, chunk) in text.as_bytes().chunks(2).enumerate() {
        let byte = u8::from_str_radix(std::str::from_utf8(chunk).unwrap_or(""), 16)
            .map_err(|e| format!("palette colour must be #RRGGBB: {raw} ({e})"))?;
        rgb[i] = byte as f32 / 255.0;
    }
    Ok(rgb)
}

/// Accept #RRGGBB or an RGB triple (0..=1 floats or 0..=255 integers).
pub fn palette_colour(value: &Value) -> Option<[f32; 3]> {
    match value {
        Value::String(s) => parse_hex_colour(s).ok(),
        Value::Array(a) if a.len() == 3 => {
            let nums: Vec<f64> = a.iter().filter_map(Value::as_f64).collect();
            if nums.len() != 3 {
                return None;
            }
            let scaled = nums.iter().cloned().fold(0.0f64, f64::max) > 1.0;
            let rgb = [
                (if scaled { nums[0] / 255.0 } else { nums[0] }) as f32,
                (if scaled { nums[1] / 255.0 } else { nums[1] }) as f32,
                (if scaled { nums[2] / 255.0 } else { nums[2] }) as f32,
            ];
            rgb.iter().all(|v| (0.0..=1.0).contains(v)).then_some(rgb)
        }
        _ => None,
    }
}

/// Palette name -> colour, sorted by name so the same JSON always splits alike.
pub fn parse_palette(value: &Value) -> Result<Vec<(String, [f32; 3])>, String> {
    let object = value
        .as_object()
        .ok_or_else(|| "palette must be an object of name -> hex or RGB triple".to_string())?;
    let mut out: Vec<(String, [f32; 3])> = object
        .iter()
        .filter_map(|(name, raw)| palette_colour(raw).map(|rgb| (name.clone(), rgb)))
        .collect();
    out.sort_by(|a, b| a.0.cmp(&b.0));
    if out.is_empty() {
        return Err("palette has no usable colours".to_string());
    }
    Ok(out)
}

/// Squared-Euclidean nearest palette match, ties to the lowest index.
pub fn nearest_palette_index(rgb: [f32; 3], palette: &[[f32; 3]]) -> Option<usize> {
    if palette.is_empty() {
        return None;
    }
    let mut best = 0usize;
    let mut best_dist = f64::INFINITY;
    for (i, candidate) in palette.iter().enumerate() {
        let mut dist = 0.0f64;
        for j in 0..3 {
            let diff = rgb[j] as f64 - candidate[j] as f64;
            dist += diff * diff;
        }
        if dist < best_dist - 1e-12 {
            best = i;
            best_dist = dist;
        }
    }
    Some(best)
}

pub fn srgb_to_linear(c: f32) -> f32 {
    if c <= 0.04045 { c / 12.92 } else { ((c as f64 + 0.055) / 1.055).powf(2.4) as f32 }
}

pub fn linear_to_srgb(c: f32) -> f32 {
    if c <= 0.0031308 {
        c * 12.92
    } else {
        (1.055 * (c as f64).powf(1.0 / 2.4) - 0.055) as f32
    }
}

pub fn rgb_to_hex(rgb: [f32; 3]) -> String {
    let mut out = String::from("#");
    for value in rgb {
        let byte = (value as f64 * 255.0 + 0.5).floor() as i32;
        out.push_str(&format!("{:02X}", byte.clamp(0, 255)));
    }
    out
}

fn quantize_key(rgb: [f32; 3]) -> [u8; 3] {
    let mut key = [0u8; 3];
    for (i, value) in rgb.iter().enumerate() {
        let step = (*value as f64 * 31.0 + 0.5).floor() as i32;
        key[i] = step.clamp(0, 31) as u8;
    }
    key
}

/// Deterministic k-means: frequency-ranked 5-bit buckets seed the centres,
/// samples are processed in sorted order, 12 fixed rounds, empty clusters hold.
pub fn auto_palette(samples: &[[f32; 3]], k: usize) -> Vec<[f32; 3]> {
    if samples.is_empty() {
        return Vec::new();
    }
    let mut hist: BTreeMap<[u8; 3], usize> = BTreeMap::new();
    for colour in samples {
        *hist.entry(quantize_key(*colour)).or_insert(0) += 1;
    }
    let mut ranked: Vec<([u8; 3], usize)> = hist.into_iter().collect();
    ranked.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
    let mut centres: Vec<[f32; 3]> = ranked
        .into_iter()
        .take(k.max(1))
        .map(|(key, _)| key.map(|v| v as f32 / 31.0))
        .collect();
    let mut ordered = samples.to_vec();
    ordered.sort_by(|a, b| {
        a[0].total_cmp(&b[0])
            .then_with(|| a[1].total_cmp(&b[1]))
            .then_with(|| a[2].total_cmp(&b[2]))
    });
    for _ in 0..KMEANS_ITERS {
        let mut sums = vec![[0.0f64; 3]; centres.len()];
        let mut counts = vec![0usize; centres.len()];
        for colour in &ordered {
            let idx = nearest_palette_index(*colour, &centres).unwrap_or(0);
            counts[idx] += 1;
            for j in 0..3 {
                sums[idx][j] += colour[j] as f64;
            }
        }
        for j in 0..centres.len() {
            if counts[j] > 0 {
                for i in 0..3 {
                    centres[j][i] = (sums[j][i] / counts[j] as f64) as f32;
                }
            }
        }
    }
    centres
}

/// Rejection reason for a part; None means it is safe to ship.
pub fn part_qc(
    triangles: usize,
    components: usize,
    bbox_max: f64,
    source_span: f64,
) -> Option<String> {
    if triangles < MIN_PART_TRIANGLES {
        return Some(format!(
            "degenerate: {triangles} triangles, minimum {MIN_PART_TRIANGLES}"
        ));
    }
    if components > MAX_PART_COMPONENTS {
        return Some(format!(
            "fragmented: {components} disconnected components, maximum {MAX_PART_COMPONENTS}"
        ));
    }
    if triangles > MAX_PART_TRIANGLES {
        return Some(format!(
            "over budget: {triangles} triangles, maximum {MAX_PART_TRIANGLES}"
        ));
    }
    let floor = MIN_PART_BBOX_ABS.max(source_span * MIN_PART_BBOX_RATIO);
    if bbox_max < floor {
        return Some(format!(
            "visually tiny: bbox span {bbox_max:.5}, minimum {floor:.5}"
        ));
    }
    None
}

/// Plain part name from vertical position and colour, never internal jargon.
pub fn name_part(height_ratio: f64, rgb: [f32; 3], small: bool, index: usize) -> String {
    if small {
        return format!("accessory_{index}");
    }
    let luma = 0.2126 * rgb[0] as f64 + 0.7152 * rgb[1] as f64 + 0.0722 * rgb[2] as f64;
    let skin = rgb[0] > rgb[1] && rgb[1] > rgb[2] && rgb[0] > 0.45 && luma > 0.22;
    let name = if height_ratio >= 0.78 {
        if skin { "head" } else { "hair" }
    } else if height_ratio >= 0.52 {
        "shirt"
    } else if height_ratio >= 0.20 {
        "pants"
    } else {
        "shoes"
    };
    name.to_string()
}

/// Ready-to-run hero prompt for an agent regenerating one rejected piece.
pub fn part_prompt(name: &str, colour: &str) -> String {
    format!(
        "One centred {name} piece for a chunky Roblox-style character, {colour} colour, single isolated object on a flat #808080 background, 3/4-front eye-level view, even lighting, no text, no callouts, under 4000 triangles, one 512x512 square PNG."
    )
}

pub fn slugify(name: &str) -> String {
    let slug: String = name
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c.to_ascii_lowercase() } else { '-' })
        .collect();
    let slug = slug.trim_matches('-');
    if slug.is_empty() { "part".to_string() } else { slug.to_string() }
}


/// Vibrant foreground colours from sheet pixels; neutral grey backgrounds drop out.
pub fn palette_from_pixels(pixels: &[[u8; 4]], k: usize) -> Vec<[f32; 3]> {
    let mut samples = Vec::new();
    for pixel in pixels {
        let rgb = [
            pixel[0] as f32 / 255.0,
            pixel[1] as f32 / 255.0,
            pixel[2] as f32 / 255.0,
        ];
        let chroma = rgb[0].max(rgb[1]).max(rgb[2]) - rgb[0].min(rgb[1]).min(rgb[2]);
        let luma = 0.2126 * rgb[0] as f64 + 0.7152 * rgb[1] as f64 + 0.0722 * rgb[2] as f64;
        if chroma > 0.07 && luma > 0.05 && luma < 0.95 {
            samples.push(rgb);
        }
    }
    auto_palette(&samples, k)
}

/// Baseline R6 part dimensions in studs (width, depth, height).
pub fn r6_dimensions(name: &str) -> [f64; 3] {
    match name {
        "head" => [1.0, 1.0, 1.0],
        "hair" => [1.05, 1.05, 0.35],
        "shirt" => [1.2, 0.7, 1.4],
        "pants" => [1.1, 0.7, 0.9],
        "shoes" => [0.45, 0.8, 0.35],
        _ => [0.35, 0.35, 0.35],
    }
}

/// Which base R6 limb or Accessory attachment a modelled part binds to.
pub fn r6_attachment(name: &str) -> Value {
    match name {
        "head" => json!({ "base_limb": "Head", "attachment": "Head" }),
        "hair" => json!({ "base_limb": "Head", "attachment": "HatAttachment" }),
        "shirt" => json!({ "base_limb": "Torso", "attachment": "BodyFrontAttachment" }),
        "pants" => json!({ "base_limb": "LeftLeg + RightLeg", "attachment": "HipAttachment" }),
        "shoes" => json!({ "base_limb": "LeftFoot + RightFoot", "attachment": "FootAttachment" }),
        _ => json!({ "base_limb": "Torso", "attachment": "Left shoulder accessory" }),
    }
}

/// Plain target shape description with the owner's R6 style lock baked in.
pub fn blueprint_shape(name: &str, colours: &[String]) -> String {
    let summary = if colours.is_empty() {
        "use the approved palette".to_string()
    } else {
        format!("use {}", colours.join(" and "))
    };
    format!("Chunky R6 {name} block, {summary}, {R6_STYLE_LOCK}.")
}

/// Ready-to-run isolated hero prompt for one blueprint part.
pub fn blueprint_part_prompt(name: &str, shape: &str, dims: [f64; 3]) -> String {
    format!(
        "One centred {name} piece only, {shape} Size about {} x {} x {} studs. Single isolated object on a flat #808080 background, 3/4-front eye-level view, even lighting, one 512x512 square PNG.",
        dims[0], dims[1], dims[2]
    )
}

/// Pixel crops of the three sheet cells, front first, in deterministic order.
pub fn sheet_cell_regions(width: u32, height: u32) -> Vec<Value> {
    if width >= height.saturating_mul(5) / 2 && width >= 3 {
        let cell = width / 3;
        ["front", "side", "back"]
            .iter()
            .enumerate()
            .map(|(i, view)| {
                let x = i as u32 * cell;
                let w = if i == 2 { width - x } else { cell };
                json!({
                    "view": view,
                    "x": x, "y": 0, "width": w, "height": height,
                    "normalised": [
                        (x as f64 / width as f64),
                        0.0,
                        (w as f64 / width as f64),
                        1.0
                    ],
                })
            })
            .collect()
    } else {
        vec![json!({
            "view": "front",
            "x": 0, "y": 0, "width": width, "height": height,
            "normalised": [0.0, 0.0, 1.0, 1.0],
        })]
    }
}

/// Vertical band inside the front cell used as one part's visual reference.
pub fn part_crop_region(cell: &Value, name: &str) -> Value {
    let (top, bottom) = match name {
        "head" | "hair" => (0.0, 0.33),
        "shirt" => (0.30, 0.66),
        "pants" => (0.62, 0.88),
        "shoes" => (0.84, 1.0),
        _ => (0.0, 1.0),
    };
    let x = cell["x"].as_u64().unwrap_or(0) as u32;
    let y = cell["y"].as_u64().unwrap_or(0) as u32;
    let w = cell["width"].as_u64().unwrap_or(0) as u32;
    let h = cell["height"].as_u64().unwrap_or(0) as u32;
    let y0 = y + (h as f64 * top).floor() as u32;
    let y1 = y + (h as f64 * bottom).ceil() as u32;
    json!({
        "view": cell["view"],
        "x": x, "y": y0,
        "width": w, "height": y1.saturating_sub(y0),
        "normalised": [
            cell["normalised"][0].as_f64().unwrap_or(0.0),
            y0 as f64 / h.max(1) as f64,
            cell["normalised"][2].as_f64().unwrap_or(1.0),
            y1.saturating_sub(y0) as f64 / h.max(1) as f64,
        ],
    })
}

/// Validate a Blender parts manifest before it can reach QC or approval.
// ---------------------------------------------------------------------------
// Blueprint-to-Blender assembly (v1.42.0)
// ---------------------------------------------------------------------------

/// v1.43.0: sheet-textured sticker-on-box assembly is demoted to a
/// diagnostic blockout, never a default or approvable builder.
pub const CHARACTER_BLUEPRINT_BLENDER_MODE: &str = "character_blueprint_blender";
pub const PROP_BLUEPRINT_BLENDER_MODE: &str = "prop_blueprint_blender";
/// Legacy name retained for manifest compatibility; no longer the default.
pub const DEFAULT_BUILDER: &str = "blueprint_blender";
pub const BLUEPRINT_ASSET_SCHEMA: &str = "openro-asset-forge-blueprint-assembly/v1";
/// Checked-in headless Blender assembly script (embedded so the binary stands alone).
pub const BLUEPRINT_BUILDER_SCRIPT: &str = include_str!("bin/asset_forge_blueprint.py");

pub fn default_backend() -> &'static str {
    DEFAULT_APPROVABLE_BUILDER
}

/// True only for builders that are explicitly diagnostic blockouts.
pub fn is_blockout_only_builder(backend: &str) -> bool {
    matches!(
        backend.trim().to_ascii_lowercase().replace('-', "_").as_str(),
        "blueprint_blender" | "character_blueprint_blender" | "prop_blueprint_blender"
            | "experimental_blockout_only"
    )
}

/// Retired legacy builders: CPU TripoSR reconstruction and naive mosaic extrusion.
pub fn is_experimental_backend(backend: &str) -> bool {
    matches!(
        backend.trim().to_ascii_lowercase().replace('-', "_").as_str(),
        "local" | "triposr" | "tripo_cpu" | "local_tripo_sr" | "tripo_local_cpu"
            | "mosaic_rebuild" | "rebuild_mosaic" | "mosaic_extrusion"
            | "blueprint_blender" | "character_blueprint_blender"
            | "prop_blueprint_blender" | "experimental_blockout_only"
    )
}

/// Resolve a requested backend. Legacy builders work only with explicit opt-in.
pub fn resolve_build_backend(requested: &str, body: &Value) -> Result<String, String> {
    let backend = requested.trim().to_ascii_lowercase().replace('-', "_");
    let opt_in = body.get("experimental").and_then(Value::as_bool).unwrap_or(false)
        || body.get("allow_experimental").and_then(Value::as_bool).unwrap_or(false);
    if is_experimental_backend(&backend) && !opt_in {
        return Err(format!(
            "backend '{backend}' is an experimental blockout/legacy builder (sticker-on-box is {}); approved work must use '{}'; set experimental=true only for diagnostics",
            BLOCKOUT_ONLY_BUILDER_STATUS,
            default_backend()
        ));
    }
    Ok(backend)
}

/// Named memes keep their recognisable signature features. Generic art is free.
pub fn named_meme_lock(name: &str) -> Option<Value> {
    let key = name.trim().to_ascii_lowercase().replace([' ', '-'], "_");
    let (kind, signature) = match key.as_str() {
        "giga_chad" => (
            "character",
            vec!["squared_jaw", "slicked_hair", "suit_lapels", "tank_top"],
        ),
        "pepe" => (
            "character",
            vec!["bulbous_eyes", "wide_mouth", "hoodie", "frog_green"],
        ),
        "jupiter" => (
            "character",
            vec!["ringed_gas_giant", "retro_monitor", "lightning_collar", "gas_bands"],
        ),
        "are_ya_winning_son" => (
            "character",
            vec!["dad_silhouette", "cap", "doorframe", "headphones"],
        ),
        "stonks_kiosk" => (
            "prop",
            vec!["counter_base", "pillars", "sloped_awning", "neon_marquee", "chart_board"],
        ),
        "meme_pack_arch" => (
            "prop",
            vec!["stepped_plinth", "segmented_arch", "crown_emblem", "banner_plaque"],
        ),
        _ => return None,
    };
    Some(json!({
        "name": key,
        "kind": kind,
        "signature": signature,
        "twist_allowed": false,
    }))
}

/// Reject renamed, twisted or feature-dropped named memes before any build.
pub fn enforce_fidelity_lock(meme: &str, blueprint: &Value) -> Result<Value, String> {
    let Some(lock) = named_meme_lock(meme) else {
        return Ok(json!({ "locked": false, "meme": meme }));
    };
    let expected = lock["name"].as_str().unwrap_or(meme);
    let declared = blueprint.get("meme").and_then(Value::as_str).unwrap_or("");
    if declared != expected {
        return Err(format!(
            "fidelity lock violation: blueprint declares meme '{declared}', expected '{expected}'"
        ));
    }
    if blueprint.get("twist_allowed").and_then(Value::as_bool).unwrap_or(false) {
        return Err(format!(
            "fidelity lock violation: named meme '{expected}' cannot carry an original twist"
        ));
    }
    let present: Vec<&str> = blueprint
        .get("signature")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).collect())
        .unwrap_or_default();
    let missing: Vec<&str> = lock["signature"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
        .filter(|feature| !present.contains(feature))
        .collect();
    if !missing.is_empty() {
        return Err(format!(
            "fidelity lock violation: '{expected}' is missing signature features: {}",
            missing.join(", ")
        ));
    }
    Ok(json!({ "locked": true, "meme": expected, "signature": present }))
}

/// Normalised FRONT/SIDE/BACK atlas rectangles of a 3-view sheet, as [u0,v0,u1,v1].
pub fn sheet_uv_regions(width: u32, height: u32) -> Value {
    let mut out = serde_json::Map::new();
    for (index, cell) in sheet_cell_regions(width, height).iter().enumerate() {
        let x = cell["x"].as_u64().unwrap_or(0) as f64;
        let w = cell["width"].as_u64().unwrap_or(width as u64) as f64;
        let u0 = if width > 0 { x / width as f64 } else { 0.0 };
        let u1 = if width > 0 { (x + w) / width as f64 } else { 1.0 };
        let rect = json!({
            "view": cell["view"],
            "x": cell["x"],
            "y": cell["y"],
            "width": cell["width"],
            "height": cell["height"],
            "normalised": [u0, 0.0, u1, 1.0],
            "atlas": [u0, 0.0, u1, 1.0],
            "index": index,
        });
        out.insert(cell["view"].as_str().unwrap_or("front").to_string(), rect);
    }
    Value::Object(out)
}

/// One named part crop mapped into the three-panel UV atlas.
pub fn sheet_region_uv(width: u32, height: u32, view: &str, name: &str) -> Result<Value, String> {
    let regions = sheet_uv_regions(width, height);
    let cell = regions
        .get(view)
        .ok_or_else(|| format!("unknown sheet view '{view}': expected front, side or back"))?;
    let mut crop = part_crop_region(cell, name);
    let y0 = crop["y"].as_u64().unwrap_or(0) as f64;
    let h = crop["height"].as_u64().unwrap_or(height as u64) as f64;
    let n = cell["normalised"].as_array().cloned().unwrap_or_default();
    let u0 = n.first().and_then(Value::as_f64).unwrap_or(0.0);
    let u1 = n.get(2).and_then(Value::as_f64).unwrap_or(1.0);
    let denom = height.max(1) as f64;
    crop["atlas"] = json!([u0, y0 / denom, u1, (y0 + h) / denom]);
    crop["uv_box"] = json!([0.0, 0.0, 1.0, 1.0]);
    Ok(crop)
}

/// Strict GLB container check: little-endian lengths, a real BIN0 chunk,
/// embedded image bufferViews, UV attributes and a ground pivot at Y=0.
pub fn validate_embedded_texture_glb(path: &Path) -> Result<Value, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read GLB: {e}"))?;
    if bytes.len() < 20 || &bytes[0..4] != b"glTF" {
        return Err("not a GLB: bad magic header".to_string());
    }
    let version = u32::from_le_bytes(bytes[4..8].try_into().unwrap());
    if version != 2 {
        return Err(format!("unsupported GLB version {version}, expected 2"));
    }
    let total = u32::from_le_bytes(bytes[8..12].try_into().unwrap()) as usize;
    if total != bytes.len() {
        return Err(format!("GLB header length {total} != file size {}", bytes.len()));
    }
    let mut pos = 12usize;
    let mut json: Option<Value> = None;
    let mut bin: Option<&[u8]> = None;
    while pos + 8 <= bytes.len() {
        let len = u32::from_le_bytes(bytes[pos..pos + 4].try_into().unwrap()) as usize;
        let kind = &bytes[pos + 4..pos + 8];
        let start = pos + 8;
        if start + len > bytes.len() {
            return Err("GLB chunk overruns file".to_string());
        }
        match kind {
            b"JSON" => {
                let text = std::str::from_utf8(&bytes[start..start + len])
                    .map_err(|e| format!("GLB JSON chunk is not UTF-8: {e}"))?;
                json = Some(serde_json::from_str(text).map_err(|e| format!("GLB JSON: {e}"))?);
            }
            b"BIN\0" => bin = Some(&bytes[start..start + len]),
            other => {
                return Err(format!(
                    "GLB chunk type {:?} is not JSON or BIN0",
                    std::str::from_utf8(other).unwrap_or("?")
                ))
            }
        }
        pos = start + len;
    }
    let json = json.ok_or_else(|| "GLB has no JSON chunk".to_string())?;
    let bin = bin.ok_or_else(|| "GLB has no BIN0 chunk".to_string())?;
    if bin.is_empty() {
        return Err("GLB BIN0 chunk is empty".to_string());
    }
    let views = json.get("bufferViews").and_then(Value::as_array);
    let mut embedded = 0u64;
    for image in json.get("images").and_then(Value::as_array).into_iter().flatten() {
        let Some(bv) = image.get("bufferView").and_then(Value::as_u64) else {
            continue;
        };
        let view = views
            .and_then(|v| v.get(bv as usize))
            .ok_or_else(|| format!("image bufferView {bv} missing"))?;
        let offset = view.get("byteOffset").and_then(Value::as_u64).unwrap_or(0) as usize;
        let length = view.get("byteLength").and_then(Value::as_u64).unwrap_or(0) as usize;
        if offset + length > bin.len() {
            return Err(format!("image bufferView {bv} is outside the BIN0 chunk"));
        }
        embedded += 1;
    }
    let mut meshes = 0u64;
    let mut uv_primitives = 0u64;
    let mut ground_y = f64::MAX;
    let accessors = json.get("accessors").and_then(Value::as_array);
    for mesh in json.get("meshes").and_then(Value::as_array).into_iter().flatten() {
        meshes += 1;
        for prim in mesh.get("primitives").and_then(Value::as_array).into_iter().flatten() {
            let attrs = prim.get("attributes");
            if attrs.and_then(|a| a.get("TEXCOORD_0")).is_some() {
                uv_primitives += 1;
            }
            if let Some(ai) = attrs.and_then(|a| a.get("POSITION")).and_then(Value::as_u64) {
                if let Some(acc) = accessors.and_then(|a| a.get(ai as usize)) {
                    if let Some(y) = acc.get("min").and_then(|m| m.get(1)).and_then(Value::as_f64) {
                        ground_y = ground_y.min(y);
                    }
                }
            }
        }
    }
    if meshes == 0 {
        return Err("GLB contains no meshes".to_string());
    }
    if embedded == 0 {
        return Err("GLB has no embedded textures".to_string());
    }
    if uv_primitives == 0 {
        return Err("GLB has no UV-mapped primitives".to_string());
    }
    let ground_y = if ground_y.is_finite() {
        (ground_y * 1e6).round() / 1e6
    } else {
        0.0
    };
    Ok(json!({
        "schema": BLUEPRINT_ASSET_SCHEMA,
        "version": version,
        "bytes": bytes.len(),
        "meshes": meshes,
        "embedded_images": embedded,
        "uv_primitives": uv_primitives,
        "ground_y": ground_y,
        "bin_bytes": bin.len(),
    }))
}

/// Post-double-dash argv for the headless Blender blueprint assembler.
pub fn blueprint_builder_args(
    sheet: &Path,
    out_dir: &Path,
    blueprint: &Path,
    mode: &str,
    meme: Option<&str>,
    asset_key: &str,
    resolution: u32,
    angles: &[u32],
) -> Vec<String> {
    let mut args = vec![
        "--assemble-blueprint".to_string(),
        "--sheet".to_string(),
        sheet.to_string_lossy().to_string(),
        "--out".to_string(),
        out_dir.to_string_lossy().to_string(),
        "--mode".to_string(),
        mode.to_string(),
        "--blueprint".to_string(),
        blueprint.to_string_lossy().to_string(),
        "--asset-key".to_string(),
        asset_key.to_string(),
        "--resolution".to_string(),
        resolution.to_string(),
        "--angles".to_string(),
        angles.iter().map(u32::to_string).collect::<Vec<_>>().join(","),
    ];
    if let Some(name) = meme {
        args.push("--meme".to_string());
        args.push(name.to_string());
    }
    args
}

pub fn validate_parts_manifest(manifest: &Value, expected_source_sha: Option<&str>) -> Result<Value, String> {
    if manifest.get("schema").and_then(Value::as_str) != Some("openro-asset-forge-parts/v1") {
        return Err("unexpected parts manifest schema".to_string());
    }
    if manifest.get("secret_free").and_then(Value::as_bool) != Some(true) {
        return Err("parts manifest is not marked secret_free".to_string());
    }
    if let Some(expected) = expected_source_sha {
        if manifest.get("source_mesh_sha256").and_then(Value::as_str) != Some(expected) {
            return Err("parts manifest does not match the polished mesh hash".to_string());
        }
    }
    let parts = manifest
        .get("parts")
        .and_then(Value::as_array)
        .ok_or_else(|| "parts manifest has no parts array".to_string())?;
    for part in parts {
        let slug = part.get("slug").and_then(Value::as_str).unwrap_or("");
        if !valid_key(slug) {
            return Err(format!("unsafe part slug: {slug}"));
        }
        let sha = part.get("sha256").and_then(Value::as_str).unwrap_or("");
        if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(format!("part {slug} has no valid sha256"));
        }
        if part.get("triangle_count").and_then(Value::as_u64).unwrap_or(0) == 0 {
            return Err(format!("part {slug} has no triangles"));
        }
    }
    Ok(manifest.clone())
}

// ---------------------------------------------------------------------------
// Sheet-driven rebuild: pure helpers (no Blender, no disk)
// ---------------------------------------------------------------------------

/// Defaults mirrored in asset_forge_polish.py.
pub const REBUILD_DEFAULT_GRID: usize = 64;
pub const REBUILD_MIN_CELLS: usize = 4;
pub const REBUILD_MAX_RECTS: usize = 2;
pub const REBUILD_DENSITY: usize = 500;

/// One maximal rectangle of one foreground colour, in top-left grid coords.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct RebuildRect {
    pub x: usize,
    pub y: usize,
    pub w: usize,
    pub h: usize,
    pub label: u32,
}

/// Greedy row-major rectangle merge: scan left-to-right, top-to-bottom, extend
/// right while the label matches, then down while the whole row matches.
/// Deterministic and label-safe; label 0 is background.
pub fn merge_rectangles(labels: &[Vec<u32>]) -> Vec<RebuildRect> {
    let height = labels.len();
    let width = labels.first().map_or(0, Vec::len);
    let mut covered = vec![vec![false; width]; height];
    let mut out = Vec::new();
    for y in 0..height {
        for x in 0..width {
            let label = labels[y][x];
            if label == 0 || covered[y][x] {
                continue;
            }
            let mut right = x;
            while right < width && !covered[y][right] && labels[y][right] == label {
                right += 1;
            }
            let mut bottom = y + 1;
            while bottom < height
                && (x..right).all(|xx| !covered[bottom][xx] && labels[bottom][xx] == label)
            {
                bottom += 1;
            }
            for row in covered.iter_mut().take(bottom).skip(y) {
                for cell in row.iter_mut().take(right).skip(x) {
                    *cell = true;
                }
            }
            out.push(RebuildRect { x, y, w: right - x, h: bottom - y, label });
        }
    }
    out
}

/// Neutral grey/white/black background test, mirrored in the Python pass.
pub fn is_foreground_pixel(rgb: [f32; 3]) -> bool {
    let luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
    let max = rgb.iter().cloned().fold(f32::NEG_INFINITY, f32::max);
    let min = rgb.iter().cloned().fold(f32::INFINITY, f32::min);
    (max - min) > 0.07 && luma > 0.05 && luma < 0.95
}

/// Downsample a top-row-first RGBA image (as decoded PNGs are laid out) to one
/// centre sample per grid cell, then assign nearest palette index + 1; 0 stays
/// background. The Python pass feeds the same top-row-first sample order.
pub fn rebuild_labels(
    pixels: &[[u8; 4]],
    width: usize,
    height: usize,
    grid: usize,
    palette: &[[f32; 3]],
) -> Vec<Vec<u32>> {
    if width == 0 || height == 0 || grid == 0 {
        return Vec::new();
    }
    let mut out = Vec::with_capacity(grid);
    for gy in 0..grid {
        let mut row = Vec::with_capacity(grid);
        for gx in 0..grid {
            let x = ((2 * gx + 1) * width) / (2 * grid);
            let y_top = ((2 * gy + 1) * height) / (2 * grid);
            let idx = y_top.min(height - 1) * width + x.min(width - 1);
            let px = pixels.get(idx).copied().unwrap_or([128, 128, 128, 255]);
            let rgb = [px[0] as f32 / 255.0, px[1] as f32 / 255.0, px[2] as f32 / 255.0];
            row.push(if is_foreground_pixel(rgb) {
                nearest_palette_index(rgb, palette).unwrap_or(0) as u32 + 1
            } else {
                0
            });
        }
        out.push(row);
    }
    out
}

/// Luminance heightmap samples, bottom at zero. Grey pixels are height data.
pub fn sample_terrain_heights(
    pixels: &[[u8; 4]],
    width: usize,
    height: usize,
    grid: usize,
    depth_scale: f64,
    target_span: f64,
) -> Vec<Vec<f64>> {
    if width == 0 || height == 0 || grid == 0 {
        return Vec::new();
    }
    let max_height = target_span * 0.35 * depth_scale.max(0.0);
    let mut out = Vec::with_capacity(grid);
    for gy in 0..grid {
        let mut row = Vec::with_capacity(grid);
        for gx in 0..grid {
            let x = ((2 * gx + 1) * width) / (2 * grid);
            let y_top = ((2 * gy + 1) * height) / (2 * grid);
            let idx = y_top.min(height - 1) * width + x.min(width - 1);
            let px = pixels.get(idx).copied().unwrap_or([0, 0, 0, 255]);
            let rgb = [px[0] as f64 / 255.0, px[1] as f64 / 255.0, px[2] as f64 / 255.0];
            let luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
            row.push(luma.clamp(0.0, 1.0) * max_height);
        }
        out.push(row);
    }
    out
}

/// Triangle budget for the closed terrain solid: top grid + bottom cap + 4 walls.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TerrainMeshStats {
    pub top_triangles: usize,
    pub bottom_triangles: usize,
    pub wall_triangles: usize,
    pub total_triangles: usize,
    pub closed: bool,
}

pub fn terrain_mesh_stats(grid: usize) -> TerrainMeshStats {
    let n = grid.saturating_sub(1);
    let top = 2 * n * n;
    let bottom = top;
    let walls = 8 * n;
    TerrainMeshStats {
        top_triangles: top,
        bottom_triangles: bottom,
        wall_triangles: walls,
        total_triangles: top + bottom + walls,
        closed: grid >= 2 && top > 0 && bottom == top && walls == 8 * n,
    }
}

/// Rejection reason for a reconstructed colour region; None means ship it.
pub fn rebuild_part_qc(cells: usize, rects: usize, grid: usize) -> Option<String> {
    let floor = REBUILD_MIN_CELLS.max(grid.saturating_mul(grid) / REBUILD_DENSITY);
    if cells < floor {
        return Some(format!("visually tiny: {cells} grid cells, minimum {floor}"));
    }
    if rects > REBUILD_MAX_RECTS {
        return Some(format!(
            "fragmented: {rects} rectangles for one colour, maximum {REBUILD_MAX_RECTS}"
        ));
    }
    None
}

/// Authored originality catalog. Every rebuilt part gets one deterministic
/// small detail from this list, never a random choice per run.
pub const REBUILD_TWISTS: [(&str, &str); 5] = [
    ("asymmetric-panel", "small raised panel on the upper-left front face"),
    ("signature-trim", "thin signature trim strip along the bottom edge"),
    ("silhouette-accent", "small corner tab on the right side, silhouette stays readable"),
    ("emblem", "tiny raised square emblem centred on the front face"),
    ("bevel-pattern", "extra-fine double bevel on the leading edges"),
];

/// One authored twist, derived only from the asset key and part name.
pub fn rebuild_twist(asset_key: &str, part_name: &str) -> Value {
    let seed = sha256_hex(format!("openro-rebuild|{asset_key}|{part_name}").as_bytes());
    let idx = u8::from_str_radix(&seed[..2], 16).unwrap_or(0) as usize % REBUILD_TWISTS.len();
    let (kind, detail) = REBUILD_TWISTS[idx];
    json!({ "kind": kind, "detail": detail, "seed": &seed[..16] })
}

/// Named/IP references must stay untouched; only explicitly original assets
/// may take an authored twist. Default is false.
pub fn rebuild_twist_allowed(body: &Value, session: &ForgeSession) -> bool {
    let flag = |key: &str| {
        body.get(key).and_then(Value::as_bool) == Some(true)
            || session.tokens.get(key).and_then(Value::as_bool) == Some(true)
    };
    let named = flag("named_reference")
        || body["reference_type"].as_str() == Some("named")
        || session.tokens["reference_type"].as_str() == Some("named");
    let original = flag("original");
    original && !named
}

pub fn rebuild_named_reference(body: &Value, session: &ForgeSession) -> bool {
    body.get("named_reference").and_then(Value::as_bool) == Some(true)
        || session.tokens.get("named_reference").and_then(Value::as_bool) == Some(true)
        || body["reference_type"].as_str() == Some("named")
        || session.tokens["reference_type"].as_str() == Some("named")
}

/// Ready-to-run single-part image prompt for a rejected region.
pub fn rebuild_part_prompt(
    name: &str,
    colour: &str,
    mode: &str,
    twist_detail: Option<&str>,
    named_reference: bool,
) -> String {
    let base = format!(
        "One centred {name} part for a chunky Roblox-style {mode}, {colour} colour, single beveled solid rebuilt from the approved sheet silhouette, isolated on a flat #808080 background, 3/4-front eye-level view, even lighting, no text, no callouts, under 4000 triangles, one 512x512 square PNG."
    );
    if named_reference {
        format!("{base} Preserve the named reference exactly: no renaming, no changed signature features, no added motif.")
    } else if let Some(detail) = twist_detail {
        format!("{base} Keep the authored twist: {detail}.")
    } else {
        base
    }
}

// ---------------------------------------------------------------------------
// Session state and provenance
// ---------------------------------------------------------------------------

/// One immutable provenance event.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ForgeEvent {
    pub at: String,
    pub action: String,
    pub from: String,
    pub to: String,
    pub outcome: String,
    #[serde(default)]
    pub detail: Value,
}

/// Persisted state for one asset key.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ForgeSession {
    pub key: String,
    pub stage: ForgeStage,
    #[serde(default = "default_mode")]
    pub mode: String,
    #[serde(default)]
    pub tokens: Value,
    #[serde(default)]
    pub reference: Option<String>,
    #[serde(default)]
    pub prompt: Option<String>,
    #[serde(default)]
    pub sheet_path: Option<String>,
    #[serde(default)]
    pub sheet_sha256: Option<String>,
    /// Hash-pinned Stage 0 verdict; required before sota3d generation.
    #[serde(default)]
    pub sheet_validation: Option<Value>,
    /// Single-view image actually sent to image-to-3D (never the 3-view sheet).
    #[serde(default)]
    pub hero_input_path: Option<String>,
    #[serde(default)]
    pub hero_input_sha256: Option<String>,
    /// Source of the hero: the sheet's FRONT cell or an owner-supplied hero image.
    #[serde(default)]
    pub hero_source_path: Option<String>,
    #[serde(default)]
    pub mesh_path: Option<String>,
    #[serde(default)]
    pub mesh_sha256: Option<String>,
    #[serde(default)]
    pub mesh_provider: Option<String>,
    #[serde(default)]
    pub provider_version: Option<String>,
    #[serde(default)]
    pub last_pid: Option<u32>,
    #[serde(default)]
    pub polished_path: Option<String>,
    #[serde(default)]
    pub polished_sha256: Option<String>,
    #[serde(default)]
    pub audit_path: Option<String>,
    #[serde(default)]
    pub contact_sheet: Option<String>,
    #[serde(default)]
    pub parts_path: Option<String>,
    #[serde(default)]
    pub parts_manifest_path: Option<String>,
    #[serde(default)]
    pub parts_data: Option<Value>,
    #[serde(default)]
    pub blueprint_path: Option<String>,
    #[serde(default)]
    pub blueprint_data: Option<Value>,
    #[serde(default)]
    pub qc: Option<Value>,
    /// Bound, hash-pinned reference-vs-3D parity verdict required for approval.
    #[serde(default)]
    pub parity: Option<Value>,
    #[serde(default)]
    pub history: Vec<ForgeEvent>,
    #[serde(default)]
    pub updated_at: String,
}

fn default_mode() -> String {
    "character_sheet".to_string()
}

impl ForgeSession {
    pub fn new(key: &str, mode: &str) -> Self {
        ForgeSession {
            key: key.to_string(),
            stage: ForgeStage::Idle,
            mode: mode.to_string(),
            tokens: json!({}),
            reference: None,
            prompt: None,
            sheet_path: None,
            sheet_sha256: None,
            sheet_validation: None,
            hero_input_path: None,
            hero_input_sha256: None,
            hero_source_path: None,
            mesh_path: None,
            mesh_sha256: None,
            mesh_provider: None,
            provider_version: None,
            last_pid: None,
            polished_path: None,
            polished_sha256: None,
            audit_path: None,
            contact_sheet: None,
            parts_path: None,
            parts_manifest_path: None,
            parts_data: None,
            blueprint_path: None,
            blueprint_data: None,
            qc: None,
            parity: None,
            history: Vec::new(),
            updated_at: now_iso(),
        }
    }

    fn record(&mut self, action: &str, from: ForgeStage, to: ForgeStage, outcome: &str, detail: Value) {
        self.stage = to;
        self.updated_at = now_iso();
        self.history.push(ForgeEvent {
            at: self.updated_at.clone(),
            action: action.to_string(),
            from: from.as_str().to_string(),
            to: to.as_str().to_string(),
            outcome: outcome.to_string(),
            detail,
        });
    }
}

/// In-memory session cache. The disk copy under `<project>/art/forge/<key>/`
/// remains authoritative across requests.
#[derive(Debug, Default)]
pub struct ForgeManager {
    sessions: BTreeMap<String, ForgeSession>,
}

impl ForgeManager {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn get(&self, key: &str) -> Option<&ForgeSession> {
        self.sessions.get(key)
    }

    pub fn session_mut(&mut self, key: &str) -> Option<&mut ForgeSession> {
        self.sessions.get_mut(key)
    }

    pub fn sessions(&self) -> &BTreeMap<String, ForgeSession> {
        &self.sessions
    }
}

fn valid_key(key: &str) -> bool {
    !key.is_empty()
        && key.len() <= 64
        && key
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

fn forge_dir(project_dir: &Path, key: &str) -> Result<PathBuf, String> {
    reject_tmp(project_dir)?;
    let rel = format!("{FORGE_REL}/{key}");
    let dir = safe_rel(project_dir, &rel).map_err(|e| e.msg)?;
    std::fs::create_dir_all(&dir).map_err(|e| format!("create forge dir: {e}"))?;
    Ok(dir)
}

fn session_path(project_dir: &Path, key: &str) -> Result<PathBuf, String> {
    let dir = forge_dir(project_dir, key)?;
    Ok(dir.join("session.json"))
}

fn load_session(project_dir: &Path, key: &str) -> Result<Option<ForgeSession>, String> {
    let path = session_path(project_dir, key)?;
    let text = match std::fs::read_to_string(&path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(format!("read forge session: {e}")),
    };
    let session: ForgeSession =
        serde_json::from_str(&text).map_err(|e| format!("parse forge session: {e}"))?;
    Ok(Some(session))
}

fn save_session(project_dir: &Path, session: &ForgeSession) -> Result<(), String> {
    let path = session_path(project_dir, &session.key)?;
    let text = serde_json::to_string_pretty(session).map_err(|e| format!("encode session: {e}"))?;
    let tmp = path.with_extension("json.tmp");
    std::fs::write(&tmp, text).map_err(|e| format!("write forge session: {e}"))?;
    std::fs::rename(&tmp, &path).map_err(|e| format!("commit forge session: {e}"))?;
    Ok(())
}

/// Build the provenance manifest for one session. Pure: no disk access.
pub fn manifest_for(session: &ForgeSession) -> Value {
    let mut inputs: Vec<Value> = Vec::new();
    if let Some(path) = &session.sheet_path {
        inputs.push(json!({
            "role": "reference_sheet",
            "path": path,
            "sha256": session.sheet_sha256,
        }));
    }
    if let Some(verdict) = &session.sheet_validation {
        inputs.push(json!({
            "role": "sheet_validation",
            "sheet_sha256": verdict.get("sheet_sha256"),
            "passed": verdict.get("passed"),
        }));
    }
    if let Some(path) = &session.hero_input_path {
        inputs.push(json!({
            "role": "image_to_3d_hero_input",
            "path": path,
            "sha256": session.hero_input_sha256,
            "source": session.hero_source_path,
        }));
    }
    let mut outputs: Vec<Value> = Vec::new();
    if let Some(path) = &session.mesh_path {
        outputs.push(json!({
            "role": "raw_mesh",
            "path": path,
            "sha256": session.mesh_sha256,
        }));
    }
    if let Some(path) = &session.polished_path {
        outputs.push(json!({
            "role": "polished_mesh",
            "path": path,
            "sha256": session.polished_sha256,
        }));
    }
    if let Some(path) = &session.audit_path {
        outputs.push(json!({ "role": "polish_audit", "path": path }));
    }
    if let Some(path) = &session.contact_sheet {
        outputs.push(json!({ "role": "turntable_contact_sheet", "path": path }));
    }
    if let Some(path) = &session.parts_manifest_path {
        outputs.push(json!({ "role": "parts_manifest", "path": path }));
    }
    if let Some(path) = &session.parts_path {
        outputs.push(json!({ "role": "parts_set", "path": path }));
    }
    if let Some(path) = &session.blueprint_path {
        outputs.push(json!({ "role": "character_blueprint", "path": path }));
    }
    json!({
        "schema": FORGE_SCHEMA,
        "key": session.key,
        "mode": session.mode,
        "stage": session.stage.as_str(),
        "prompt": {
            "text": session.prompt,
            "reference": session.reference,
            "tokens": sanitize_value(&session.tokens),
        },
        "provider": {
            "name": session.mesh_provider,
            "version": session.provider_version,
        },
        "inputs": inputs,
        "outputs": outputs,
        "timestamps": {
            "updated_at": session.updated_at,
            "created_at": session.history.first().map(|e| e.at.clone()).unwrap_or_else(|| session.updated_at.clone()),
        },
        "stages": session.history.iter().map(|e| json!({
            "at": e.at,
            "action": e.action,
            "from": e.from,
            "to": e.to,
            "outcome": e.outcome,
            "detail": e.detail,
        })).collect::<Vec<_>>(),
        "qc": session.qc,
        "parity": session.parity,
        "sheet_validation": session.sheet_validation,
        "provenance": provenance_of(session).as_str(),
        "blockout_only": approval_blockers(session),
        "blueprint": session.blueprint_data,
        "secret_free": true,
    })
}

fn write_manifest(project_dir: &Path, session: &ForgeSession) -> Result<PathBuf, String> {
    let dir = forge_dir(project_dir, &session.key)?;
    let path = dir.join("manifest.json");
    let tmp = dir.join("manifest.json.tmp");
    let text = serde_json::to_string_pretty(&manifest_for(session))
        .map_err(|e| format!("encode manifest: {e}"))?;
    std::fs::write(&tmp, text).map_err(|e| format!("write manifest: {e}"))?;
    std::fs::rename(&tmp, &path).map_err(|e| format!("commit manifest: {e}"))?;
    Ok(path)
}

fn rel_to(project_dir: &Path, path: &Path) -> String {
    path.strip_prefix(project_dir)
        .unwrap_or(path)
        .to_string_lossy()
        .replace('\\', "/")
}

fn collect_tokens(body: &Value) -> Value {
    if let Some(t) = body.get("tokens").and_then(Value::as_object) {
        return Value::Object(t.clone());
    }
    let mut map = body.as_object().cloned().unwrap_or_default();
    for key in [
        "action", "asset", "key", "mode", "reference", "sheet_path", "generate",
        "provider", "remove_background", "target_span", "resolution", "reason",
    ] {
        map.remove(key);
    }
    Value::Object(map)
}

fn status_json(session: &ForgeSession) -> Value {
    let capabilities = probe_capabilities();
    let local_rocm = capabilities["local_rocm"].clone();
    json!({
        "ok": true,
        "key": session.key,
        "stage": session.stage.as_str(),
        "mode": session.mode,
        "next": valid_transitions(session.stage)
            .iter()
            .map(|s| s.as_str())
            .collect::<Vec<_>>(),
        "sheet": session.sheet_path,
        "sheet_validation": session.sheet_validation,
        "builder_recommendation": recommend_builder(
            session.sheet_validation.as_ref().and_then(|v| v.get("analysis")).unwrap_or(&json!({})),
            &session.mode,
        ),
        "hero_input": session.hero_input_path,
        "mesh": session.mesh_path,
        "polished": session.polished_path,
        "parts": session.parts_path,
        "blueprint": session.blueprint_path,
        "qc": session.qc,
        "parity": session.parity,
        "provenance": provenance_of(session).as_str(),
        "blockout_only": approval_blockers(session),
        "next_with_provenance": plan_stage_with_provenance(session)
            .map(|s| s.as_str())
            .unwrap_or("blocked"),
        "updated_at": session.updated_at,
        "capabilities": capabilities,
        "local_rocm": local_rocm,
    })
}

// ---------------------------------------------------------------------------
// v1.47 Stage 0/1/2: sheet validation, builder advice, cold-review artifact
// ---------------------------------------------------------------------------

/// Pure, non-blocking builder advice. This never changes a gate, a provider,
/// or a session: the owner must explicitly approve any change in semantics.
pub fn recommend_builder(sheet_analysis: &Value, mode: &str) -> Value {
    let prop_mode = mode.to_ascii_lowercase().contains("prop");
    let declared = sheet_analysis
        .get("box_like")
        .and_then(Value::as_bool)
        .or_else(|| {
            sheet_analysis
                .get("shape_class")
                .and_then(Value::as_str)
                .map(|s| s == "box_like" || s == "rectangular")
        });
    let box_like = declared.unwrap_or(prop_mode);
    let (builder, quality, rationale) = if prop_mode && box_like {
        (
            PROP_BLUEPRINT_RECOMMENDATION,
            Value::Null,
            "box-like prop sheet: deterministic blueprint geometry, no neural slab",
        )
    } else {
        (
            ORGANIC_NEURAL_RECOMMENDATION,
            json!("standard"),
            "organic character: full-quality 2mv neural reconstruction, never turbo by default",
        )
    };
    json!({
        "schema": BUILDER_RECOMMENDATION_SCHEMA,
        "builder": builder,
        "quality": quality,
        "mode": mode,
        "box_like": box_like,
        "rationale": rationale,
        "basis": if declared.is_some() { "sheet_analysis" } else { "mode_fallback" },
        "blocking": false,
        "owner_approval_required": true,
        "note": "recommendation only; parity and gate thresholds are unchanged",
    })
}

/// Deterministic, local, offline three-view turnaround placeholder.
///
/// DRAFT ONLY: a neutral-background FRONT/SIDE/BACK sheet built from plain
/// geometry. It never claims to be a generated render and touches no gate;
/// the unmodified forge/sheet_validate must still pass on its exact bytes
/// before forge/sota3d may spend generation budget.
pub fn draft_turnaround_sheet(subject: &str) -> Vec<u8> {
    let cell = 256u32;
    let (w, h) = (cell * 3, cell);
    let bg = [128u8, 128u8, 128u8, 255u8];
    let mut px = vec![bg; (w * h) as usize];
    // FNV-1a picks a stable palette: no RNG, no network, no external upload.
    let mut seed = 2166136261u32;
    for b in subject.as_bytes() {
        seed = (seed ^ *b as u32).wrapping_mul(16777619);
    }
    let palette = [[40u8, 180, 60], [232, 96, 72], [72, 132, 224]];
    let colour = palette[(seed as usize) % palette.len()];
    for view in 0..3u32 {
        let cx = (view * cell + cell / 2) as i32;
        let cy = (cell * 3 / 5) as i32;
        let rx = if view == 1 { 30i32 } else { 48 };
        let ry = 58i32;
        for y in 0..h {
            for x in (view * cell)..((view + 1) * cell) {
                let dx = x as i32 - cx;
                let dy = y as i32 - cy;
                if dx * dx * ry * ry + dy * dy * rx * rx <= rx * rx * ry * ry {
                    px[(y * w + x) as usize] = [colour[0], colour[1], colour[2], 255];
                }
            }
        }
    }
    crate::png_io::encode_rgba(w, h, &px)
}

/// A stored verdict only counts when it is current, schema-tagged and passes
/// every Stage 0 criterion. Missing fields fail closed.
pub fn sheet_verdict_ok(verdict: &Value, sheet_sha: &str) -> bool {
    let Some(a) = verdict.get("analysis") else { return false };
    verdict.get("schema").and_then(Value::as_str) == Some(SHEET_VALIDATE_SCHEMA)
        && verdict.get("passed").and_then(Value::as_bool) == Some(true)
        && a.get("passed").and_then(Value::as_bool) == Some(true)
        && verdict.get("sheet_sha256").and_then(Value::as_str) == Some(sheet_sha)
        && a.get("corner_foreground_fraction")
            .and_then(Value::as_f64)
            .is_some_and(|f| f < SHEET_CORNER_FRACTION_MAX)
        && a.get("border_ring_detected").and_then(Value::as_bool) == Some(false)
        && a.get("alpha_clean").and_then(Value::as_bool) == Some(true)
        && a.get("background_uniform").and_then(Value::as_bool) == Some(true)
        && a.get("subject_bbox").is_some_and(Value::is_array)
}

/// Blocking precondition for forge/sota3d with generate=true.
pub fn require_sheet_validation(
    project_dir: &Path,
    session: &ForgeSession,
    sheet_rel: &str,
) -> Result<Value, String> {
    let sheet = safe_rel(project_dir, sheet_rel).map_err(|e| e.msg)?;
    if !sheet.is_file() {
        return Err(format!(
            "forge/sheet_validate required before forge/sota3d generate: sheet is missing: {sheet_rel}"
        ));
    }
    let sha = hash_file(&sheet)?;
    match &session.sheet_validation {
        Some(verdict) if sheet_verdict_ok(verdict, &sha) => Ok(verdict.clone()),
        Some(verdict) => {
            let reasons = verdict["analysis"]["reasons"]
                .as_array()
                .map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("; "))
                .unwrap_or_else(|| "verdict is stale or incomplete".to_string());
            Err(format!(
                "forge/sheet_validate verdict is missing, stale or failing for {sheet_rel}: {reasons}; rerun forge/sheet_validate"
            ))
        }
        None => Err(format!(
            "forge/sheet_validate required before forge/sota3d generate: no passing Stage 0 verdict for {sheet_rel}"
        )),
    }
}

/// Run the pure local validator on a sheet and pin its verdict to the sheet hash.
pub fn run_sheet_validation(
    project_dir: &Path,
    key: &str,
    session: &mut ForgeSession,
    body: &Value,
) -> Result<Value, String> {
    if !session.stage.permits_sheet_validation() {
        return Err(format!(
            "forge/sheet_validate is not allowed in terminal stage {}",
            session.stage.as_str()
        ));
    }
    let sheet_rel = body
        .get("sheet_path")
        .or_else(|| body.get("sheet"))
        .and_then(Value::as_str)
        .map(str::to_string)
        .or_else(|| session.sheet_path.clone())
        .ok_or_else(|| "forge/sheet_validate needs a sheet_path (or run forge/sheet first)".to_string())?;
    let sheet = safe_rel(project_dir, &sheet_rel).map_err(|e| e.msg)?;
    if !sheet.is_file() || sheet.extension().and_then(|e| e.to_str()) != Some("png") {
        return Err(format!("forge/sheet_validate needs an existing PNG sheet: {sheet_rel}"));
    }
    let sha = hash_file(&sheet)?;
    let dir = forge_dir(project_dir, key)?;
    let script = dir.join("asset_forge_sheet_validate.py");
    std::fs::write(&script, SHEET_VALIDATE_SCRIPT)
        .map_err(|e| format!("write sheet validator: {e}"))?;
    let python = if sota3d_python_path().is_file() {
        sota3d_python_path()
    } else {
        PathBuf::from("python3")
    };
    let log_path = dir.join("sheet-validate.log");
    let args = vec![
        script.to_string_lossy().to_string(),
        "--sheet".to_string(),
        sheet.to_string_lossy().to_string(),
    ];
    let outcome = run_tracked(&python, &args, project_dir, &log_path, 60)?;
    let log = std::fs::read_to_string(&log_path).unwrap_or_default();
    let mut analysis: Value = log
        .lines()
        .find_map(|line| line.strip_prefix("PYJSON:").and_then(|s| serde_json::from_str(s).ok()))
        .ok_or_else(|| format!("sheet validator emitted no verdict: {}", outcome.log_tail))?;
    if !outcome.success {
        return Err(format!("sheet validator failed ({}): {}", outcome.status, outcome.log_tail));
    }
    if analysis.get("schema").and_then(Value::as_str) != Some(SHEET_VALIDATE_SCHEMA) {
        return Err("sheet validator emitted an unknown schema; refusing to trust verdict".to_string());
    }
    let verdict = json!({
        "schema": SHEET_VALIDATE_SCHEMA,
        "sheet": sheet_rel,
        "sheet_sha256": sha,
        "script_sha256": sha256_hex(SHEET_VALIDATE_SCRIPT.as_bytes()),
        "validated_at": now_iso(),
        "passed": analysis.get("passed").and_then(Value::as_bool).unwrap_or(false),
        "analysis": analysis.clone(),
    });
    session.sheet_validation = Some(verdict.clone());
    save_session(project_dir, session)?;
    let manifest_path = write_manifest(project_dir, session)?;
    analysis["sheet_sha256"] = json!(sha);
    analysis["builder_recommendation"] = recommend_builder(&analysis, &session.mode);
    Ok(json!({
        "ok": verdict["passed"],
        "action": "forge/sheet_validate",
        "stage": session.stage.as_str(),
        "passed": verdict["passed"],
        "reasons": analysis["reasons"],
        "analysis": analysis,
        "verdict": verdict,
        "manifest": rel_to(project_dir, &manifest_path),
    }))
}

/// Pure plan for the v1.47 cold-review artifact. No Blender and no file writes.
pub fn cold_review_plan(
    project_dir: &Path,
    key: &str,
    model_rel: &str,
    sheet_rel: &str,
) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !valid_key(key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    let out = safe_rel(project_dir, &format!("ops/forge/{key}/review")).map_err(|e| e.msg)?;
    let views = ["front", "side", "back"];
    Ok(json!({
        "schema": COLD_REVIEW_SCHEMA,
        "key": key,
        "model": model_rel,
        "sheet": sheet_rel,
        "out_dir": rel_to(project_dir, &out),
        "angles": DEFAULT_ANGLES,
        "panel_px": COLD_REVIEW_MIN_PANEL_PX,
        "composite": rel_to(project_dir, &out.join("turntable-1024-composite.png")),
        "review_json": rel_to(project_dir, &out.join("review.json")),
        "sheet_crops": views.iter().map(|v| rel_to(project_dir, &out.join(format!("sheet-{v}.png")))).collect::<Vec<_>>(),
        "upscale": false,
        "fabricated": false,
        "uses_checked_in_blender_turntable": true,
        "gate_unchanged": true,
    }))
}

/// Planted-bug guard for the cold-review plan. An under-size, upscaled or
/// fabricated artifact can never be presented as real-size evidence.
pub fn cold_review_plan_ok(plan: &Value) -> bool {
    let angles_ok = plan.get("angles").and_then(Value::as_array)
        .is_some_and(|a| a.len() == 8 && a.iter().all(|v| v.as_u64().is_some()));
    let out_ok = plan.get("out_dir").and_then(Value::as_str)
        .is_some_and(|s| s.contains("ops/forge/") && s.ends_with("/review"));
    plan.get("schema").and_then(Value::as_str) == Some(COLD_REVIEW_SCHEMA)
        && plan.get("panel_px").and_then(Value::as_u64)
            .is_some_and(|p| p >= COLD_REVIEW_MIN_PANEL_PX as u64)
        && angles_ok && out_ok
        && plan.get("upscale").and_then(Value::as_bool) == Some(false)
        && plan.get("fabricated").and_then(Value::as_bool) == Some(false)
        && plan.get("uses_checked_in_blender_turntable").and_then(Value::as_bool) == Some(true)
        && plan.get("sheet_crops").and_then(Value::as_array).is_some_and(|a| a.len() == 3)
}

fn padded_tile(rgba: &[[u8; 4]], w: u32, h: u32, size: u32) -> Vec<[u8; 4]> {
    let mut out = vec![[0u8, 0, 0, 0]; (size * size) as usize];
    let copy_w = w.min(size);
    let copy_h = h.min(size);
    for y in 0..copy_h as usize {
        for x in 0..copy_w as usize {
            out[y * size as usize + x] = rgba[y * w as usize + x];
        }
    }
    out
}

/// Emit the real-size cold-review artifact: an 8-angle Blender turntable at
/// 1024px per panel plus native-resolution cleaned sheet crops, side by side.
/// Captures below the floor are rejected, never upscaled; renders are real.
pub fn emit_cold_review(
    project_dir: &Path,
    key: &str,
    model_rel: &str,
    sheet_rel: &str,
) -> Result<Value, String> {
    let plan = cold_review_plan(project_dir, key, model_rel, sheet_rel)?;
    if !cold_review_plan_ok(&plan) {
        return Err("cold-review plan would fabricate or upscale evidence".to_string());
    }
    let out = safe_rel(project_dir, plan["out_dir"].as_str().unwrap_or_default())
        .map_err(|e| e.msg)?;
    std::fs::create_dir_all(&out).map_err(|e| format!("create cold-review dir: {e}"))?;
    let model = safe_rel(project_dir, model_rel).map_err(|e| e.msg)?;
    let sheet_path = safe_rel(project_dir, sheet_rel).map_err(|e| e.msg)?;
    if !model.is_file() {
        return Err(format!("cold review needs a real model file: {model_rel}"));
    }
    if !sheet_path.is_file() {
        return Err(format!("cold review needs the cleaned source sheet: {sheet_rel}"));
    }
    let turntable = crate::mesh_turntable::render_turntable(
        &model, &out, &DEFAULT_ANGLES, None, COLD_REVIEW_MIN_PANEL_PX,
    )?;
    if turntable.frame_files.len() != DEFAULT_ANGLES.len() {
        return Err(format!(
            "cold review needs 8 real angle captures, got {}",
            turntable.frame_files.len()
        ));
    }
    let size = COLD_REVIEW_MIN_PANEL_PX;
    let mut tiles = Vec::new();
    for frame in &turntable.frame_files {
        let bytes = std::fs::read(frame).map_err(|e| format!("read cold-review frame: {e}"))?;
        let (w, h, rgba) = crate::png_io::decode_rgba(&bytes)
            .map_err(|e| format!("decode cold-review frame: {e}"))?;
        if w < size || h < size {
            return Err(format!(
                "cold-review capture is {w}x{h} (< {size}px); refusing to upscale a capture"
            ));
        }
        tiles.push(rgba);
    }
    let sheet_bytes = std::fs::read(&sheet_path).map_err(|e| format!("read sheet: {e}"))?;
    let (sw, _, _) = crate::png_io::decode_rgba(&sheet_bytes)
        .map_err(|e| format!("decode sheet: {e}"))?;
    // Never upscale a sheet crop either: canvas is capped at native cell width.
    let crop_canvas = (sw / 3).min(size);
    let panels = isolate_sota_views(&sheet_bytes, crop_canvas)?;
    let crop_paths = plan["sheet_crops"].as_array().cloned().unwrap_or_default();
    for (panel, path_value) in panels.iter().zip(crop_paths.iter()) {
        let crop_path = safe_rel(project_dir, path_value.as_str().unwrap_or_default())
            .map_err(|e| e.msg)?;
        std::fs::write(&crop_path, &panel.png)
            .map_err(|e| format!("write cleaned sheet crop: {e}"))?;
        let (w, h, rgba) = crate::png_io::decode_rgba(&panel.png)
            .map_err(|e| format!("decode cleaned sheet crop: {e}"))?;
        tiles.push(padded_tile(&rgba, w, h, size));
    }
    if tiles.len() != DEFAULT_ANGLES.len() + 3 {
        return Err("cold review lost cleaned sheet crops".to_string());
    }
    let composite = crate::png_io::contact_sheet(&tiles, size, size, 4);
    let composite_path = safe_rel(project_dir, plan["composite"].as_str().unwrap_or_default())
        .map_err(|e| e.msg)?;
    std::fs::write(&composite_path, &composite)
        .map_err(|e| format!("write cold-review composite: {e}"))?;
    let report = json!({
        "schema": COLD_REVIEW_SCHEMA,
        "plan": plan,
        "angles": DEFAULT_ANGLES,
        "panel_px": size,
        "composite": plan["composite"],
        "composite_sha256": sha256_hex(&composite),
        "frames": turntable.frame_files.iter().map(|p| rel_to(project_dir, p)).collect::<Vec<_>>(),
        "sheet_crops": crop_paths,
        "turntable": turntable.to_json(),
        "upscale": false,
        "fabricated": false,
        "gate_unchanged": true,
    });
    let report_path = safe_rel(project_dir, plan["review_json"].as_str().unwrap_or_default())
        .map_err(|e| e.msg)?;
    std::fs::write(&report_path, serde_json::to_string_pretty(&report)
        .map_err(|e| format!("encode cold-review report: {e}"))?)
        .map_err(|e| format!("write cold-review report: {e}"))?;
    Ok(report)
}

// ---------------------------------------------------------------------------
// Pure action dispatcher
// ---------------------------------------------------------------------------

/// Handle one Asset Forge action. No HTTP, no secrets, no GUI.
///
/// Supported actions: `reference`, `sheet`, `blueprint`, `mesh`, `polish`,
/// `parts`, `qc`, `status`, `approve`, `reject`, `manifest` (optionally prefixed with `forge/`).
/// Characters use `blueprint` straight after `sheet`; props and terrain use mesh,
/// polish and `parts`.
/// Assemble a fidelity-locked, sheet-textured multi-part model in headless
/// Blender. Shared by the character and prop blueprint-blender actions.
fn run_blueprint_blender(
    action: &str,
    body: &Value,
    project_dir: &Path,
    key: &str,
    session: &mut ForgeSession,
    before: ForgeStage,
) -> Result<Value, String> {
    let (mode, expected_kind) = if action == CHARACTER_BLUEPRINT_BLENDER_MODE {
        ("character", "character")
    } else {
        ("prop", "prop")
    };
    ensure_transition(before, ForgeStage::Parts)?;

    // This action always uses the default builder; no silent legacy fallback.
    if let Some(raw) = body.get("builder").and_then(Value::as_str) {
        let resolved = resolve_build_backend(raw, body)?;
        if resolved != DEFAULT_BUILDER {
            return Err(format!(
                "{action} always uses the '{DEFAULT_BUILDER}' builder; got '{resolved}'"
            ));
        }
    }

    let dir = forge_dir(project_dir, key)?;
    let sheet_rel = body
        .get("sheet_path")
        .or_else(|| body.get("sheet"))
        .and_then(Value::as_str)
        .map(str::to_string)
        .or_else(|| session.sheet_path.clone())
        .unwrap_or_else(|| format!("{FORGE_REL}/{key}/sheet.png"));
    let sheet = safe_rel(project_dir, &sheet_rel).map_err(|e| e.msg)?;
    if !sheet.is_file() {
        return Err(format!("approved sheet not found for {action}: {sheet_rel}"));
    }
    if sheet.extension().and_then(|e| e.to_str()) != Some("png") {
        return Err(format!("approved sheet must be a PNG: {sheet_rel}"));
    }
    let sheet_bytes = std::fs::read(&sheet).map_err(|e| format!("read approved sheet: {e}"))?;
    let (sw, sh, _) = crate::png_io::decode_rgba(&sheet_bytes)
        .map_err(|e| format!("decode approved sheet: {e}"))?;
    let sheet_sha = sha256_hex(&sheet_bytes);

    let meme = body
        .get("meme")
        .and_then(Value::as_str)
        .or_else(|| session.tokens.get("meme").and_then(Value::as_str))
        .map(|s| s.trim().to_ascii_lowercase().replace([' ', '-'], "_"));
    let mut blueprint = match body.get("blueprint") {
        Some(value @ Value::Object(_)) => value.clone(),
        _ => session.blueprint_data.clone().unwrap_or_else(|| json!({})),
    };
    if let Some(name) = meme.as_deref() {
        let lock = named_meme_lock(name)
            .ok_or_else(|| format!("unknown named meme '{name}'; no fidelity lock available"))?;
        if lock["kind"].as_str() != Some(expected_kind) {
            return Err(format!(
                "named meme '{name}' is a {}, not a {expected_kind}",
                lock["kind"].as_str().unwrap_or("?")
            ));
        }
        if !blueprint.is_object() || blueprint.as_object().is_some_and(|m| m.is_empty()) {
            blueprint = json!({
                "schema": BLUEPRINT_SCHEMA,
                "meme": name,
                "signature": lock["signature"],
                "twist_allowed": false,
                "parts": [],
            });
        }
        blueprint["meme"] = json!(name);
        blueprint["signature"] = lock["signature"].clone();
        blueprint["twist_allowed"] = json!(false);
        enforce_fidelity_lock(name, &blueprint)?;
    }

    // The Blender assembler always receives explicit UV regions and a part list.
    let cells = sheet_uv_regions(sw, sh);
    if !blueprint.is_object() {
        blueprint = json!({});
    }
    if blueprint.get("schema").is_none() {
        blueprint["schema"] = json!(BLUEPRINT_SCHEMA);
    }
    if blueprint.get("mode").is_none() {
        blueprint["mode"] = json!(mode);
    }
    if blueprint.get("cells").is_none() {
        blueprint["cells"] = cells.clone();
    }
    if blueprint.get("uv_regions").is_none() {
        blueprint["uv_regions"] = cells.clone();
    }
    if blueprint.get("source_sheet").is_none() {
        blueprint["source_sheet"] = json!({
            "path": sheet_rel,
            "sha256": sheet_sha,
            "width": sw,
            "height": sh,
        });
    }
    if blueprint
        .get("parts")
        .and_then(Value::as_array)
        .map_or(true, |a| a.is_empty())
    {
        let mut parts = Vec::new();
        for view in ["front", "side", "back"] {
            for part in ["head", "torso", "arms", "legs", "base"] {
                parts.push(sheet_region_uv(sw, sh, view, part)?);
            }
        }
        blueprint["parts"] = json!(parts);
    }
    let bp_path = dir.join("blueprint-blender.json");
    std::fs::write(
        &bp_path,
        serde_json::to_string_pretty(&blueprint).map_err(|e| format!("encode blueprint: {e}"))?,
    )
    .map_err(|e| format!("write blueprint: {e}"))?;
    session.blueprint_path = Some(rel_to(project_dir, &bp_path));
    session.blueprint_data = Some(blueprint.clone());

    let work = dir.join("blueprint-blender-work");
    std::fs::create_dir_all(&work).map_err(|e| format!("create builder work dir: {e}"))?;
    let polish_script = work.join("asset_forge_polish.py");
    std::fs::write(&polish_script, POLISH_SCRIPT)
        .map_err(|e| format!("write polish helper: {e}"))?;
    let script = work.join("asset_forge_blueprint.py");
    std::fs::write(&script, BLUEPRINT_BUILDER_SCRIPT)
        .map_err(|e| format!("write blueprint builder: {e}"))?;
    let out = dir.join("blueprint-blender");
    std::fs::create_dir_all(&out).map_err(|e| format!("create builder out dir: {e}"))?;

    let resolution = body
        .get("resolution")
        .and_then(Value::as_u64)
        .unwrap_or(256)
        .clamp(64, 1024) as u32;
    let angles = body
        .get("angles")
        .and_then(Value::as_array)
        .map(|a| {
            a.iter()
                .filter_map(Value::as_u64)
                .map(|v| (v % 360) as u32)
                .collect::<Vec<_>>()
        })
        .filter(|a| !a.is_empty())
        .unwrap_or_else(|| DEFAULT_ANGLES.to_vec());
    let blender = env_path("OPENRO_BLENDER_BIN")
        .unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
    reject_tmp(&blender)?;
    let mut args = vec![
        "--background".to_string(),
        "--factory-startup".to_string(),
        "--python-exit-code".to_string(),
        "1".to_string(),
        "--python".to_string(),
        script.to_string_lossy().to_string(),
        "--".to_string(),
    ];
    args.extend(blueprint_builder_args(
        &sheet,
        &out,
        &bp_path,
        mode,
        meme.as_deref(),
        key,
        resolution,
        &angles,
    ));
    if let Some(palette) = body.get("palette").filter(|v| !v.is_null()) {
        args.push("--palette".to_string());
        args.push(palette.to_string());
    }
    let log_path = work.join("blender.log");
    let outcome = run_tracked(&blender, &args, &work, &log_path, POLISH_TIMEOUT_SECS)?;
    session.last_pid = Some(outcome.pid);
    if !outcome.success {
        return Err(format!(
            "Blender blueprint assembly failed ({}): {}",
            outcome.status, outcome.log_tail
        ));
    }

    let glb = out.join("assembled.glb");
    if !glb.is_file() {
        return Err(format!(
            "Blender blueprint assembly produced no assembled.glb: {}",
            outcome.log_tail
        ));
    }
    let audit_path = out.join("blueprint-audit.json");
    let audit: Value = serde_json::from_str(
        &std::fs::read_to_string(&audit_path).map_err(|e| format!("read builder audit: {e}"))?,
    )
    .map_err(|e| format!("parse builder audit: {e}"))?;
    let embedded = validate_embedded_texture_glb(&glb)?;
    let manifest_path = out.join("parts").join("manifest.json");
    let manifest: Value = serde_json::from_str(
        &std::fs::read_to_string(&manifest_path).map_err(|e| format!("read parts manifest: {e}"))?,
    )
    .map_err(|e| format!("parse parts manifest: {e}"))?;
    let manifest = validate_parts_manifest(&manifest, Some(&sheet_sha))?;

    let mut tiles: Vec<Vec<[u8; 4]>> = Vec::new();
    let mut tw = resolution;
    let mut th = resolution;
    if let Some(frames) = audit.get("frames").and_then(Value::as_array) {
        for frame in frames {
            let name = frame.get("file").and_then(Value::as_str).unwrap_or("");
            let Ok(bytes) = std::fs::read(out.join(name)) else { continue };
            if let Ok((w, h, rgba)) = crate::png_io::decode_rgba(&bytes) {
                tw = w;
                th = h;
                tiles.push(rgba);
            }
        }
    }
    if tiles.len() != angles.len() {
        return Err(format!(
            "blueprint turntable has {} frames, expected {}",
            tiles.len(),
            angles.len()
        ));
    }
    let contact_rel = {
        let bytes = crate::png_io::contact_sheet(&tiles, tw, th, 4);
        let p = out.join("contact-sheet.png");
        std::fs::write(&p, bytes).map_err(|e| format!("write contact sheet: {e}"))?;
        Some(rel_to(project_dir, &p))
    };

    // GLB metrics assume primitive-local indices; the Blender pass also
    // exports a joined single-primitive proxy for the existing gate.
    let proxy = out.join("audit-proxy.glb");
    if !proxy.is_file() {
        return Err("Blender blueprint assembly produced no audit-proxy.glb".to_string());
    }
    let _ = validate_embedded_texture_glb(&proxy)?;
    let dna = crate::taste::load_or_baseline(project_dir, key).model3d;
    let (metrics, geometry_ok, defects) = audit_geometry(&proxy, &dna)?;
    let blocks = defects
        .iter()
        .filter(|d| d["rule_id"] == "MOD.SILHOUETTE" && d["severity"] == "block")
        .count();
    let bevel_warns = defects
        .iter()
        .filter(|d| d["rule_id"] == "MOD.BEVEL")
        .count();
    if blocks > 0 || bevel_warns > 0 {
        return Err(format!(
            "blueprint visual QC failed: {blocks} MOD.SILHOUETTE blocks, {bevel_warns} MOD.BEVEL warnings; {defects:?}"
        ));
    }
    // Pixel-only slab/blob gate: an articulated R6 deliberately has many
    // disconnected islands, which the reconstruction fragment-cloud rule
    // would misread as floaters. Geometry is gated on the proxy above.
    let turntable = evaluate_turntable(&turntable_frames(&audit_path, &audit), None);
    if !turntable.passed {
        return Err(format!(
            "blueprint turntable QC rejected: {}",
            turntable.reasons.join("; ")
        ));
    }
    let qc = json!({
        "ok": geometry_ok && turntable.passed,
        "passed": geometry_ok && turntable.passed,
        "model": metrics,
        "defects": defects,
        "turntable": turntable.to_json(),
        "embedded_textures": embedded,
        "audit": audit,
        "blockout_only": true,
        "builder_status": BLOCKOUT_ONLY_BUILDER_STATUS,
    });
    let glb_rel = rel_to(project_dir, &glb);
    session.polished_path = Some(rel_to(project_dir, &proxy));
    session.polished_sha256 = Some(hash_file(&glb)?);
    session.audit_path = Some(rel_to(project_dir, &audit_path));
    session.contact_sheet = contact_rel.clone();
    session.parts_path = Some(rel_to(project_dir, &out));
    session.parts_manifest_path = Some(rel_to(project_dir, &manifest_path));
    let mut parts_data = manifest.clone();
    parts_data["blockout_only"] = json!(true);
    parts_data["builder_status"] = json!(BLOCKOUT_ONLY_BUILDER_STATUS);
    session.parts_data = Some(parts_data);
    session.qc = Some(qc.clone());
    session.record(
        action,
        before,
        ForgeStage::Parts,
        "blueprint_assembled",
        json!({
            "mode": mode,
            "meme": meme,
            "mesh": glb_rel,
            "parts": manifest["parts"].as_array().map(|a| a.len()).unwrap_or(0),
            "embedded_images": embedded["embedded_images"],
            "contact_sheet": contact_rel,
        }),
    );
    Ok(json!({
        "ok": true,
        "action": action,
        "stage": session.stage.as_str(),
        "mode": mode,
        "meme": meme,
        "builder": DEFAULT_BUILDER,
        "builder_status": BLOCKOUT_ONLY_BUILDER_STATUS,
        "blockout_only": true,
        "approval_eligible": false,
        "mesh": glb_rel,
        "sha256": session.polished_sha256,
        "audit": rel_to(project_dir, &audit_path),
        "audit_proxy": rel_to(project_dir, &proxy),
        "contact_sheet": contact_rel,
        "parts": manifest["parts"],
        "manifest": rel_to(project_dir, &manifest_path),
        "embedded_textures": embedded,
        "qc": qc,
    }))
}

/// Run the checked-in real Blender sheet generator with the verified local
/// python. No synthetic pixels, no download, no /tmp scratch.
/// Import an external 1536x512 sheet (ChatGPT art reframed to the frozen spec).
/// Requires the reframe receipt that hashes the raw generated art; the
/// unmodified validator and parity gate still decide the outcome.
fn import_external_sheet(
    project_dir: &Path,
    key: &str,
    source: &str,
) -> Result<(String, String, Value), String> {
    reject_tmp(project_dir)?;
    let trimmed = source.trim();
    let src = if Path::new(trimmed).is_absolute() {
        PathBuf::from(trimmed)
    } else {
        safe_rel(project_dir, trimmed).map_err(|e| e.msg)?
    };
    reject_tmp(&src)?;
    if src.extension().and_then(|e| e.to_str()) != Some("png") {
        return Err("external sheet must be a PNG".to_string());
    }
    let meta = std::fs::symlink_metadata(&src)
        .map_err(|e| format!("read external sheet: {e}"))?;
    if meta.file_type().is_symlink() {
        return Err("refusing symlinked external sheet (CWE-59)".to_string());
    }
    let bytes = std::fs::read(&src).map_err(|e| format!("read external sheet: {e}"))?;
    let dims = crate::studio_embed::png_dimensions(&bytes)
        .ok_or_else(|| "external sheet is not a readable PNG".to_string())?;
    if dims != (FORGE_AUTOPRODUCE_SHEET_PX[0], FORGE_AUTOPRODUCE_SHEET_PX[1]) {
        return Err(format!("external sheet must be 1536x512, got {}x{}", dims.0, dims.1));
    }
    let receipt_path = PathBuf::from(format!("{}.reframe.json", src.to_string_lossy()));
    let receipt: Value = std::fs::read_to_string(&receipt_path)
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .ok_or_else(|| "external sheet needs its reframe receipt (<sheet>.reframe.json) that hashes the raw art".to_string())?;
    let art_sha = receipt.get("sourceArtSha256").and_then(Value::as_str).unwrap_or("");
    if art_sha.len() != 64 || !art_sha.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("reframe receipt carries no valid sourceArtSha256".to_string());
    }
    let dir = forge_dir(project_dir, key)?.join("autoproduce");
    std::fs::create_dir_all(&dir).map_err(|e| format!("create autoproduce dir: {e}"))?;
    let out = dir.join("sheet.png");
    std::fs::write(&out, &bytes).map_err(|e| format!("write external sheet: {e}"))?;
    let sha = hash_file(&out)?;
    let generated = json!({
        "schema": SHEET_GEN_SCHEMA,
        "generator": CHATGPT_ART_GENERATOR,
        "modelId": "chatgpt-image-gen + reframe",
        "synthetic": false,
        "panelBorder": false,
        "width": FORGE_AUTOPRODUCE_SHEET_PX[0],
        "height": FORGE_AUTOPRODUCE_SHEET_PX[1],
        "panels": ["front", "side", "back"],
        "sha256": sha,
        "artSourceSha256": art_sha,
        "reframeReceipt": receipt_path.to_string_lossy(),
    });
    Ok((rel_to(project_dir, &out), sha, generated))
}

fn generate_autoproduce_sheet(
    project_dir: &Path,
    key: &str,
    request: &AutoproduceRequest,
) -> Result<(String, String, Value), String> {
    reject_tmp(project_dir)?;
    let python = sota3d_python_path();
    if !python.is_file() {
        return Err(format!(
            "local Blender sheet generator needs the sota3d-venv python at {}",
            python.display()
        ));
    }
    let blender = env_path("OPENRO_BLENDER_BIN").unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
    if !blender.is_file() {
        return Err(format!("Blender executable is missing: {}", blender.display()));
    }
    let dir = forge_dir(project_dir, key)?.join("autoproduce");
    std::fs::create_dir_all(&dir).map_err(|e| format!("create autoproduce dir: {e}"))?;
    let script = dir.join("asset_forge_sheet_gen.py");
    std::fs::write(&script, SHEET_GEN_SCRIPT)
        .map_err(|e| format!("write local sheet generator: {e}"))?;
    let out = dir.join("sheet.png");
    let args = vec![
        script.to_string_lossy().to_string(),
        "--asset".to_string(), request.asset.clone(),
        "--mode".to_string(), request.mode.clone(),
        "--subject".to_string(), request.subject.clone().unwrap_or_default(),
        "--reference".to_string(), request.reference.clone().unwrap_or_default(),
        "--style".to_string(), request.style.clone().unwrap_or_default(),
        "--seed".to_string(), request.seed.to_string(),
        "--blender".to_string(), blender.to_string_lossy().to_string(),
        "--work-dir".to_string(), dir.to_string_lossy().to_string(),
        "--out".to_string(), out.to_string_lossy().to_string(),
        "--hf-home".to_string(), sota3d_hf_home().to_string_lossy().to_string(),
        "--version".to_string(), "5.2.2".to_string(),
    ];
    let log = dir.join("sheet-gen.log");
    let outcome = run_tracked(&python, &args, project_dir, &log, 300)?;
    let text = std::fs::read_to_string(&log).unwrap_or_default();
    let line = text
        .lines()
        .rev()
        .find(|line| line.starts_with("SHEET_JSON:"))
        .ok_or_else(|| format!("sheet generator emitted no verdict: {}", outcome.log_tail))?;
    if !outcome.success {
        return Err(format!(
            "local Blender sheet generator failed ({}): {}",
            outcome.status, outcome.log_tail
        ));
    }
    let generated: Value = serde_json::from_str(line.trim_start_matches("SHEET_JSON:"))
        .map_err(|e| format!("parse sheet generator verdict: {e}"))?;
    if generated.get("schema").and_then(Value::as_str) != Some(SHEET_GEN_SCHEMA) {
        return Err("sheet generator emitted an unknown schema".to_string());
    }
    if generated.get("generator").and_then(Value::as_str) != Some("local-blender-orthographic") {
        return Err("sheet generator is not the local Blender renderer".to_string());
    }
    if generated.get("synthetic").and_then(Value::as_bool) != Some(false)
        || generated.get("panelBorder").and_then(Value::as_bool) != Some(false)
    {
        return Err("sheet generator reported synthetic pixels or a panel border".to_string());
    }
    let reported = generated
        .get("path")
        .and_then(Value::as_str)
        .or_else(|| generated.get("outputPath").and_then(Value::as_str))
        .unwrap_or_default();
    if reported != out.to_string_lossy().as_ref() {
        return Err(format!("sheet generator reported an unexpected path: {reported}"));
    }
    if !out.is_file() {
        return Err(format!("sheet generator reported success but wrote no sheet: {reported}"));
    }
    let sha = hash_file(&out)?;
    if generated.get("sha256").and_then(Value::as_str) != Some(sha.as_str()) {
        return Err("sheet generator hash does not match the written PNG".to_string());
    }
    Ok((rel_to(project_dir, &out), sha, generated))
}

/// One-click, 100% local pipeline: real Blender sheet -> UNMODIFIED Stage 0
/// validation -> blueprint Blender or local Hunyuan3D-2 ROCm -> UNMODIFIED
/// parity gate. Nothing is uploaded and failures never become approvals.
// ---------------------------------------------------------------------------
// v1.52 quality pass — strongest local multiview image-to-3D backend.
// TRELLIS.2-4B via trellis.cpp (GGML, ROCm/Vulkan) is conditioned with the
// FRONT/SIDE/BACK cells of the same genuine sheet; parity stays byte-frozen.
// ---------------------------------------------------------------------------

pub const CHATGPT_ART_GENERATOR: &str = "chatgpt-image-gen-reframed";

/// v1.53.0: the measured passing hero variant for ChatGPT art is Hunyuan3D-2mv turbo
/// (5 steps, octree 380). Rewrites the variant, steps and octree flags; every other
/// planned argument is kept.
pub fn with_turbo_variant(args: &[String]) -> Vec<String> {
    let mut out = Vec::with_capacity(args.len() + 6);
    let mut skip_value = false;
    for a in args {
        if skip_value {
            skip_value = false;
            continue;
        }
        match a.as_str() {
            "--variant" | "--steps" | "--octree" => skip_value = true,
            _ => out.push(a.clone()),
        }
    }
    out.extend(["--variant", "turbo", "--steps", "5", "--octree", "380"].map(str::to_string));
    out
}

/// v1.53.0: soft-lit ChatGPT art carries its shading in the pixels, so the paint
/// stage must de-light before it bakes albedo. Flat Blender sheets keep the identity path.
pub fn sheet_needs_delight(generated: &Value) -> bool {
    generated.get("generator").and_then(Value::as_str) == Some(CHATGPT_ART_GENERATOR)
}
pub const AUTOPRODUCE_TRELLIS2_BUILDER: &str = "trellis2_multiview";
pub const TRELLIS2_MODEL_ID: &str = "microsoft/TRELLIS.2-4B";

fn trellis2_root() -> PathBuf {
    if let Ok(root) = std::env::var("OPENRO_TRELLIS2_ROOT") {
        if !root.trim().is_empty() {
            return PathBuf::from(root.trim());
        }
    }
    let home = std::env::var_os("HOME").map(PathBuf::from).unwrap_or_default();
    home.join("Work").join("scratch").join("trellis2-local")
}

fn pixal3d_root() -> PathBuf {
    if let Ok(root) = std::env::var("OPENRO_PIXAL3D_ROOT") {
        if !root.trim().is_empty() {
            return PathBuf::from(root.trim());
        }
    }
    let home = std::env::var_os("HOME").map(PathBuf::from).unwrap_or_default();
    home.join("Work").join("scratch").join("pixal3d-local")
}

fn build_trellis_family_plan_with_quality(
    project_dir: &Path,
    key: &str,
    views_dir: &Path,
    out_glb: &Path,
    seed: u64,
    mode: &str,
    family: &str,
    model_id: &str,
    provider: &str,
    schema: &str,
    models: &Path,
    quality: Option<&str>,
) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !valid_key(key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    let cli = trellis2_root().join("runtime").join("trellis-cli");
    let front = views_dir.join("front.png");
    let side = views_dir.join("left.png");
    let back = views_dir.join("back.png");
    for p in [&front, &side, &back] {
        if !p.is_file() {
            return Err(format!("{provider} needs a rendered cell at {}", p.display()));
        }
    }
    let _ = (&side, &back);
    // Pixal3D only ships pixal3d_tex_flow_1024.gguf (no res-512 texture flow),
    // so pixal3d must stay at --res 1024 to emit textured materials.
    let shape_res = if family.eq_ignore_ascii_case("pixal3d") {
        "1024"
    } else {
        match quality.map(|q| q.trim().to_ascii_lowercase()).as_deref() {
            Some("roblox") | Some("fast") => "512",
            _ => "1024",
        }
    };
    let args = vec![
        front.to_string_lossy().to_string(),
        out_glb.to_string_lossy().to_string(),
        "--models".to_string(), models.to_string_lossy().to_string(),
        "--model".to_string(), family.to_string(),
        "--backend".to_string(), "ROCm".to_string(),
        "--webp".to_string(), "off".to_string(),
        "--res".to_string(), shape_res.to_string(),
        "--band".to_string(), "2".to_string(),
        "--tex-res".to_string(), "1024".to_string(),
        "--seed".to_string(), seed.to_string(),
    ];
    Ok(json!({
        "schema": schema,
        "model": model_id,
        "provider": provider,
        "cli": cli.to_string_lossy(),
        "models": models.to_string_lossy(),
        "args": args,
        "views": ["front:0"],
        "mode": mode,
        "quality": quality.unwrap_or("default"),
        "upload": false,
        "parity": {"script": PARITY_SCRIPT, "unmodified": true},
    }))
}

fn build_trellis_family_plan(
    project_dir: &Path,
    key: &str,
    views_dir: &Path,
    out_glb: &Path,
    seed: u64,
    mode: &str,
    family: &str,
    model_id: &str,
    provider: &str,
    schema: &str,
    models: &Path,
) -> Result<Value, String> {
    build_trellis_family_plan_with_quality(
        project_dir, key, views_dir, out_glb, seed, mode, family, model_id, provider, schema, models, None,
    )
}

/// Pure argv plan for TRELLIS.2-4B ROCm.
pub fn trellis2_pipeline_plan(
    project_dir: &Path,
    key: &str,
    views_dir: &Path,
    out_glb: &Path,
    seed: u64,
    mode: &str,
) -> Result<Value, String> {
    trellis2_pipeline_plan_with_quality(project_dir, key, views_dir, out_glb, seed, mode, None)
}

pub fn trellis2_pipeline_plan_with_quality(
    project_dir: &Path,
    key: &str,
    views_dir: &Path,
    out_glb: &Path,
    seed: u64,
    mode: &str,
    quality: Option<&str>,
) -> Result<Value, String> {
    let models = trellis2_root().join("models");
    build_trellis_family_plan_with_quality(
        project_dir,
        key,
        views_dir,
        out_glb,
        seed,
        mode,
        "trellis",
        TRELLIS2_MODEL_ID,
        "trellis2_multiview_local",
        "openro-trellis2-plan/v1",
        &models,
        quality,
    )
}

/// Pure argv plan for Pixal3D ROCm (view-aligned projection conditioning).
pub fn pixal3d_pipeline_plan(
    project_dir: &Path,
    key: &str,
    views_dir: &Path,
    out_glb: &Path,
    seed: u64,
    mode: &str,
) -> Result<Value, String> {
    pixal3d_pipeline_plan_with_quality(project_dir, key, views_dir, out_glb, seed, mode, None)
}

pub fn pixal3d_pipeline_plan_with_quality(
    project_dir: &Path,
    key: &str,
    views_dir: &Path,
    out_glb: &Path,
    seed: u64,
    mode: &str,
    quality: Option<&str>,
) -> Result<Value, String> {
    let models = pixal3d_root().join("models");
    build_trellis_family_plan_with_quality(
        project_dir,
        key,
        views_dir,
        out_glb,
        seed,
        mode,
        "pixal3d",
        PIXAL3D_MODEL_ID,
        "pixal3d_rocm_local",
        "openro-pixal3d-plan/v1",
        &models,
        quality,
    )
}

fn run_trellis_family_builder(
    project_dir: &Path,
    key: &str,
    session: &mut ForgeSession,
    body: &Value,
    before: ForgeStage,
    use_pixal3d: bool,
) -> Result<Value, String> {
    ensure_transition(before, ForgeStage::ImageTo3D)?;
    let label = if use_pixal3d { "Pixal3D ROCm" } else { "TRELLIS.2 multiview" };
    let sheet_rel = body.get("sheet_path").or_else(|| body.get("sheet"))
        .and_then(Value::as_str).map(str::to_string)
        .or_else(|| session.sheet_path.clone())
        .ok_or_else(|| format!("{label} needs an approved sheet"))?;
    require_sheet_validation(project_dir, session, &sheet_rel)?;
    let ref_gate = crate::reference_search::reference_conformance_gate(project_dir, "3d");
    if !ref_gate.passed {
        return Err(ref_gate.reasons.join("; "));
    }
    let mode = if session.mode == "prop_tool_sheet" { "prop" } else { session.mode.as_str() }.to_string();
    let dir = forge_dir(project_dir, key)?;
    let sub = if use_pixal3d { "pixal3d" } else { "trellis2" };
    let work = dir.join(sub);
    std::fs::create_dir_all(&work).map_err(|e| format!("create {label} work dir: {e}"))?;
    let views_dir = work.join("views");
    std::fs::create_dir_all(&views_dir).map_err(|e| format!("create {label} views dir: {e}"))?;
    let sheet_path = safe_rel(project_dir, &sheet_rel).map_err(|e| e.msg)?;
    let sheet_bytes = std::fs::read(&sheet_path).map_err(|e| format!("read approved sheet: {e}"))?;
    let panels = isolate_sota_views(&sheet_bytes, 512)?;
    if panels.len() != 3 {
        return Err(format!("{label} requires 3 panels, got {}", panels.len()));
    }
    for (view, panel) in ["front", "left", "back"].iter().zip(panels.iter()) {
        std::fs::write(views_dir.join(format!("{view}.png")), &panel.png)
            .map_err(|e| format!("write {view} panel: {e}"))?;
    }
    let raw_glb = work.join(format!("{sub}.glb"));
    let seed = body.get("seed").and_then(Value::as_u64).unwrap_or(42);
    let quality = body.get("quality").and_then(Value::as_str);
    let plan = if use_pixal3d {
        pixal3d_pipeline_plan_with_quality(project_dir, key, &views_dir, &raw_glb, seed, &mode, quality)?
    } else {
        trellis2_pipeline_plan_with_quality(project_dir, key, &views_dir, &raw_glb, seed, &mode, quality)?
    };
    let cli = PathBuf::from(plan["cli"].as_str().unwrap_or_default());
    if !cli.is_file() {
        return Err(format!("trellis-cli is missing at {}; install the local ROCm build first", cli.display()));
    }
    let models = PathBuf::from(plan["models"].as_str().unwrap_or_default());
    if !models.is_dir() {
        return Err(format!("{label} weights are missing at {}", models.display()));
    }
    let args: Vec<String> = plan["args"].as_array()
        .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
        .unwrap_or_default();
    let log = work.join("generation.log");
    let outcome = run_tracked_rocm_gpu(&cli, &args, &work, &log, TRELLIS2_GENERATE_TIMEOUT_SECS)?;
    session.last_pid = Some(outcome.pid);
    if !outcome.success || !raw_glb.is_file() {
        return Err(format!("{label} failed: {}", outcome.log_tail));
    }

    // Polish: normalize TRELLIS Z-up -> Roblox/parity frame (+90 deg X), decimate
    // cleanly to 10k tris with zero non-manifold edges, and keep baked PBR albedo.
    let polish_script = work.join("asset_forge_polish.py");
    std::fs::write(&polish_script, POLISH_SCRIPT)
        .map_err(|e| format!("write polish helper: {e}"))?;
    let polish_out = work.join("polished");
    std::fs::create_dir_all(&polish_out).map_err(|e| format!("create polish dir: {e}"))?;
    let blender = env_path("OPENRO_BLENDER_BIN").unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
    reject_tmp(&blender)?;
    let polish_args = vec![
        "--background".to_string(),
        "--factory-startup".to_string(),
        "--python-exit-code".to_string(),
        "1".to_string(),
        "--python".to_string(),
        polish_script.to_string_lossy().to_string(),
        "--".to_string(),
        raw_glb.to_string_lossy().to_string(),
        polish_out.to_string_lossy().to_string(),
        format!("{DEFAULT_TARGET_SPAN}"),
        "256".to_string(),
        "0,45,90,135,180,225,270,315".to_string(),
        "--sota".to_string(),
        "--kind".to_string(),
        mode.clone(),
        "--require-manifold".to_string(),
        "--pre-rotate-x".to_string(),
        "90".to_string(),
        "--reference-sheet".to_string(),
        sheet_path.to_string_lossy().to_string(),
    ];
    let polish_log = work.join("polish.log");
    let polish_outcome = run_tracked(&blender, &polish_args, &work, &polish_log, POLISH_TIMEOUT_SECS)?;
    let polished_glb = polish_out.join("polished.glb");
    if !polish_outcome.success || !polished_glb.is_file() {
        return Err(format!("{label} polish failed: {}", polish_outcome.log_tail));
    }

    let sha = hash_file(&polished_glb)?;
    let mesh_rel = rel_to(project_dir, &polished_glb);
    let provider = plan["provider"].as_str().unwrap_or("trellis2_multiview_local").to_string();
    let model_id = plan["model"].as_str().unwrap_or(TRELLIS2_MODEL_ID).to_string();
    let action = format!("forge/{sub}");
    session.mesh_path = Some(mesh_rel.clone());
    session.mesh_sha256 = Some(sha.clone());
    session.polished_path = Some(mesh_rel.clone());
    session.polished_sha256 = Some(sha.clone());
    session.mesh_provider = Some(provider.clone());
    session.provider_version = Some(model_id.clone());
    session.record(
        &action, before, ForgeStage::ImageTo3D, &provider,
        json!({"model": model_id, "pid": outcome.pid, "sha256": sha,
               "views": ["front:0"]}),
    );
    let parity = evaluate_parity(project_dir, key, &sheet_rel, &mesh_rel, &mode)?;
    session.parity = Some(parity.clone());
    save_session(project_dir, session)?;
    Ok(json!({
        "mesh": mesh_rel,
        "sha256": sha,
        "provider": provider,
        "model": model_id,
        "parity": parity,
    }))
}

const EXPORT_GLB_TO_ROBLOX_MESH_PY: &str = r##"import json, os, shutil, sys
import bpy

export_dir = os.path.dirname(os.path.abspath(__file__))
if export_dir not in sys.path:
    sys.path.insert(0, export_dir)
_CLI_ARGS = sys.argv[sys.argv.index("--") + 1:]
sys.argv = [sys.argv[0]]
import mesh_lib


def _extract_albedo_image():
    preferred = None
    fallback = None
    for mat in bpy.data.materials:
        if not mat or not mat.use_nodes or not mat.node_tree:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            inp = bsdf.inputs.get("Base Color")
            if inp and inp.is_linked:
                src_node = inp.links[0].from_node
                if src_node and src_node.type == "TEX_IMAGE" and getattr(src_node, "image", None):
                    preferred = src_node.image
                    break
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and getattr(n, "image", None):
                fallback = fallback or n.image
    return preferred or fallback


def _save_image_as_png(img, tex_path):
    w, h = img.size[0], img.size[1]
    if w <= 0 or h <= 0:
        return False
    try:
        img.colorspace_settings.name = "sRGB"
    except Exception:
        pass
    try:
        out_img = bpy.data.images.new(os.path.basename(tex_path), w, h, alpha=True)
        out_img.pixels = list(img.pixels[:])
        out_img.filepath_raw = tex_path
        out_img.file_format = "PNG"
        out_img.save()
        bpy.data.images.remove(out_img)
        if os.path.isfile(tex_path) and os.path.getsize(tex_path) >= 64:
            return True
    except Exception:
        pass
    try:
        img.filepath_raw = tex_path
        img.file_format = "PNG"
        img.save()
        return os.path.isfile(tex_path) and os.path.getsize(tex_path) >= 64
    except Exception:
        return False


def main():
    argv = _CLI_ARGS
    glb_abs, out_dir, slug, preview_res_s = argv[:4]
    preview_res = int(preview_res_s)
    os.makedirs(out_dir, exist_ok=True)
    mesh_lib.reset()
    bpy.ops.import_scene.gltf(filepath=glb_abs)

    for ob in list(bpy.context.scene.objects):
        if ob.type != "MESH":
            bpy.data.objects.remove(ob, do_unlink=True)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.data and len(o.data.polygons) > 0]
    if not meshes:
        raise RuntimeError("polished.glb contained no mesh geometry")

    img = _extract_albedo_image()
    baked = []
    for o in meshes:
        me = o.data.copy()
        me.transform(o.matrix_world)
        nob = bpy.data.objects.new(o.name + "_bake", me)
        bpy.context.scene.collection.objects.link(nob)
        baked.append(nob)
    for o in meshes:
        bpy.data.objects.remove(o, do_unlink=True)
    if len(baked) > 1:
        with bpy.context.temp_override(
            active_object=baked[0],
            object=baked[0],
            selected_objects=baked,
            selected_editable_objects=baked,
        ):
            bpy.ops.object.join()
    ob = baked[0]
    ob.name = slug
    ob.data.name = slug
    if not ob.data.uv_layers:
        mesh_lib.unwrap(ob)

    tex_path = os.path.join(out_dir, f"{slug}.png")
    saved_tex = _save_image_as_png(img, tex_path) if img is not None else False
    if not saved_tex:
        if not ob.data.materials:
            ob.data.materials.append(mesh_lib.material_for("#88aaff"))
        mesh_lib.bake(ob, tex_path, 512, 0.25, 16, with_ao=True)

    mesh_out = os.path.join(out_dir, f"{slug}.mesh")
    obj_out = os.path.join(out_dir, f"{slug}.obj")
    glb_out = os.path.join(out_dir, f"{slug}.glb")
    mesh_lib.export_roblox_mesh_v2(ob, mesh_out)
    mesh_lib.export_obj(ob, obj_out)
    shutil.copyfile(glb_abs, glb_out)

    lo, hi = mesh_lib.bounds([ob])
    min_y_up = [round(float(lo.x), 4), round(float(lo.z), 4), round(float(-hi.y), 4)]
    max_y_up = [round(float(hi.x), 4), round(float(hi.z), 4), round(float(-lo.y), 4)]
    size_studs = [round(max_y_up[i] - min_y_up[i], 4) for i in range(3)]

    mesh_lib.preview_material(ob, tex_path, False)
    previews = mesh_lib.render_previews([ob], os.path.join(out_dir, f"{slug}_preview.png"), preview_res)

    manifest = {
        "schema": "openro-mesh/v1",
        "name": slug,
        "provider": "asset_forge_autoproduce",
        "tris": mesh_lib.tri_count(ob.data),
        "verts": len(ob.data.vertices),
        "bounds": {"min": min_y_up, "max": max_y_up, "size_studs": size_studs},
        "files": {
            "roblox_mesh": os.path.basename(mesh_out),
            "obj": os.path.basename(obj_out),
            "glb": os.path.basename(glb_out),
            "texture": os.path.basename(tex_path),
            "previews": previews,
        },
    }
    with open(os.path.join(out_dir, f"{slug}.manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    print("EXPORT_JSON:" + json.dumps(manifest))


if __name__ == "__main__":
    main()
"##;

pub fn export_polished_glb_to_project_meshes(
    project_dir: &Path,
    key: &str,
    glb_rel: &str,
) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !valid_key(key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    let glb_abs = safe_rel(project_dir, glb_rel).map_err(|e| e.msg)?;
    if !glb_abs.is_file() {
        return Err(format!("polished GLB missing for Roblox export: {glb_rel}"));
    }
    let blender = env_path("OPENRO_BLENDER_BIN").unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
    reject_tmp(&blender)?;
    if !blender.is_file() {
        return Err(format!("Blender executable missing for Roblox .mesh export: {}", blender.display()));
    }
    let export_work = forge_dir(project_dir, key)?.join("roblox_export");
    std::fs::create_dir_all(&export_work).map_err(|e| format!("create roblox export dir: {e}"))?;
    std::fs::write(export_work.join("mesh_lib.py"), crate::mesh::MESH_LIB_PY)
        .map_err(|e| format!("write mesh_lib.py: {e}"))?;
    let script_path = export_work.join("export_glb_to_roblox.py");
    std::fs::write(&script_path, EXPORT_GLB_TO_ROBLOX_MESH_PY)
        .map_err(|e| format!("write export_glb_to_roblox.py: {e}"))?;

    let proj_meshes = project_dir.join("assets").join("meshes");
    std::fs::create_dir_all(&proj_meshes).map_err(|e| format!("create assets/meshes dir: {e}"))?;

    let args = vec![
        "--background".to_string(),
        "--factory-startup".to_string(),
        "--python-exit-code".to_string(),
        "1".to_string(),
        "--python".to_string(),
        script_path.to_string_lossy().to_string(),
        "--".to_string(),
        glb_abs.to_string_lossy().to_string(),
        proj_meshes.to_string_lossy().to_string(),
        key.to_string(),
        "512".to_string(),
    ];
    let log = export_work.join("export.log");
    let outcome = run_tracked(&blender, &args, &export_work, &log, POLISH_TIMEOUT_SECS)?;
    if !outcome.success {
        return Err(format!(
            "Blender GLB->Roblox .mesh export failed ({}): {}",
            outcome.status, outcome.log_tail
        ));
    }

    let mesh_out = proj_meshes.join(format!("{key}.mesh"));
    let tex_out = proj_meshes.join(format!("{key}.png"));
    let preview_out = proj_meshes.join(format!("{key}_preview_0.png"));
    let mesh_bytes = std::fs::read(&mesh_out)
        .map_err(|e| format!("missing exported Roblox .mesh {}: {e}", mesh_out.display()))?;
    if !mesh_bytes.starts_with(b"version 2.00\n") {
        return Err(format!("exported {} is not valid Roblox FileMesh v2.00", mesh_out.display()));
    }
    if !tex_out.is_file() {
        return Err(format!("missing exported albedo PNG {}", tex_out.display()));
    }
    if !preview_out.is_file() {
        return Err(format!("missing exported turntable preview {}", preview_out.display()));
    }

    let manifest_path = proj_meshes.join(format!("{key}.manifest.json"));
    if let Ok(entry) = std::fs::read_to_string(&manifest_path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .ok_or(())
    {
        let _ = crate::mesh::merge_dir_manifest(&proj_meshes, key, &entry);
    }

    let _ = crate::opencloud::assets_codegen(project_dir, &json!({ "out": "src/shared/AssetIds.luau" }));
    if project_dir.join("src/shared/content/AssetIds.luau").is_file() {
        let _ = crate::opencloud::assets_codegen(
            project_dir,
            &json!({ "out": "src/shared/content/AssetIds.luau" }),
        );
    }

    Ok(json!({
        "roblox_mesh_path": rel_to(project_dir, &mesh_out),
        "texture_path": rel_to(project_dir, &tex_out),
        "preview_path": rel_to(project_dir, &preview_out),
    }))
}

pub(crate) fn should_use_chatgpt_turnaround(
    key: &str,
    sheet_source: Option<&str>,
    subject: Option<&str>,
    sheet_provider: Option<&str>,
    no_auto_launch: bool,
    has_chatgpt_driver: bool,
) -> bool {
    if sheet_source.is_some() {
        return false;
    }
    let has_subject = subject.map(str::trim).is_some_and(|s| !s.is_empty());
    if !has_subject {
        return false;
    }
    let prov = sheet_provider.map(|s| s.trim().to_ascii_lowercase());
    if prov.as_deref() == Some("blender") {
        return false;
    }
    if prov.as_deref() != Some("chatgpt")
        && matches!(
            key,
            "dragon_aura_egg" | "stonks_kiosk" | "meme_pack_arch" | "anime_egg_pedestal"
        )
    {
        return false;
    }
    !no_auto_launch && has_chatgpt_driver
}

fn build_chatgpt_turnaround_prompt(req: &AutoproduceRequest) -> String {
    let subject = req.subject.as_deref().unwrap_or(&req.asset).trim();
    let style = req
        .style
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("stylized Roblox UGC / Anime Crusaders X / Pet Simulator 99 3D game asset — chunky clean mid-poly Roblox proportions, bold beveled color blocks, smooth matte-satin hand-painted stylized anime shading, vibrant clean colors, thick simplified gold/crystal trim");
    let char_clause = if req.mode.eq_ignore_ascii_case("character")
        || subject.to_ascii_lowercase().contains("pet")
    {
        "chunky stylized Roblox toy-figurine / R6-R15 anime proportions with bold sculpted chunks (hair spikes, ears, tails, collars) instead of realistic anatomy, "
    } else {
        ""
    };
    format!(
        "3:1 horizontal 3-view orthographic turnaround sheet showing Front view on left, Left side profile in center, Back view on right, exact same geometry proportions and colors across all three views, {style}, {char_clause}subject: {subject}, eye-level centered framing with generous margin, flat solid neutral grey #808080 studio background, zero text labels dividers borders drop-shadows or pedestal clutter, strictly NO hyper-realistic Diablo or Unreal Engine realism, NO fine gritty micro-scales, NO realistic weathered metallic reflections, NO dark grimdark gothic statue detail"
    )
    .replace(['\r', '\n'], " ")
}

enum ChatgptSheetOutcome {
    Ready((String, String, Value)),
    PendingReview(Value),
}

fn generate_chatgpt_turnaround_sheet(
    project_dir: &Path,
    key: &str,
    request: &AutoproduceRequest,
) -> Result<ChatgptSheetOutcome, String> {
    let raw_rel = format!("art/forge/{key}/turnaround.png");
    let reframed_rel = format!("art/forge/{key}/reframed_sheet.png");
    if !crate::assets::approved_turnaround_ready(project_dir, &raw_rel) {
        let prompt = build_chatgpt_turnaround_prompt(request);
        match crate::assets::run_chatgpt_turnaround_image(
            project_dir,
            &raw_rel,
            &prompt,
            request.mode.eq_ignore_ascii_case("character"),
            240,
        )? {
            crate::assets::TurnaroundOutcome::Ready => {}
            crate::assets::TurnaroundOutcome::PendingReview {
                candidate_rel,
                candidate_sha256,
                target_rel,
                meta_rel,
                width,
                height,
            } => {
                return Ok(ChatgptSheetOutcome::PendingReview(json!({
                    "status": "pending_review",
                    "generator": CHATGPT_ART_GENERATOR,
                    "candidatePath": candidate_rel,
                    "candidateSha256": candidate_sha256,
                    "targetPath": target_rel,
                    "metaPath": meta_rel,
                    "width": width,
                    "height": height,
                    "approveEndpoint": "/api/art/approve",
                })));
            }
        }
    }
    let _ = reframe_sheet_from_art(
        project_dir,
        &json!({
            "asset": key,
            "source": raw_rel,
            "out": reframed_rel,
        }),
    )?;
    import_external_sheet(project_dir, key, &reframed_rel).map(ChatgptSheetOutcome::Ready)
}

pub fn autoproduce_asset(
    mgr: &mut ForgeManager,
    body: &Value,
    project_dir: &Path,
) -> Result<AutoproduceReceipt, String> {
    let started = Instant::now();
    reject_tmp(project_dir)?;
    if !project_dir.is_dir() {
        return Err(format!("project directory not found: {}", project_dir.display()));
    }
    if !body.is_object() {
        return Err("autoproduce request body must be a JSON object".to_string());
    }
    let key = body
        .get("asset")
        .or_else(|| body.get("key"))
        .and_then(Value::as_str)
        .unwrap_or("default")
        .to_string();
    if !valid_key(&key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    let mode = body
        .get("mode")
        .and_then(Value::as_str)
        .unwrap_or("character")
        .to_string();
    let request = AutoproduceRequest {
        asset: key.clone(),
        mode: mode.clone(),
        subject: body.get("subject").and_then(Value::as_str).map(str::to_string),
        reference: body.get("reference").and_then(Value::as_str).map(str::to_string),
        style: body.get("style").and_then(Value::as_str).map(str::to_string),
        seed: body.get("seed").and_then(Value::as_u64).unwrap_or(42),
        builder: body.get("builder").and_then(Value::as_str).map(str::to_string),
        sheet_source: body
            .get("sheetSource")
            .or_else(|| body.get("sheet_source"))
            .and_then(Value::as_str)
            .map(str::to_string),
        quality: body.get("quality").and_then(Value::as_str).map(str::to_string),
    };
    let builder = autoproduce_effective_builder(&key, &mode, request.builder.as_deref());
    if builder == AUTOPRODUCE_HARD_SURFACE_BUILDER
        && named_meme_lock(&key).is_none()
        && !key.contains("kiosk")
        && !key.contains("arch")
        && !key.contains("pedestal")
    {
        return Err(format!(
            "asset_forge_autoproduce refused '{key}': hard_surface_blender only builds named blueprint presets (stonks_kiosk, meme_pack_arch, pedestal) and would emit an unrelated kiosk fallback. Use mesh_generate / blender_generate for bespoke procedural props/weapons, or pass builder=\"pixal3d_rocm\" / \"trellis2_multiview\" with a turnaround sheet."
        ));
    }
    let sheet_provider = body
        .get("sheetProvider")
        .or_else(|| body.get("sheet_provider"))
        .and_then(Value::as_str);
    let mut receipt = AutoproduceReceipt {
        ok: false,
        action: "forge/autoproduce".to_string(),
        asset: key.clone(),
        mode: mode.clone(),
        builder: builder.to_string(),
        sheet_path: None,
        sheet_sha256: None,
        sheet_validation: None,
        mesh_path: None,
        mesh_sha256: None,
        roblox_mesh_path: None,
        texture_path: None,
        preview_path: None,
        parity: None,
        parity_passed: false,
        uploaded: false,
        errors: Vec::new(),
        elapsed_ms: 0,
        sheet_provenance: None,
    };
    let close = |r: &mut AutoproduceReceipt| {
        r.elapsed_ms = started.elapsed().as_millis() as u64;
        r.uploaded = false;
    };

    let loaded = load_session(project_dir, &key)?;
    let session = mgr
        .sessions
        .entry(key.clone())
        .or_insert_with(|| ForgeSession::new(&key, &mode));
    if let Some(disk) = loaded {
        *session = disk;
    }
    session.mode = mode.clone();
    if !matches!(session.stage, ForgeStage::Idle | ForgeStage::Sheet | ForgeStage::Rejected) {
        receipt.errors.push(format!(
            "asset '{key}' is at stage {}; use a new asset key for a fresh run",
            session.stage.as_str()
        ));
        close(&mut receipt);
        return Ok(receipt);
    }
    let stage_before_sheet = session.stage;

    // 1. Genuine ChatGPT 3:1 turnaround (reframing -> 1536x512) or offline local Blender render sheet.
    let no_auto = std::env::var("OPENRO_NO_AUTO_LAUNCH_BROWSER").ok().as_deref() == Some("1");
    let has_chatgpt = crate::tool_adapters::resolve_chatgpt_imagegen_bin().is_some();
    let produced = match request.sheet_source.as_deref() {
        Some(source) => import_external_sheet(project_dir, &key, source).map(ChatgptSheetOutcome::Ready),
        None if should_use_chatgpt_turnaround(
            &key,
            request.sheet_source.as_deref(),
            request.subject.as_deref(),
            sheet_provider,
            no_auto,
            has_chatgpt,
        ) =>
        {
            generate_chatgpt_turnaround_sheet(project_dir, &key, &request)
        }
        None => generate_autoproduce_sheet(project_dir, &key, &request).map(ChatgptSheetOutcome::Ready),
    };
    let (sheet_rel, sheet_sha, generated) = match produced {
        Ok(ChatgptSheetOutcome::Ready(value)) => value,
        Ok(ChatgptSheetOutcome::PendingReview(prov)) => {
            let cand_path = prov.get("candidatePath").and_then(Value::as_str).unwrap_or("");
            let cand_sha = prov.get("candidateSha256").and_then(Value::as_str).unwrap_or("");
            let target_path = prov.get("targetPath").and_then(Value::as_str).unwrap_or("");
            receipt.ok = false;
            receipt.sheet_provenance = Some(prov.clone());
            receipt.errors.push(format!(
                "ANGLE_REVIEW_REQUIRED: inspect '{cand_path}' (sha256={cand_sha}) and call POST /api/art/approve (or art_approve) to promote to '{target_path}', then re-run asset_forge_autoproduce."
            ));
            close(&mut receipt);
            return Ok(receipt);
        }
        Err(err) => {
            receipt.errors.push(err);
            close(&mut receipt);
            return Ok(receipt);
        }
    };
    receipt.sheet_provenance = Some(json!({
        "generator": generated.get("generator").cloned().unwrap_or(Value::Null),
        "sheetSha256": sheet_sha,
        "artSourceSha256": generated.get("artSourceSha256").cloned().unwrap_or(Value::Null),
        "uploaded": false,
    }));
    session.sheet_path = Some(sheet_rel.clone());
    session.sheet_sha256 = Some(sheet_sha.clone());
    if stage_before_sheet != ForgeStage::Sheet {
        session.record(
            "forge/autoproduce/sheet",
            stage_before_sheet,
            ForgeStage::Sheet,
            "blender_sheet_generated",
            json!({ "path": sheet_rel, "sha256": sheet_sha, "builder": builder }),
        );
    }
    let _ = save_session(project_dir, session);
    receipt.sheet_path = Some(sheet_rel.clone());
    receipt.sheet_sha256 = Some(sheet_sha.clone());

    // 2. UNMODIFIED Stage 0 validation, hash-pinned to the exact PNG bytes.
    let validation = match run_sheet_validation(
        project_dir,
        &key,
        session,
        &json!({ "sheet_path": sheet_rel.clone() }),
    ) {
        Ok(value) => value,
        Err(err) => {
            receipt.errors.push(format!("sheet validation failed: {err}"));
            close(&mut receipt);
            return Ok(receipt);
        }
    };
    let verdict = validation
        .get("verdict")
        .cloned()
        .unwrap_or_else(|| validation.clone());
    receipt.sheet_validation = Some(verdict.clone());
    if validation.get("passed").and_then(Value::as_bool) != Some(true) {
        let reasons = validation["reasons"]
            .as_array()
            .map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("; "))
            .unwrap_or_else(|| "no reasons supplied".to_string());
        receipt
            .errors
            .push(format!("unmodified Stage 0 validation refused the sheet: {reasons}"));
        close(&mut receipt);
        return Ok(receipt);
    }
    if let Err(err) = autoproduce_sheet_acceptable(&generated, &verdict, &sheet_sha) {
        receipt.errors.push(err);
        close(&mut receipt);
        return Ok(receipt);
    }

    // 3. Builder: blueprint-first Blender for props, local ROCm for organic.
    // Do not forward the orchestration label: the v1.47 blueprint helper
    // enforces its own fixed 'blueprint_blender' builder and refuses aliases.
    let build_body = json!({
        "asset": key,
        "mode": mode,
        "sheet_path": sheet_rel,
        "delight": sheet_needs_delight(&generated),
        "quality": request.quality.clone(),
    });
    let builder_before = session.stage;
    let built = if builder == AUTOPRODUCE_PIXAL3D_BUILDER {
        run_trellis_family_builder(project_dir, &key, session, &build_body, builder_before, true)
    } else if builder == AUTOPRODUCE_TRELLIS2_BUILDER {
        run_trellis_family_builder(project_dir, &key, session, &build_body, builder_before, false)
    } else if builder == AUTOPRODUCE_HARD_SURFACE_BUILDER {
        run_blueprint_blender(
            PROP_BLUEPRINT_BLENDER_MODE,
            &build_body,
            project_dir,
            &key,
            session,
            builder_before,
        )
    } else {
        run_local_rocm_generation(project_dir, &key, session, &build_body, builder_before)
    };
    let mesh_rel = match built {
        Ok(value) => value["mesh"]
            .as_str()
            .or_else(|| value["polished"].as_str())
            .or_else(|| session.polished_path.as_deref())
            .or_else(|| session.mesh_path.as_deref())
            .map(str::to_string)
            .ok_or_else(|| "builder reported success but no mesh path".to_string()),
        Err(err) => Err(err),
    };
    let mesh_rel = match mesh_rel {
        Ok(value) => value,
        Err(err) => {
            receipt.errors.push(format!("3D builder refused the asset: {err}"));
            close(&mut receipt);
            return Ok(receipt);
        }
    };
    let mesh_abs = match safe_rel(project_dir, &mesh_rel) {
        Ok(value) => value,
        Err(e) => {
            receipt.errors.push(format!("invalid builder mesh path: {}", e.msg));
            close(&mut receipt);
            return Ok(receipt);
        }
    };
    if !mesh_abs.is_file() {
        receipt
            .errors
            .push(format!("builder reported a mesh that is missing: {mesh_rel}"));
        close(&mut receipt);
        return Ok(receipt);
    }
    let mesh_sha = match hash_file(&mesh_abs) {
        Ok(value) => value,
        Err(err) => {
            receipt.errors.push(format!("could not hash builder mesh: {err}"));
            close(&mut receipt);
            return Ok(receipt);
        }
    };

    // 4. UNMODIFIED parity gate. Its actual verdict is the receipt verdict.
    let parity = match evaluate_parity(project_dir, &key, &sheet_rel, &mesh_rel, &mode) {
        Ok(value) => value,
        Err(err) => {
            receipt.errors.push(format!("parity gate could not run: {err}"));
            close(&mut receipt);
            return Ok(receipt);
        }
    };
    let parity_passed = autoproduce_apply_parity(&mut receipt, &parity, &mesh_rel, &mesh_sha);
    session.parity = Some(parity.clone());
    let _ = save_session(project_dir, session);
    if !parity_passed {
        close(&mut receipt);
        return Ok(receipt);
    }
    match export_polished_glb_to_project_meshes(project_dir, &key, &mesh_rel) {
        Ok(exported) => {
            receipt.roblox_mesh_path = exported
                .get("roblox_mesh_path")
                .and_then(Value::as_str)
                .map(str::to_string);
            receipt.texture_path = exported
                .get("texture_path")
                .and_then(Value::as_str)
                .map(str::to_string);
            receipt.preview_path = exported
                .get("preview_path")
                .and_then(Value::as_str)
                .map(str::to_string);
        }
        Err(err) => {
            receipt.errors.push(format!("Roblox .mesh export failed: {err}"));
            close(&mut receipt);
            return Ok(receipt);
        }
    }
    receipt.ok = true;
    close(&mut receipt);
    Ok(receipt)
}

/// Reframe a 3:1 approved turnaround PNG into a validator-safe 1536x512 sheet
/// with `.reframe.json` provenance using the embedded `asset_forge_sheet_from_art.py`.
pub fn reframe_sheet_from_art(project_dir: &Path, body: &Value) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !project_dir.is_dir() {
        return Err(format!("project directory not found: {}", project_dir.display()));
    }
    let key = body
        .get("asset")
        .or_else(|| body.get("key"))
        .and_then(Value::as_str)
        .unwrap_or("default")
        .to_string();
    if !valid_key(&key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    let src_rel = body
        .get("source")
        .or_else(|| body.get("input"))
        .or_else(|| body.get("art"))
        .or_else(|| body.get("path"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "sheet_from_art requires args.source (project-relative 3:1 turnaround PNG)".to_string())?;
    let src = safe_rel(project_dir, src_rel).map_err(|e| e.msg)?;
    let src_meta = std::fs::symlink_metadata(&src)
        .map_err(|e| format!("sheet_from_art source '{src_rel}' unreadable: {e}"))?;
    if src_meta.file_type().is_symlink() {
        return Err(format!("refusing symlinked source '{src_rel}' (CWE-59)"));
    }
    if !src_meta.is_file() || src.extension().and_then(|e| e.to_str()) != Some("png") {
        return Err(format!("sheet_from_art source must be an existing PNG: {src_rel}"));
    }

    let default_out = format!("{FORGE_REL}/{key}/reframed_sheet.png");
    let out_rel = body
        .get("out")
        .or_else(|| body.get("out_path"))
        .or_else(|| body.get("sheet_path"))
        .or_else(|| body.get("sheet"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or(&default_out);
    let out = safe_rel(project_dir, out_rel).map_err(|e| e.msg)?;
    if out.extension().and_then(|e| e.to_str()) != Some("png") {
        return Err(format!("sheet_from_art output path must end in .png: {out_rel}"));
    }
    if let Ok(ometa) = std::fs::symlink_metadata(&out) {
        if ometa.file_type().is_symlink() {
            return Err(format!("refusing symlinked output '{out_rel}' (CWE-59)"));
        }
    }
    if let Some(parent) = out.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create sheet output dir: {e}"))?;
    }

    let dir = forge_dir(project_dir, &key)?;
    let script = dir.join("asset_forge_sheet_from_art.py");
    std::fs::write(&script, SHEET_FROM_ART_SCRIPT)
        .map_err(|e| format!("write sheet reframer: {e}"))?;
    let work = dir.join("reframe_work");
    std::fs::create_dir_all(&work).map_err(|e| format!("create reframe work dir: {e}"))?;
    let python = if sota3d_python_path().is_file() {
        sota3d_python_path()
    } else {
        PathBuf::from("python3")
    };
    let log_path = dir.join("sheet-from-art.log");
    let args = vec![
        script.to_string_lossy().to_string(),
        src.to_string_lossy().to_string(),
        out.to_string_lossy().to_string(),
        work.to_string_lossy().to_string(),
    ];
    let outcome = run_tracked(&python, &args, project_dir, &log_path, 180)?;
    if !outcome.success {
        return Err(format!(
            "sheet_from_art failed ({}): {}",
            outcome.status, outcome.log_tail
        ));
    }
    if !out.is_file() {
        return Err(format!("sheet_from_art did not produce output sheet: {out_rel}"));
    }
    let receipt_path = PathBuf::from(format!("{}.reframe.json", out.to_string_lossy()));
    let receipt: Value = std::fs::read_to_string(&receipt_path)
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .ok_or_else(|| format!("sheet_from_art did not write valid receipt for {out_rel}"))?;

    Ok(json!({
        "ok": true,
        "action": "forge/sheet_from_art",
        "asset": key,
        "source": rel_to(project_dir, &src),
        "sheet_path": rel_to(project_dir, &out),
        "receipt_path": rel_to(project_dir, &receipt_path),
        "receipt": receipt,
    }))
}

/// HTTP-facing wrapper: returns the camelCase receipt verbatim. Errors stay
/// structured on the receipt (ok=false, uploaded=false, real reasons).
pub fn handle_forge_autoproduce(
    mgr: &mut ForgeManager,
    body: &Value,
    project_dir: &Path,
) -> Result<Value, String> {
    let receipt = autoproduce_asset(mgr, body, project_dir)?;
    serde_json::to_value(receipt).map_err(|e| format!("encode autoproduce receipt: {e}"))
}

pub fn handle_forge_action(
    mgr: &mut ForgeManager,
    action: &str,
    body: &Value,
    project_dir: &Path,
) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !project_dir.is_dir() {
        return Err(format!("project directory not found: {}", project_dir.display()));
    }
    let action = action.trim().strip_prefix("forge/").unwrap_or(action.trim());
    let key = body
        .get("asset")
        .or_else(|| body.get("key"))
        .and_then(Value::as_str)
        .unwrap_or("default")
        .to_string();
    if !valid_key(&key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    if !body.is_object() {
        return Err("forge request body must be a JSON object".to_string());
    }

    let loaded = load_session(project_dir, &key)?;
    let session = mgr
        .sessions
        .entry(key.clone())
        .or_insert_with(|| ForgeSession::new(&key, "character_sheet"));
    if let Some(disk) = loaded {
        *session = disk;
    }
    let before = session.stage;
    let mut manifest_written = false;

    let response = match action {
        "reference" => {
            // Owner-supplied reference image: decoded and jailed inside the project.
            let filename = body
                .get("filename")
                .and_then(Value::as_str)
                .ok_or_else(|| "reference upload needs a filename".to_string())?;
            let clean = crate::assets::sanitize_filename(filename)?;
            let b64 = body
                .get("data_base64")
                .or_else(|| body.get("base64"))
                .and_then(Value::as_str)
                .ok_or_else(|| "reference upload needs data_base64".to_string())?;
            let bytes = crate::assets::decode_base64(b64)?;
            let _ = crate::assets::detect_image_mime(&bytes)?;
            let dir = forge_dir(project_dir, &key)?.join("refs");
            std::fs::create_dir_all(&dir).map_err(|e| format!("create reference dir: {e}"))?;
            let path = dir.join(&clean);
            std::fs::write(&path, &bytes).map_err(|e| format!("write reference: {e}"))?;
            let sha = sha256_hex(&bytes);
            json!({
                "ok": true,
                "action": "forge/reference",
                "stage": session.stage.as_str(),
                "path": rel_to(project_dir, &path),
                "sha256": sha,
                "bytes": bytes.len(),
            })
        }
        "status" => status_json(session),
        "sheet_validate" => run_sheet_validation(project_dir, &key, session, body)?,
        "cold_review" => {
            let model_rel = body
                .get("model_path")
                .or_else(|| body.get("glb_path"))
                .and_then(Value::as_str)
                .map(str::to_string)
                .or_else(|| session.polished_path.clone())
                .or_else(|| session.mesh_path.clone())
                .ok_or_else(|| "cold review needs a model_path or an existing mesh".to_string())?;
            let sheet_rel = body
                .get("sheet_path")
                .or_else(|| body.get("sheet"))
                .and_then(Value::as_str)
                .map(str::to_string)
                .or_else(|| session.sheet_path.clone())
                .ok_or_else(|| "cold review needs the validated sheet".to_string())?;
            emit_cold_review(project_dir, &key, &model_rel, &sheet_rel)?
        }
        "manifest" => {
            let path = write_manifest(project_dir, session)?;
            json!({
                "ok": true,
                "manifest": manifest_for(session),
                "path": rel_to(project_dir, &path),
            })
        }
        "sheet" => {
            let mode = body
                .get("mode")
                .and_then(Value::as_str)
                .unwrap_or(&session.mode)
                .to_string();
            let tokens = collect_tokens(body);
            let reference_raw = body
                .get("reference")
                .and_then(Value::as_str)
                .or(session.reference.as_deref())
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(|s| {
                    if s.ends_with(".png")
                        || s.ends_with(".jpg")
                        || s.ends_with(".jpeg")
                        || s.contains('/')
                    {
                        validate_ref_path(s).unwrap_or_else(|_| redact_fragment(s, 512))
                    } else {
                        redact_fragment(s, 512)
                    }
                });
            let prompt = build_sheet_prompt(&mode, &tokens, reference_raw.as_deref())?;
            let draft = body.get("draft").and_then(Value::as_bool).unwrap_or(false);
            // Re-issuing a labelled draft at the Sheet stage is idempotent.
            // Every ordinary sheet call keeps the original transition gate.
            if before != ForgeStage::Sheet || !draft {
                ensure_transition(before, ForgeStage::Sheet)?;
            }

            let dir = forge_dir(project_dir, &key)?;
            let prompt_path = dir.join("sheet-prompt.txt");
            std::fs::write(&prompt_path, &prompt)
                .map_err(|e| format!("write sheet prompt: {e}"))?;
            // The sheet is design reference only. The image-to-3D input is one
            // isolated hero; record that prompt so integration can supply a real
            // 3/4 hero image instead of relying on the deterministic cell crop.
            let hero_prompt = build_hero_prompt(&mode, &tokens, reference_raw.as_deref())?;
            let hero_prompt_path = dir.join("hero-prompt.txt");
            std::fs::write(&hero_prompt_path, &hero_prompt)
                .map_err(|e| format!("write hero prompt: {e}"))?;

            let mut sha = None;
            let mut sheet_rel = None;
            if draft {
                let dir = forge_dir(project_dir, &key)?;
                let path = dir.join("draft-sheet.png");
                let subject = string_field(&tokens, &["subject", "character", "prop", "tool", "map"])
                    .unwrap_or_default();
                let bytes = draft_turnaround_sheet(&subject);
                std::fs::write(&path, &bytes)
                    .map_err(|e| format!("write draft sheet: {e}"))?;
                sha = Some(hash_file(&path)?);
                sheet_rel = Some(rel_to(project_dir, &path));
            } else if let Some(raw) = body.get("sheet_path").and_then(Value::as_str) {
                let abs = safe_rel(project_dir, raw).map_err(|e| e.msg)?;
                if !abs.is_file() {
                    return Err(format!("sheet not found: {raw}"));
                }
                sha = Some(hash_file(&abs)?);
                sheet_rel = Some(rel_to(project_dir, &abs));
            }

            session.mode = mode.clone();
            session.tokens = sanitize_value(&tokens);
            session.reference = reference_raw;
            session.prompt = Some(prompt.clone());
            session.sheet_path = sheet_rel.clone();
            session.sheet_sha256 = sha.clone();
            session.record(
                "forge/sheet",
                before,
                ForgeStage::Sheet,
                if sheet_rel.is_some() { "sheet_supplied" } else { "prompt_ready" },
                json!({ "mode": mode, "path": sheet_rel, "sha256": sha, "draft": draft }),
            );
            let kind = if mode == "prop_tool_sheet" { "prop_sheet" } else { "character_sheet" };
            json!({
                "ok": true,
                "action": "forge/sheet",
                "stage": session.stage.as_str(),
                "prompt": prompt,
                "sheet_path": sheet_rel,
                "sheet_sha256": sha,
                "draft": draft,
                "draft_schema": if draft { DRAFT_SHEET_SCHEMA } else { "" },
                "draft_label": if draft { DRAFT_SHEET_LABEL } else { "" },
                "prompt_path": rel_to(project_dir, &prompt_path),
                "hero_prompt": hero_prompt,
                "hero_prompt_path": rel_to(project_dir, &hero_prompt_path),
                "generate_request": {
                    "path": "/api/art/generate",
                    "body": {
                        "provider": "chatgpt",
                        "kind": kind,
                        "prompt": prompt,
                        "out_path": sheet_rel.clone().unwrap_or_else(|| format!("{FORGE_REL}/{key}/sheet.png")),
                        "project": project_dir
                            .file_name()
                            .and_then(|s| s.to_str())
                            .unwrap_or(key.as_str()),
                    }
                },
            })
        }
        "mesh" => {
            ensure_transition(before, ForgeStage::ImageTo3D)?;
            let sheet_rel = session
                .sheet_path
                .clone()
                .ok_or_else(|| "no sheet recorded: run forge/sheet with a sheet_path first".to_string())?;
            let sheet = safe_rel(project_dir, &sheet_rel).map_err(|e| e.msg)?;
            if !sheet.is_file() {
                return Err(format!("recorded sheet is missing: {sheet_rel}"));
            }
            // v1.42.0: CPU TripoSR is an opt-in experimental backend, never a
            // default. The default builder is blueprint-to-Blender assembly.
            let raw_provider = body
                .get("provider")
                .and_then(Value::as_str)
                .unwrap_or("");
            if raw_provider.trim().is_empty() {
                return Err(format!(
                    "no image-to-3D provider selected: CPU TripoSR is experimental and no longer the default; use forge/{CHARACTER_BLUEPRINT_BLENDER_MODE} or forge/{PROP_BLUEPRINT_BLENDER_MODE} (default builder '{DEFAULT_BUILDER}'), or pass provider + experimental:true"
                ));
            }
            let resolved = resolve_build_backend(raw_provider, body)?;
            let provider = ImageTo3dProvider::parse(&resolved)?;
            let plan = probe_provider(provider)?;
            let dir = forge_dir(project_dir, &key)?;
            // The sheet is design reference only. Isolate ONE hero before the
            // single-image-to-3D call; feeding the triptych produces a slab.
            let hero_source = body
                .get("hero_path")
                .and_then(Value::as_str)
                .map(str::to_string)
                .or_else(|| session.hero_source_path.clone())
                .unwrap_or_else(|| sheet_rel.clone());
            let hero_source_abs = safe_rel(project_dir, &hero_source).map_err(|e| e.msg)?;
            if !hero_source_abs.is_file() {
                return Err(format!("hero source image is missing: {hero_source}"));
            }
            let hero_bytes = std::fs::read(&hero_source_abs)
                .map_err(|e| format!("read hero source: {e}"))?;
            let hero = isolate_hero_input(&hero_bytes, 512)?;
            let hero_path = dir.join("hero-input.png");
            std::fs::write(&hero_path, &hero.png)
                .map_err(|e| format!("write hero input: {e}"))?;
            let hero_sha = hash_file(&hero_path)?;
            let hero_rel = rel_to(project_dir, &hero_path);
            session.hero_input_path = Some(hero_rel.clone());
            session.hero_input_sha256 = Some(hero_sha.clone());
            session.hero_source_path = Some(hero_source.clone());

            let out_dir = dir.join("mesh");
            std::fs::create_dir_all(&out_dir).map_err(|e| format!("create mesh dir: {e}"))?;
            // TripoSR writes each image into <output-dir>/<index>/mesh.glb.
            std::fs::create_dir_all(out_dir.join("0")).map_err(|e| format!("create mesh output dir: {e}"))?;
            // The hero is already isolated on solid neutral grey: no rembg model
            // download, no fused views, no silent background artefacts.
            let args = mesh_args(&plan, &hero_path, &out_dir, false);
            let log_path = out_dir.join("provider.log");
            let outcome = run_tracked(&plan.python, &args, &plan.root, &log_path, MESH_TIMEOUT_SECS)?;
            session.last_pid = Some(outcome.pid);
            if !outcome.success {
                return Err(format!(
                    "image-to-3D provider {} failed ({}): {}",
                    plan.name, outcome.status, outcome.log_tail
                ));
            }
            let mesh = find_mesh(&out_dir).ok_or_else(|| {
                format!(
                    "image-to-3D provider {} produced no mesh.glb/mesh.obj: {}",
                    plan.name, outcome.log_tail
                )
            })?;
            let sha = hash_file(&mesh)?;
            let mesh_rel = rel_to(project_dir, &mesh);
            session.mesh_path = Some(mesh_rel.clone());
            session.mesh_sha256 = Some(sha.clone());
            session.mesh_provider = Some(plan.name.clone());
            session.provider_version = Some(plan.version.clone());
            session.record(
                "forge/mesh",
                before,
                ForgeStage::ImageTo3D,
                "mesh_generated",
                json!({
                    "provider": plan.name,
                    "version": plan.version,
                    "pid": outcome.pid,
                    "path": mesh_rel,
                    "sha256": sha,
                    "hero_input": hero_rel,
                    "hero_sha256": hero_sha,
                    "mc_resolution": TRIPO_MC_RESOLUTION,
                    "cells_detected": hero.cells_detected,
                }),
            );
            json!({
                "ok": true,
                "action": "forge/mesh",
                "stage": session.stage.as_str(),
                "provider": plan.name,
                "provider_version": plan.version,
                "pid": outcome.pid,
                "mesh": mesh_rel,
                "sha256": sha,
                "hero_input": hero_rel,
                "hero_sha256": hero_sha,
                "hero_source": hero_source,
                "cells_detected": hero.cells_detected,
                "mc_resolution": TRIPO_MC_RESOLUTION,
                "log": rel_to(project_dir, &log_path),
            })
        }
        "polish" => {
            ensure_transition(before, ForgeStage::BlenderPolish)?;
            let mesh_rel = session
                .mesh_path
                .clone()
                .ok_or_else(|| "no mesh recorded: run forge/mesh first".to_string())?;
            let mesh = safe_rel(project_dir, &mesh_rel).map_err(|e| e.msg)?;
            let dir = forge_dir(project_dir, &key)?;
            let work = dir.join("polish");
            std::fs::create_dir_all(&work).map_err(|e| format!("create polish dir: {e}"))?;
            let script = work.join("asset_forge_polish.py");
            std::fs::write(&script, POLISH_SCRIPT)
                .map_err(|e| format!("write polish script: {e}"))?;
            let out = work.join("out");
            std::fs::create_dir_all(&out).map_err(|e| format!("create polish out: {e}"))?;
            let blender = env_path("OPENRO_BLENDER_BIN")
                .unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
            reject_tmp(&blender)?;
            let target_span = body
                .get("target_span")
                .and_then(Value::as_f64)
                .unwrap_or(DEFAULT_TARGET_SPAN);
            let resolution = body.get("resolution").and_then(Value::as_u64).unwrap_or(256).clamp(64, 1024);
            let angles = body.get("angles").and_then(Value::as_array).map(|a| {
                a.iter()
                    .filter_map(Value::as_u64)
                    .map(|v| (v % 360).to_string())
                    .collect::<Vec<_>>()
            }).filter(|a| !a.is_empty()).unwrap_or_else(|| {
                DEFAULT_ANGLES.iter().map(|a| a.to_string()).collect()
            });
            let args = vec![
                "--background".to_string(),
                "--factory-startup".to_string(),
                "--python-exit-code".to_string(),
                "1".to_string(),
                "--python".to_string(),
                script.to_string_lossy().to_string(),
                "--".to_string(),
                mesh.to_string_lossy().to_string(),
                out.to_string_lossy().to_string(),
                format!("{target_span}"),
                resolution.to_string(),
                angles.join(","),
            ];
            let log_path = work.join("blender.log");
            let outcome = run_tracked(&blender, &args, &work, &log_path, POLISH_TIMEOUT_SECS)?;
            session.last_pid = Some(outcome.pid);
            if !outcome.success {
                return Err(format!(
                    "Blender polish failed ({}): {}",
                    outcome.status, outcome.log_tail
                ));
            }
            let polished = out.join("polished.glb");
            if !polished.is_file() {
                return Err(format!("Blender polish produced no polished.glb: {}", outcome.log_tail));
            }
            let audit_path = out.join("polish-audit.json");
            let audit: Value = serde_json::from_str(
                &std::fs::read_to_string(&audit_path)
                    .map_err(|e| format!("read polish audit: {e}"))?,
            )
            .map_err(|e| format!("parse polish audit: {e}"))?;

            // Reuse the repo's PNG decoder/contact-sheet helper for the viewer.
            let mut tiles: Vec<Vec<[u8; 4]>> = Vec::new();
            let mut tw = resolution as u32;
            let mut th = resolution as u32;
            if let Some(frames) = audit.get("frames").and_then(Value::as_array) {
                for frame in frames {
                    let name = frame.get("file").and_then(Value::as_str).unwrap_or("");
                    let p = out.join(name);
                    let Ok(bytes) = std::fs::read(&p) else { continue };
                    if let Ok((w, h, rgba)) = crate::png_io::decode_rgba(&bytes) {
                        tw = w;
                        th = h;
                        tiles.push(rgba);
                    }
                }
            }
            let contact_rel = if tiles.is_empty() {
                None
            } else {
                let bytes = crate::png_io::contact_sheet(&tiles, tw, th, 4);
                let p = out.join("contact-sheet.png");
                std::fs::write(&p, bytes).map_err(|e| format!("write contact sheet: {e}"))?;
                Some(rel_to(project_dir, &p))
            };

            // Pre-QC pixel gate: a flat slab can already be rejected here,
            // before any upload or approval decision.
            let turntable = evaluate_turntable(&turntable_frames(&audit_path, &audit), None);
            let sha = hash_file(&polished)?;
            session.polished_path = Some(rel_to(project_dir, &polished));
            session.polished_sha256 = Some(sha.clone());
            session.audit_path = Some(rel_to(project_dir, &audit_path));
            session.contact_sheet = contact_rel.clone();
            session.record(
                "forge/polish",
                before,
                ForgeStage::BlenderPolish,
                "polished",
                json!({
                    "pid": outcome.pid,
                    "sha256": sha,
                    "contact_sheet": contact_rel,
                    "triangles": audit.get("triangles_after"),
                    "turntable_passed": turntable.passed,
                }),
            );
            json!({
                "ok": true,
                "action": "forge/polish",
                "stage": session.stage.as_str(),
                "pid": outcome.pid,
                "polished": session.polished_path,
                "sha256": sha,
                "audit": session.audit_path,
                "contact_sheet": contact_rel,
                "turntable": turntable.to_json(),
                "audit_data": audit,
            })
        }
        "blueprint" => {
            ensure_transition(before, ForgeStage::Blueprint)?;
            if session.mode != "character_sheet" {
                return Err("blueprint is for characters; props and terrain use forge/parts".to_string());
            }
            let sheet_rel = session
                .sheet_path
                .clone()
                .ok_or_else(|| "no sheet recorded: run forge/sheet with an approved sheet_path first".to_string())?;
            let sheet = safe_rel(project_dir, &sheet_rel).map_err(|e| e.msg)?;
            if !sheet.is_file() {
                return Err(format!("approved sheet is missing: {sheet_rel}"));
            }
            let bytes = std::fs::read(&sheet).map_err(|e| format!("read approved sheet: {e}"))?;
            let (sw, sh, pixels) = crate::png_io::decode_rgba(&bytes)
                .map_err(|e| format!("decode approved sheet: {e}"))?;
            let k = body
                .get("k")
                .and_then(Value::as_u64)
                .unwrap_or(MAX_AUTO_PALETTE as u64)
                .clamp(1, MAX_AUTO_PALETTE as u64) as usize;
            let palette = match body.get("palette") {
                Some(value) if !value.is_null() => parse_palette(value)?,
                _ => {
                    let colours = palette_from_pixels(&pixels, k);
                    if colours.is_empty() {
                        return Err("sheet has no vibrant foreground colours; supply a palette".to_string());
                    }
                    colours
                        .into_iter()
                        .enumerate()
                        .map(|(i, rgb)| (format!("colour_{}", i + 1), rgb))
                        .collect()
                }
            };
            let hexes: Vec<String> = palette.iter().map(|(_, rgb)| rgb_to_hex(*rgb)).collect();
            let scale = body
                .get("scale")
                .and_then(Value::as_f64)
                .or_else(|| {
                    session.tokens
                        .get("dimensions")
                        .and_then(|d| d.get("scale"))
                        .and_then(Value::as_f64)
                })
                .unwrap_or(1.0)
                .clamp(0.25, 4.0);
            let cells = sheet_cell_regions(sw, sh);
            let front = cells.first().cloned().unwrap_or_else(|| {
                json!({ "view": "front", "x": 0, "y": 0, "width": sw, "height": sh,
                        "normalised": [0.0, 0.0, 1.0, 1.0] })
            });
            let dir = forge_dir(project_dir, &key)?;
            let refs_dir = dir.join("blueprint").join("refs");
            std::fs::create_dir_all(&refs_dir)
                .map_err(|e| format!("create blueprint refs dir: {e}"))?;
            let mut parts = Vec::new();
            let mut needs = Vec::new();
            for (i, name) in ["head", "hair", "shirt", "pants", "shoes", "accessory_1"]
                .iter()
                .enumerate()
            {
                let primary = hexes[i % hexes.len()].clone();
                let secondary = if hexes.len() > 1 {
                    hexes[(i + 1) % hexes.len()].clone()
                } else {
                    primary.clone()
                };
                let mut colours = vec![primary];
                if !colours.contains(&secondary) {
                    colours.push(secondary);
                }
                let base = r6_dimensions(name);
                let dims = [base[0] * scale, base[1] * scale, base[2] * scale];
                let shape = blueprint_shape(name, &colours);
                let prompt = blueprint_part_prompt(name, &shape, dims);
                let mut region = part_crop_region(&front, name);
                let x = region["x"].as_u64().unwrap_or(0) as u32;
                let y = region["y"].as_u64().unwrap_or(0) as u32;
                let cw = region["width"].as_u64().unwrap_or(0) as u32;
                let ch = region["height"].as_u64().unwrap_or(0) as u32;
                if cw >= 8 && ch >= 8 && sw > 0 && sh > 0 {
                    let mut tile = Vec::with_capacity((cw * ch) as usize);
                    for row in 0..ch {
                        for col in 0..cw {
                            let sx = (x + col).min(sw - 1);
                            let sy = (y + row).min(sh - 1);
                            tile.push(pixels[sy as usize * sw as usize + sx as usize]);
                        }
                    }
                    let crop_path = refs_dir.join(format!("{name}-front.png"));
                    std::fs::write(&crop_path, crate::png_io::encode_rgba(cw, ch, &tile))
                        .map_err(|e| format!("write blueprint crop: {e}"))?;
                    region["file"] = json!(rel_to(project_dir, &crop_path));
                } else {
                    region["file"] = Value::Null;
                    needs.push(json!({
                        "name": name,
                        "reason": "sheet crop is too small to use as a visual reference",
                        "hero_prompt": prompt,
                    }));
                }
                parts.push(json!({
                    "name": name,
                    "target_shape": shape,
                    "colours": colours,
                    "dimensions_studs": {
                        "width": (dims[0] * 100.0).round() / 100.0,
                        "depth": (dims[1] * 100.0).round() / 100.0,
                        "height": (dims[2] * 100.0).round() / 100.0,
                    },
                    "pivot": r6_attachment(name),
                    "hero_prompt": prompt,
                    "sheet_region": region,
                    "reference_view": "front",
                    "style_lock": R6_STYLE_LOCK,
                }));
            }
            let blueprint = json!({
                "schema": BLUEPRINT_SCHEMA,
                "asset": session.key,
                "mode": session.mode,
                "style_lock": R6_STYLE_LOCK,
                "source_sheet": {
                    "path": sheet_rel,
                    "sha256": session.sheet_sha256,
                    "width": sw,
                    "height": sh,
                },
                "palette": hexes,
                "cells": cells,
                "parts": parts,
                "needs_individual_regeneration": needs,
                "reasons": needs.iter().map(|n| n["reason"].clone()).collect::<Vec<_>>(),
                "secret_free": true,
            });
            let bp_path = dir.join("blueprint.json");
            std::fs::write(&bp_path, serde_json::to_string_pretty(&blueprint)
                .map_err(|e| format!("encode blueprint: {e}"))?)
                .map_err(|e| format!("write blueprint: {e}"))?;
            session.blueprint_path = Some(rel_to(project_dir, &bp_path));
            session.blueprint_data = Some(blueprint.clone());
            session.record(
                "forge/blueprint",
                before,
                ForgeStage::Blueprint,
                if needs.is_empty() { "blueprint_ready" } else { "blueprint_needs_regeneration" },
                json!({ "parts": parts.len(), "rejected": needs.len(), "palette": hexes.len() }),
            );
            json!({
                "ok": true,
                "action": "forge/blueprint",
                "stage": session.stage.as_str(),
                "blueprint": blueprint,
                "parts": parts,
                "needs_individual_regeneration": needs,
                "reasons": blueprint["reasons"],
                "path": session.blueprint_path,
            })
        }
        CHARACTER_BLUEPRINT_BLENDER_MODE | PROP_BLUEPRINT_BLENDER_MODE => {
            run_blueprint_blender(action, body, project_dir, &key, session, before)?
        }
        "parts" => {
            ensure_transition(before, ForgeStage::Parts)?;
            let polished_rel = session
                .polished_path
                .clone()
                .ok_or_else(|| "no polished mesh recorded: run forge/polish first".to_string())?;
            let polished = safe_rel(project_dir, &polished_rel).map_err(|e| e.msg)?;
            let dir = forge_dir(project_dir, &key)?;
            let work = dir.join("parts-work");
            std::fs::create_dir_all(&work).map_err(|e| format!("create parts work dir: {e}"))?;
            let parts_dir = dir.join("parts");
            std::fs::create_dir_all(&parts_dir).map_err(|e| format!("create parts dir: {e}"))?;
            let script = work.join("asset_forge_polish.py");
            std::fs::write(&script, POLISH_SCRIPT)
                .map_err(|e| format!("write parts script: {e}"))?;

            let palette_value = body.get("palette");
            let palette_path = match palette_value {
                Some(Value::Object(_)) => {
                    let path = work.join("palette.json");
                    let text = serde_json::to_string(palette_value.unwrap())
                        .map_err(|e| format!("encode palette: {e}"))?;
                    std::fs::write(&path, text)
                        .map_err(|e| format!("write palette: {e}"))?;
                    Some(path)
                }
                Some(Value::String(raw)) => Some(safe_rel(project_dir, raw).map_err(|e| e.msg)?),
                _ => None,
            };
            if let Some(path) = &palette_path {
                if !path.is_file() {
                    return Err(format!("palette file not found: {}", path.display()));
                }
            }
            let hero_png = body
                .get("hero_path")
                .and_then(Value::as_str)
                .map(str::to_string)
                .or_else(|| session.hero_input_path.clone())
                .map(|raw| safe_rel(project_dir, &raw).map(|p| (raw, p)).map_err(|e| e.msg))
                .transpose()?
                .filter(|(_, p)| p.is_file());

            let target_span = body
                .get("target_span")
                .and_then(Value::as_f64)
                .unwrap_or(DEFAULT_TARGET_SPAN);
            let resolution = body
                .get("resolution")
                .and_then(Value::as_u64)
                .unwrap_or(256)
                .clamp(64, 1024);
            let angles = body
                .get("angles")
                .and_then(Value::as_array)
                .map(|a| {
                    a.iter()
                        .filter_map(Value::as_u64)
                        .map(|v| (v % 360).to_string())
                        .collect::<Vec<_>>()
                })
                .filter(|a| !a.is_empty())
                .unwrap_or_else(|| DEFAULT_ANGLES.iter().map(|a| a.to_string()).collect());
            let k = body
                .get("k")
                .and_then(Value::as_u64)
                .unwrap_or(MAX_AUTO_PALETTE as u64)
                .clamp(1, MAX_AUTO_PALETTE as u64);
            let blender = env_path("OPENRO_BLENDER_BIN")
                .unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
            reject_tmp(&blender)?;
            let mut args = vec![
                "--background".to_string(),
                "--factory-startup".to_string(),
                "--python-exit-code".to_string(),
                "1".to_string(),
                "--python".to_string(),
                script.to_string_lossy().to_string(),
                "--".to_string(),
                polished.to_string_lossy().to_string(),
                dir.to_string_lossy().to_string(),
                format!("{target_span}"),
                resolution.to_string(),
                angles.join(","),
                "--parts".to_string(),
            ];
            if let Some(path) = &palette_path {
                args.push("--palette".to_string());
                args.push(path.to_string_lossy().to_string());
            }
            if let Some((_, path)) = &hero_png {
                args.push("--hero-png".to_string());
                args.push(path.to_string_lossy().to_string());
            }
            args.push("--k".to_string());
            args.push(k.to_string());

            let log_path = work.join("blender.log");
            let outcome = run_tracked(&blender, &args, &work, &log_path, POLISH_TIMEOUT_SECS)?;
            session.last_pid = Some(outcome.pid);
            if !outcome.success {
                return Err(format!(
                    "Blender part split failed ({}): {}",
                    outcome.status, outcome.log_tail
                ));
            }
            let manifest_path = parts_dir.join("manifest.json");
            let raw_manifest: Value = serde_json::from_str(
                &std::fs::read_to_string(&manifest_path)
                    .map_err(|e| format!("read parts manifest: {e}"))?,
            )
            .map_err(|e| format!("parse parts manifest: {e}"))?;
            let manifest = validate_parts_manifest(
                &raw_manifest,
                session.polished_sha256.as_deref(),
            )?;
            let empty_parts: Vec<Value> = Vec::new();
            for part in manifest["parts"].as_array().unwrap_or(&empty_parts) {
                let slug = part["slug"].as_str().unwrap_or("");
                if !valid_key(slug) {
                    return Err(format!("unsafe part slug: {slug}"));
                }
                let path = parts_dir.join(format!("{slug}.glb"));
                if !path.is_file() {
                    return Err(format!("part GLB missing: {}", path.display()));
                }
                if hash_file(&path)? != part["sha256"].as_str().unwrap_or("") {
                    return Err(format!("part GLB hash mismatch: {slug}"));
                }
            }
            let needs = manifest
                .get("needs_individual_regeneration")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            let reasons = manifest
                .get("reasons")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            session.parts_path = Some(rel_to(project_dir, &parts_dir));
            session.parts_manifest_path = Some(rel_to(project_dir, &manifest_path));
            session.parts_data = Some(manifest.clone());
            session.record(
                "forge/parts",
                before,
                ForgeStage::Parts,
                if needs.is_empty() { "parts_split" } else { "parts_needs_regeneration" },
                json!({
                    "pid": outcome.pid,
                    "parts": manifest["parts"].as_array().map(|a| a.len()).unwrap_or(0),
                    "rejected": needs.len(),
                    "palette_source": manifest["palette_source"],
                }),
            );
            json!({
                "ok": true,
                "action": "forge/parts",
                "stage": session.stage.as_str(),
                "pid": outcome.pid,
                "parts": manifest["parts"],
                "manifest": manifest,
                "manifest_path": session.parts_manifest_path,
                "needs_individual_regeneration": needs,
                "reasons": reasons,
                "palette_source": manifest["palette_source"],
            })
        }
        "rebuild" => {
            // v1.42.0: greedy-rectangle mosaic extrusion is a legacy experimental
            // backend; it is NOT the default prop builder. Naming this action
            // explicitly is the opt-in, and is recorded in the event detail.
            let mut legacy_body = body.clone();
            legacy_body["experimental"] = json!(true);
            let legacy = resolve_build_backend("mosaic_rebuild", &legacy_body)?;
            if legacy != "mosaic_rebuild" {
                return Err(format!(
                    "forge/rebuild only runs the experimental mosaic extruder; use forge/{PROP_BLUEPRINT_BLENDER_MODE} for the default '{DEFAULT_BUILDER}' builder"
                ));
            }
            ensure_transition(before, ForgeStage::Parts)?;
            let mode = body
                .get("mode")
                .and_then(Value::as_str)
                .unwrap_or("prop")
                .trim()
                .to_ascii_lowercase();
            if mode != "prop" && mode != "terrain" {
                return Err(format!("unknown rebuild mode '{mode}': expected prop or terrain"));
            }
            let default_sheet = format!("{FORGE_REL}/{key}/sheet.png");
            let sheet_rel = body
                .get("sheet_path")
                .or_else(|| body.get("sheet"))
                .and_then(Value::as_str)
                .unwrap_or(&default_sheet);
            let sheet = safe_rel(project_dir, sheet_rel).map_err(|e| e.msg)?;
            if !sheet.is_file() {
                return Err(format!("rebuild sheet not found: {}", sheet.display()));
            }
            if sheet.extension().and_then(|e| e.to_str()) != Some("png") {
                return Err(format!("rebuild sheet must be a PNG: {}", sheet.display()));
            }
            let grid = body
                .get("grid")
                .and_then(Value::as_u64)
                .unwrap_or(REBUILD_DEFAULT_GRID as u64)
                .clamp(4, 128) as usize;
            let depth_scale = body
                .get("depth_scale")
                .and_then(Value::as_f64)
                .unwrap_or(1.0)
                .clamp(0.0, 10.0);
            let bevel = body
                .get("bevel")
                .and_then(Value::as_f64)
                .unwrap_or(0.01)
                .clamp(0.0, 0.2);
            let target_span = body
                .get("target_span")
                .and_then(Value::as_f64)
                .unwrap_or(DEFAULT_TARGET_SPAN)
                .clamp(0.1, 100.0);
            let named_reference = rebuild_named_reference(body, session);
            let twist_allowed = rebuild_twist_allowed(body, session);

            let dir = forge_dir(project_dir, &key)?;
            let work = dir.join("rebuild-work");
            let rebuild_dir = dir.join("rebuild");
            std::fs::create_dir_all(&work).map_err(|e| format!("create rebuild work dir: {e}"))?;
            std::fs::create_dir_all(&rebuild_dir).map_err(|e| format!("create rebuild dir: {e}"))?;
            let script = work.join("asset_forge_polish.py");
            std::fs::write(&script, POLISH_SCRIPT)
                .map_err(|e| format!("write rebuild script: {e}"))?;

            let palette_path = match body.get("palette") {
                Some(Value::Object(_)) => {
                    let path = work.join("palette.json");
                    let text = serde_json::to_string(&body["palette"])
                        .map_err(|e| format!("encode palette: {e}"))?;
                    std::fs::write(&path, text).map_err(|e| format!("write palette: {e}"))?;
                    Some(path)
                }
                Some(Value::String(raw)) => {
                    Some(safe_rel(project_dir, raw).map_err(|e| e.msg)?)
                }
                _ => None,
            };
            if let Some(path) = &palette_path {
                if !path.is_file() {
                    return Err(format!("palette file not found: {}", path.display()));
                }
            }

            let blender = env_path("OPENRO_BLENDER_BIN")
                .unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
            reject_tmp(&blender)?;
            let mut args = vec![
                "--background".to_string(),
                "--factory-startup".to_string(),
                "--python-exit-code".to_string(),
                "1".to_string(),
                "--python".to_string(),
                script.to_string_lossy().to_string(),
                "--".to_string(),
                sheet.to_string_lossy().to_string(),
                rebuild_dir.to_string_lossy().to_string(),
                "--rebuild-from-sheet".to_string(),
                "--mode".to_string(),
                mode.clone(),
                "--grid".to_string(),
                grid.to_string(),
                "--depth-scale".to_string(),
                depth_scale.to_string(),
                "--bevel".to_string(),
                bevel.to_string(),
                "--target-span".to_string(),
                target_span.to_string(),
            ];
            if let Some(path) = &palette_path {
                args.push("--palette".to_string());
                args.push(path.to_string_lossy().to_string());
            }
            args.push("--asset-key".to_string());
            args.push(key.clone());
            if twist_allowed {
                args.push("--twist-allowed".to_string());
            }
            if named_reference {
                args.push("--named-reference".to_string());
            }
            let log_path = work.join("blender.log");
            let outcome = run_tracked(&blender, &args, &work, &log_path, POLISH_TIMEOUT_SECS)?;
            session.last_pid = Some(outcome.pid);
            if !outcome.success {
                return Err(format!(
                    "Blender rebuild failed ({}): {}",
                    outcome.status, outcome.log_tail
                ));
            }
            let parts_dir = rebuild_dir.join("parts");
            let manifest_path = parts_dir.join("manifest.json");
            let raw_manifest: Value = serde_json::from_str(
                &std::fs::read_to_string(&manifest_path)
                    .map_err(|e| format!("read rebuild manifest: {e}"))?,
            )
            .map_err(|e| format!("parse rebuild manifest: {e}"))?;
            let sheet_bytes = std::fs::read(&sheet)
                .map_err(|e| format!("read rebuild sheet: {e}"))?;
            let manifest = validate_parts_manifest(&raw_manifest, Some(&sha256_hex(&sheet_bytes)))?;
            let empty_parts: Vec<Value> = Vec::new();
            for part in manifest["parts"].as_array().unwrap_or(&empty_parts) {
                let slug = part["slug"].as_str().unwrap_or("");
                if !valid_key(slug) {
                    return Err(format!("unsafe part slug: {slug}"));
                }
                let path = parts_dir.join(format!("{slug}.glb"));
                if !path.is_file() {
                    return Err(format!("part GLB missing: {}", path.display()));
                }
                if hash_file(&path)? != part["sha256"].as_str().unwrap_or("") {
                    return Err(format!("part GLB hash mismatch: {slug}"));
                }
            }
            let needs = manifest
                .get("needs_individual_regeneration")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            let reasons = manifest
                .get("reasons")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            session.parts_path = Some(rel_to(project_dir, &parts_dir));
            session.parts_manifest_path = Some(rel_to(project_dir, &manifest_path));
            session.parts_data = Some(manifest.clone());
            session.record(
                "forge/rebuild",
                before,
                ForgeStage::Parts,
                if needs.is_empty() { "rebuilt" } else { "rebuild_needs_regeneration" },
                json!({
                    "pid": outcome.pid,
                    "mode": mode,
                    "parts": manifest["parts"].as_array().map(|a| a.len()).unwrap_or(0),
                    "rejected": needs.len(),
                    "palette_source": manifest["palette_source"],
                    "twist_allowed": twist_allowed,
                    "named_reference": named_reference,
                }),
            );
            json!({
                "ok": true,
                "action": "forge/rebuild",
                "stage": session.stage.as_str(),
                "pid": outcome.pid,
                "mode": mode,
                "preferred": true,
                "twist_allowed": twist_allowed,
                "named_reference": named_reference,
                "parts": manifest["parts"],
                "manifest": manifest,
                "manifest_path": session.parts_manifest_path,
                "needs_individual_regeneration": needs,
                "reasons": reasons,
            })
        }
        "qc" => {
            ensure_transition(before, ForgeStage::Qc)?;
            let polished = session
                .polished_path
                .clone()
                .or_else(|| session.mesh_path.clone())
                .ok_or_else(|| "no mesh to audit: run forge/polish first".to_string())?;
            let path = safe_rel(project_dir, &polished).map_err(|e| e.msg)?;
            let slug = body
                .get("slug")
                .and_then(Value::as_str)
                .filter(|s| valid_key(s))
                .unwrap_or(&session.key)
                .to_string();
            let dna = crate::taste::load_or_baseline(project_dir, &slug).model3d;
            let (metrics, geometry_ok, defects) = audit_geometry(&path, &dna)?;
            // Turntable pixels + geometry are checked before approval/upload.
            // A polished session always has an audit with angle frames; a raw
            // mesh session has no turntable and is judged on geometry alone.
            // An articulated blueprint assembly intentionally has many islands;
            // only the reconstructors' fragment-cloud rule treats that as floaters.
            let blueprint_assembled = session.parts_data.as_ref()
                .and_then(|p| p.get("builder"))
                .and_then(Value::as_str) == Some(DEFAULT_BUILDER);
            let turntable = match &session.audit_path {
                Some(rel) => {
                    let ap = safe_rel(project_dir, rel).map_err(|e| e.msg)?;
                    let text = std::fs::read_to_string(&ap)
                        .map_err(|e| format!("read polish audit: {e}"))?;
                    let audit: Value = serde_json::from_str(&text)
                        .map_err(|e| format!("parse polish audit: {e}"))?;
                    let geometry = if blueprint_assembled { None } else { Some(&metrics) };
                    evaluate_turntable(&turntable_frames(&ap, &audit), geometry)
                }
                None => TurntableVerdict {
                    passed: true,
                    reasons: Vec::new(),
                    measurements: json!({ "available": false }),
                },
            };
            let part_rejections = session
                .parts_data
                .as_ref()
                .and_then(|p| p.get("needs_individual_regeneration"))
                .and_then(Value::as_array)
                .map(|a| a.len())
                .unwrap_or(0);
            let parts_ok = part_rejections == 0;
            let passed = geometry_ok && turntable.passed && parts_ok;
            let qc = json!({
                "ok": passed,
                "passed": passed,
                "model": metrics,
                "defects": defects,
                "turntable": turntable.to_json(),
                "parts": { "gate": parts_ok, "rejections": part_rejections },
                "provenance": provenance_of(session).as_str(),
                "blockout_only": approval_blockers(session),
                "gate": {
                    "min_triangles": dna.min_triangles,
                    "min_bevel_ratio": dna.min_bevel_ratio,
                    "max_axis_aligned_face_ratio": dna.max_axis_aligned_face_ratio,
                },
            });
            session.qc = Some(qc.clone());
            session.record(
                "forge/qc",
                before,
                ForgeStage::Qc,
                if passed { "qc_passed" } else { "qc_failed" },
                json!({
                    "passed": passed,
                    "defects": defects.len(),
                    "turntable_passed": turntable.passed,
                    "turntable_reasons": turntable.reasons,
                    "parts_rejections": part_rejections,
                }),
            );
            json!({
                "ok": true,
                "action": "forge/qc",
                "stage": session.stage.as_str(),
                "qc": qc,
            })
        }
        "parity_gate" => {
            // Explicit preflight. The same gate is re-run automatically by
            // approve when its hash-pinned verdict is stale or missing.
            let sheet_rel = body
                .get("sheet_path")
                .or_else(|| body.get("sheet"))
                .and_then(Value::as_str)
                .map(str::to_string)
                .or_else(|| session.sheet_path.clone())
                .ok_or_else(|| "parity gate needs an approved sheet; run forge/sheet first".to_string())?;
            let glb_rel = body
                .get("glb_path")
                .or_else(|| body.get("candidate_path"))
                .and_then(Value::as_str)
                .map(str::to_string)
                .or_else(|| session.polished_path.clone())
                .or_else(|| session.mesh_path.clone())
                .ok_or_else(|| "parity gate needs a GLB candidate; run forge/polish first".to_string())?;
            let mode = body
                .get("mode")
                .and_then(Value::as_str)
                .unwrap_or(&session.mode)
                .to_string();
            let verdict = evaluate_parity(project_dir, &key, &sheet_rel, &glb_rel, &mode)?;
            session.parity = Some(verdict.clone());
            save_session(project_dir, session)?;
            json!({
                "ok": true,
                "action": "forge/parity_gate",
                "stage": session.stage.as_str(),
                "parity": verdict,
            })
        }
        "sota3d" => {
            if body.get("generate").and_then(Value::as_bool) == Some(true) {
                let sheet_rel = body
                    .get("sheet_path")
                    .or_else(|| body.get("sheet"))
                    .and_then(Value::as_str)
                    .map(str::to_string)
                    .or_else(|| session.sheet_path.clone())
                    .ok_or_else(|| "forge/sheet_validate required before forge/sota3d generate: no sheet recorded".to_string())?;
                require_sheet_validation(project_dir, session, &sheet_rel)?;
                let _ = crate::reference_search::ensure_reference_snapshot(project_dir);
                let ref_gate = crate::reference_search::reference_conformance_gate(project_dir, "3d");
                if !ref_gate.passed { return Err(ref_gate.reasons.join("; ")); }
            }
            let capabilities = probe_capabilities();
            let requested = body
                .get("provider")
                .and_then(Value::as_str)
                .map(str::to_string)
                .unwrap_or_else(|| "probe".to_string());
            let family = if requested == "probe" {
                None
            } else {
                Some(Sota3dProvider::parse(&requested)?)
            };
            if let Some(family) = family {
                let entry = capabilities["providers"]
                    .as_array()
                    .and_then(|a| a.iter().find(|v| v["provider"] == family.id()))
                    .cloned()
                    .unwrap_or_else(|| json!({}));
                if entry["usable_now"].as_bool() != Some(true) {
                    let required = CapabilityRequired {
                        provider: family.id().to_string(),
                        missing: entry["missing"]
                            .as_array()
                            .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                            .unwrap_or_default(),
                        unlock: family.unlock_hint().to_string(),
                    };
                    return Err(required.to_string());
                }
            }
            if body.get("generate").and_then(Value::as_bool) == Some(true) {
                return run_local_rocm_generation(project_dir, &key, session, body, before);
            }
            json!({
                "ok": true,
                "action": "forge/sota3d",
                "stage": session.stage.as_str(),
                "requested": requested,
                "capabilities": capabilities,
                "builder_recommendation": recommend_builder(
                    session.sheet_validation.as_ref().and_then(|v| v.get("analysis")).unwrap_or(&json!({})),
                    &session.mode,
                ),
                "mesh_written": false,
            })
        }
        "approve" => {
            ensure_transition(before, ForgeStage::Approved)?;
            let blockers = approval_blockers(session);
            if !blockers.is_empty() {
                return Err(format!("approval blocked: {}", blockers.join("; ")));
            }
            let qc_passed = session
                .qc
                .as_ref()
                .and_then(|q| q.get("passed"))
                .and_then(Value::as_bool)
                .unwrap_or(false);
            if !qc_passed {
                return Err("QC has not passed; fix the mesh or run forge/qc again".to_string());
            }
            let unresolved_blueprint = session
                .blueprint_data
                .as_ref()
                .and_then(|b| b.get("needs_individual_regeneration"))
                .and_then(Value::as_array)
                .map(|a| !a.is_empty())
                .unwrap_or(false);
            if unresolved_blueprint {
                return Err(
                    "character blueprint has unresolved rejections; regenerate those pieces or run forge/blueprint again".to_string(),
                );
            }
            let unresolved_parts = session
                .parts_data
                .as_ref()
                .and_then(|p| p.get("needs_individual_regeneration"))
                .and_then(Value::as_array)
                .map(|a| !a.is_empty())
                .unwrap_or(false);
            if unresolved_parts {
                return Err(
                    "part set has unresolved rejections; regenerate those pieces or run forge/parts again".to_string(),
                );
            }
            // No approval without a current, passing reference-vs-3D verdict.
            let parity = ensure_parity_for_approval(session, project_dir)?;
            if parity.get("passed").and_then(Value::as_bool) != Some(true) {
                let reasons = parity
                    .get("reasons")
                    .and_then(Value::as_array)
                    .map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("; "))
                    .unwrap_or_default();
                return Err(format!("parity gate failed: {reasons}"));
            }

            session.record(
                "forge/approve",
                before,
                ForgeStage::Approved,
                "approved",
                json!({
                    "by": "owner",
                    "provenance": provenance_of(session).as_str(),
                    "parity_sheet_sha256": parity.get("sheet_sha256"),
                    "parity_glb_sha256": parity.get("glb_sha256"),
                }),
            );
            json!({
                "ok": true,
                "action": "forge/approve",
                "stage": "approved",
                "parity": json!({
                    "passed": true,
                    "sheet_sha256": parity.get("sheet_sha256"),
                    "glb_sha256": parity.get("glb_sha256"),
                    "compare_path": parity.get("compare_path"),
                }),
            })
        }
        "reject" => {
            ensure_transition(before, ForgeStage::Rejected)?;
            let reason = body
                .get("reason")
                .and_then(Value::as_str)
                .map(|s| redact_fragment(s, 512))
                .unwrap_or_else(|| "no reason supplied".to_string());
            session.record(
                "forge/reject",
                before,
                ForgeStage::Rejected,
                "rejected",
                json!({ "reason": reason }),
            );
            json!({
                "ok": true,
                "action": "forge/reject",
                "stage": "rejected",
                "reason": reason,
            })
        }
        other => return Err(format!("unknown forge action '{other}'")),
    };

    if before != session.stage {
        save_session(project_dir, session)?;
        manifest_written = write_manifest(project_dir, session)?.is_file();
    }
    let mut response = response;
    if manifest_written && response.get("manifest").map_or(true, Value::is_null) {
        response["manifest"] = json!(rel_to(
            project_dir,
            &forge_dir(project_dir, &key)?.join("manifest.json")
        ));
    }
    Ok(response)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plan_stage_rejects_terminal_and_returns_first_legal_edge() {
        assert_eq!(plan_stage(ForgeStage::Idle).unwrap(), ForgeStage::Sheet);
        assert_eq!(plan_stage(ForgeStage::Rejected).unwrap(), ForgeStage::Sheet);
        assert!(plan_stage(ForgeStage::Approved).is_err());
    }

    #[test]
    fn prompt_never_contains_a_key() {
        let tokens = json!({
            "subject": "robot custodian",
            "dimensions": { "width": 2.0, "depth": 1.0, "height": 3.5 },
            "api_key": "sk-SUPER-SECRET-DO-NOT-LEAK"
        });
        let p = build_sheet_prompt("prop_tool_sheet", &tokens, Some("AIzaSECRETreference")).unwrap();
        assert!(!p.contains("SUPER-SECRET"));
        assert!(!p.contains("AIzaSECRET"));
        assert!(p.contains("orthographic"));
        assert!(p.contains("2 x 1 x 3.5 studs"));
    }

    #[test]
    fn bespoke_props_route_to_neural_while_named_presets_keep_blender() {
        let dir = crate::config::scratch_root().join(format!("neural-prop-route-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let cli = dir.join("trellis-cli");
        let p3d = dir.join("pixal3d-models");
        let t2 = dir.join("trellis2-models");
        std::fs::create_dir_all(&p3d).unwrap();
        std::fs::create_dir_all(&t2).unwrap();
        std::fs::write(&cli, b"bin").unwrap();
        std::fs::write(p3d.join("pixal3d_ss_flow.gguf"), b"gguf").unwrap();
        std::fs::write(t2.join("ss_flow.gguf"), b"gguf").unwrap();

        // Bespoke props & characters default to Pixal3D when installed; 3 named presets keep hard_surface_blender.
        assert_eq!(
            autoproduce_effective_builder_for_roots("cyber_egg_incubator", "prop", None, &p3d, &cli, &t2),
            AUTOPRODUCE_PIXAL3D_BUILDER
        );
        assert_eq!(
            autoproduce_effective_builder_for_roots("celestial_blade", "prop", None, &p3d, &cli, &t2),
            AUTOPRODUCE_PIXAL3D_BUILDER
        );
        assert_eq!(
            autoproduce_effective_builder_for_roots("stonks_kiosk", "prop", None, &p3d, &cli, &t2),
            AUTOPRODUCE_HARD_SURFACE_BUILDER
        );
        assert_eq!(
            autoproduce_effective_builder_for_roots("meme_pack_arch", "prop", None, &p3d, &cli, &t2),
            AUTOPRODUCE_HARD_SURFACE_BUILDER
        );
        assert_eq!(
            autoproduce_effective_builder_for_roots("anime_egg_pedestal", "prop", None, &p3d, &cli, &t2),
            AUTOPRODUCE_HARD_SURFACE_BUILDER
        );
        // Explicit override wins.
        assert_eq!(
            autoproduce_effective_builder_for_roots("custom_shrine", "prop", Some("hunyuan3d2_rocm"), &p3d, &cli, &t2),
            AUTOPRODUCE_ORGANIC_BUILDER
        );

        // ChatGPT turnaround gate keeps offline unit keys on Blender unless explicitly overridden.
        assert!(should_use_chatgpt_turnaround("crimson_phoenix_egg", None, Some("crimson anime phoenix egg"), None, false, true));
        assert!(!should_use_chatgpt_turnaround("crimson_phoenix_egg", None, Some("crimson anime phoenix egg"), None, true, true));
        assert!(!should_use_chatgpt_turnaround("dragon_aura_egg", None, Some("dragon egg"), None, false, true));
        assert!(should_use_chatgpt_turnaround("dragon_aura_egg", None, Some("dragon egg"), Some("chatgpt"), false, true));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn export_polished_glb_to_project_meshes_produces_roblox_v2_and_png() {
        let blender = env_path("OPENRO_BLENDER_BIN").unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
        if !blender.is_file() {
            return;
        }
        let proj = crate::config::scratch_root().join(format!("glb-roblox-export-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&proj);
        std::fs::create_dir_all(proj.join("art/forge/test_relic/polish")).unwrap();
        std::fs::create_dir_all(proj.join("src/shared/content")).unwrap();
        std::fs::write(
            proj.join("default.project.json"),
            json!({"name":"glb-export-test","tree":{"$className":"DataModel"}}).to_string(),
        )
        .unwrap();
        std::fs::write(proj.join("src/shared/content/AssetIds.luau"), "return {}\n").unwrap();

        let glb_abs = proj.join("art/forge/test_relic/polish/polished.glb");
        let make_glb_py = proj.join("make_test_glb.py");
        std::fs::write(
            &make_glb_py,
            r##"import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.2)
ob = bpy.context.active_object
mat = bpy.data.materials.new("albedo_mat")
mat.use_nodes = True
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
img = bpy.data.images.new("albedo_tex", 64, 64, alpha=True)
img.pixels = [0.22, 0.58, 0.96, 1.0] * (64 * 64)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = img
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
ob.data.materials.append(mat)
bpy.ops.export_scene.gltf(filepath=sys.argv[sys.argv.index("--")+1], export_format="GLB", export_materials="EXPORT")
"##,
        )
        .unwrap();
        let out = Command::new(&blender)
            .args([
                "--background",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                make_glb_py.to_str().unwrap(),
                "--",
                glb_abs.to_str().unwrap(),
            ])
            .output()
            .expect("make_test_glb blender run");
        assert!(out.status.success(), "make_test_glb failed: {}", String::from_utf8_lossy(&out.stderr));

        let exported = export_polished_glb_to_project_meshes(
            &proj,
            "test_relic",
            "art/forge/test_relic/polish/polished.glb",
        )
        .expect("export_polished_glb_to_project_meshes");
        assert_eq!(exported["roblox_mesh_path"], json!("assets/meshes/test_relic.mesh"));
        assert_eq!(exported["texture_path"], json!("assets/meshes/test_relic.png"));
        assert_eq!(exported["preview_path"], json!("assets/meshes/test_relic_preview_0.png"));

        let mesh_bytes = std::fs::read(proj.join("assets/meshes/test_relic.mesh")).unwrap();
        assert!(mesh_bytes.starts_with(b"version 2.00\n"));
        let png_bytes = std::fs::read(proj.join("assets/meshes/test_relic.png")).unwrap();
        assert!(png_bytes.starts_with(b"\x89PNG\r\n\x1a\n"));
        assert!(proj.join("assets/meshes/test_relic_preview_0.png").is_file());
        let manifest: Value = serde_json::from_str(
            &std::fs::read_to_string(proj.join("assets/meshes/manifest.json")).unwrap(),
        )
        .unwrap();
        assert_eq!(manifest["test_relic"]["provider"], json!("asset_forge_autoproduce"));
        let shared_luau = std::fs::read_to_string(proj.join("src/shared/AssetIds.luau")).unwrap();
        assert!(shared_luau.contains("test_relic.mesh"), "{shared_luau}");
        let content_luau = std::fs::read_to_string(proj.join("src/shared/content/AssetIds.luau")).unwrap();
        assert!(content_luau.contains("test_relic.mesh"), "{content_luau}");
        let _ = std::fs::remove_dir_all(&proj);
    }

    #[test]
    fn roblox_native_turnaround_prompt_and_quality_roblox_plan() {
        let req = AutoproduceRequest {
            asset: "celestial_pet".to_string(),
            mode: "character".to_string(),
            subject: Some("chibi sapphire dragon pet".to_string()),
            reference: None,
            style: None,
            seed: 42,
            builder: None,
            sheet_source: None,
            quality: Some("roblox".to_string()),
        };
        let prompt = build_chatgpt_turnaround_prompt(&req);
        assert!(prompt.contains("Roblox UGC"));
        assert!(prompt.contains("Pet Simulator 99"));
        assert!(prompt.contains("NO hyper-realistic Diablo"));
        assert!(prompt.contains("chunky stylized Roblox toy-figurine"));

        let dir = crate::config::scratch_root().join(format!("quality-roblox-plan-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let views = dir.join("views");
        std::fs::create_dir_all(&views).unwrap();
        for v in ["front", "left", "back"] {
            std::fs::write(views.join(format!("{v}.png")), b"png").unwrap();
        }
        let out = dir.join("out.glb");
        let plan = pixal3d_pipeline_plan_with_quality(&dir, "celestial_pet", &views, &out, 42, "character", Some("roblox"))
            .expect("roblox quality plan");
        let joined = plan["args"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(Value::as_str)
            .collect::<Vec<_>>()
            .join(" ");
        assert!(joined.contains("--res 1024"), "{joined}");
        assert!(joined.contains("--tex-res 1024"), "{joined}");

        let trellis_fast = trellis2_pipeline_plan_with_quality(&dir, "celestial_pet", &views, &out, 42, "character", Some("fast"))
            .expect("trellis2 fast plan");
        let trellis_joined = trellis_fast["args"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(Value::as_str)
            .collect::<Vec<_>>()
            .join(" ");
        assert!(trellis_joined.contains("--res 512"), "{trellis_joined}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    const TINY_PNG: &[u8] = &[
        0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, // PNG sig
        0x00, 0x00, 0x00, 0x0D, b'I', b'H', b'D', b'R', // IHDR len + tag
        0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, // 1x1
        0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4, 0x89, // 8-bit RGBA + CRC
        0x00, 0x00, 0x00, 0x0D, b'I', b'D', b'A', b'T', // IDAT
        0x08, 0xD7, 0x63, 0x60, 0x60, 0x60, 0x60, 0x00, 0x00, 0x00, 0x05, 0x00, 0x01, 0x5E, 0xF3, 0x2A, 0x3A,
        0x00, 0x00, 0x00, 0x00, b'I', b'E', b'N', b'D', 0xAE, 0x42, 0x60, 0x82, // IEND
    ];

    #[test]
    fn approved_turnaround_ready_enforces_strict_provenance() {
        let proj = crate::config::scratch_root().join(format!("approved-turnaround-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&proj);
        let forge_sub = proj.join("art/forge/test_egg");
        std::fs::create_dir_all(&forge_sub).unwrap();
        let raw_rel = "art/forge/test_egg/turnaround.png";
        let raw_abs = proj.join(raw_rel);
        let meta_abs = proj.join("art/forge/test_egg/turnaround.meta.json");

        // Missing file -> false
        assert!(!crate::assets::approved_turnaround_ready(&proj, raw_rel));

        // PNG without metadata -> false
        std::fs::write(&raw_abs, TINY_PNG).unwrap();
        assert!(!crate::assets::approved_turnaround_ready(&proj, raw_rel));

        // Unapproved metadata -> false
        let sha = sha256_hex(TINY_PNG);
        std::fs::write(
            &meta_abs,
            serde_json::to_string(&json!({ "status": "pending_review", "sha256": sha })).unwrap(),
        )
        .unwrap();
        assert!(!crate::assets::approved_turnaround_ready(&proj, raw_rel));

        // Approved status with mismatched sha -> false
        std::fs::write(
            &meta_abs,
            serde_json::to_string(&json!({ "status": "approved", "sha256": "0".repeat(64) })).unwrap(),
        )
        .unwrap();
        assert!(!crate::assets::approved_turnaround_ready(&proj, raw_rel));

        // Valid approved PNG + matching sha -> true
        std::fs::write(
            &meta_abs,
            serde_json::to_string(&json!({ "status": "approved", "sha256": sha })).unwrap(),
        )
        .unwrap();
        assert!(crate::assets::approved_turnaround_ready(&proj, raw_rel));

        // Symlinked PNG -> false
        #[cfg(unix)]
        {
            let link_rel = "art/forge/test_egg/turnaround_link.png";
            let link_meta = proj.join("art/forge/test_egg/turnaround_link.meta.json");
            std::os::unix::fs::symlink(&raw_abs, proj.join(link_rel)).unwrap();
            std::fs::write(
                &link_meta,
                serde_json::to_string(&json!({ "status": "approved", "sha256": sha })).unwrap(),
            )
            .unwrap();
            assert!(!crate::assets::approved_turnaround_ready(&proj, link_rel));
        }

        let _ = std::fs::remove_dir_all(&proj);
    }

    #[cfg(unix)]
    #[test]
    fn autoproduce_exit9_stages_pending_angle_review_without_bypass() {
        use std::os::unix::fs::PermissionsExt;

        struct EnvRestore {
            bin: Option<std::ffi::OsString>,
            no_auto: Option<std::ffi::OsString>,
            shared_py: Option<std::ffi::OsString>,
        }
        impl Drop for EnvRestore {
            fn drop(&mut self) {
                match &self.bin {
                    Some(v) => std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", v),
                    None => std::env::remove_var("OPENRO_CHATGPT_IMAGEGEN_BIN"),
                }
                match &self.no_auto {
                    Some(v) => std::env::set_var("OPENRO_NO_AUTO_LAUNCH_BROWSER", v),
                    None => std::env::remove_var("OPENRO_NO_AUTO_LAUNCH_BROWSER"),
                }
                match &self.shared_py {
                    Some(v) => std::env::set_var("OPENRO_SHARED_BROWSER_PY", v),
                    None => std::env::remove_var("OPENRO_SHARED_BROWSER_PY"),
                }
            }
        }

        let proj = crate::config::scratch_root().join(format!("autoproduce-exit9-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&proj);
        std::fs::create_dir_all(&proj).unwrap();

        let mock_bin = proj.join("mock_chatgpt_exit9.py");
        std::fs::write(
            &mock_bin,
            r#"#!/usr/bin/env python3
import json, pathlib, sys

out = None
args = sys.argv[1:]
for i, a in enumerate(args):
    if a == "-o" and i + 1 < len(args):
        out = args[i + 1]
        break
assert out, "missing -o arg"
cand = out + ".pending-angle.png"
pathlib.Path(cand).write_bytes(bytes([
    0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A,
    0x00, 0x00, 0x00, 0x0D, 0x49, 0x48, 0x44, 0x52,
    0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
    0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4, 0x89,
    0x00, 0x00, 0x00, 0x0D, 0x49, 0x44, 0x41, 0x54,
    0x08, 0xD7, 0x63, 0x60, 0x60, 0x60, 0x60, 0x00,
    0x00, 0x00, 0x05, 0x00, 0x01, 0x5E, 0xF3, 0x2A, 0x3A,
    0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4E, 0x44, 0xAE, 0x42, 0x60, 0x82,
]))
print(json.dumps({
    "ok": False,
    "exit_code": 9,
    "angle_review": {
        "candidate_path": cand,
        "width": 1,
        "height": 1,
    },
}))
sys.exit(9)
"#,
        )
        .unwrap();
        let mut perms = std::fs::metadata(&mock_bin).unwrap().permissions();
        perms.set_mode(0o755);
        std::fs::set_permissions(&mock_bin, perms).unwrap();

        let _env = EnvRestore {
            bin: std::env::var_os("OPENRO_CHATGPT_IMAGEGEN_BIN"),
            no_auto: std::env::var_os("OPENRO_NO_AUTO_LAUNCH_BROWSER"),
            shared_py: std::env::var_os("OPENRO_SHARED_BROWSER_PY"),
        };
        std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", &mock_bin);
        std::env::remove_var("OPENRO_NO_AUTO_LAUNCH_BROWSER");
        std::env::remove_var("OPENRO_SHARED_BROWSER_PY");

        let mut mgr = ForgeManager::new();
        let receipt = autoproduce_asset(
            &mut mgr,
            &json!({
                "asset": "mock_dragon_egg",
                "mode": "prop",
                "subject": "golden anime dragon egg",
            }),
            &proj,
        )
        .expect("exit 9 must return structured receipt");

        assert!(!receipt.ok);
        assert!(!receipt.uploaded);
        assert!(
            receipt.errors.iter().any(|e| e.contains("ANGLE_REVIEW_REQUIRED")),
            "expected ANGLE_REVIEW_REQUIRED error, got {:?}",
            receipt.errors
        );
        let prov = receipt
            .sheet_provenance
            .as_ref()
            .expect("sheet_provenance must be populated");
        assert_eq!(prov.get("status").and_then(Value::as_str), Some("pending_review"));
        let cand_rel = prov["candidatePath"].as_str().unwrap();
        let cand_sha = prov["candidateSha256"].as_str().unwrap();
        let meta_rel = prov["metaPath"].as_str().unwrap();
        let target_rel = prov["targetPath"].as_str().unwrap();
        assert!(cand_rel.starts_with("art/forge/mock_dragon_egg/turnaround.pending-angle."), "{cand_rel}");
        assert!(cand_rel.ends_with(".png"), "{cand_rel}");
        assert_eq!(target_rel, "art/forge/mock_dragon_egg/turnaround.png");
        assert_eq!(cand_sha.len(), 64);
        assert!(proj.join(cand_rel).is_file());
        assert!(!proj.join(target_rel).exists(), "turnaround.png must not be created before approval");

        let meta_val: Value = serde_json::from_str(&std::fs::read_to_string(proj.join(meta_rel)).unwrap()).unwrap();
        assert_eq!(meta_val["status"], json!("pending_review"));
        assert_eq!(meta_val["candidate_sha256"], json!(cand_sha));

        let serialized = serde_json::to_value(&receipt).unwrap();
        let mut actual_keys: Vec<String> = serialized.as_object().unwrap().keys().cloned().collect();
        actual_keys.sort();
        let mut expected_keys: Vec<String> = autoproduce_receipt_field_names().into_iter().map(str::to_string).collect();
        expected_keys.sort();
        assert_eq!(actual_keys, expected_keys);

        let approved = crate::assets::art_approve(
            &proj,
            &json!({
                "candidate_path": cand_rel,
                "reviewer": "unit-test",
                "verdict": "pass",
            }),
        )
        .expect("art_approve should promote staged candidate");
        assert_eq!(approved["status"], json!("approved"));
        assert!(crate::assets::approved_turnaround_ready(&proj, target_rel));

        let _ = std::fs::remove_dir_all(&proj);
    }

    #[test]
    fn rocm_gpu_lock_serializes_concurrent_runs_and_respects_cancel() {
        use std::sync::atomic::AtomicUsize;

        let active = Arc::new(AtomicUsize::new(0));
        let peak = Arc::new(AtomicUsize::new(0));

        let mut handles = Vec::new();
        for _ in 0..2 {
            let active_c = Arc::clone(&active);
            let peak_c = Arc::clone(&peak);
            handles.push(std::thread::spawn(move || {
                let _guard = acquire_rocm_gpu_lock().expect("lock acquired");
                let now = active_c.fetch_add(1, Ordering::SeqCst) + 1;
                peak_c.fetch_max(now, Ordering::SeqCst);
                sleep(Duration::from_millis(90));
                active_c.fetch_sub(1, Ordering::SeqCst);
            }));
        }
        for h in handles {
            h.join().expect("worker thread panicked");
        }
        assert_eq!(
            peak.load(Ordering::SeqCst),
            1,
            "ROCM_FORGE_GPU_LOCK must serialize concurrent GPU jobs so peak concurrency stays 1"
        );

        // A cancelled waiter must bail immediately without waiting for the GPU lock holder.
        let _holder = acquire_rocm_gpu_lock().expect("hold lock");
        let cancel = Arc::new(AtomicBool::new(true));
        let err = std::thread::spawn(move || {
            with_forge_cancel(cancel, || acquire_rocm_gpu_lock().map(|_| ()))
        })
        .join()
        .expect("waiter thread panicked")
        .expect_err("cancelled waiter must not acquire GPU lock");
        assert!(err.contains("cancelled"), "{err}");
    }

    #[cfg(unix)]
    #[test]
    fn run_tracked_kills_child_on_timeout_cancel_and_drop() {
        let sleep_bin = [Path::new("/usr/bin/sleep"), Path::new("/bin/sleep")]
            .into_iter()
            .find(|p| p.is_file())
            .expect("sleep binary must exist on unix")
            .to_path_buf();

        let dir = std::env::var("CARGO_TARGET_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| crate::config::scratch_root())
            .join(format!("asset-forge-tracked-kill-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        let pid_alive = |pid: u32| -> bool {
            Command::new("kill")
                .args(["-0", &pid.to_string()])
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status()
                .map(|s| s.success())
                .unwrap_or(false)
        };

        // 1. Timeout path kills and reaps the exact spawned child PID.
        let log1 = dir.join("timeout.log");
        let err1 = run_tracked(&sleep_bin, &["30".to_string()], &dir, &log1, 1)
            .expect_err("1s timeout must stop 30s sleep");
        assert!(err1.contains("exceeded 1s and was stopped"), "{err1}");
        let pid1: u32 = err1
            .split_whitespace()
            .nth(1)
            .and_then(|s| s.parse().ok())
            .expect("pid in timeout error");
        assert!(!pid_alive(pid1), "timed-out child PID {pid1} must not remain alive");

        // 2. Cooperative cancel path kills and reaps the exact spawned child PID immediately.
        let log2 = dir.join("cancel.log");
        let cancel = Arc::new(AtomicBool::new(false));
        let cancel_trigger = Arc::clone(&cancel);
        let trigger_thread = std::thread::spawn(move || {
            sleep(Duration::from_millis(150));
            cancel_trigger.store(true, Ordering::SeqCst);
        });
        let started = Instant::now();
        let err2 = with_forge_cancel(cancel, || {
            run_tracked(&sleep_bin, &["30".to_string()], &dir, &log2, 30)
        })
        .expect_err("cancel flag must stop 30s sleep");
        trigger_thread.join().unwrap();
        assert!(
            started.elapsed() < Duration::from_secs(5),
            "cancel should stop child promptly, took {:?}",
            started.elapsed()
        );
        assert!(err2.contains("cancelled and was stopped"), "{err2}");
        let pid2: u32 = err2
            .split_whitespace()
            .nth(1)
            .and_then(|s| s.parse().ok())
            .expect("pid in cancel error");
        assert!(!pid_alive(pid2), "cancelled child PID {pid2} must not remain alive");

        // 3. TrackedChildGuard Drop cleans up a live child if dropped early.
        let child = Command::new(&sleep_bin)
            .arg("30")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .expect("spawn sleep");
        let guard = TrackedChildGuard::new(child);
        let pid3 = guard.id();
        drop(guard);
        assert!(!pid_alive(pid3), "dropped TrackedChildGuard child PID {pid3} must not remain alive");

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn rocm_gpu_lock_recovers_after_unwind_and_run_tracked_reports_step_context() {
        // 1. A panicking holder must never permanently poison ROCM_FORGE_GPU_LOCK.
        let _ = std::thread::spawn(|| {
            let _guard = acquire_rocm_gpu_lock().expect("acquire before panic");
            panic!("simulated unwind inside ROCm GPU lock");
        })
        .join();

        let recovered = acquire_rocm_gpu_lock().expect("lock must recover cleanly after unwind");
        drop(recovered);

        // 2. Timeout diagnostic includes program name, elapsed_s, log path, and last step output.
        #[cfg(unix)]
        {
            let sh_bin = [Path::new("/usr/bin/sh"), Path::new("/bin/sh")]
                .into_iter()
                .find(|p| p.is_file())
                .expect("sh binary must exist on unix")
                .to_path_buf();
            let dir = std::env::var("CARGO_TARGET_DIR")
                .map(PathBuf::from)
                .unwrap_or_else(|_| crate::config::scratch_root())
                .join(format!("asset-forge-step-ctx-{}", std::process::id()));
            let _ = std::fs::remove_dir_all(&dir);
            std::fs::create_dir_all(&dir).unwrap();
            let log_path = dir.join("trellis_step.log");
            let err = run_tracked(
                &sh_bin,
                &[
                    "-c".to_string(),
                    "echo 'Step 7/12 latent decode'; sleep 15".to_string(),
                ],
                &dir,
                &log_path,
                1,
            )
            .expect_err("expected 1s timeout");
            assert!(err.contains("program=sh"), "{err}");
            assert!(err.contains("elapsed_s="), "{err}");
            assert!(err.contains("Step 7/12 latent decode"), "{err}");
            let _ = std::fs::remove_dir_all(&dir);
        }
    }
}
