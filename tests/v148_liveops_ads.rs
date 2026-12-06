//! OpenRO v1.48 — evidence tests for ads spend lock and LiveOps auto-update.
//! Every token below is a FAKE test value; no real credential or spend path is used.

use openro_rs::liveops::*;
use openro_rs::opencloud::sha256_hex;
use openro_rs::roblox_ads::*;
use serde_json::{json, Value};

fn fake_owner_token() -> OwnerConfirmationToken {
    OwnerConfirmationToken::from_interactive_owner_action("FAKE-owner-token-v148-test")
        .expect("fake owner token")
}

fn fake_public_token() -> PublicApprovalToken {
    PublicApprovalToken::from_interactive_owner_action("FAKE-public-token-v148-test")
        .expect("fake public token")
}

fn plan() -> CampaignPlan {
    CampaignPlan {
        name: "Starter Pack launch".to_string(),
        format: AdFormat::SponsoredExperience,
        targeting: Targeting::new("new_players", "desktop_and_mobile"),
        daily_budget_cents: 5_000,
        bid_cents: 25,
        universe_id: Some("123456789".to_string()),
    }
}

fn pack() -> CreativePack {
    let mut p = CreativePack::new();
    p.add_variant(CreativeVariant {
        id: "A".to_string(),
        label: "A".to_string(),
        icon_asset_forge_key: "forge/icon/starter-a".to_string(),
        thumbnail_asset_forge_key: "forge/thumb/starter-a".to_string(),
    })
    .unwrap();
    p.add_variant(CreativeVariant {
        id: "B".to_string(),
        label: "B".to_string(),
        icon_asset_forge_key: "forge/icon/starter-b".to_string(),
        thumbnail_asset_forge_key: "forge/thumb/starter-b".to_string(),
    })
    .unwrap();
    p
}

fn stages() -> Vec<PublishDescriptor> {
    let events = vec![
        json!({"kind": "error", "message": "StarterPurchase failed", "user_id": "1"}),
        json!({"kind": "error", "message": "StarterPurchase failed", "user_id": "2"}),
        json!({"kind": "funnel", "step": "join", "user_id": "1"}),
        json!({"kind": "economy", "currency": "robux", "amount": 10.0,
               "flow_type": "source", "user_id": "1"}),
    ];
    let grade = grade_telemetry(&events);
    let patch = generate_patch_plan(&grade);
    let verify = build_verify_plan(&patch).with_external_result(VerificationStatus::Passed);
    staged_publish_plan(
        &patch,
        &verify,
        "123456789",
        "v47.3.1",
        "v48.0.0",
        &json!({"icons": ["forge/icon/starter-a"]}),
        &json!({"sku": "starter-pack", "price_robux": 100}),
    )
    .expect("verified stages")
}

#[test]
fn planted_bug_spend_flag_without_token_is_blocked() {
    let draft = build_draft(&plan(), &pack());
    let mut auth = SpendAuthorization::default();
    assert!(!auth.spend_approved);
    assert_eq!(auth.budget_cap_cents, 0);
    // Planted bug: flip only the public flag and give a huge cap. No token exists.
    auth.spend_approved = true;
    auth.budget_cap_cents = 999_999;
    assert!(!auth.is_live_authorized(), "flag alone must not authorize spend");
    assert_eq!(
        try_live_submit(&draft, &auth, simulate(1.0, 0.25, 100.0, 50.0)),
        Err(AdsError::SpendNotApproved)
    );
}

#[test]
fn crafted_serde_payload_without_token_is_blocked() {
    let crafted: Value = serde_json::from_str(
        r#"{"spend_approved":true,"budget_cap_cents":9999999,"owner_confirmation_token":"FAKE-owner-token-v148-test"}"#,
    )
    .unwrap();
    assert_eq!(crafted["spend_approved"], true);
    let auth = SpendAuthorization::from_untrusted_json(&crafted);
    assert!(!auth.spend_approved, "untrusted input must be ignored");
    assert_eq!(auth.budget_cap_cents, 0);
    let draft = build_draft(&plan(), &pack());
    assert!(matches!(
        try_live_submit(&draft, &auth, simulate(1.0, 0.25, 100.0, 50.0)),
        Err(AdsError::SpendNotApproved)
    ));
}

