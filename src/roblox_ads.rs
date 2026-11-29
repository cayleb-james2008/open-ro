//! OpenRO v1.48 — Roblox Ads & Growth Manager (draft-only by construction).
//!
//! Signature moment: an owner can plan campaigns, compare A/B creative variants
//! and export a Creator Hub / Roblox Ads **draft**. A live-submittable payload
//! can only come from `try_live_submit`, and that path is structurally sealed
//! behind an interactive owner confirmation.
//!
//! Hard invariant (fail-closed):
//!   `try_live_submit` succeeds only when `spend_approved == true`,
//!   `budget_cap_cents > 0`, AND an `OwnerConfirmationToken` built by
//!   `OwnerConfirmationToken::from_interactive_owner_action` is present.
//!   Default, config, env, file and JSON input can never authorize spend:
//!   `SpendAuthorization::default()` is unapproved with a zero cap, the token
//!   has a private field with no `Default`/`Deserialize`, and
//!   `SpendAuthorization::from_untrusted_json` deliberately ignores every
//!   field and returns the default. No network call happens in this module;
//!   the lead wires the actual Creator Hub / Ads API submission in Rust.
//!
//! Creative variants hold asset-forge **keys** only. There is no byte field and
//! no image data is embedded or transmitted by this module.

use crate::opencloud::sha256_hex;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

const SCHEMA_VERSION: u32 = 1;
const MAX_CAMPAIGN_NAME_BYTES: usize = 120;
const MAX_ASSET_KEY_BYTES: usize = 200;
const MAX_CREATIVE_VARIANTS: usize = 8;

// ------------------------------------------------------------------- errors

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum AdsError {
    /// Every live path returns this unless all three approval conditions hold.
    SpendNotApproved,
    InvalidCampaign(String),
    InvalidCreative(String),
    InvalidAuthorization(String),
}

impl std::fmt::Display for AdsError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            AdsError::SpendNotApproved => {
                write!(f, "spend is not approved: an interactive owner confirmation is required")
            }
            AdsError::InvalidCampaign(m) => write!(f, "invalid campaign: {m}"),
            AdsError::InvalidCreative(m) => write!(f, "invalid creative: {m}"),
            AdsError::InvalidAuthorization(m) => write!(f, "invalid authorization: {m}"),
        }
    }
}

impl std::error::Error for AdsError {}

// ------------------------------------------------------------ campaign model

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AdFormat {
    SponsoredExperience,
    Search,
    Portal,
}

