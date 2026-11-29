//! OpenRO v1.48.0 Subagent C: universal Roblox place analyzer + deterministic
//! Studio viewport preparation. Fully offline: fake fetcher, real PNG bytes,
//! pure state machines. No live Studio, Xvfb or network is used.

use openro_rs::playtest::{
    advance_viewport_prep, classify_viewport_prep_state, device_capture_info,
    device_viewport_matches_profile, poll_viewport_prep_ready, verify_device_png_evidence,
    viewport_evidence_verdict, ViewportPrepState,
};
use openro_rs::png_io::encode_rgba;
use openro_rs::studio_embed::{
    exact_viewport_xvfb_screen, png_dimensions, preferred_studio_viewport_layout,
    stamp_device_png_provenance, xvfb_screen_spec,
};
use openro_rs::taste::dna::REFERENCE_KINDS;
use openro_rs::taste::place_analyzer::{
    analyze_reference, is_public_roblox_url, parse_place_reference, place_universe_url,
    reference_thumbnail_path, reference_thumbnail_rel_path, resolve_place_universe,
    AnalyzerError, DNA_REFERENCE_KIND, ParsedReference, PlaceFetcher, ReferenceKind,
};
use serde_json::{json, Value};
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::path::Path;

const PLACE: u64 = 114_326_934_417_838;
const UNIVERSE: u64 = 10_765_288_803;

/// Deterministic fake: no socket is ever opened. Call log doubles as proof
/// that resolution used the exact public URL.
#[derive(Default)]
struct FakePlaceFetcher {
    responses: RefCell<BTreeMap<String, Value>>,
    calls: RefCell<Vec<String>>,
}

impl FakePlaceFetcher {
    fn with(entries: Vec<(&str, Value)>) -> Self {
        FakePlaceFetcher {
            responses: RefCell::new(
                entries
                    .into_iter()
                    .map(|(url, value)| (url.to_string(), value))
                    .collect(),
            ),
            calls: RefCell::new(Vec::new()),
        }
    }
}

impl PlaceFetcher for FakePlaceFetcher {
    fn fetch_json(&self, url: &str) -> Result<Value, AnalyzerError> {
        self.calls.borrow_mut().push(url.to_string());
        self.responses
            .borrow()
            .get(url)
            .cloned()
            .ok_or_else(|| AnalyzerError::Resolution(format!("no fake response for {url}")))
    }
}

fn games_url() -> String {
    format!("https://games.roblox.com/v1/games?universeIds={UNIVERSE}")
}

fn thumbnails_url() -> String {
    format!(
        "https://thumbnails.roblox.com/v1/games/multiget/thumbnails?universeIds={UNIVERSE}&countPerUniverse=6&defaults=true&size=768x432&format=Png&isCircular=false"
    )
}

fn png(w: u32, h: u32) -> Vec<u8> {
    let mut px = Vec::with_capacity((w as usize) * (h as usize));
    for y in 0..h {
        for x in 0..w {
            px.push([(x % 251) as u8, (y % 251) as u8, ((x + y) % 251) as u8, 255]);
        }
    }
    encode_rgba(w, h, &px)
}

fn stamped(w: u32, h: u32) -> Vec<u8> {
    stamp_device_png_provenance(&png(w, h)).expect("stamp genuine framebuffer PNG")
}

#[test]
fn parses_valid_urls_and_bare_ids() {
    let cases: [(&str, u64, ReferenceKind); 6] = [
        ("114326934417838", PLACE, ReferenceKind::Place),
        (
            " https://www.roblox.com/games/114326934417838/My-Game/ ",
            PLACE,
            ReferenceKind::Place,
        ),
        (
            "http://roblox.com/games/114326934417838",
            PLACE,
            ReferenceKind::Place,
        ),
        (
            "https://www.roblox.com/games/114326934417838/?foo=1#frag",
            PLACE,
            ReferenceKind::Place,
        ),
        (
            "https://www.roblox.com/games/?placeId=114326934417838",
            PLACE,
            ReferenceKind::Place,
        ),
        (
            "https://www.roblox.com/games/?universeId=10765288803",
            UNIVERSE,
            ReferenceKind::Universe,
        ),
    ];
    for (raw, id, kind) in cases {
        let got = parse_place_reference(raw).unwrap_or_else(|e| panic!("{raw}: {e}"));
        assert_eq!(got, ParsedReference { id, kind }, "input: {raw}");
    }
}