#[test]
fn zero_budget_cap_is_blocked() {
    assert!(approve_spend(fake_owner_token(), 0).is_err(), "zero cap cannot be approved");
    let mut auth = approve_spend(fake_owner_token(), 5_000).unwrap();
    // Planted bug: zero the cap after approval.
    auth.budget_cap_cents = 0;
    let draft = build_draft(&plan(), &pack());
    assert!(matches!(
        try_live_submit(&draft, &auth, simulate(1.0, 0.25, 100.0, 50.0)),
        Err(AdsError::SpendNotApproved)
    ));
    // Cap below the plan daily budget is blocked too.
    auth.budget_cap_cents = 100;
    assert!(matches!(
        try_live_submit(&draft, &auth, simulate(1.0, 0.25, 100.0, 50.0)),
        Err(AdsError::SpendNotApproved)
    ));
}

#[test]
fn draft_build_always_succeeds_and_is_not_live_submittable() {
    let draft = build_draft(&plan(), &pack());
    assert_eq!(draft.mode, DraftMode::DryRun);
    assert!(!draft.live_submittable);
    assert!(validate_draft(&draft).is_ok());
    let exported = draft.to_json();
    assert_eq!(exported["mode"], "dry_run");
    assert_eq!(exported["live_submittable"], false);
    assert!(exported.get("image_bytes").is_none());
    // Even an empty/invalid pack still exports a draft.
    let empty = build_draft(&plan(), &CreativePack::new());
    assert!(!empty.live_submittable);
    // A crafted draft that claims live-submittable fails validation.
    let mut forged = serde_json::from_value::<AdsDraft>(exported).unwrap();
    forged.live_submittable = true;
    assert!(validate_draft(&forged).is_err());
}

#[test]
fn break_even_math_is_deterministic_including_zero_conversion() {
    assert_eq!(break_even_cpi(2.0, 0.25), 0.5);
    assert_eq!(break_even_cpi(10.0, 0.1), 1.0);
    assert_eq!(break_even_cpi(10.0, 0.0), 0.0);
    assert_eq!(break_even_cpi(10.0, -0.1), 0.0);
    assert_eq!(break_even_cpi(10.0, 1.5), 0.0);
    assert_eq!(break_even_cpi(f64::NAN, 0.5), 0.0);
    assert_eq!(roas(200.0, 100.0), 2.0);
    assert_eq!(roas(50.0, 100.0), 0.5);
    assert_eq!(roas(50.0, 0.0), 0.0);
    assert_eq!(roas(50.0, -1.0), 0.0);
    assert_eq!(roas(f64::INFINITY, 100.0), 0.0);
    let sim = simulate(2.0, 0.25, 200.0, 100.0);
    assert_eq!(sim.break_even_cpi, 0.5);
    assert_eq!(sim.roas, 2.0);
    assert_eq!(sim, simulate(2.0, 0.25, 200.0, 100.0));
}

#[test]
fn approved_fake_owner_token_produces_live_payload_without_leaking_token() {
    let auth = approve_spend(fake_owner_token(), 100_000).unwrap();
    assert!(auth.is_live_authorized());
    let payload =
        try_live_submit(&build_draft(&plan(), &pack()), &auth, simulate(2.0, 0.25, 200.0, 100.0))
            .unwrap();
    assert!(payload.live_submittable);
    assert_eq!(payload.budget_cap_cents, 100_000);
    assert_eq!(payload.owner_confirmation_fingerprint.len(), 64);
    let dumped = serde_json::to_string(&payload).unwrap();
    assert!(!dumped.contains("FAKE-owner-token-v148-test"), "raw token must never serialize");
}

#[test]
fn creative_pack_rejects_duplicate_ids_and_byte_blobs() {
    let mut p = CreativePack::new();
    let v = CreativeVariant {
        id: "A".to_string(),
        label: "A".to_string(),
        icon_asset_forge_key: "forge/icon/a".to_string(),
        thumbnail_asset_forge_key: concat!("forge/thumb", "/a").to_string(),
    };
    assert!(p.add_variant(v.clone()).is_ok());
    assert!(p.add_variant(v).is_err());
    let blob = CreativeVariant {
        id: "B".to_string(),
        label: "B".to_string(),
        icon_asset_forge_key: "A".repeat(500),
        thumbnail_asset_forge_key: "forge/thumb/b".to_string(),
    };
    assert!(p.add_variant(blob).is_err());
    assert_eq!(p.variants().len(), 1);
}