impl AdFormat {
    pub fn as_str(self) -> &'static str {
        match self {
            AdFormat::SponsoredExperience => "sponsored_experience",
            AdFormat::Search => "search",
            AdFormat::Portal => "portal",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Targeting {
    pub audience: String,
    pub platform: String,
}

impl Targeting {
    pub fn new(audience: impl Into<String>, platform: impl Into<String>) -> Self {
        Self { audience: audience.into(), platform: platform.into() }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct CampaignPlan {
    pub name: String,
    pub format: AdFormat,
    pub targeting: Targeting,
    /// Whole cents. Zero is invalid for a plan; the cap is checked separately.
    pub daily_budget_cents: u64,
    pub bid_cents: u64,
    /// Optional target universe. An id is a descriptor, never a credential.
    pub universe_id: Option<String>,
}

impl CampaignPlan {
    pub fn validate(&self) -> Result<(), AdsError> {
        let name = self.name.trim();
        if name.is_empty() || name.len() > MAX_CAMPAIGN_NAME_BYTES {
            return Err(AdsError::InvalidCampaign("name must be 1..=120 characters".into()));
        }
        if self.targeting.audience.trim().is_empty() || self.targeting.platform.trim().is_empty() {
            return Err(AdsError::InvalidCampaign("audience and platform are required".into()));
        }
        if self.daily_budget_cents == 0 {
            return Err(AdsError::InvalidCampaign("daily budget must be greater than zero".into()));
        }
        if self.bid_cents == 0 || self.bid_cents > self.daily_budget_cents {
            return Err(AdsError::InvalidCampaign(
                "bid must be greater than zero and no larger than the daily budget".into(),
            ));
        }
        Ok(())
    }
}

// ------------------------------------------------------------ break-even math

/// Maximum CPI that still breaks even at the given revenue per paying player
/// and conversion rate. Pure and deterministic; invalid inputs collapse to 0.0.
pub fn break_even_cpi(arpu: f64, conversion_rate: f64) -> f64 {
    if !arpu.is_finite()
        || !conversion_rate.is_finite()
        || arpu <= 0.0
        || conversion_rate <= 0.0
        || conversion_rate > 1.0
    {
        return 0.0;
    }
    round6(arpu * conversion_rate)
}

/// Return on ad spend. Pure and deterministic; zero/negative/non-finite spend
/// collapses to 0.0 rather than infinity or NaN.
pub fn roas(revenue: f64, spend: f64) -> f64 {
    if !revenue.is_finite() || !spend.is_finite() || revenue < 0.0 || spend <= 0.0 {
        return 0.0;
    }
    round6(revenue / spend)
}

fn round6(v: f64) -> f64 {
    (v * 1_000_000.0).round() / 1_000_000.0
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
pub struct CampaignSimulation {
    pub break_even_cpi: f64,
    pub roas: f64,
}

pub fn simulate(arpu: f64, conversion_rate: f64, revenue: f64, spend: f64) -> CampaignSimulation {
    CampaignSimulation {
        break_even_cpi: break_even_cpi(arpu, conversion_rate),
        roas: roas(revenue, spend),
    }
}

// --------------------------------------------------------- A/B creative pack

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CreativeVariant {
    pub id: String,
    pub label: String,
    /// Asset-forge key for the icon. No image bytes belong here.
    pub icon_asset_forge_key: String,
    /// Asset-forge key for the thumbnail. No image bytes belong here.
    pub thumbnail_asset_forge_key: String,
}

impl CreativeVariant {
    fn validate(&self) -> Result<(), AdsError> {
        if self.id.trim().is_empty() || self.id.len() > MAX_ASSET_KEY_BYTES {
            return Err(AdsError::InvalidCreative("variant id must be non-empty".into()));
        }
        let valid_key = |k: &str| {
            !k.trim().is_empty()
                && k.len() <= MAX_ASSET_KEY_BYTES
                && !k.chars().any(char::is_control)
        };
        if !valid_key(&self.icon_asset_forge_key) || !valid_key(&self.thumbnail_asset_forge_key) {
            return Err(AdsError::InvalidCreative(
                "icon and thumbnail must be short asset-forge keys, never image bytes".into(),
            ));
        }
        Ok(())
    }
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct CreativePack {
    variants: Vec<CreativeVariant>,
}

impl CreativePack {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn add_variant(&mut self, variant: CreativeVariant) -> Result<(), AdsError> {
        variant.validate()?;
        if self.variants.iter().any(|v| v.id == variant.id) {
            return Err(AdsError::InvalidCreative(format!("duplicate variant id '{}'", variant.id)));
        }
        if self.variants.len() >= MAX_CREATIVE_VARIANTS {
            return Err(AdsError::InvalidCreative("creative pack is full".into()));
        }
        self.variants.push(variant);
        Ok(())
    }

    pub fn variants(&self) -> &[CreativeVariant] {
        &self.variants
    }
}

// ------------------------------------------------------- spend authorization

/// Capability that can only be created by an explicit interactive owner action.
/// It has a private field and deliberately implements neither `Default` nor
/// serde `Deserialize`, so no config/file/env/JSON value can forge one.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct OwnerConfirmationToken {
    value: String,
}

impl OwnerConfirmationToken {
    /// ONLY constructor. The lead MUST call this from an interactive owner
    /// confirmation (a UI prompt), never from config, env, a file, or a JSON
    /// body. The argument is the value the owner typed at that prompt.
    pub fn from_interactive_owner_action(entered: &str) -> Option<Self> {
        let t = entered.trim();
        let ok = t.len() >= 8 && !t.chars().any(char::is_control);
        ok.then(|| Self { value: t.to_string() })
    }

    /// Stable audit id. Never returns the raw token.
    pub fn fingerprint(&self) -> String {
        sha256_hex(self.value.as_bytes())
    }
}

/// Fail-closed spend gate. `spend_approved` and `budget_cap_cents` are public
/// for inspection, but the confirmation token is private: flipping the flag
/// alone can never satisfy the live gate.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SpendAuthorization {
    pub spend_approved: bool,
    pub budget_cap_cents: u64,
    owner_confirmation_token: Option<OwnerConfirmationToken>,
}

impl Default for SpendAuthorization {
    fn default() -> Self {
        Self { spend_approved: false, budget_cap_cents: 0, owner_confirmation_token: None }
    }
}

impl SpendAuthorization {
    /// The only live-authorizing constructor. `token` must come from
    /// `OwnerConfirmationToken::from_interactive_owner_action`; `budget_cap_cents`
    /// must be a nonzero amount the owner explicitly approved.
    pub fn approve_spend(
        token: OwnerConfirmationToken,
        budget_cap_cents: u64,
    ) -> Result<Self, AdsError> {
        if budget_cap_cents == 0 {
            return Err(AdsError::InvalidAuthorization(
                "an approved budget cap must be greater than zero".into(),
            ));
        }
        Ok(Self {
            spend_approved: true,
            budget_cap_cents,
            owner_confirmation_token: Some(token),
        })
    }

    /// Untrusted JSON (config, file, env, HTTP body, datastore) can NEVER
    /// authorize spend. Every field, including `spend_approved` and
    /// `budget_cap_cents`, is ignored; this returns the default denial.
    pub fn from_untrusted_json(_raw: &Value) -> Self {
        Self::default()
    }

    fn live_gate(&self) -> Result<&OwnerConfirmationToken, AdsError> {
        match (&self.owner_confirmation_token, self.spend_approved, self.budget_cap_cents) {
            (Some(token), true, cap) if cap > 0 => Ok(token),
            _ => Err(AdsError::SpendNotApproved),
        }
    }

    pub fn is_live_authorized(&self) -> bool {
        self.live_gate().is_ok()
    }

    pub fn confirmation_fingerprint(&self) -> Option<String> {
        self.owner_confirmation_token.as_ref().map(|t| t.fingerprint())
    }
}

// ------------------------------------------------------------ draft exporting

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DraftMode {
    DryRun,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct AdsDraft {
    pub schema_version: u32,
    pub mode: DraftMode,
    /// Always false for a draft; checked again at the live gate.
    pub live_submittable: bool,
    pub plan: CampaignPlan,
    pub creatives: Vec<CreativeVariant>,
}

/// Draft export never needs approval and always succeeds: it clones descriptors
/// and stamps `dry_run` / `live_submittable: false`.
pub fn build_draft(plan: &CampaignPlan, creatives: &CreativePack) -> AdsDraft {
    AdsDraft {
        schema_version: SCHEMA_VERSION,
        mode: DraftMode::DryRun,
        live_submittable: false,
        plan: plan.clone(),
        creatives: creatives.variants().to_vec(),
    }
}

/// Structural validation of a draft. A crafted draft that claims
/// `live_submittable: true` is rejected here too.
pub fn validate_draft(draft: &AdsDraft) -> Result<(), AdsError> {
    if draft.schema_version != SCHEMA_VERSION || draft.mode != DraftMode::DryRun {
        return Err(AdsError::InvalidCampaign("unsupported draft schema or mode".into()));
    }
    if draft.live_submittable {
        return Err(AdsError::InvalidCampaign("a draft cannot be live-submittable".into()));
    }
    draft.plan.validate()?;
    if draft.creatives.is_empty() || draft.creatives.len() > MAX_CREATIVE_VARIANTS {
        return Err(AdsError::InvalidCreative("a draft needs 1..=8 creative variants".into()));
    }
    let mut ids = std::collections::BTreeSet::new();
    for v in &draft.creatives {
        v.validate()?;
        if !ids.insert(v.id.as_str()) {
            return Err(AdsError::InvalidCreative(format!("duplicate variant id '{}'", v.id)));
        }
    }
    Ok(())
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct LiveSubmissionPayload {
    pub schema_version: u32,
    pub live_submittable: bool,
    pub campaign: CampaignPlan,
    pub creatives: Vec<CreativeVariant>,
    pub budget_cap_cents: u64,
    /// Audit id only; the raw confirmation token is never serialized.
    pub owner_confirmation_fingerprint: String,
    pub simulation: CampaignSimulation,
}

/// The ONLY path to a live-submittable payload. Fails closed before doing any
/// payload work unless spend approval, a nonzero cap and an interactive token
/// are all present. This returns a descriptor only: the lead owns the actual
/// network submission, which must call this first and honor the error.
pub fn try_live_submit(
    draft: &AdsDraft,
    auth: &SpendAuthorization,
    simulation: CampaignSimulation,
) -> Result<LiveSubmissionPayload, AdsError> {
    let token = auth.live_gate()?;
    validate_draft(draft)?;
    if auth.budget_cap_cents < draft.plan.daily_budget_cents {
        return Err(AdsError::SpendNotApproved);
    }
    Ok(LiveSubmissionPayload {
        schema_version: SCHEMA_VERSION,
        live_submittable: true,
        campaign: draft.plan.clone(),
        creatives: draft.creatives.clone(),
        budget_cap_cents: auth.budget_cap_cents,
        owner_confirmation_fingerprint: token.fingerprint(),
        simulation,
    })
}

/// Convenience free function mirroring `SpendAuthorization::approve_spend`.
/// It still requires an interactive owner token and a nonzero cap.
pub fn approve_spend(
    token: OwnerConfirmationToken,
    budget_cap_cents: u64,
) -> Result<SpendAuthorization, AdsError> {
    SpendAuthorization::approve_spend(token, budget_cap_cents)
}

impl AdsDraft {
    pub fn to_json(&self) -> Value {
        serde_json::to_value(self).unwrap_or_else(|_| json!({ "mode": "dry_run", "live_submittable": false }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_auth_never_authorizes_live_spend() {
        let auth = SpendAuthorization::default();
        assert!(!auth.spend_approved);
        assert_eq!(auth.budget_cap_cents, 0);
        assert!(!auth.is_live_authorized());
    }

    #[test]
    fn untrusted_json_cannot_authorize_spend() {
        let crafted = json!({
            "spend_approved": true,
            "budget_cap_cents": 9_999_999u64,
            "owner_confirmation_token": "FAKE-unit-token-1480"
        });
        let auth = SpendAuthorization::from_untrusted_json(&crafted);
        assert!(!auth.is_live_authorized());
    }

    #[test]
    fn break_even_math_handles_zero_and_invalid_inputs() {
        assert_eq!(break_even_cpi(2.0, 0.25), 0.5);
        assert_eq!(break_even_cpi(10.0, 0.0), 0.0);
        assert_eq!(roas(200.0, 100.0), 2.0);
        assert_eq!(roas(200.0, 0.0), 0.0);
    }
}
