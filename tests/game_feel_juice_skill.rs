use openro_rs::skills::search_oss_skill_packs_in;

#[test]
fn game_feel_juice_is_registered_discoverable_and_numeric() {
    let res = search_oss_skill_packs_in("game-feel-juice", 10, None);
    let skills = res["skills"].as_array().expect("skills array");
    assert!(
        skills.iter().any(|s| s["name"] == "game-feel-juice"),
        "game-feel-juice not discoverable: {res}"
    );
    let body = include_str!("../skills/openro-quality/game-feel-juice/SKILL.md");
    for needle in [
        "name: game-feel-juice",
        "Hitstop 60 to 90 ms",
        "Camera shake",
        "Capsule / egg opening",
        "Mythic",
        "Debris:AddItem",
        "Failure signatures",
        "Pre-handoff checklist",
    ] {
        assert!(body.contains(needle), "missing section: {needle}");
    }
}