#[test]
fn rejects_junk_with_typed_invalid_reference_error() {
    let junk = [
        "",
        "   ",
        "abc",
        "0",
        "-1",
        "1.5",
        "99999999999999999999999999999",
        "https://evil.com/games/123",
        "https://www.roblox.com/games/123abc",
        "https://www.roblox.com/games/",
        "ftp://www.roblox.com/games/123",
        "https://user:pass@www.roblox.com/games/123",
        "https://www.roblox.com/games/?placeId=xyz",
        "//www.roblox.com/games/123",
    ];
    for raw in junk {
        match parse_place_reference(raw) {
            Err(AnalyzerError::InvalidReference(_)) => {}
            other => panic!("junk '{raw}' was not rejected as InvalidReference: {other:?}"),
        }
    }
}

#[test]
fn universe_resolution_uses_injected_fetcher_and_confirmed_pair() {
    let url = place_universe_url(PLACE);
    assert_eq!(
        url,
        "https://apis.roblox.com/universes/v1/places/114326934417838/universe"
    );
    let fake = FakePlaceFetcher::with(vec![(
        url.as_str(),
        json!({ "universeId": UNIVERSE }),
    )]);
    assert_eq!(resolve_place_universe(&fake, PLACE), Ok(UNIVERSE));
    assert_eq!(fake.calls.borrow().len(), 1);
    assert_eq!(fake.calls.borrow()[0], url);
}

#[test]
fn analyze_reference_builds_full_descriptor_and_blueprint() {
    let fake = FakePlaceFetcher::with(vec![
        (
            place_universe_url(PLACE).as_str(),
            json!({ "universeId": UNIVERSE }),
        ),
        (
            games_url().as_str(),
            json!({ "data": [{
                "name": "Demo Game",
                "description": "A demo experience",
                "genre": "All",
                "rootPlaceId": PLACE,
            }] }),
        ),
        (
            thumbnails_url().as_str(),
            json!({ "data": [{ "thumbnails": [
                { "imageUrl": "https://img.example/a.png" },
                { "imageUrl": "https://img.example/b.png" },
            ] }] }),
        ),
    ]);
    let dna = analyze_reference(
        "https://www.roblox.com/games/114326934417838/Demo-Game",
        &fake,
    )
    .expect("analyze place URL");

    assert_eq!(dna.place_id, Some(PLACE));
    assert_eq!(dna.universe_id, UNIVERSE);
    assert_eq!(dna.name, "Demo Game");
    assert_eq!(dna.description, "A demo experience");
    assert_eq!(dna.thumbnail_urls.len(), 2);
    assert_eq!(dna.icon_url.as_deref(), Some("https://img.example/a.png"));
    assert_eq!(dna.badges.len(), 1);
    assert_eq!(dna.gamepasses.len(), 1);
    assert_eq!(dna.badges[0].asset_id, None, "never invent a badge ID");
    assert_eq!(dna.gamepasses[0].asset_id, None, "never invent a gamepass ID");
    assert!(dna.badges[0].status.contains("placeholder"));

    assert!(!dna.blueprint.core_loop.is_empty());
    assert!(!dna.blueprint.economy.is_empty());
    assert!(!dna.blueprint.ui.is_empty());
    assert!(!dna.blueprint.assets3d.is_empty());
    for section in [
        "scale",
        "typography",
        "button_geometry",
        "color",
        "motion",
        "model3d",
        "layout",
        "overrides",
    ] {
        assert!(dna.blueprint.section_hints.contains_key(section), "{section}");
    }

    let reference = dna.to_reference_entry();
    assert_eq!(reference["kind"], DNA_REFERENCE_KIND);
    assert!(REFERENCE_KINDS.contains(&DNA_REFERENCE_KIND));
    assert!(reference["uri"].as_str().unwrap_or("").len() > 0);
    assert_eq!(reference["sha256"], "");

    let blueprint = dna.to_blueprint_json();
    assert_eq!(blueprint["artifact"], "taste.dna.json");
    assert_eq!(blueprint["references"][0]["kind"], "roblox_universe");
    assert_eq!(
        blueprint["hints"]["ui"][0].as_str(),
        Some(dna.blueprint.ui[0].as_str())
    );
}

