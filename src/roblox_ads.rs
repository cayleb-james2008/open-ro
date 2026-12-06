//! Roblox Ads: offline planning, the client for Roblox's Ads API
//! (`/ads-management/v1`) and Analytics Query API, the owner approval gate for
//! spend, and a pause-only optimiser driven by [`AdsManager::tick`].
//! Docs: <https://create.roblox.com/docs/cloud/guides/advertising>.
//!
//! The Open Cloud key is the one in `SecretStore` (`opencloud_api_key`). It needs
//! `ad.campaign:read`, `ad.campaign:write`, `ad.billing:read`, `asset:read`,
//! `asset:write` and `universe.analytics:read` on the advertised experience.
//!
//! # Owner rules
//! * Nothing is approved by default: dry run, cap zero, `tick` makes no calls.
//! * Creating a campaign, resuming a campaign or ad, and raising a budget happen
//!   only inside [`AdsManager::approve`], which needs the owner passphrase and the
//!   digest of one pending proposal. The proposal is consumed before the request
//!   is sent, so a failed send needs a new approval.
//! * Pausing and lowering a budget need no approval.
//! * A campaign with no end date (`durationInDays` 0) is never approved, and an
//!   approved one that becomes open-ended is paused.
//! * Missing metrics, API errors and clock problems pause or hold. `tick` can
//!   only ever send `{"status":"PAUSED"}`.
//!
//! # Optimiser
//! Plays per ad are NOT readable: only `SponsoredAdsImpressions`,
//! `SponsoredAdsClicks` and `SponsoredAdsSpendUsd` carry the `AdId` dimension, and
//! Roblox's guide says they report no plays. So the optimiser compares **click
//! rates** (CTR), which may not follow plays: a person should check an ad's plays in
//! Ads Manager before trusting a pause. "Rotating" thumbnails means all approved
//! ones start serving and losers are paused; it never turns anything back on.
//!
//! An ad is paused for its click rate only when all of these hold (thresholds are
//! this product's choice, not Roblox rules; they only delay or prevent a pause):
//! * day 4 of serving or later, counted from the later of the schedule's start and
//!   the first pass that saw it serving; never while Roblox reports `LEARNING`;
//! * judged on whole UTC days that ended at least 48 hours ago;
//! * every serving ad has readable data; the best click rate has 100 clicks on at
//!   least 2,000 impressions;
//! * the loser has 2,000 impressions, enough to expect 60 clicks at the best rate,
//!   a rate below best / 1.5 and a two-proportion z of at least 2.58;
//! * no other ad was paused for its click rate in the last 24 hours, and at least
//!   two ads stay serving.
//!
//! Spend-protection pauses (over approval, unapproved thumbnail) have no such waits.
//! Nothing raises a budget: [`AdsManager::status`] only suggests when a raise of up to
//! 25% could be considered (after day 7, 3 days apart), and a raise needs approval.
//!
//! # Threat model
//! The adversary is the in-app agent. It can run Luau in Studio whose
//! `HttpService` may reach this server on 127.0.0.1 (so it can send any HTTP
//! request the UI can, including `confirm: true` bodies), and it has project file
//! tools and agent-chosen strings (names, ids, paths).
//!
//! **It is not established that those routes cannot approve spend, so real spend is
//! switched off** (`REAL_SPEND_ENABLED`): [`AdsManager::approve`] works only against
//! a loopback test server. Reads, uploads, proposals and pausing work.
//!
//! Enforced today:
//! * Approval needs a passphrase that this module never stores, returns or logs.
//!   Only a salted PBKDF2-SHA256 hash (600k rounds) is kept. No flag, token, config
//!   value or state file authorizes.
//! * `SecretStore` names cannot reach the hash file, and tool adapters are refused
//!   the Open Cloud key. HTTP adapters cannot write or upload the secrets folder,
//!   the data folder's top-level files or its `bin/`.
//! * CLI adapters run only when the server process was started with
//!   `OPENRO_ALLOW_LOCAL_PROGRAMS=1`; so, in the app, does an MCP bridge command
//!   other than the owner's environment or this machine's Studio bridge. Approval is
//!   refused while that switch is on. It cannot undo what a program left behind in
//!   an earlier run with the switch on.
//! * Approval is refused while the data or secrets folder is inside a project,
//!   where project file tools could rewrite the hash.
//! * Guessing: five wrong tries, then a lockout that doubles, kept on disk.
//! * First-time setting is not an HTTP action: it is read from a terminal
//!   (`openro-rs --set-ads-passphrase`) and cannot be replaced afterwards without
//!   deleting the secret file by hand. Never route [`set_owner_passphrase`].
//! * Proposals are not secret and anyone may create one. The digest covers the
//!   whole action plus a nonce, and `summary` is generated here, naming the budget,
//!   the experience and the billed account. The passphrase must be typed into a
//!   password field of the app, never into chat.
//! * Ids are checked before they enter a URL; redirects are not followed.
//! * It can lock approvals out by guessing (denial only; pausing still works).
//!
//! **Still open, and why spend is off:** `POST /api/projects/{id}/run-lune` and the
//! agent's `project_run_lune` tool run a project script with `lune run`,
//! unsandboxed. Such code can read the Open Cloud key and call Roblox directly, or
//! rewrite the hash and state files. Gate or sandbox both, and audit the other server
//! routes for process launches and file writes (`/api/settings` can still replace or
//! clear the key), before turning spend on. Nothing here stops an agent with desktop
//! control from using a passphrase it has seen typed.
//!
//! Creative variants in the planning half hold asset-forge **keys** only; no image
//! data is embedded there.

use crate::opencloud::{self, sha256_hex, Client, Ctx};
use crate::secrets::SecretStore;
use ring::pbkdf2;
use ring::rand::{SecureRandom, SystemRandom};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::io::{IsTerminal, Write};
use std::path::{Path, PathBuf};
use std::sync::{Mutex, MutexGuard};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const SCHEMA_VERSION: u32 = 1;
/// Off until no HTTP request can make this process run a program (see the threat
/// model). While off, only a loopback test server can be approved against.
const REAL_SPEND_ENABLED: bool = false;
const MAX_CAMPAIGN_NAME_BYTES: usize = 120;
const MAX_ASSET_KEY_BYTES: usize = 200;
const MAX_CREATIVE_VARIANTS: usize = 8;

// ------------------------------------------------------------------- errors

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum AdsError {
    InvalidCampaign(String),
    InvalidCreative(String),
    /// The owner rules forbid it.
    Denied(String),
    /// Roblox refused, failed or answered something unreadable.
    Api(String),
    /// Local state or clock is not trustworthy.
    State(String),
}

impl std::fmt::Display for AdsError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            AdsError::InvalidCampaign(m) => write!(f, "invalid campaign: {m}"),
            AdsError::InvalidCreative(m) => write!(f, "invalid creative: {m}"),
            AdsError::Denied(m) => write!(f, "not allowed: {m}"),
            AdsError::Api(m) | AdsError::State(m) => f.write_str(m),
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
    /// Always false: a draft never spends. Live spend goes through `AdsManager::approve`.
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

impl AdsDraft {
    pub fn to_json(&self) -> Value {
        serde_json::to_value(self).unwrap_or_else(|_| json!({ "mode": "dry_run", "live_submittable": false }))
    }
}

// ================================================================ live client

const ADS: &str = "/ads-management/v1";
const ANALYTICS: &str = "/analytics-query-api";
const STATE_FILE: &str = "ads_state.json";
/// Folder of the data folder that holds [`STATE_FILE`]. Protected like the secrets and
/// Discord folders (`secrets::protect_data_dir`), so guarded programs and OpenRO's own
/// writers cannot reset the guessing counter or plant campaign ids.
pub const ADS_DIR: &str = "ads";
/// In the secrets folder, but with a dot: `SecretStore` (and so Settings and tool
/// adapters, which write secrets by name) cannot read, replace or clear it.
const PASSPHRASE_FILE: &str = "ads_owner.pbkdf2";
const PBKDF2_ROUNDS: u32 = 600_000;
const MIN_PASSPHRASE_CHARS: usize = 12;
const FREE_ATTEMPTS: u32 = 5;
const LOCK_SECS: u64 = 15 * 60;
const PROPOSAL_TTL_SECS: u64 = 60 * 60;
const MAX_PROPOSALS: usize = 20;
const CLOCK_SLACK_SECS: u64 = 5 * 60;
const TICK_SECS: u64 = 15 * 60;
const TICK_BUDGET: Duration = Duration::from_secs(60);
const MAX_PAGES: usize = 50;
const DAY_SECS: u64 = 86_400;
// When a click rate may be judged, and what makes an ad a loser (module doc, Optimiser).
const PAUSE_AFTER_SECS: u64 = 3 * DAY_SECS;
const DATA_LAG_SECS: u64 = 2 * DAY_SECS;
const MIN_IMPRESSIONS: f64 = 2_000.0;
const MIN_EXPECTED_CLICKS: f64 = 60.0;
const MIN_BEST_CLICKS: f64 = 100.0;
const LOSER_CTR_RATIO: f64 = 1.5;
const LOSER_Z: f64 = 2.58;
const MIN_LIVE_ADS: usize = 2;
// Budget raises are only ever suggested.
const RAISE_AFTER_SECS: u64 = 7 * DAY_SECS;
const RAISE_GAP_SECS: u64 = 3 * DAY_SECS;
const RAISE_STEP_PERCENT: u64 = 25;