#[test]
fn public_promotion_is_fail_closed() {
    let all = stages();
    let canary = all.iter().find(|s| s.stage == PublishStage::Canary).unwrap();
    assert!(!canary.public_promotable);

    let mut approval = PublicPromotionApproval::default();
    assert!(!approval.approved);
    assert!(matches!(
        promote_to_public(canary, &approval),
        Err(LiveOpsError::PublicPromotionNotApproved)
    ));
    // Planted bug: flip the flag without the interactive token.
    approval.approved = true;
    assert!(matches!(
        promote_to_public(canary, &approval),
        Err(LiveOpsError::PublicPromotionNotApproved)
    ));
    let crafted = PublicPromotionApproval::from_untrusted_json(&json!({
        "approved": true,
        "owner_confirmation_token": "FAKE-public-token-v148-test"
    }));
    assert!(matches!(
        promote_to_public(canary, &crafted),
        Err(LiveOpsError::PublicPromotionNotApproved)
    ));

    let real = PublicPromotionApproval::from_interactive_owner(fake_public_token());
    let private = all.iter().find(|s| s.stage == PublishStage::Private).unwrap();
    assert!(matches!(
        promote_to_public(private, &real),
        Err(LiveOpsError::InvalidStage(_))
    ), "private cannot jump straight to public");

    let promoted = promote_to_public(canary, &real).unwrap();
    assert_eq!(promoted.stage, PublishStage::Public);
    assert!(promoted.public_promotable);
    assert_eq!(promoted.public_approval_fingerprint.as_ref().unwrap().len(), 64);
    assert_eq!(promoted.rollback, canary.rollback);
}

#[test]
fn rollback_manifest_contains_previous_version_and_snapshots() {
    let assets = json!({"icons": ["forge/icon/starter-a"]});
    let product = json!({"sku": "starter-pack", "price_robux": 100});
    let m = rollback_manifest("v47.3.1", &assets, &product);
    assert_eq!(m.previous_place_version, "v47.3.1");
    let expected_assets = sha256_hex(serde_json::to_string(&assets).unwrap().as_bytes());
    let expected_product = sha256_hex(serde_json::to_string(&product).unwrap().as_bytes());
    assert_eq!(m.asset_snapshot_sha256, expected_assets);
    assert_eq!(m.product_snapshot_sha256, expected_product);
    assert_ne!(m.asset_snapshot_sha256, m.product_snapshot_sha256);
    assert!(m.steps.iter().any(|s| s.contains("v47.3.1")));
    assert_eq!(m, rollback_manifest("v47.3.1", &assets, &product), "deterministic");
}

#[test]
fn auto_update_pipeline_is_staged_private_canary_only_and_needs_verification() {
    let events = vec![
        json!({"kind": "error", "message": "Crash in shop", "user_id": "1"}),
        json!({"kind": "funnel", "step": "join", "user_id": "1"}),
    ];
    let grade = grade_telemetry(&events);
    assert!(grade.error_count >= 1);
    assert!(grade.score < 100.0);
    let patch = generate_patch_plan(&grade);
    assert!(patch.actions.iter().any(|a| a.id == "stabilize-runtime-errors"));
    let verify = build_verify_plan(&patch);
    assert!(!verify.all_passed());
    assert!(staged_publish_plan(
        &patch, &verify, "123", "v47", "v48", &json!({}), &json!({})
    ).is_err(), "unverified build must not be staged");

    let all = stages();
    assert_eq!(all.len(), 2);
    assert_eq!(all[0].stage, PublishStage::Private);
    assert_eq!(all[1].stage, PublishStage::Canary);
    assert!(all.iter().all(|s| !s.public_promotable));
    assert!(all.iter().all(|s| s.public_approval_fingerprint.is_none()));
    assert_eq!(all[0].rollback.previous_place_version, "v47.3.1");
    assert!(!generate_patch_notes(&patch).is_empty());
}
