//! v1.53.0 quality routing: the turbo hero variant rewrites only the variant, steps and
//! octree flags and keeps every other planned argument (delight, tris, views).

use openro_rs::asset_forge::with_turbo_variant;

fn s(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

#[test]
fn turbo_rewrites_variant_steps_and_octree_only() {
    let planned = s(&["script.py", "--sheet", "a.png", "--variant", "standard", "--steps", "50", "--octree", "416", "--target-tris", "24000", "--delight"]);
    let turbo = with_turbo_variant(&planned);
    assert!(turbo.windows(2).any(|w| w == ["--variant", "turbo"]));
    assert!(turbo.windows(2).any(|w| w == ["--steps", "5"]));
    assert!(turbo.windows(2).any(|w| w == ["--octree", "380"]));
    assert!(!turbo.iter().any(|a| a == "standard" || a == "50" || a == "416"));
    assert!(turbo.windows(2).any(|w| w == ["--target-tris", "24000"]));
    assert!(turbo.iter().any(|a| a == "--delight"));
    assert_eq!(turbo[1], "--sheet");
}