/// Serialises every read-modify-write of the state file, and passphrase checks.
static STATE_LOCK: Mutex<()> = Mutex::new(());

fn lock() -> MutexGuard<'static, ()> {
    STATE_LOCK.lock().unwrap_or_else(|e| e.into_inner())
}

fn denied<T>(msg: impl Into<String>) -> Result<T, AdsError> {
    Err(AdsError::Denied(msg.into()))
}

fn api_err<T>(msg: impl Into<String>) -> Result<T, AdsError> {
    Err(AdsError::Api(msg.into()))
}

/// A campaign as the Ads API creates it. Money is micro-USD (`5_000_000` = $5).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct CampaignSpec {
    pub name: String,
    /// `PLAYS`, `ENGAGEMENT` or `ROBUX_SPEND`, as `campaign_options` allows.
    pub objective: String,
    /// `ADS_CREDIT` or `CREDIT_CARD`.
    pub payment_type: String,
    pub target_universe_id: String,
    /// Roblox image asset ids: the approved thumbnails.
    pub creative_asset_ids: Vec<String>,
    /// `DAILY` or `LIFETIME`.
    pub budget_type: String,
    pub budget_micros: u64,
    /// RFC 3339 UTC.
    pub start_time: String,
    pub duration_days: u32,
    #[serde(default)]
    pub billing_account_id: Option<String>,
    #[serde(default)]
    pub targeting: Option<Value>,
}

impl CampaignSpec {
    fn check(&self) -> Result<(), AdsError> {
        let bad = |m: &str| Err(AdsError::InvalidCampaign(m.into()));
        let name = self.name.trim();
        if name.is_empty() || name.len() > MAX_CAMPAIGN_NAME_BYTES || name.chars().any(char::is_control) {
            return bad("name must be 1..=120 printable characters");
        }
        if !["PLAYS", "ENGAGEMENT", "ROBUX_SPEND"].contains(&self.objective.as_str()) {
            return bad("objective must be PLAYS, ENGAGEMENT or ROBUX_SPEND");
        }
        if !["ADS_CREDIT", "CREDIT_CARD"].contains(&self.payment_type.as_str()) {
            return bad("payment type must be ADS_CREDIT or CREDIT_CARD");
        }
        if !["DAILY", "LIFETIME"].contains(&self.budget_type.as_str()) || self.budget_micros == 0 {
            return bad("budget must be DAILY or LIFETIME and greater than zero");
        }
        if !(1..=3650).contains(&self.duration_days) {
            return bad("duration must be 1..=3650 days");
        }
        if self.start_time.is_empty() || self.start_time.len() > 40 || !self.start_time.bytes().all(|b| b.is_ascii_graphic()) {
            return bad("start time must be an RFC 3339 UTC timestamp");
        }
        let unique: std::collections::BTreeSet<_> = self.creative_asset_ids.iter().collect();
        if unique.is_empty() || unique.len() != self.creative_asset_ids.len() || unique.len() > MAX_CREATIVE_VARIANTS {
            return bad("give 1..=8 different thumbnail asset ids");
        }
        for id in self.creative_asset_ids.iter().chain([&self.target_universe_id]) {
            roblox_id(id)?;
        }
        if let Some(id) = &self.billing_account_id {
            check_id(id)?;
        }
        if self.targeting.as_ref().is_some_and(|t| !t.is_object()) {
            return bad("targeting must be an object");
        }
        Ok(())
    }

    fn body(&self) -> Value {
        let mut body = json!({
            "name": self.name.trim(),
            "objective": self.objective,
            "paymentType": self.payment_type,
            "targetUniverseId": self.target_universe_id,
            "creativeAssetIds": self.creative_asset_ids,
            "budget": { "type": self.budget_type, "amountMicros": self.budget_micros.to_string() },
            "schedule": { "startTime": self.start_time, "durationInDays": self.duration_days },
            // Auto-reload converts more Robux into credit: never switched on here.
            "autoReloadAdCreditEnabled": false,
        });
        if let Some(id) = &self.billing_account_id {
            body["billingAccountId"] = json!(id);
        }
        if let Some(t) = &self.targeting {
            body["targeting"] = t.clone();
        }
        body
    }

    fn terms(&self) -> Terms {
        Terms {
            budget_type: self.budget_type.clone(),
            budget_micros: self.budget_micros,
            duration_days: self.duration_days,
            creative_asset_ids: sorted(&self.creative_asset_ids),
        }
    }

    /// Same spec, same key: retrying after a timeout cannot make a second campaign
    /// (Roblox returns the original for 24 hours).
    fn idempotency_key(&self) -> String {
        let h = sha256_hex(&serde_json::to_vec(&self.body()).unwrap_or_default());
        format!("{}-{}-4{}-8{}-{}", &h[..8], &h[8..12], &h[13..16], &h[17..20], &h[20..32])
    }
}

/// What an approval allows a campaign to be.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
struct Terms {
    budget_type: String,
    budget_micros: u64,
    duration_days: u32,
    creative_asset_ids: Vec<String>,
}

impl Terms {
    fn total_micros(&self) -> u64 {
        match self.budget_type.as_str() {
            "DAILY" => self.budget_micros.saturating_mul(self.duration_days.into()),
            _ => self.budget_micros,
        }
    }

    fn describe(&self) -> String {
        format!(
            "{} {} over {} days (at most {} in total), thumbnails {}",
            self.budget_type,
            usd(self.budget_micros),
            self.duration_days,
            usd(self.total_micros()),
            self.creative_asset_ids.join(", ")
        )
    }
}

/// What the caller asks the owner to approve.
#[derive(Clone, Debug, Deserialize)]
#[serde(tag = "action", rename_all = "snake_case")]
pub enum SpendRequest {
    Create { spec: CampaignSpec },
    Resume { campaign_id: String },
    IncreaseBudget { campaign_id: String, to_micros: u64 },
    ResumeAd { campaign_id: String, ad_id: String },
}

/// The experience a campaign advertises and the account billed for it.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
struct Payer {
    universe_id: String,
    /// As Roblox reports it; it may leave it out.
    billing_account_id: Option<String>,
}

impl Payer {
    fn of(campaign: &Value) -> Result<Payer, AdsError> {
        Ok(Payer {
            universe_id: text(campaign, "/targetUniverseId")?.to_string(),
            billing_account_id: campaign["billingAccountId"].as_str().filter(|s| !s.is_empty()).map(String::from),
        })
    }

