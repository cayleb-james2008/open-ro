//! Frozen parity thresholds (the local multi-view generator this file also covered was removed).
use openro_rs::asset_forge::PARITY_SCRIPT;
use std::fs;
use std::path::Path;

fn frozen_thresholds(script: &str) -> Result<(), String> {
    let expect = [
        ("LOW_COLOUR_CORRELATION = ", "0.55"),
        ("STICKER_AXIS_RATIO = ", "0.65"),
        (r#""character": 0.72"#, r#""character": 0.72"#),
        (r#""prop": 0.75"#, r#""prop": 0.75"#),
        (r#""min_front_iou": min_iou"#, r#""min_front_iou": min_iou"#),
        (r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#,
         r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#),
    ];
    for (needle, exact) in expect {
        let line = script.lines().find(|l| l.contains(needle))
            .ok_or_else(|| format!("missing {needle}"))?;
        if !line.contains(exact) {
            return Err(format!("threshold drift: {line}"));
        }
    }
    Ok(())
}

#[test]
fn parity_thresholds_are_exact_and_unmodified() {
    let disk = fs::read_to_string(
        Path::new(env!("CARGO_MANIFEST_DIR")).join("src/bin/asset_forge_parity.py"))
        .expect("parity script on disk");
    assert_eq!(disk, PARITY_SCRIPT, "parity script changed since embed");
    frozen_thresholds(PARITY_SCRIPT).expect("frozen thresholds");
    assert!(PARITY_SCRIPT.contains("PARITY_JSON:"));
    // Planted bug: weaken colour floor -> must fail.
    let bug = PARITY_SCRIPT.replace("LOW_COLOUR_CORRELATION = 0.55",
                                    "LOW_COLOUR_CORRELATION = 0.40");
    assert_ne!(bug, PARITY_SCRIPT, "planted threshold bug did not apply");
    assert!(frozen_thresholds(&bug).is_err(), "planted threshold bug was not detected");
}