#[test]
fn to_blueprint_json_is_deterministic() {
    let fake = FakePlaceFetcher::with(vec![
        (
            place_universe_url(PLACE).as_str(),
            json!({ "universeId": UNIVERSE }),
        ),
        (games_url().as_str(), json!({ "data": [] })),
        (thumbnails_url().as_str(), json!({})),
    ]);
    let a = analyze_reference("114326934417838", &fake).expect("first analysis");
    let b = analyze_reference("114326934417838", &fake).expect("second analysis");
    assert_eq!(a.to_blueprint_json(), b.to_blueprint_json());
}

#[test]
fn empty_public_data_is_tolerated_without_inventing_values() {
    let fake = FakePlaceFetcher::with(vec![
        (
            place_universe_url(PLACE).as_str(),
            json!({ "universeId": UNIVERSE }),
        ),
        (games_url().as_str(), json!({ "data": [] })),
        (thumbnails_url().as_str(), json!({})),
    ]);
    let dna = analyze_reference("114326934417838", &fake).expect("empty metadata must be OK");
    assert!(dna.name.is_empty());
    assert!(dna.description.is_empty());
    assert!(dna.thumbnail_urls.is_empty());
    assert!(dna.icon_url.is_none());
    assert_eq!(dna.place_id, Some(PLACE));
    assert!(dna.notes.iter().any(|n| n.contains("left empty")));
    assert!(dna.notes.iter().any(|n| n.contains("no auth token")));
}

#[test]
fn failed_resolution_fails_closed() {
    let fake = FakePlaceFetcher::default();
    let err = analyze_reference("114326934417838", &fake).unwrap_err();
    assert!(matches!(err, AnalyzerError::Resolution(_)), "{err}");
}

#[test]
fn thumbnail_path_helper_is_local_and_traversal_free() {
    assert_eq!(
        reference_thumbnail_rel_path(UNIVERSE, 0),
        "refs/10765288803/thumb_01.png"
    );
    assert_eq!(
        reference_thumbnail_path(Path::new("/project"), UNIVERSE, 2),
        Path::new("/project/refs/10765288803/thumb_03.png")
    );
}

#[test]
fn real_fetcher_allowlist_rejects_non_public_endpoints() {
    assert!(is_public_roblox_url(&place_universe_url(PLACE)));
    assert!(is_public_roblox_url(&games_url()));
    assert!(!is_public_roblox_url("http://apis.roblox.com/universes/v1/x"));
    assert!(!is_public_roblox_url("https://evil.com/games/114326934417838"));
    assert!(!is_public_roblox_url("https://user@apis.roblox.com/x"));
}

#[test]
fn camera_viewport_and_png_provenance_are_reported_as_separate_facts() {
    // v1.45 evidence: real Studio chrome reports 917x637 inside a 1920x1080
    // Xvfb. Exact equality with 844x390 is impossible, even with genuine PNG.
    let genuine = stamped(844, 390);
    let v = viewport_evidence_verdict(Some([917, 637]), [844, 390], &genuine);
    assert!(!v.camera_matches);
    assert!(v.png_magic_ok && v.png_dimensions_match && v.png_provenance_match);
    assert!(v.png_evidence_ok, "genuine PNG must be recognized as genuine");
    assert!(!v.both_match, "chrome mismatch must not be masked by good PNG");
    assert!(!device_viewport_matches_profile(
        &json!({ "width": 917, "height": 637 }),
        844,
        390
    ));

    // The inverse: camera matches but the PNG is a different profile.
    let wide = stamped(917, 637);
    let v2 = viewport_evidence_verdict(Some([844, 390]), [844, 390], &wide);
    assert!(v2.camera_matches);
    assert!(!v2.png_dimensions_match);
    assert!(!v2.both_match);

    let v3 = viewport_evidence_verdict(Some([844, 390]), [844, 390], &genuine);
    assert!(v3.both_match);
}

#[test]
fn planted_bug_jpeg_mislabeled_as_png_is_rejected() {
    // v1.41 defect: JPEG bytes stored as studio-device-*.png reported passed.
    let jpeg = vec![0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, 0x4A, 0x46, 0x49, 0x46];
    let v = viewport_evidence_verdict(Some([844, 390]), [844, 390], &jpeg);
    assert!(v.camera_matches, "camera fact is independent and may be true");
    assert!(!v.png_magic_ok);
    assert_eq!(png_dimensions(&jpeg), None);
    assert!(!v.png_evidence_ok && !v.both_match);
    let err = verify_device_png_evidence(&jpeg, 844, 390).unwrap_err();
    assert!(err.contains("PNG magic"), "wrong rejection reason: {err}");
    let info = device_capture_info(&jpeg, 844, 390, 844, 390);
    assert_eq!(info["matches_profile"], false, "JPEG accepted as PNG: {info}");
}