    fn describe(&self) -> String {
        let billed = self.billing_account_id.as_ref().map_or_else(
            || "billing account not reported by Roblox (check Ads Manager)".to_string(),
            |id| format!("billed to account {id}"),
        );
        format!("experience {}, {billed}", self.universe_id)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
enum Action {
    Create { spec: CampaignSpec },
    Resume { campaign_id: String, payer: Payer, terms: Terms },
    IncreaseBudget { campaign_id: String, payer: Payer, from_micros: u64, terms: Terms },
    ResumeAd { campaign_id: String, payer: Payer, ad_id: String, creative_asset_id: String },
}

impl Action {
    fn summary(&self) -> String {
        match self {
            Action::Create { spec } => format!(
                "CREATE campaign {:?} for experience {}, billed to {}: {}; objective {}, paid by {}, starting {}, targeting {}",
                spec.name.trim(),
                spec.target_universe_id,
                // Roblox bills the key owner's personal account when none is named.
                spec.billing_account_id.as_ref().map_or("your personal account".to_string(), |id| format!("account {id}")),
                spec.terms().describe(),
                spec.objective,
                spec.payment_type,
                spec.start_time,
                spec.targeting.as_ref().map_or("everyone".to_string(), Value::to_string),
            ),
            Action::Resume { campaign_id, payer, terms } => {
                format!("RESUME campaign {campaign_id} for {}: {}", payer.describe(), terms.describe())
            }
            Action::IncreaseBudget { campaign_id, payer, from_micros, terms } => format!(
                "RAISE the budget of campaign {campaign_id} for {} from {}: {}",
                payer.describe(),
                usd(*from_micros),
                terms.describe()
            ),
            Action::ResumeAd { campaign_id, payer, ad_id, creative_asset_id } => format!(
                "RESUME ad {ad_id} (thumbnail {creative_asset_id}) in campaign {campaign_id} for {}",
                payer.describe()
            ),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct Pending {
    digest: String,
    nonce: String,
    created: u64,
    action: Action,
}

impl Pending {
    fn digest_of(nonce: &str, created: u64, action: &Action) -> String {
        sha256_hex(&serde_json::to_vec(&(nonce, created, action)).unwrap_or_default())
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct Approved {
    universe_id: String,
    terms: Terms,
    total_micros: u64,
    /// Largest budget amount approved; lowering leaves it, since a decrease is delayed.
    peak_micros: u64,
    approval_digest: String,
    approved_at: u64,
    /// First optimiser pass that saw it serving; cleared when it stops or is resumed.
    #[serde(default)]
    serving_since: Option<u64>,
    #[serde(default)]
    raised_at: Option<u64>,
    #[serde(default)]
    last_pause: Option<AdPause>,
}

impl Approved {
    /// What the owner could consider, never something this module does.
    fn next_raise(&self) -> Value {
        let budget = self.terms.budget_micros;
        let not_before = self.serving_since.map(|since| {
            let after_raise = self.raised_at.map_or(0, |at| at.saturating_add(RAISE_GAP_SECS));
            since.saturating_add(RAISE_AFTER_SECS).max(after_raise)
        });
        json!({
            "max_budget_micros": budget.saturating_add(budget.saturating_mul(RAISE_STEP_PERCENT) / 100),
            "not_before": not_before,
        })
    }
}

/// The last ad paused for its click rate, with the numbers behind it.
#[derive(Clone, Debug, Serialize, Deserialize)]
struct AdPause {
    at: u64,
    ad_id: String,
    impressions: f64,
    clicks: f64,
    best_ad_id: String,
    best_impressions: f64,
    best_clicks: f64,
    /// End of the data judged.
    data_until: String,
    /// Roblox confirmed the pause. When false, check Ads Manager.
    done: bool,
}

/// What an approval is for, as far as the optimiser's waits are concerned.
#[derive(Clone, Copy)]
enum Approval {
    Create,
    Resume,
    Raise,
}

type Campaigns = BTreeMap<String, Approved>;

#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
struct State {
    proposals: Vec<Pending>,
    campaigns: BTreeMap<String, Approved>,
    failed_attempts: u32,
    locked_until: u64,
    clock_high_water: u64,
    last_tick: u64,
}

impl State {
    /// Current time, refused when it is earlier than a time already seen.
    fn clock(&mut self) -> Result<u64, AdsError> {
        let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
        if now == 0 || now.saturating_add(CLOCK_SLACK_SECS) < self.clock_high_water {
            return Err(AdsError::State(
                "the system clock is earlier than a time already recorded; fix the clock first".into(),
            ));
        }
        self.clock_high_water = self.clock_high_water.max(now);
        Ok(now)
    }
}

/// A pending approval, safe to show to anyone.
#[derive(Clone, Debug, Serialize)]
pub struct Proposal {
    pub digest: String,
    pub summary: String,
    pub expires_in_secs: u64,
}

#[derive(Clone, Copy, Debug, Default, Serialize)]
pub struct AdStats {
    pub impressions: Option<f64>,
    pub clicks: Option<f64>,
    pub spend_usd: Option<f64>,
    /// A point was projected, not significant or unreadable: do not judge.
    pub suspect: bool,
}

// ---------------------------------------------------------------- passphrase

/// Store the owner passphrase as a salted slow hash. Works only while none is set.
/// For the terminal command and tests: **never expose this over HTTP or to the agent**.
pub fn set_owner_passphrase(store: &SecretStore, passphrase: &str) -> Result<(), AdsError> {
    let _guard = lock();
    outside_projects(store.dir())?;
    let path = store.dir().join(PASSPHRASE_FILE);
    if path.exists() {
        return denied(format!("a passphrase is already set; to reset it, delete {} by hand", path.display()));
    }
    let passphrase = passphrase.trim();
    if passphrase.chars().count() < MIN_PASSPHRASE_CHARS {
        return denied(format!("use at least {MIN_PASSPHRASE_CHARS} characters"));
    }
    let salt: [u8; 16] = random()?;
    let mut hash = [0u8; 32];
    pbkdf2::derive(
        pbkdf2::PBKDF2_HMAC_SHA256,
        std::num::NonZeroU32::new(PBKDF2_ROUNDS).expect("nonzero"),
        &salt,
        passphrase.as_bytes(),
        &mut hash,
    );
    let record = format!("pbkdf2-sha256${PBKDF2_ROUNDS}${}${}", hex(&salt), hex(&hash));
    write_new_private(store.dir(), &path, &record)
        .map_err(|e| AdsError::State(format!("cannot save the passphrase hash: {e}")))
}

fn write_new_private(dir: &Path, path: &Path, text: &str) -> std::io::Result<()> {
    let mut file = std::fs::OpenOptions::new();
    file.write(true).create_new(true);
    std::fs::create_dir_all(dir)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
        std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700))?;
        file.mode(0o600);
    }
    file.open(path)?.write_all(text.as_bytes())
}

/// Project file tools write anywhere under a project folder, so approval state
/// inside one could be rewritten by the agent.
fn outside_projects(dir: &Path) -> Result<(), AdsError> {
    let full = std::fs::canonicalize(dir).or_else(|_| std::path::absolute(dir));
    let full = full.map_err(|e| AdsError::State(format!("cannot resolve {}: {e}", dir.display())))?;
    match full.ancestors().find(|a| crate::projects::is_project_dir(a)) {
        Some(root) => denied(format!(
            "{} is inside the project folder {}, where the agent can edit files; move the data folder out",
            dir.display(),
            root.display()
        )),
        None => Ok(()),
    }
}

/// `openro-rs --set-ads-passphrase`: typed twice at a terminal, not echoed.
pub fn set_owner_passphrase_from_terminal(store: &SecretStore) -> Result<(), AdsError> {
    if !std::io::stdin().is_terminal() {
        return denied("the passphrase can only be typed at an interactive terminal");
    }
    let first = read_hidden("New ads passphrase (12 or more characters): ")?;
    if first != read_hidden("Same passphrase again: ")? {
        return denied("the two entries differ; nothing was saved");
    }
    set_owner_passphrase(store, &first)
}

fn read_hidden(prompt: &str) -> Result<String, AdsError> {
    let echo = |mode: &str| crate::spawn::host("stty").arg(mode).status().is_ok_and(|s| s.success());
    eprint!("{prompt}");
    let _ = std::io::stderr().flush();
    if !echo("-echo") {
        return denied("cannot turn terminal echo off, so the passphrase was not read");
    }
    let mut line = String::new();
    let read = std::io::stdin().read_line(&mut line);
    echo("echo");
    eprintln!();
    read.map_err(|e| AdsError::Denied(format!("could not read: {e}")))?;
    Ok(line.trim().to_string())
}

/// Whether the owner passphrase has been set at a terminal.
pub fn owner_passphrase_set(store: &SecretStore) -> bool {
    store.dir().join(PASSPHRASE_FILE).is_file()
}

/// Check the owner passphrase for an action outside ads (the Discord switches that open
/// things up). Same hash, same guessing limit as ads approvals, with its own counter
/// in `counter` (keep it in a protected folder so a script cannot reset it).
pub fn check_owner_passphrase(store: &SecretStore, counter: &Path, entered: &str) -> Result<(), AdsError> {
    #[derive(Default, Serialize, Deserialize)]
    #[serde(default)]
    struct Tries {
        failed_attempts: u32,
        locked_until: u64,
    }
    static LOCK: Mutex<()> = Mutex::new(());
    let _guard = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let Ok(stored) = std::fs::read_to_string(store.dir().join(PASSPHRASE_FILE)) else {
        return denied("no owner passphrase is set: run `openro-rs --set-ads-passphrase` in a terminal first");
    };
    if entered.trim().is_empty() {
        return denied("type the owner passphrase");
    }
    let mut tries: Tries = std::fs::read(counter).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    if now < tries.locked_until {
        return denied(format!("locked for {} more minutes after wrong passphrases", (tries.locked_until - now).div_ceil(60)));
    }
    let save = |t: &Tries| {
        std::fs::write(counter, serde_json::to_vec(t).unwrap_or_default())
            .map_err(|e| AdsError::State(format!("cannot record the passphrase try: {e}")))
    };
    // Count the try before checking it, so interrupting cannot buy free guesses.
    tries.failed_attempts = tries.failed_attempts.saturating_add(1);
    if tries.failed_attempts >= FREE_ATTEMPTS {
        tries.locked_until = now + (LOCK_SECS << (tries.failed_attempts - FREE_ATTEMPTS).min(6));
    }
    save(&tries)?;
    if !passphrase_matches(stored.trim(), entered) {
        return denied("wrong passphrase");
    }
    save(&Tries::default())
}

fn passphrase_matches(stored: &str, entered: &str) -> bool {
    let mut parts = stored.split('$');
    let (Some("pbkdf2-sha256"), Some(rounds), Some(salt), Some(hash)) =
        (parts.next(), parts.next(), parts.next(), parts.next())
    else {
        return false;
    };
    let rounds = rounds.parse::<u32>().ok().filter(|r| *r >= PBKDF2_ROUNDS);
    let (Some(rounds), Some(salt), Some(hash)) =
        (rounds.and_then(std::num::NonZeroU32::new), unhex(salt), unhex(hash))
    else {
        return false;
    };
    pbkdf2::verify(pbkdf2::PBKDF2_HMAC_SHA256, rounds, &salt, entered.trim().as_bytes(), &hash).is_ok()
}

fn random<const N: usize>() -> Result<[u8; N], AdsError> {
    let mut out = [0u8; N];
    SystemRandom::new()
        .fill(&mut out)
        .map_err(|_| AdsError::State("the system random source failed".into()))?;
    Ok(out)
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn unhex(s: &str) -> Option<Vec<u8>> {
    if !s.len().is_multiple_of(2) || !s.is_ascii() {
        return None;
    }
    (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).ok()).collect()
}

// ------------------------------------------------------------------- helpers

/// Anything that goes into a URL path or query.
fn check_id(id: &str) -> Result<(), AdsError> {
    if id.is_empty() || id.len() > 64 || !id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-') {
        return Err(AdsError::InvalidCampaign("invalid id".into()));
    }
    Ok(())
}

/// Experience and asset ids are decimal numbers.
fn roblox_id(id: &str) -> Result<(), AdsError> {
    if id.is_empty() || id.len() > 20 || !id.bytes().all(|b| b.is_ascii_digit()) {
        return Err(AdsError::InvalidCampaign("experience and asset ids are numbers".into()));
    }
    Ok(())
}

fn usd(micros: u64) -> String {
    format!("${}.{:02}", micros / 1_000_000, micros % 1_000_000 / 10_000)
}

fn sorted(ids: &[String]) -> Vec<String> {
    let mut out = ids.to_vec();
    out.sort();
    out
}

fn text<'a>(v: &'a Value, pointer: &str) -> Result<&'a str, AdsError> {
    v.pointer(pointer)
        .and_then(Value::as_str)
        .ok_or_else(|| AdsError::Api(format!("Roblox's answer has no {pointer}")))
}

/// A campaign's budget: `(type, amount now, pending decrease)`.
fn budget(c: &Value) -> Result<(&str, u64, Option<u64>), AdsError> {
    let micros = |s: &str| s.parse::<u64>().or_else(|_| api_err("unreadable budget amount"));
    let pending = match c.pointer("/budget/scheduledAmountMicros").and_then(Value::as_str) {
        Some(s) if !s.is_empty() => Some(micros(s)?),
        _ => None,
    };
    Ok((text(c, "/budget/type")?, micros(text(c, "/budget/amountMicros")?)?, pending))
}

fn duration_days(c: &Value) -> Result<u32, AdsError> {
    c.pointer("/schedule/durationInDays")
        .and_then(Value::as_u64)
        .and_then(|d| u32::try_from(d).ok())
        .ok_or_else(|| AdsError::Api("Roblox's answer has no schedule length".into()))
}

/// The campaign's current terms, taking the larger amount while a decrease is pending.
fn live_terms(c: &Value) -> Result<Terms, AdsError> {
    let (kind, amount, pending) = budget(c)?;
    let creatives = c
        .get("creativeAssetIds")
        .and_then(Value::as_array)
        .and_then(|a| a.iter().map(|v| v.as_str().map(String::from)).collect::<Option<Vec<_>>>())
        .ok_or_else(|| AdsError::Api("Roblox's answer has no thumbnails".into()))?;
    if c.get("status").and_then(Value::as_str) == Some("CANCELLED") {
        return denied("a cancelled campaign cannot be changed");
    }
    let duration_days = duration_days(c)?;
    if duration_days == 0 {
        return denied("this campaign has no end date (durationInDays 0), so its cost has no limit; it cannot be approved");
    }
    Ok(Terms {
        budget_type: kind.to_string(),
        budget_micros: amount.max(pending.unwrap_or(0)),
        duration_days,
        creative_asset_ids: sorted(&creatives),
    })
}

// ------------------------------------------------------------------- manager

/// Cheap to build per request; all durable state lives in `<data_dir>/ads_state.json`.
pub struct AdsManager {
    data_dir: PathBuf,
    store: SecretStore,
    base: String,
    tick_secs: u64,
}

/// The build switch for real spend (false): approvals then work only against a loopback
/// test server. [`AdsManager::status`]'s `real_spend_enabled` is also true there.
pub fn real_spend_switch() -> bool {
    REAL_SPEND_ENABLED
}

impl AdsManager {
    pub fn new(data_dir: &Path) -> Self {
        Self::with_base(data_dir, SecretStore::for_data_dir(data_dir), opencloud::base_url())
    }

