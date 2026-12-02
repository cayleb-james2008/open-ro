//! v1.53.0 — Pixal3D + TRELLIS.2-4B ROCm provider wiring & selection priority tests.

use openro_rs::asset_forge::{
    autoproduce_builder_for_roots, autoproduce_pipeline_plan, pixal3d_pipeline_plan,
    trellis2_pipeline_plan, AUTOPRODUCE_HARD_SURFACE_BUILDER, AUTOPRODUCE_ORGANIC_BUILDER,
    AUTOPRODUCE_PIXAL3D_BUILDER, AUTOPRODUCE_TRELLIS2_BUILDER, PIXAL3D_MODEL_ID,
};
use std::path::PathBuf;

fn scratch(label: &str) -> PathBuf {
    let root = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from("target"));
    let dir = root.join("v153-pixal3d-tests").join(format!("{label}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(dir.join("views")).expect("scratch views");
    for v in ["front", "left", "back"] {
        std::fs::write(dir.join("views").join(format!("{v}.png")), b"not-a-real-png")
            .expect("view fixture");
    }
    dir
}

#[test]
fn pixal3d_plan_uses_rocm_webp_off_and_unmodified_parity() {
    let project = scratch("plan");
    let views = project.join("views");
    let out = project.join("pixal3d.glb");
    let plan = pixal3d_pipeline_plan(&project, "dragon_aura_egg", &views, &out, 42, "character")
        .expect("pixal3d plan");
    assert_eq!(plan["schema"], "openro-pixal3d-plan/v1");
    assert_eq!(plan["model"], PIXAL3D_MODEL_ID);
    assert_eq!(plan["provider"], "pixal3d_rocm_local");
    assert_eq!(plan["upload"], false);
    assert_eq!(plan["parity"]["unmodified"], true);
    let args = plan["args"].as_array().expect("argv");
    let joined = args.iter().filter_map(|v| v.as_str()).collect::<Vec<_>>().join(" ");
    assert!(joined.contains("--model pixal3d"), "{joined}");
    assert!(joined.contains("--backend ROCm"), "{joined}");
    assert!(joined.contains("--webp off"), "{joined}");
    assert!(joined.contains("--res 1024"), "{joined}");
    assert!(joined.contains("--band 2"), "{joined}");
    assert!(joined.contains("--tex-res 1024"), "{joined}");
    assert!(!joined.contains("http"), "{joined}");

    let t2 = trellis2_pipeline_plan(&project, "dragon_aura_egg", &views, &out, 42, "character")
        .expect("trellis2 plan");
    let t2_joined = t2["args"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|v| v.as_str())
        .collect::<Vec<_>>()
        .join(" ");
    assert!(t2_joined.contains("--model trellis"), "{t2_joined}");
    assert!(t2_joined.contains("--webp off"), "{t2_joined}");
    assert!(t2_joined.contains("--band 2"), "{t2_joined}");
}

#[test]
fn builder_priority_prefers_pixal3d_then_trellis2_then_hunyuan_and_props_stay_blender() {
    let root = scratch("priority");
    let cli = root.join("trellis-cli");
    let p3d = root.join("pixal3d-models");
    let t2 = root.join("trellis2-models");
    let missing = root.join("missing");

    std::fs::write(&cli, b"bin").unwrap();
    std::fs::create_dir_all(&p3d).unwrap();
    std::fs::create_dir_all(&t2).unwrap();
    std::fs::write(p3d.join("pixal3d_ss_flow.gguf"), b"gguf").unwrap();
    std::fs::write(t2.join("ss_flow.gguf"), b"gguf").unwrap();

    // Both installed -> Pixal3D wins for organic; pedestals/props stay hard-surface Blender.
    assert_eq!(
        autoproduce_builder_for_roots("dragon_aura_egg", "character", &p3d, &cli, &t2),
        AUTOPRODUCE_PIXAL3D_BUILDER
    );
    assert_eq!(
        autoproduce_builder_for_roots("anime_egg_pedestal", "character", &p3d, &cli, &t2),
        AUTOPRODUCE_HARD_SURFACE_BUILDER
    );
    assert_eq!(
        autoproduce_builder_for_roots("dragon_egg", "prop", &p3d, &cli, &t2),
        AUTOPRODUCE_HARD_SURFACE_BUILDER
    );

    // Without Pixal3D weights -> falls back to TRELLIS.2.
    assert_eq!(
        autoproduce_builder_for_roots("dragon_aura_egg", "character", &missing, &cli, &t2),
        AUTOPRODUCE_TRELLIS2_BUILDER
    );

    // Without trellis-cli or weights -> falls back to Hunyuan3D-2mv ROCm.
    assert_eq!(
        autoproduce_builder_for_roots("dragon_aura_egg", "character", &p3d, &missing, &t2),
        AUTOPRODUCE_ORGANIC_BUILDER
    );

    let plan = autoproduce_pipeline_plan(AUTOPRODUCE_PIXAL3D_BUILDER);
    let order: Vec<&str> = plan["order"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|v| v.as_str())
        .collect();
    assert_eq!(
        order,
        ["sheet_gen", "sheet_validate", "trellis_rocm", "polish", "parity"]
    );
}