#[test]
fn planted_bug_wrong_viewport_png_is_rejected_even_with_matching_camera() {
    let wide = stamped(917, 637);
    let v = viewport_evidence_verdict(Some([844, 390]), [844, 390], &wide);
    assert!(v.camera_matches);
    assert!(!v.png_dimensions_match);
    assert!(!v.both_match);
    let err = verify_device_png_evidence(&wide, 844, 390).unwrap_err();
    assert!(err.contains("917x637"), "wrong rejection reason: {err}");

    let tiny = stamped(1, 1);
    let err2 = verify_device_png_evidence(&tiny, 1920, 1080).unwrap_err();
    assert!(err2.contains("1x1"), "IHDR hint lie not caught: {err2}");
}

#[test]
fn unstamped_genuine_png_still_lacks_device_provenance() {
    let raw = png(844, 390);
    assert_eq!(png_dimensions(&raw), Some((844, 390)));
    let err = verify_device_png_evidence(&raw, 844, 390).unwrap_err();
    assert!(err.contains("provenance"), "wrong rejection reason: {err}");
}

#[test]
fn modal_wait_state_machine_waits_past_stale_opening_dialog() {
    let opening = json!({ "playing": false, "status": "Opening starter.rbxlx" });
    let modal = json!({ "playing": true, "modal_open": true });
    let pending = json!({ "playing": false });
    let clean = json!({ "playing": true, "active_datamodel": "Client" });

    assert_eq!(
        classify_viewport_prep_state(&opening),
        ViewportPrepState::WaitingForOpen
    );
    assert_eq!(
        classify_viewport_prep_state(&modal),
        ViewportPrepState::WaitingForModal
    );
    assert_eq!(classify_viewport_prep_state(&clean), ViewportPrepState::Ready);

    assert_eq!(
        advance_viewport_prep(ViewportPrepState::Ready, &opening),
        ViewportPrepState::WaitingForOpen,
        "a regression to a stale modal must revoke Ready"
    );
    assert_eq!(
        advance_viewport_prep(ViewportPrepState::WaitingForOpen, &pending),
        ViewportPrepState::WaitingForOpen,
        "PlayPending must not clear an earlier Opening state"
    );
    assert_eq!(
        advance_viewport_prep(ViewportPrepState::WaitingForModal, &clean),
        ViewportPrepState::Ready
    );

    let states = vec![opening, modal, clean];
    let mut i = 0usize;
    let (state, attempts) = poll_viewport_prep_ready(
        || {
            let s = states[i].clone();
            i += 1;
            Ok(s)
        },
        3,
    )
    .expect("must become ready on the third, modal-free poll");
    assert_eq!(state, ViewportPrepState::Ready);
    assert_eq!(attempts, 3);

    let stuck = json!({ "playing": false, "status": "Opening stale.rbxlx" });
    let err = poll_viewport_prep_ready(|| Ok(stuck.clone()), 4).unwrap_err();
    assert!(err.contains("not ready"), "wedged modal must fail closed: {err}");
}

#[test]
fn exact_viewport_xvfb_is_launched_at_target_not_shrunk_with_randr() {
    // RandR cannot shrink a connected 1920x1080 output to 844x390; the fix is
    // to launch Studio directly on an 844x390 private Xvfb.
    assert_eq!(
        exact_viewport_xvfb_screen(844, 390, 24),
        Ok((844, 390, 24))
    );
    assert_eq!(xvfb_screen_spec(844, 390, 24).expect("valid spec"), "844x390x24");
    assert!(xvfb_screen_spec(0, 390, 24).is_err());
    assert!(xvfb_screen_spec(844, 0, 24).is_err());
    assert!(xvfb_screen_spec(844, 390, 8).is_err());

    let layout = preferred_studio_viewport_layout();
    assert_eq!(layout["collapse_docks"], true);
    assert_eq!(layout["prefer_fullscreen_viewport"], true);
    assert!(layout["goal"]
        .as_str()
        .unwrap_or("")
        .contains("matches_exact_xvfb_framebuffer"));
}