    pub fn with_base(data_dir: &Path, store: SecretStore, base: impl Into<String>) -> Self {
        Self { data_dir: data_dir.to_path_buf(), store, base: base.into(), tick_secs: TICK_SECS }
    }

    /// Minimum seconds between optimiser passes (default 900).
    pub fn tick_every(mut self, secs: u64) -> Self {
        self.tick_secs = secs;
        self
    }

    fn spend_enabled(&self) -> bool {
        REAL_SPEND_ENABLED || crate::config::is_loopback_test_base(&self.base)
    }

    // ------------------------------------------------------------ state

    fn load(&self) -> Result<State, AdsError> {
        match std::fs::read(self.state_dir().join(STATE_FILE)) {
            Ok(bytes) => serde_json::from_slice(&bytes).map_err(|_| {
                AdsError::State(format!("{STATE_FILE} is unreadable; nothing can be approved until it is repaired"))
            }),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(State::default()),
            Err(e) => Err(AdsError::State(format!("cannot read {STATE_FILE}: {e}"))),
        }
    }

    fn save(&self, state: &State) -> Result<(), AdsError> {
        let fail = |e: std::io::Error| AdsError::State(format!("cannot save {STATE_FILE}: {e}"));
        let dir = self.state_dir();
        std::fs::create_dir_all(&dir).map_err(fail)?;
        let tmp = dir.join(format!(".{STATE_FILE}.tmp"));
        let bytes = serde_json::to_vec_pretty(state).map_err(|e| AdsError::State(e.to_string()))?;
        std::fs::write(&tmp, bytes).map_err(fail)?;
        std::fs::rename(&tmp, dir.join(STATE_FILE)).map_err(fail)
    }

    fn state_dir(&self) -> PathBuf {
        self.data_dir.join(ADS_DIR)
    }

