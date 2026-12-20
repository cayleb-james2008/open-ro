//! Every program OpenRO starts goes through `src/spawn.rs`.
//!
//! `spawn::host` starts a program with the server's own rights (no sandbox). Each use is
//! counted per file below, so a new unsandboxed program is a deliberate edit to this
//! table and to the inventory, never a quiet `Command::new` somewhere. Agent-written
//! code and programs that read agent- or project-controlled files belong in the
//! sandboxed helpers in `projects.rs` (`guarded_command`, `guarded_script_command`).

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

/// `spawn::host(` uses per source file. Update only together with the spawn inventory.
const HOST_SPAWNS: &[(&str, usize)] = &[
    ("src/asset_forge.rs", 4),
    ("src/assets.rs", 3),
    ("src/audio_library.rs", 5),
    ("src/camoufox_browser.rs", 4),
    ("src/codeart_pixel.rs", 1),
    ("src/content_safety_media.rs", 2),
    ("src/creator_hub.rs", 3),
    ("src/desktop.rs", 1),
    ("src/e2e_prove.rs", 1),
    ("src/forma.rs", 1),
    ("src/gui_designer.rs", 1),
    ("src/image_ops.rs", 2),
    ("src/library.rs", 2),
    ("src/mcp.rs", 2),
    ("src/mesh.rs", 2),
    ("src/mesh_turntable.rs", 1),
    ("src/model.rs", 1),
    ("src/opencloud.rs", 4),
    ("src/polyhaven.rs", 2),
    ("src/projects.rs", 6),
    ("src/reference_search.rs", 2),
    ("src/sober_runner.rs", 7),
    ("src/studio_audio.rs", 2),
    ("src/studio_confinement.rs", 3),
    ("src/studio_embed.rs", 31),
    ("src/study_check.rs", 1),
    ("src/supervise.rs", 1),
    ("src/teardown.rs", 1),
    ("src/ui_kit.rs", 1),
    ("src/update.rs", 3),
    ("src/vfx_forge.rs", 2),
    ("src/world_kit.rs", 2),
];

fn rust_files(dir: &Path, out: &mut Vec<PathBuf>) {
    for entry in std::fs::read_dir(dir).unwrap() {
        let p = entry.unwrap().path();
        if p.is_dir() {
            rust_files(&p, out);
        } else if p.extension().is_some_and(|e| e == "rs") {
            out.push(p);
        }
    }
}

fn code_lines(text: &str) -> impl Iterator<Item = (usize, &str)> {
    text.lines().enumerate().filter(|(_, l)| !l.trim_start().starts_with("//"))
}

#[test]
fn programs_start_only_through_the_spawn_module() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let mut files = vec![root.join("build.rs")];
    rust_files(&root.join("src"), &mut files);
    let mut stray = Vec::new();
    let mut counts: BTreeMap<String, usize> = BTreeMap::new();
    for f in &files {
        let rel = f.strip_prefix(root).unwrap().to_string_lossy().replace('\\', "/");
        let text = std::fs::read_to_string(f).unwrap();
        for (n, line) in code_lines(&text) {
            let direct = ["Command::new(", "process::Command::new("].iter().any(|p| line.contains(p));
            if direct && rel != "src/spawn.rs" {
                stray.push(format!("{rel}:{}: {}", n + 1, line.trim()));
            }
            let hosts = line.matches("spawn::host(").count();
            if hosts > 0 {
                *counts.entry(rel.clone()).or_default() += hosts;
            }
        }
    }
    assert!(
        stray.is_empty(),
        "start programs through crate::spawn (host, or the sandboxed helpers in projects.rs), not Command::new:\n{}",
        stray.join("\n")
    );
    let want: BTreeMap<String, usize> = HOST_SPAWNS.iter().map(|(f, n)| (f.to_string(), *n)).collect();
    assert_eq!(
        counts, want,
        "the unsandboxed program starts changed: check the new ones against the spawn inventory, then update HOST_SPAWNS"
    );
}
