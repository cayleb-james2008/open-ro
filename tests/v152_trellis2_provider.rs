//! v1.52 quality pass — TRELLIS.2-4B local provider wiring, without a GPU.
//! Proves the frozen model id, real local CLI path, single-view argv and the
//! unmodified parity gate are present; no upload or network step is possible.

use openro_rs::asset_forge::{
    trellis2_pipeline_plan, AUTOPRODUCE_TRELLIS2_BUILDER, TRELLIS2_GENERATE_TIMEOUT_SECS,
    TRELLIS2_MODEL_ID,
};
use std::path::PathBuf;

fn scratch(label: &str) -> PathBuf {
    let root = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from("target"));
    let dir = root.join("v152-trellis2-tests").join(label).join("views");
    std::fs::create_dir_all(&dir).expect("scratch views");
    for v in ["front", "left", "back"] {
        std::fs::write(dir.join(format!("{v}.png")), b"not-a-real-png").expect("view fixture");
    }
    dir
}

#[test]
fn trellis2_plan_is_local_and_parity_is_frozen() {
    let views = scratch("plan");
    let project = views.parent().unwrap().to_path_buf();
    let out = project.join("trellis2.glb");
    let plan = trellis2_pipeline_plan(&project, "dragon_aura_egg", &views, &out, 42, "character")
        .expect("plan");
    assert_eq!(plan["schema"], "openro-trellis2-plan/v1");
    assert_eq!(plan["model"], TRELLIS2_MODEL_ID);
    assert_eq!(plan["upload"], false);
    assert_eq!(plan["parity"]["unmodified"], true);
    assert_eq!(plan["views"][0], "front:0");
    let args = plan["args"].as_array().expect("argv");
    let joined = args.iter().filter_map(|v| v.as_str()).collect::<Vec<_>>().join(" ");
    assert!(joined.contains("--models"), "weights must be local");
    assert!(joined.contains("--backend ROCm"), "local Radeon backend must be explicit");
    assert!(joined.contains("front.png"), "genuine sheet cell must be the conditioning image");
    assert!(joined.contains("trellis2.glb"), "output must be the pinned GLB path");
    assert!(!joined.contains("http"), "no network step in the 3D pipeline");
}

#[test]
fn trellis2_builder_is_a_distinct_frozen_choice() {
    assert_eq!(AUTOPRODUCE_TRELLIS2_BUILDER, "trellis2_multiview");
    assert!(TRELLIS2_GENERATE_TIMEOUT_SECS >= 600, "generation needs a bounded but real budget");
    assert!(TRELLIS2_GENERATE_TIMEOUT_SECS <= 3600, "never an unbounded wait");
}