    /// Mode, caps and pending approvals. No network, no secrets.
    pub fn status(&self) -> Value {
        let _guard = lock();
        let (state, error) = match self.load() {
            Ok(s) => (s, Value::Null),
            Err(e) => (State::default(), json!(e.to_string())),
        };
        let cap = state.campaigns.values().fold(0u64, |sum, a| sum.saturating_add(a.terms.budget_micros));
        json!({
            "mode": if state.campaigns.is_empty() { "dry_run" } else { "live" },
            "approved_cap_micros": cap,
            "campaigns": state.campaigns.iter()
                .map(|(id, a)| {
                    let mut v = json!(a);
                    v["next_raise"] = a.next_raise();
                    (id.clone(), v)
                })
                .collect::<serde_json::Map<_, _>>(),
            "proposals": state.proposals.iter()
                .map(|p| json!({ "digest": p.digest, "summary": p.action.summary(), "created": p.created }))
                .collect::<Vec<_>>(),
            "passphrase_set": self.store.dir().join(PASSPHRASE_FILE).is_file(),
            "locked_until": state.locked_until,
            "optimises_on": "click_through_rate",
            "real_spend_enabled": self.spend_enabled(),
            "error": error,
        })
    }

    // ------------------------------------------------------------ HTTP

    fn client(&self) -> Result<Client, AdsError> {
        let resolve = |_: &str| None;
        let ctx = Ctx { data_dir: &self.data_dir, store: self.store.clone(), resolve: &resolve, active_project: None };
        Client::new_with_base(&ctx, self.base.clone()).map_err(|e| AdsError::Api(e.msg))
    }

    fn send(client: &Client, method: &str, path: &str, body: Option<&Value>) -> Result<Value, AdsError> {
        let bytes = body.map(|b| b.to_string().into_bytes());
        client
            .json(method, path, body.map(|_| "application/json"), bytes.as_deref())
            .map_err(|e| AdsError::Api(e.msg))
    }

    fn get(&self, path: &str) -> Result<Value, AdsError> {
        Self::send(&self.client()?, "GET", path, None)
    }

    /// Follow `nextPageToken` to the end: a page may be empty while more remain.
    fn pages(client: &Client, path: &str, field: &str) -> Result<Vec<Value>, AdsError> {
        let mut out = Vec::new();
        let mut token = String::new();
        for _ in 0..MAX_PAGES {
            let url = match token.is_empty() {
                true => path.to_string(),
                false => format!("{path}{}pageToken={}", if path.contains('?') { '&' } else { '?' }, encode(&token)),
            };
            let page = Self::send(client, "GET", &url, None)?;
            if let Some(items) = page.get(field).and_then(Value::as_array) {
                out.extend(items.iter().cloned());
            }
            match page.get("nextPageToken").and_then(Value::as_str) {
                Some(next) if !next.is_empty() => token = next.to_string(),
                _ => return Ok(out),
            }
        }
        api_err("too many result pages")
    }

    // ------------------------------------------------------------ reads

    pub fn advertisable_universes(&self) -> Result<Value, AdsError> {
        self.get(&format!("{ADS}/advertisable-universes"))
    }

    pub fn campaign_options(&self, universe_id: &str) -> Result<Value, AdsError> {
        roblox_id(universe_id)?;
        self.get(&format!("{ADS}/campaign-options?universeId={universe_id}"))
    }

    pub fn billing_accounts(&self) -> Result<Vec<Value>, AdsError> {
        Self::pages(&self.client()?, &format!("{ADS}/billing-accounts"), "billingAccounts")
    }

    pub fn billing_account(&self, id: &str) -> Result<Value, AdsError> {
        check_id(id)?;
        self.get(&format!("{ADS}/billing-accounts/{id}"))
    }

    pub fn campaigns(&self, universe_id: Option<&str>) -> Result<Vec<Value>, AdsError> {
        let query = match universe_id {
            Some(id) => {
                roblox_id(id)?;
                format!("?targetUniverseIds={id}")
            }
            None => String::new(),
        };
        Self::pages(&self.client()?, &format!("{ADS}/campaigns{query}"), "campaigns")
    }

    pub fn campaign(&self, campaign_id: &str) -> Result<Value, AdsError> {
        check_id(campaign_id)?;
        self.get(&format!("{ADS}/campaigns/{campaign_id}"))
    }

    pub fn ads_of(&self, campaign_id: &str) -> Result<Vec<Value>, AdsError> {
        check_id(campaign_id)?;
        Self::pages(&self.client()?, &format!("{ADS}/campaigns/{campaign_id}/ads"), "ads")
    }

    /// Per-ad totals between two RFC 3339 times.
    pub fn metrics(
        &self,
        universe_id: &str,
        campaign_id: &str,
        start: &str,
        end: &str,
    ) -> Result<BTreeMap<String, AdStats>, AdsError> {
        Self::metrics_with(&self.client()?, universe_id, campaign_id, start, end)
    }

    fn metrics_with(
        client: &Client,
        universe_id: &str,
        campaign_id: &str,
        start: &str,
        end: &str,
    ) -> Result<BTreeMap<String, AdStats>, AdsError> {
        roblox_id(universe_id)?;
        check_id(campaign_id)?;
        let mut out: BTreeMap<String, AdStats> = BTreeMap::new();
        let mut any_clicks = false;
        for metric in ["SponsoredAdsImpressions", "SponsoredAdsClicks", "SponsoredAdsSpendUsd"] {
            let query = json!({
                "metric": metric,
                "granularity": "None",
                "startTime": start,
                "endTime": end,
                "breakdown": ["AdId"],
                "filter": [{ "dimension": "CampaignId", "values": [campaign_id], "operation": "In" }],
                "limit": 100,
            });
            let path = format!("{ANALYTICS}/v1/universes/{universe_id}/metrics");
            let mut op = Self::send(client, "POST", &path, Some(&query))?;
            for _ in 0..3 {
                if op.get("done").and_then(Value::as_bool) == Some(true) {
                    break;
                }
                let next = text(&op, "/path")?.trim_start_matches('/').to_string();
                if !next.starts_with("v1/universes/") || next.contains("..") || next.contains(['?', '#']) {
                    return api_err("unexpected analytics operation path");
                }
                std::thread::sleep(Duration::from_secs(1));
                op = Self::send(client, "GET", &format!("{ANALYTICS}/{next}"), None)?;
            }
            let series = op
                .pointer("/response/values")
                .and_then(Value::as_array)
                .filter(|_| op.get("done").and_then(Value::as_bool) == Some(true) && op.get("error").is_none())
                .ok_or_else(|| AdsError::Api(format!("no result for {metric}")))?;
            for s in series {
                let ad = s
                    .get("breakdowns")
                    .and_then(Value::as_array)
                    .and_then(|b| b.iter().find(|d| d["dimension"] == "AdId"))
                    .and_then(|d| d["value"].as_str());
                let (Some(ad), Some(points)) = (ad, s.get("dataPoints").and_then(Value::as_array)) else {
                    return api_err(format!("unreadable series in {metric}"));
                };
                let stats = out.entry(ad.to_string()).or_default();
                let mut sum = None;
                for p in points {
                    match p["value"].as_f64().filter(|v| v.is_finite() && *v >= 0.0) {
                        Some(v) => sum = Some(sum.unwrap_or(0.0) + v),
                        None => stats.suspect = true,
                    }
                    if p.get("status").is_some_and(|s| !s.is_null() && s != "Valid") {
                        stats.suspect = true;
                    }
                }
                match metric {
                    "SponsoredAdsImpressions" => stats.impressions = sum,
                    "SponsoredAdsClicks" => {
                        stats.clicks = sum;
                        any_clicks = true;
                    }
                    _ => stats.spend_usd = sum,
                }
            }
        }
        // An ad left out of a click report that lists other ads had none.
        if any_clicks {
            for s in out.values_mut() {
                s.clicks.get_or_insert(0.0);
            }
        }
        Ok(out)
    }

    // ------------------------------------------------------------ free actions

    /// Roblox's dry run: every create check, nothing created.
    pub fn validate(&self, spec: &CampaignSpec) -> Result<Value, AdsError> {
        spec.check()?;
        Self::send(&self.client()?, "POST", &format!("{ADS}/campaigns:validate"), Some(&spec.body()))
    }

