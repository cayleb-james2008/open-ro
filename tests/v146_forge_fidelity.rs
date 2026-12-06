//! Frozen parity gate (the local generator fidelity checks this file also held were removed).
use openro_rs::asset_forge::PARITY_SCRIPT;
use sha2::{Digest, Sha256};
use std::process::Command;
use std::fs;
use std::path::{Path};

fn parity_thresholds_frozen(script: &str) -> Result<(), String> {
    let expected = [
        ("LOW_COLOUR_CORRELATION = ", "0.55"),
        ("STICKER_AXIS_RATIO = ", "0.65"),
        (r#""character": 0.72"#, r#""character": 0.72"#),
        (r#""prop": 0.75"#, r#""prop": 0.75"#),
        (r#""min_front_iou": min_iou"#, r#""min_front_iou": min_iou"#),
        (r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#,
         r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#),
    ];
    for (needle, value) in expected {
        let line = script.lines().find(|l| l.contains(needle))
            .ok_or_else(|| format!("missing {needle}"))?;
        if !line.contains(value) { return Err(format!("threshold drift: {line}")); }
    }
    Ok(())
}

#[test]
fn parity_gate_is_byte_frozen_and_git_diff_is_empty() {
    let on_disk = fs::read_to_string(
        Path::new(env!("CARGO_MANIFEST_DIR")).join("src/bin/asset_forge_parity.py"))
        .expect("parity script on disk");
    assert_eq!(on_disk, PARITY_SCRIPT, "parity script changed since embed");
    let digest = Sha256::digest(on_disk.as_bytes());
    let hex = digest.iter().map(|b| format!("{b:02x}")).collect::<String>();
    assert_eq!(hex,
               "2306b3d06c587c865e2e38a54b518b30b938026e58c9501d3abf276a43311cd5",
               "frozen parity gate hash drifted");
    parity_thresholds_frozen(PARITY_SCRIPT).expect("frozen thresholds");
    assert!(PARITY_SCRIPT.contains("PARITY_JSON:"));
    // No border-trim diagnostic may be implemented as an official pass.
    assert!(!PARITY_SCRIPT.contains("border_trim_pass"));
    let diff = Command::new("git")
        .args(["diff", "--exit-code", "--", "src/bin/asset_forge_parity.py"])
        .current_dir(env!("CARGO_MANIFEST_DIR")).output().expect("git diff");
    assert_eq!(diff.status.code(), Some(0), "parity gate has an uncommitted diff");
    // Planted bug: weaken the colour floor, the frozen checker must reject it.
    let bug = PARITY_SCRIPT.replace("LOW_COLOUR_CORRELATION = 0.55",
                                    "LOW_COLOUR_CORRELATION = 0.40");
    assert_ne!(bug, PARITY_SCRIPT);
    assert!(parity_thresholds_frozen(&bug).is_err(), "planted threshold bug was not detected");
}