    /// Upload a local image and register it as an ad creative. Spends nothing.
    /// The caller must confine `path` to the project folder.
    pub fn upload_creative(&self, path: &Path, universe_id: &str) -> Result<Value, AdsError> {
        roblox_id(universe_id)?;
        let client = self.client()?;
        let (asset_id, moderation) = client.upload_image(&self.data_dir, path).map_err(|e| AdsError::Api(e.msg))?;
        let body = json!({ "assetId": asset_id, "universeId": universe_id }).to_string();
        let (status, answer) = client
            .call("POST", &format!("{ADS}/creatives"), Some("application/json"), Some(body.as_bytes()))
            .map_err(|e| AdsError::Api(e.msg))?;
        // 409: already in the library.
        if status != 409 {
            client.check(status, &answer).map_err(|e| AdsError::Api(e.msg))?;
        }
        Ok(json!({ "asset_id": asset_id, "moderation": moderation }))
    }

    fn patch(client: &Client, path: &str, body: Value) -> Result<Value, AdsError> {
        Self::send(client, "PATCH", &format!("{ADS}/campaigns/{path}"), Some(&body))
    }

    pub fn pause_campaign(&self, campaign_id: &str) -> Result<Value, AdsError> {
        check_id(campaign_id)?;
        Self::patch(&self.client()?, campaign_id, json!({ "status": "PAUSED" }))
    }

    pub fn pause_ad(&self, campaign_id: &str, ad_id: &str) -> Result<Value, AdsError> {
        check_id(campaign_id)?;
        check_id(ad_id)?;
        Self::patch(&self.client()?, &format!("{campaign_id}/ads/{ad_id}"), json!({ "status": "PAUSED" }))
    }

    /// Lower a budget. Refused unless strictly below both the current amount and any
    /// pending one; Roblox applies it at the next midnight of the billing time zone.
    pub fn lower_budget(&self, campaign_id: &str, micros: u64) -> Result<Value, AdsError> {
        let current = self.campaign(campaign_id)?;
        let (_, amount, pending) = budget(&current)?;
        let floor = pending.map_or(amount, |p| p.min(amount));
        if micros == 0 || micros >= floor {
            return denied(format!("a lower budget must be above zero and below {}", usd(floor)));
        }
        let answer = Self::patch(
            &self.client()?,
            campaign_id,
            json!({ "budget": { "amountMicros": micros.to_string() } }),
        )?;
        let _guard = lock();
        if let Ok(mut state) = self.load() {
            if let Some(a) = state.campaigns.get_mut(campaign_id) {
                a.terms.budget_micros = a.terms.budget_micros.min(micros);
                if a.terms.budget_type == "LIFETIME" {
                    a.total_micros = a.total_micros.min(micros);
                }
                self.save(&state)?;
            }
        }
        Ok(answer)
    }

    // ------------------------------------------------------------ approval

    /// Refuse a budget under the experience's minimum, as `campaign-options` gives it.
    /// Without a readable minimum nothing is proposed.
    fn check_minimum(&self, universe_id: &str, budget_type: &str, micros: u64, duration_days: u32) -> Result<(), AdsError> {
        let options = self.campaign_options(universe_id)?;
        let minimum = options["budgetConstraints"]
            .as_array()
            .and_then(|all| all.iter().find(|c| c["budgetType"] == budget_type))
            .and_then(|c| c["minimumAmountMicros"].as_str()?.parse::<u64>().ok());
        let Some(mut minimum) = minimum else {
            return api_err("Roblox gave no readable minimum budget for this experience, so nothing was proposed");
        };
        // A lifetime minimum is per day of the schedule.
        if budget_type == "LIFETIME" {
            minimum = minimum.saturating_mul(duration_days.into());
        }
        if micros < minimum {
            return Err(AdsError::InvalidCampaign(format!(
                "{} is under Roblox's minimum budget of {} for this experience",
                usd(micros),
                usd(minimum)
            )));
        }
        Ok(())
    }

    /// Record what would be spent and return its digest. Spends nothing.
    pub fn propose(&self, request: SpendRequest) -> Result<Proposal, AdsError> {
        {
            let _guard = lock();
            self.load()?;
        }
        let action = match request {
            SpendRequest::Create { spec } => {
                spec.check()?;
                self.check_minimum(&spec.target_universe_id, &spec.budget_type, spec.budget_micros, spec.duration_days)?;
                let check = self.validate(&spec)?;
                if check["valid"] != true {
                    return Err(AdsError::InvalidCampaign(format!("Roblox rejects it: {}", check["errors"])));
                }
                Action::Create { spec }
            }
            SpendRequest::Resume { campaign_id } => {
                let current = self.campaign(&campaign_id)?;
                let terms = live_terms(&current)?;
                Action::Resume { campaign_id, payer: Payer::of(&current)?, terms }
            }
            SpendRequest::IncreaseBudget { campaign_id, to_micros } => {
                let current = self.campaign(&campaign_id)?;
                let mut terms = live_terms(&current)?;
                let (_, amount, pending) = budget(&current)?;
                let from_micros = pending.map_or(amount, |p| p.min(amount));
                if to_micros <= from_micros {
                    return denied("that is not an increase; lowering needs no approval");
                }
                terms.budget_micros = to_micros;
                let payer = Payer::of(&current)?;
                self.check_minimum(&payer.universe_id, &terms.budget_type, to_micros, terms.duration_days)?;
                Action::IncreaseBudget { campaign_id, payer, from_micros, terms }
            }
            SpendRequest::ResumeAd { campaign_id, ad_id } => {
                check_id(&ad_id)?;
                let current = self.campaign(&campaign_id)?;
                live_terms(&current)?;
                let ads = self.ads_of(&campaign_id)?;
                let ad = ads.iter().find(|a| a["id"] == ad_id.as_str());
                let Some(ad) = ad else { return api_err("no such ad in that campaign") };
                let creative_asset_id = text(ad, "/creativeAssetId")?.to_string();
                Action::ResumeAd { campaign_id, payer: Payer::of(&current)?, ad_id, creative_asset_id }
            }
        };
        let _guard = lock();
        let mut state = self.load()?;
        let created = state.clock()?;
        let nonce = hex(&random::<16>()?);
        let digest = Pending::digest_of(&nonce, created, &action);
        let summary = action.summary();
        state.proposals.retain(|p| created.saturating_sub(p.created) <= PROPOSAL_TTL_SECS);
        state.proposals.push(Pending { digest: digest.clone(), nonce, created, action });
        let excess = state.proposals.len().saturating_sub(MAX_PROPOSALS);
        state.proposals.drain(..excess);
        self.save(&state)?;
        Ok(Proposal { digest, summary, expires_in_secs: PROPOSAL_TTL_SECS })
    }

    /// The only path that can start or raise spend. `passphrase` must come from the
    /// owner's own keyboard; it is checked and dropped, never stored or echoed.
    pub fn approve(&self, digest: &str, passphrase: &str) -> Result<Value, AdsError> {
        if !self.spend_enabled() {
            return denied("real ad spend is switched off in this build: some HTTP routes can still run programs, which could forge an approval. Start campaigns in Roblox Ads Manager");
        }
        if crate::tool_adapters::local_programs_allowed() {
            return denied(format!(
                "{} is on, so requests can run local programs; restart without it to approve ad spend",
                crate::tool_adapters::ALLOW_LOCAL_PROGRAMS_ENV
            ));
        }
        let pending = self.consume(digest, passphrase)?;
        self.execute(pending)
    }

    fn consume(&self, digest: &str, passphrase: &str) -> Result<Pending, AdsError> {
        let _guard = lock();
        let mut state = self.load()?;
        let now = state.clock()?;
        if now < state.locked_until {
            return denied(format!(
                "approvals are locked for {} more minutes after wrong passphrases",
                (state.locked_until - now).div_ceil(60)
            ));
        }
        let Some(index) = state.proposals.iter().position(|p| p.digest == digest) else {
            return denied("no pending proposal has that digest (each is approved once)");
        };
        let p = &state.proposals[index];
        if Pending::digest_of(&p.nonce, p.created, &p.action) != p.digest {
            return denied("the proposal changed after it was made");
        }
        if now.saturating_sub(p.created) > PROPOSAL_TTL_SECS || p.created > now + CLOCK_SLACK_SECS {
            return denied("that proposal expired; make a new one");
        }
        outside_projects(&self.data_dir)?;
        outside_projects(self.store.dir())?;
        let Ok(stored) = std::fs::read_to_string(self.store.dir().join(PASSPHRASE_FILE)) else {
            return denied("no owner passphrase is set: run `openro-rs --set-ads-passphrase` in a terminal");
        };
        // Count the try before checking it, so interrupting cannot buy free guesses.
        state.failed_attempts = state.failed_attempts.saturating_add(1);
        if state.failed_attempts >= FREE_ATTEMPTS {
            state.locked_until = now + (LOCK_SECS << (state.failed_attempts - FREE_ATTEMPTS).min(6));
        }
        self.save(&state)?;
        if !passphrase_matches(stored.trim(), passphrase) {
            return denied("wrong passphrase");
        }
        state.failed_attempts = 0;
        state.locked_until = 0;
        let pending = state.proposals.remove(index);
        self.save(&state)?;
        Ok(pending)
    }

    fn execute(&self, pending: Pending) -> Result<Value, AdsError> {
        let client = self.client()?;
        let digest = pending.digest;
        match pending.action {
            Action::Create { spec } => {
                let mut body = spec.body();
                body["idempotencyKey"] = json!(spec.idempotency_key());
                let created = Self::send(&client, "POST", &format!("{ADS}/campaigns"), Some(&body)).map_err(|e| {
                    AdsError::Api(format!(
                        "{e}. Check Ads Manager: the campaign may still exist. Approving the same plan again within 24 hours will not duplicate it"
                    ))
                })?;
                let id = text(&created, "/id")?;
                check_id(id)?;
                if let Err(e) = self.record(id, &spec.target_universe_id, spec.terms(), &digest, Approval::Create) {
                    // Unrecorded means unwatched: do not leave it running.
                    let paused = self.pause_campaign(id).is_ok();
                    return Err(AdsError::State(format!("{e}; campaign {id} paused: {paused}")));
                }
                Ok(created)
            }
            Action::Resume { campaign_id, payer, terms } => {
                let current = self.campaign(&campaign_id)?;
                if live_terms(&current)? != terms || Payer::of(&current)? != payer {
                    return denied("the campaign changed since it was proposed; propose again");
                }
                self.record(&campaign_id, &payer.universe_id, terms, &digest, Approval::Resume)?;
                Self::patch(&client, &campaign_id, json!({ "status": "ACTIVE" }))
            }
            Action::IncreaseBudget { campaign_id, payer, from_micros, terms } => {
                let current = self.campaign(&campaign_id)?;
                let now = live_terms(&current)?;
                let (_, amount, pending) = budget(&current)?;
                if pending.map_or(amount, |p| p.min(amount)) != from_micros
                    || (Terms { budget_micros: terms.budget_micros, ..now }) != terms
                    || Payer::of(&current)? != payer
                {
                    return denied("the campaign changed since it was proposed; propose again");
                }
                let amount = terms.budget_micros.to_string();
                self.record(&campaign_id, &payer.universe_id, terms, &digest, Approval::Raise)?;
                Self::patch(&client, &campaign_id, json!({ "budget": { "amountMicros": amount } }))
            }
            Action::ResumeAd { campaign_id, payer, ad_id, creative_asset_id } => {
                let approved = {
                    let _guard = lock();
                    self.load()?.campaigns.get(&campaign_id).cloned()
                };
                let Some(approved) = approved else {
                    return denied("resume the campaign itself through an approval first");
                };
                let current = self.campaign(&campaign_id)?;
                if live_terms(&current)?.budget_micros > approved.terms.budget_micros {
                    return denied("the campaign's budget is above what was approved");
                }
                if Payer::of(&current)? != payer {
                    return denied("the campaign changed since it was proposed; propose again");
                }
                if !self.ads_of(&campaign_id)?.iter().any(|a| {
                    a["id"] == ad_id.as_str() && a["creativeAssetId"] == creative_asset_id.as_str()
                }) {
                    return denied("the ad changed since it was proposed");
                }
                {
                    let _guard = lock();
                    let mut state = self.load()?;
                    if let Some(a) = state.campaigns.get_mut(&campaign_id) {
                        if !a.terms.creative_asset_ids.contains(&creative_asset_id) {
                            a.terms.creative_asset_ids.push(creative_asset_id);
                            a.terms.creative_asset_ids.sort();
                        }
                    }
                    self.save(&state)?;
                }
                Self::patch(&client, &format!("{campaign_id}/ads/{ad_id}"), json!({ "status": "ACTIVE" }))
            }
        }
    }

    fn record(
        &self,
        campaign_id: &str,
        universe_id: &str,
        terms: Terms,
        digest: &str,
        why: Approval,
    ) -> Result<(), AdsError> {
        let _guard = lock();
        let mut state = self.load()?;
        let approved_at = state.clock()?;
        let before = state.campaigns.remove(campaign_id);
        let mut approved = Approved {
            universe_id: universe_id.to_string(),
            total_micros: terms.total_micros(),
            peak_micros: terms.budget_micros,
            terms,
            approval_digest: digest.to_string(),
            approved_at,
            serving_since: before.as_ref().and_then(|a| a.serving_since),
            raised_at: before.as_ref().and_then(|a| a.raised_at),
            last_pause: before.and_then(|a| a.last_pause),
        };
        match why {
            Approval::Create => {}
            // A restart can restart Roblox's learning, so the days are counted again.
            Approval::Resume => approved.serving_since = None,
            Approval::Raise => approved.raised_at = Some(approved_at),
        }
        state.campaigns.insert(campaign_id.to_string(), approved);
        self.save(&state)
    }

    /// Change one approved campaign's record. `None` when it is no longer recorded.
    fn update<T>(&self, campaign_id: &str, change: impl FnOnce(&mut Approved) -> T) -> Result<Option<T>, AdsError> {
        let _guard = lock();
        let mut state = self.load()?;
        let Some(approved) = state.campaigns.get_mut(campaign_id) else { return Ok(None) };
        let out = change(approved);
        self.save(&state)?;
        Ok(Some(out))
    }

    // ------------------------------------------------------------ optimiser

    /// One bounded optimiser pass over approved campaigns. Call it as often as you
    /// like: it does nothing until `tick_every` has passed. It only pauses.
    pub fn tick(&self) -> Value {
        let (campaigns, now) = {
            let _guard = lock();
            let begin = || -> Result<Option<(Campaigns, u64)>, AdsError> {
                let mut state = self.load()?;
                let now = state.clock()?;
                if state.campaigns.is_empty() || now.saturating_sub(state.last_tick) < self.tick_secs {
                    return Ok(None);
                }
                state.last_tick = now;
                self.save(&state)?;
                Ok(Some((state.campaigns, now)))
            };
            match begin() {
                Ok(Some(c)) => c,
                Ok(None) => return json!({ "ran": false }),
                Err(e) => return json!({ "ran": false, "held": e.to_string() }),
            }
        };
        let client = match self.client() {
            Ok(c) => c.quick(),
            Err(e) => return json!({ "ran": false, "held": e.to_string() }),
        };
        let started = Instant::now();
        let mut actions = Vec::new();
        for (id, approved) in &campaigns {
            if started.elapsed() > TICK_BUDGET {
                actions.push(json!({ "campaign_id": id, "action": "hold", "reason": "out of time this pass" }));
                continue;
            }
            if let Err(e) = self.optimise(&client, id, approved, now, &mut actions) {
                actions.push(json!({ "campaign_id": id, "action": "hold", "reason": e.to_string() }));
            }
        }
        json!({ "ran": true, "metric": "click_through_rate", "actions": actions })
    }

    fn optimise(
        &self,
        client: &Client,
        id: &str,
        approved: &Approved,
        now: u64,
        actions: &mut Vec<Value>,
    ) -> Result<(), AdsError> {
        check_id(id)?;
        let campaign = Self::send(client, "GET", &format!("{ADS}/campaigns/{id}"), None)?;
        if text(&campaign, "/status")? != "ACTIVE" {
            self.update(id, |a| a.serving_since = None)?;
            return Ok(());
        }
        let pause = |actions: &mut Vec<Value>, ad: Option<&str>, reason: &str| {
            let path = ad.map_or(id.to_string(), |ad| format!("{id}/ads/{ad}"));
            let result = Self::patch(client, &path, json!({ "status": "PAUSED" }));
            actions.push(json!({
                "campaign_id": id,
                "ad_id": ad,
                "action": if ad.is_some() { "pause_ad" } else { "pause_campaign" },
                "reason": reason,
                "error": result.err().map(|e| e.to_string()),
            }));
        };

        // A budget we cannot read counts as over. The amount in force may exceed a
        // lowered cap until midnight, but never what was once approved.
        let within = budget(&campaign).is_ok_and(|(kind, amount, pending)| {
            kind == approved.terms.budget_type
                && amount <= approved.peak_micros
                && pending.unwrap_or(amount) <= approved.terms.budget_micros
        }) && duration_days(&campaign).is_ok_and(|d| d != 0 && d <= approved.terms.duration_days);
        if !within {
            pause(actions, None, "budget or schedule is above what the owner approved");
            return Ok(());
        }

        let ads = Self::pages(client, &format!("{ADS}/campaigns/{id}/ads"), "ads")?;
        let mut active = Vec::new();
        let mut unapproved = Vec::new();
        for ad in ads.iter().filter(|a| a["status"] == "ACTIVE") {
            let ad_id = text(ad, "/id")?;
            check_id(ad_id)?;
            let creative = ad["creativeAssetId"].as_str().unwrap_or("");
            match approved.terms.creative_asset_ids.iter().any(|c| c == creative) {
                true => active.push(ad_id),
                false => unapproved.push(ad_id),
            }
        }
        if !unapproved.is_empty() {
            if active.is_empty() {
                pause(actions, None, "no approved thumbnail is serving");
                return Ok(());
            }
            for ad in unapproved {
                pause(actions, Some(ad), "thumbnail was not approved");
            }
        }

        let start = text(&campaign, "/schedule/startTime")?;
        let spend = Self::metrics_with(client, &approved.universe_id, id, start, &opencloud::now_iso())?;
        let spent: f64 = spend.values().filter_map(|s| s.spend_usd).sum();
        if spent * 1_000_000.0 >= approved.total_micros as f64 {
            pause(actions, None, "total spend reached the approved amount");
            return Ok(());
        }

        // From here on only click rates are judged, and every doubt is a hold.
        let serving: Vec<&str> = active
            .iter()
            .copied()
            .filter(|id| ads.iter().any(|a| a["id"] == *id && a["deliveryStatus"] == "SERVING"))
            .collect();
        match self.judge(client, id, approved, &campaign, start, &serving, now)? {
            Err(reason) => actions.push(json!({ "campaign_id": id, "action": "hold", "reason": reason })),
            Ok(loser) => {
                // Written down before it is sent: a failed save means no pause, and a
                // failed send still uses up the day.
                let ad = loser.ad_id.clone();
                let claimed = self.update(id, |a| {
                    let free = a.last_pause.as_ref().is_none_or(|p| now >= p.at.saturating_add(DAY_SECS));
                    if free {
                        a.last_pause = Some(loser);
                    }
                    free
                })?;
                if claimed != Some(true) {
                    return Ok(());
                }
                pause(actions, Some(&ad), "click rate is far below the best thumbnail's; check its plays in Ads Manager");
                if actions.last().is_some_and(|a| a["error"].is_null()) {
                    self.update(id, |a| {
                        if let Some(p) = &mut a.last_pause {
                            p.done = true;
                        }
                    })?;
                }
            }
        }
        Ok(())
    }

    /// The one ad to pause for its click rate, or why none is.
    #[allow(clippy::too_many_arguments)]
    fn judge(
        &self,
        client: &Client,
        id: &str,
        approved: &Approved,
        campaign: &Value,
        start: &str,
        serving: &[&str],
        now: u64,
    ) -> Result<Result<AdPause, &'static str>, AdsError> {
        if campaign["deliveryStatus"] != "SERVING" {
            return Ok(Err("the campaign is not serving"));
        }
        let Some(since) = self.update(id, |a| *a.serving_since.get_or_insert(now))? else {
            return Ok(Err("the campaign is no longer recorded as approved"));
        };
        let learning = campaign["deliveryStatusReasons"]
            .as_array()
            .is_some_and(|r| r.iter().any(|v| v == "LEARNING"));
        if learning {
            return Ok(Err("Roblox is still learning"));
        }
        let Some(started) = opencloud::unix_from_iso(start) else {
            return Ok(Err("the campaign's start time is unreadable"));
        };
        if now < since.max(started).saturating_add(PAUSE_AFTER_SECS) {
            return Ok(Err("waiting for day 4 of serving"));
        }
        if approved.last_pause.as_ref().is_some_and(|p| now < p.at.saturating_add(DAY_SECS)) {
            return Ok(Err("one ad was already paused in the last day"));
        }
        if serving.len() <= MIN_LIVE_ADS {
            return Ok(Err("two or fewer ads are serving"));
        }
        let cutoff = now.saturating_sub(DATA_LAG_SECS) / DAY_SECS * DAY_SECS;
        if cutoff <= started {
            return Ok(Err("no full day of data is 48 hours old yet"));
        }
        let until = opencloud::iso_from_unix(cutoff as i64);
        let stats = Self::metrics_with(client, &approved.universe_id, id, start, &until)?;
        // (ad, impressions, clicks). One unreadable ad could be the best one.
        let mut rows = Vec::new();
        for ad in serving {
            let row = stats
                .get(*ad)
                .filter(|s| !s.suspect)
                .and_then(|s| Some((*ad, s.impressions?, s.clicks?)))
                .filter(|(_, shown, clicks)| *shown > 0.0 && clicks <= shown);
            let Some(row) = row else { return Ok(Err("an ad has missing or unreadable data")) };
            rows.push(row);
        }
        let rate = |(_, shown, clicks): &(&str, f64, f64)| clicks / shown;
        let Some(&best) = rows.iter().max_by(|a, b| rate(a).total_cmp(&rate(b))) else {
            return Ok(Err("no data"));
        };
        let (best_ad, best_shown, best_clicks) = best;
        if best_shown < MIN_IMPRESSIONS || best_clicks < MIN_BEST_CLICKS {
            return Ok(Err("the best click rate does not have enough views and clicks yet"));
        }
        let best_rate = rate(&best);
        let loser = rows
            .iter()
            .filter(|row| {
                let (_, shown, clicks) = **row;
                if shown < MIN_IMPRESSIONS || shown * best_rate < MIN_EXPECTED_CLICKS {
                    return false;
                }
                if rate(row) * LOSER_CTR_RATIO >= best_rate {
                    return false;
                }
                // Two-proportion z test with the pooled rate.
                let pooled = (clicks + best_clicks) / (shown + best_shown);
                let error = (pooled * (1.0 - pooled) * (1.0 / shown + 1.0 / best_shown)).sqrt();
                error > 0.0 && (best_rate - rate(row)) / error >= LOSER_Z
            })
            .min_by(|a, b| rate(a).total_cmp(&rate(b)));
        let Some(&(ad, shown, clicks)) = loser else { return Ok(Err("no ad is clearly worse than the best")) };
        Ok(Ok(AdPause {
            at: now,
            ad_id: ad.to_string(),
            impressions: shown,
            clicks,
            best_ad_id: best_ad.to_string(),
            best_impressions: best_shown,
            best_clicks,
            data_until: until,
            done: false,
        }))
    }
}

fn encode(s: &str) -> String {
    s.bytes()
        .map(|b| match b {
            b'-' | b'_' | b'.' | b'~' => (b as char).to_string(),
            b if b.is_ascii_alphanumeric() => (b as char).to_string(),
            b => format!("%{b:02X}"),
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_old_or_future_dated_proposal_is_expired() {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("no-such-test-dir");
        let dir = std::env::var_os("CARGO_TARGET_DIR").map(PathBuf::from).unwrap_or(dir).join(format!("ads-expiry-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let m = AdsManager::with_base(&dir, SecretStore::at(dir.join("secrets")), "http://127.0.0.1:1");
        let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs();
        for created in [now - PROPOSAL_TTL_SECS - 5, now + CLOCK_SLACK_SECS + 60] {
            let action = Action::ResumeAd {
                campaign_id: "c".into(),
                payer: Payer { universe_id: "1".into(), billing_account_id: None },
                ad_id: "a".into(),
                creative_asset_id: "1".into(),
            };
            let digest = Pending::digest_of("n", created, &action);
            let mut state = State::default();
            state.proposals.push(Pending { digest: digest.clone(), nonce: "n".into(), created, action });
            m.save(&state).unwrap();
            let e = m.approve(&digest, "irrelevant passphrase").unwrap_err().to_string();
            assert!(e.contains("expired"), "{created}: {e}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn break_even_math_handles_zero_and_invalid_inputs() {
        assert_eq!(break_even_cpi(2.0, 0.25), 0.5);
        assert_eq!(break_even_cpi(10.0, 0.0), 0.0);
        assert_eq!(roas(200.0, 100.0), 2.0);
        assert_eq!(roas(200.0, 0.0), 0.0);
    }
}
