//! Roblox Ads client, owner approval and optimiser against a loopback mock.
//! No real Roblox call, key or spend is involved; every value here is fake.

use openro_rs::roblox_ads::*;
use openro_rs::secrets::{SecretStore, OPENCLOUD_KEY};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU16, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

const CID: &str = "7225a97c-4f1e-4b8a-9c3d-2e5f6a7b8c9d";

fn fake_key() -> String {
    ["fake", "ads", "key", "0001"].join("-")
}

#[derive(Clone, Debug)]
struct Hit {
    method: String,
    path: String,
    head: String,
    body: Vec<u8>,
}

impl Hit {
    fn json(&self) -> Value {
        serde_json::from_slice(&self.body).unwrap_or(Value::Null)
    }
}

/// What the fake Roblox currently holds. Tests mutate it, then assert on `hits`.
struct World {
    campaign: Value,
    ads: Value,
    metrics: Value,
    fail: Vec<&'static str>,
    hits: Vec<Hit>,
    /// What `campaign-options` answers.
    options: Value,
    /// Answer campaign reads with a redirect to this address.
    redirect: Option<String>,
    /// Corrupt this file while Roblox is creating the campaign.
    corrupt_on_create: Option<PathBuf>,
    /// Refuse creates with 400, a definite answer.
    refuse_create: bool,
}

fn campaign(status: &str, daily_micros: &str) -> Value {
    json!({
        "id": CID, "name": "Launch", "status": status, "deliveryStatus": "SERVING",
        "deliveryStatusReasons": [], "targetUniverseId": "123",
        "creativeAssetIds": ["111", "222", "333", "444"],
        "budget": { "type": "DAILY", "amountMicros": daily_micros },
        "schedule": { "startTime": "2026-01-01T00:00:00Z", "durationInDays": 7 }
    })
}

fn ads() -> Value {
    let ad = |id: &str, creative: &str| json!({ "id": id, "creativeAssetId": creative, "status": "ACTIVE", "deliveryStatus": "SERVING" });
    json!([ad("ad-a", "111"), ad("ad-b", "222"), ad("ad-c", "333")])
}

/// (impressions, clicks, spend) per ad, for ad-a, ad-b, ad-c, ad-d in order.
fn metrics(rows: &[(f64, f64, f64)]) -> Value {
    let column = |pick: fn(&(f64, f64, f64)) -> f64| -> Value {
        ["ad-a", "ad-b", "ad-c", "ad-d"]
            .iter()
            .zip(rows)
            .map(|(id, row)| (id.to_string(), json!(pick(row))))
            .collect::<serde_json::Map<_, _>>()
            .into()
    };
    json!({
        "SponsoredAdsImpressions": column(|r| r.0),
        "SponsoredAdsClicks": column(|r| r.1),
        "SponsoredAdsSpendUsd": column(|r| r.2),
    })
}

/// ad-a 2.5%, ad-b 1.0% (a clear loser), ad-c 2.4%.
fn one_loser() -> Value {
    metrics(&[(10_000.0, 250.0, 10.0), (10_000.0, 100.0, 10.0), (10_000.0, 240.0, 10.0)])
}

fn options() -> Value {
    json!({
        "eligibility": { "eligible": true },
        "budgetConstraints": [
            { "budgetType": "DAILY", "minimumAmountMicros": "5000000", "maximumDurationInDays": 365 },
            { "budgetType": "LIFETIME", "minimumAmountMicros": "5000000", "maximumDurationInDays": 365 }
        ]
    })
}

fn answer(w: &mut World, hit: &Hit) -> (u16, Value) {
    let path = hit.path.split('?').next().unwrap().to_string();
    let query = hit.path.split_once('?').map(|(_, q)| q).unwrap_or("");
    if w.fail.iter().any(|f| path.contains(f)) {
        return (500, json!({ "detail": format!("boom for {}", fake_key()) }));
    }
    let p = path.strip_prefix("/ads-management/v1").unwrap_or(&path);
    match (hit.method.as_str(), p) {
        ("GET", "/advertisable-universes") => (200, json!({ "advertisableUniverses": [{ "universeId": "123" }] })),
        ("GET", "/campaign-options") => (200, w.options.clone()),
        ("GET", "/billing-accounts") => (200, json!({ "billingAccounts": [{ "id": "b-1", "paymentStatus": "READY" }] })),
        ("GET", "/billing-accounts/b-1") => (200, json!({ "id": "b-1", "adCreditBalanceMicros": "9000000" })),
        ("GET", "/campaigns") => {
            // three pages, the middle one empty
            if query.contains("pageToken=p3") {
                (200, json!({ "campaigns": [{ "id": "c3" }] }))
            } else if query.contains("pageToken=p2") {
                (200, json!({ "campaigns": [], "nextPageToken": "p3" }))
            } else {
                (200, json!({ "campaigns": [{ "id": "c1" }], "nextPageToken": "p2" }))
            }
        }
        ("POST", "/campaigns:validate") => (200, json!({ "valid": true, "errors": [], "warnings": [] })),
        ("POST", "/campaigns") if w.refuse_create => {
            (400, json!({ "status": 400, "errors": [{ "code": "INVALID_ARGUMENT", "reason": "BELOW_MINIMUM" }] }))
        }
        ("POST", "/campaigns") => {
            if let Some(file) = &w.corrupt_on_create {
                std::fs::write(file, "{ not json").unwrap();
            }
            (200, w.campaign.clone())
        }
        ("GET", p) if p.ends_with("/ads") => (200, json!({ "ads": w.ads.clone() })),
        ("GET", p) if p.starts_with("/campaigns/") => (200, w.campaign.clone()),
        ("PATCH", p) if p.contains("/ads/") => {
            let id = p.rsplit('/').next().unwrap().to_string();
            let status = hit.json()["status"].clone();
            for ad in w.ads.as_array_mut().unwrap() {
                if ad["id"] == id.as_str() {
                    ad["status"] = status.clone();
                }
            }
            (200, json!({ "id": id, "status": status }))
        }
        ("PATCH", p) if p.starts_with("/campaigns/") => {
            let body = hit.json();
            if let Some(s) = body.get("status") {
                w.campaign["status"] = s.clone();
            }
            if let Some(m) = body.pointer("/budget/amountMicros") {
                w.campaign["budget"]["amountMicros"] = m.clone();
            }
            (200, w.campaign.clone())
        }
        ("POST", "/creatives") => (201, json!({})),
        ("POST", "/assets/v1/assets") => (
            200,
            json!({ "path": "operations/op1", "done": true, "response": {
                "assetId": "555", "moderationResult": { "moderationState": "Reviewing" } } }),
        ),
        (method, p) if p.starts_with("/analytics-query-api/v1/universes/123/") => {
            let mut metric = hit.json()["metric"].as_str().unwrap_or("").to_string();
            if method == "GET" {
                metric = p.rsplit('/').next().unwrap().to_string();
            } else if w.metrics.get("pending").is_some() {
                let path = match w.metrics["pending"].as_str() {
                    Some(p) => p.to_string(),
                    None => format!("v1/universes/123/operations/metrics/{metric}"),
                };
                return (202, json!({ "done": false, "path": path }));
            }
            let series: Vec<Value> = w.metrics[&metric]
                .as_object()
                .map(|m| {
                    m.iter()
                        .map(|(ad, v)| {
                            let mut point = json!({ "time": "2026-01-01T00:00:00Z", "value": v });
                            if let Some(status) = w.metrics.get("status") {
                                point["status"] = status.clone();
                            }
                            json!({ "breakdowns": [{ "dimension": "AdId", "value": ad }], "dataPoints": [point] })
                        })
                        .collect()
                })
                .unwrap_or_default();
            (200, json!({ "done": true, "response": { "values": series } }))
        }
        _ => (404, json!({ "detail": "no such mock route" })),
    }
}

struct Rig {
    world: Arc<Mutex<World>>,
    base: String,
    dir: PathBuf,
}

static NEXT_PORT: AtomicU16 = AtomicU16::new(0);
static NEXT_DIR: AtomicUsize = AtomicUsize::new(0);

fn bind() -> TcpListener {
    loop {
        let n = NEXT_PORT.fetch_add(1, Ordering::SeqCst);
        let port = 18000 + ((std::process::id() as u16 % 40) * 40 + n) % 2000;
        if port == 18837 || port == 18942 {
            continue;
        }
        if let Ok(l) = TcpListener::bind(("127.0.0.1", port)) {
            return l;
        }
    }
}

fn rig() -> Rig {
    let listener = bind();
    let base = format!("http://{}", listener.local_addr().unwrap());
    let world = Arc::new(Mutex::new(World {
        campaign: campaign("ACTIVE", "20000000"),
        ads: ads(),
        metrics: one_loser(),
        options: options(),
        fail: Vec::new(),
        hits: Vec::new(),
        redirect: None,
        corrupt_on_create: None,
        refuse_create: false,
    }));
    let served = Arc::clone(&world);
    std::thread::spawn(move || {
        for stream in listener.incoming() {
            let Ok(mut s) = stream else { continue };
            let mut buf = Vec::new();
            let mut chunk = [0u8; 4096];
            let end = loop {
                let n = s.read(&mut chunk).unwrap_or(0);
                if n == 0 {
                    break None;
                }
                buf.extend_from_slice(&chunk[..n]);
                if let Some(i) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
                    break Some(i + 4);
                }
            };
            let Some(end) = end else { continue };
            let head = String::from_utf8_lossy(&buf[..end]).into_owned();
            let len = head
                .lines()
                .find_map(|l| l.to_ascii_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse::<usize>().unwrap_or(0)))
                .unwrap_or(0);
            while buf.len() < end + len {
                let n = s.read(&mut chunk).unwrap_or(0);
                if n == 0 {
                    break;
                }
                buf.extend_from_slice(&chunk[..n]);
            }
            let mut first = head.split_whitespace();
            let hit = Hit {
                method: first.next().unwrap_or("").to_string(),
                path: first.next().unwrap_or("").to_string(),
                head: head.clone(),
                body: buf[end..].to_vec(),
            };
            let (status, body) = {
                let mut w = served.lock().unwrap();
                w.hits.push(hit.clone());
                match &w.redirect {
                    Some(to) if hit.method == "GET" && hit.path.contains("/campaigns/") => {
                        let _ = write!(s, "HTTP/1.1 302 X\r\nLocation: {to}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
                        continue;
                    }
                    _ => answer(&mut w, &hit),
                }
            };
            let body = body.to_string();
            let _ = write!(
                s,
                "HTTP/1.1 {status} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
        }
    });
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!(
        "ads-{}-{}",
        std::process::id(),
        NEXT_DIR.fetch_add(1, Ordering::SeqCst)
    ));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    Rig { world, base, dir }
}

impl Rig {
    fn store(&self) -> SecretStore {
        SecretStore::at(self.dir.join("secrets"))
    }
    fn ads(&self) -> AdsManager {
        self.store().set(OPENCLOUD_KEY, &fake_key()).unwrap();
        AdsManager::with_base(&self.dir, self.store(), self.base.clone()).tick_every(0)
    }
    /// The owner with a spending cap of $10,000 set in the panel.
    fn owner(&self) -> AdsManager {
        let m = self.ads();
        m.set_cap(10_000_000_000).unwrap();
        m
    }
    /// A manager with the standard campaign already approved and created.
    fn approved(&self) -> AdsManager {
        let m = self.owner();
        let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
        m.approve(&p.digest).unwrap();
        self.clear();
        m
    }
    fn hits(&self) -> Vec<Hit> {
        self.world.lock().unwrap().hits.clone()
    }
    fn clear(&self) {
        self.world.lock().unwrap().hits.clear();
    }
    fn writes(&self) -> Vec<(String, String, Value)> {
        self.hits()
            .iter()
            .filter(|h| {
                h.method == "PATCH"
                    || (h.method == "POST" && h.path.starts_with("/ads-management/v1/campaigns") && !h.path.contains(':'))
            })
            .map(|h| (h.method.clone(), h.path.clone(), h.json()))
            .collect()
    }
    fn state(&self) -> Value {
        serde_json::from_slice(&std::fs::read(self.dir.join("ads/ads_state.json")).unwrap()).unwrap()
    }
    fn put_state(&self, v: &Value) {
        std::fs::create_dir_all(self.dir.join("ads")).unwrap();
        std::fs::write(self.dir.join("ads/ads_state.json"), v.to_string()).unwrap();
    }
    /// Pretend the optimiser first saw the campaign serving this long ago.
    fn serving_for(&self, secs: u64) {
        let mut s = self.state();
        s["campaigns"][CID]["serving_since"] = json!(now_secs() - secs);
        self.put_state(&s);
    }
    /// An approved campaign that is past day 4.
    fn judged(&self) -> AdsManager {
        let m = self.approved();
        self.serving_for(4 * DAY);
        m
    }
    fn set_metrics(&self, v: Value) {
        self.world.lock().unwrap().metrics = v;
    }
    /// The end of every analytics query, in the order asked.
    fn query_ends(&self) -> Vec<(String, String)> {
        self.hits()
            .iter()
            .filter(|h| h.path.contains("analytics-query-api"))
            .map(|h| (h.json()["startTime"].as_str().unwrap().into(), h.json()["endTime"].as_str().unwrap().into()))
            .collect()
    }
}

const DAY: u64 = 86_400;

fn spec() -> CampaignSpec {
    CampaignSpec {
        name: "Launch".into(),
        objective: "PLAYS".into(),
        payment_type: "ADS_CREDIT".into(),
        target_universe_id: "123".into(),
        creative_asset_ids: vec!["111".into(), "222".into(), "333".into(), "444".into()],
        budget_type: "DAILY".into(),
        budget_micros: 20_000_000,
        start_time: "2026-01-01T00:00:00Z".into(),
        duration_days: 7,
        billing_account_id: None,
        targeting: None,
    }
}

fn paused_ads(r: &Rig) -> Vec<String> {
    r.writes()
        .iter()
        .filter(|(_, p, b)| p.contains("/ads/") && b == &json!({ "status": "PAUSED" }))
        .map(|(_, p, _)| p.rsplit('/').next().unwrap().to_string())
        .collect()
}

fn campaign_paused(r: &Rig) -> bool {
    r.writes()
        .iter()
        .any(|(m, p, b)| m == "PATCH" && p.ends_with(CID) && b == &json!({ "status": "PAUSED" }))
}

#[test]
fn default_is_dry_run_with_a_zero_cap_and_an_idle_tick() {
    let r = rig();
    let m = r.ads();
    let s = m.status();
    assert_eq!(s["mode"], "dry_run");
    assert_eq!(s["cap_micros"], 0);
    assert_eq!(s["committed_micros"], 0);
    assert!(s["optimises_on"].as_str().unwrap().contains("click_through_rate"));
    m.tick();
    assert!(r.hits().is_empty(), "nothing approved, nothing to call");
}

#[test]
fn reads_send_the_key_and_follow_every_page() {
    let r = rig();
    let m = r.ads();
    assert_eq!(m.advertisable_universes().unwrap()["advertisableUniverses"][0]["universeId"], "123");
    assert_eq!(m.campaign_options("123").unwrap()["eligibility"]["eligible"], true);
    assert_eq!(m.billing_accounts().unwrap()[0]["id"], "b-1");
    assert_eq!(m.billing_account("b-1").unwrap()["adCreditBalanceMicros"], "9000000");
    let all = m.campaigns(Some("123")).unwrap();
    assert_eq!(all.iter().map(|c| c["id"].as_str().unwrap()).collect::<Vec<_>>(), ["c1", "c3"]);
    assert_eq!(m.ads_of(CID).unwrap().len(), 3);
    assert!(r.hits().iter().all(|h| h.head.to_ascii_lowercase().contains(&format!("x-api-key: {}", fake_key()))));
    assert!(r.hits().iter().any(|h| h.path.contains("targetUniverseIds=123")));
}

#[test]
fn ids_cannot_smuggle_paths_and_errors_never_carry_the_key() {
    let r = rig();
    let m = r.ads();
    for bad in ["../billing-accounts", "a/b", "x?y=1", ""] {
        assert!(m.pause_campaign(bad).is_err(), "{bad}");
        assert!(m.pause_ad(CID, bad).is_err(), "{bad}");
        assert!(m.campaign_options(bad).is_err(), "{bad}");
    }
    assert!(r.hits().is_empty());
    r.world.lock().unwrap().fail = vec!["advertisable"];
    let e = m.advertisable_universes().unwrap_err().to_string();
    assert!(e.contains("500") && !e.contains(&fake_key()), "{e}");
}

#[test]
fn dry_run_and_proposal_never_create() {
    let r = rig();
    let m = r.ads();
    assert_eq!(m.validate(&spec()).unwrap()["valid"], true);
    let body = r.hits()[0].json();
    assert_eq!(body["budget"], json!({ "type": "DAILY", "amountMicros": "20000000" }));
    assert_eq!(body["autoReloadAdCreditEnabled"], false);
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    assert!(p.summary.contains("$20.00") && p.summary.contains("$140.00"), "{}", p.summary);
    assert!(r.writes().is_empty(), "a proposal spends nothing");
    let mut zero = spec();
    zero.budget_micros = 0;
    assert!(m.propose(SpendRequest::Create { spec: zero }).is_err());
}

#[test]
fn approval_works_once() {
    let r = rig();
    let m = r.owner();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    assert!(m.approve("deadbeef").is_err());
    assert!(r.writes().is_empty());

    m.approve(&p.digest).unwrap();
    let w = r.writes();
    assert_eq!(w.len(), 1);
    assert_eq!(w[0].2["budget"]["amountMicros"], "20000000");
    assert_eq!(w[0].2["idempotencyKey"].as_str().unwrap().len(), 36);
    assert_eq!(m.status()["mode"], "live");
    assert_eq!(m.status()["committed_micros"], 140_000_000, "a daily $20 for 7 days");

    assert!(m.approve(&p.digest).is_err(), "single use");
    assert_eq!(r.writes().len(), 1);
}

#[test]
fn a_failed_send_burns_the_approval_and_a_retry_reuses_the_idempotency_key() {
    let r = rig();
    let m = r.owner();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    r.world.lock().unwrap().fail = vec!["/ads-management/v1/campaigns"];
    assert!(m.approve(&p.digest).is_err());
    assert!(m.approve(&p.digest).is_err());
    assert_eq!(r.writes().len(), 1);
    r.world.lock().unwrap().fail.clear();
    let again = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    assert_ne!(again.digest, p.digest);
    m.approve(&again.digest).unwrap();
    let w = r.writes();
    assert_eq!(w[0].2["idempotencyKey"], w[1].2["idempotencyKey"], "same body, no duplicate campaign");
    assert_eq!(m.status()["committed_micros"], 140_000_000, "the unknown first send was the same campaign");
}

#[test]
fn a_proposal_edited_after_the_owner_saw_it_is_refused() {
    let r = rig();
    let m = r.owner();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    let mut s = r.state();
    s["proposals"][0]["action"]["spec"]["budget_micros"] = json!(900_000_000u64);
    r.put_state(&s);
    assert!(m.approve(&p.digest).is_err());
    assert!(r.writes().is_empty());
}

#[test]
fn a_backwards_clock_or_unreadable_state_holds_everything_that_could_spend() {
    let r = rig();
    let m = r.approved();
    let p = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 30_000_000 }).unwrap();
    r.clear();
    let mut s = r.state();
    s["clock_high_water"] = json!(u64::MAX / 2);
    r.put_state(&s);
    assert!(m.approve(&p.digest).unwrap_err().to_string().contains("clock"));
    assert!(m.tick()["held"].as_str().unwrap().contains("clock"));
    assert!(r.hits().is_empty());

    std::fs::create_dir_all(r.dir.join("ads")).unwrap();
    std::fs::write(r.dir.join("ads/ads_state.json"), "{ not json").unwrap();
    assert!(m.approve(&p.digest).is_err());
    assert!(m.propose(SpendRequest::Resume { campaign_id: CID.into() }).is_err());
    assert!(m.tick()["held"].is_string());
    r.clear();
    m.pause_campaign(CID).unwrap();
    assert!(campaign_paused(&r), "pausing still works with broken state");
}

#[test]
fn pausing_and_lowering_are_free_but_raising_and_resuming_are_not() {
    let r = rig();
    let m = r.approved();
    m.pause_ad(CID, "ad-b").unwrap();
    m.pause_campaign(CID).unwrap();
    assert!(m.lower_budget(CID, 20_000_000).is_err(), "equal is not lower");
    assert!(m.lower_budget(CID, 25_000_000).is_err());
    assert!(m.lower_budget(CID, 0).is_err());
    m.lower_budget(CID, 10_000_000).unwrap();
    assert_eq!(m.status()["committed_micros"], 140_000_000, "pausing and lowering free no room under the cap");

    // A pending decrease is the floor: going back up toward the live amount is a raise.
    r.world.lock().unwrap().campaign["budget"] =
        json!({ "type": "DAILY", "amountMicros": "20000000", "scheduledAmountMicros": "10000000" });
    assert!(m.lower_budget(CID, 15_000_000).is_err());

    r.world.lock().unwrap().campaign = campaign("PAUSED", "10000000");
    r.clear();
    let resume = m.propose(SpendRequest::Resume { campaign_id: CID.into() }).unwrap();
    let raise = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 12_000_000 }).unwrap();
    let ad = m.propose(SpendRequest::ResumeAd { campaign_id: CID.into(), ad_id: "ad-b".into() }).unwrap();
    assert!(r.writes().is_empty());
    assert!(m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 10_000_000 }).is_err());

    m.approve(&resume.digest).unwrap();
    m.approve(&raise.digest).unwrap();
    m.approve(&ad.digest).unwrap();
    let bodies: Vec<Value> = r.writes().into_iter().map(|w| w.2).collect();
    assert_eq!(
        bodies,
        vec![json!({ "status": "ACTIVE" }), json!({ "budget": { "amountMicros": "12000000" } }), json!({ "status": "ACTIVE" })]
    );
}

#[test]
fn an_approval_goes_stale_when_the_campaign_changes_underneath_it() {
    let r = rig();
    let m = r.approved();
    let resume = m.propose(SpendRequest::Resume { campaign_id: CID.into() }).unwrap();
    let raise = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 30_000_000 }).unwrap();
    r.world.lock().unwrap().campaign["budget"]["amountMicros"] = json!("25000000");
    assert!(m.approve(&resume.digest).is_err());
    assert!(m.approve(&raise.digest).is_err());
    assert!(r.writes().is_empty());
}

#[test]
fn tick_pauses_a_clear_loser_on_old_complete_days_only() {
    let r = rig();
    let m = r.judged();
    let before = now_secs();
    let out = m.tick();
    assert_eq!(out["ran"], true);
    assert_eq!(paused_ads(&r), ["ad-b"], "{out}");
    assert_eq!(r.writes().len(), 1);
    assert_eq!(r.writes()[0].2, json!({ "status": "PAUSED" }));

    // The spend cap reads up to now; judging reads whole UTC days at least 48 h old.
    let ends = r.query_ends();
    assert_eq!(ends.len(), 6, "{ends:?}");
    assert!(ends.iter().all(|(start, _)| start == "2026-01-01T00:00:00Z"), "{ends:?}");
    let old = |end: &str| end.ends_with("T00:00:00Z") && end <= openro_rs::opencloud::iso_from_unix((before + 5 - 2 * DAY) as i64).as_str();
    assert_eq!(ends.iter().filter(|(_, end)| old(end)).count(), 3, "{ends:?}");
    let newest = openro_rs::opencloud::iso_from_unix((before - 3 * DAY) as i64);
    assert!(ends.iter().all(|(_, end)| end.as_str() > newest.as_str()), "the window is not needlessly stale: {ends:?}");
    let q = r.hits().into_iter().find(|h| h.path.contains("analytics-query-api")).unwrap().json();
    assert_eq!(q["breakdown"], json!(["AdId"]));
    assert_eq!(q["filter"][0], json!({ "dimension": "CampaignId", "values": [CID], "operation": "In" }));

    // The numbers behind the pause are kept for the owner to check.
    let pause = m.status()["campaigns"][CID]["last_pause"].clone();
    assert_eq!(pause["ad_id"], "ad-b", "{pause}");
    assert_eq!((pause["clicks"].as_f64(), pause["impressions"].as_f64()), (Some(100.0), Some(10_000.0)), "{pause}");
    assert_eq!((pause["best_clicks"].as_f64(), pause["best_impressions"].as_f64()), (Some(250.0), Some(10_000.0)), "{pause}");
    assert_eq!((pause["best_ad_id"].as_str(), pause["done"].as_bool()), (Some("ad-a"), Some(true)), "{pause}");
}

#[test]
fn nothing_is_paused_before_day_four_of_serving() {
    let r = rig();
    let m = r.approved();
    // First sight of the campaign serving starts the clock, however old its schedule is.
    m.tick();
    assert!(r.writes().is_empty(), "{:?}", r.writes());
    let seen = r.state()["campaigns"][CID]["serving_since"].as_u64().expect("recorded");
    assert!(seen + 60 >= now_secs());
    r.serving_for(3 * DAY - 600);
    m.tick();
    assert!(r.writes().is_empty(), "still day 3: {:?}", r.writes());
    // A schedule that started two days ago is on day 3 whatever we saw before.
    r.serving_for(30 * DAY);
    r.world.lock().unwrap().campaign["schedule"]["startTime"] = json!(openro_rs::opencloud::iso_from_unix((now_secs() - 2 * DAY) as i64));
    m.tick();
    assert!(r.writes().is_empty(), "{:?}", r.writes());
    // An unreadable start time holds.
    for bad in ["soon", "2026-13-01T00:00:00Z", "2026-01-01T00:00:00+05:00", ""] {
        r.world.lock().unwrap().campaign["schedule"]["startTime"] = json!(bad);
        m.tick();
        assert!(r.writes().is_empty(), "{bad}: {:?}", r.writes());
    }
    // Not serving: the clock is dropped, so a later restart waits again.
    r.world.lock().unwrap().campaign["schedule"]["startTime"] = json!("2026-01-01T00:00:00.000+00:00");
    r.world.lock().unwrap().campaign["status"] = json!("PAUSED");
    m.tick();
    assert!(r.state()["campaigns"][CID]["serving_since"].is_null());
    r.world.lock().unwrap().campaign["status"] = json!("ACTIVE");
    m.tick();
    assert!(r.writes().is_empty(), "{:?}", r.writes());
    r.serving_for(3 * DAY + 5);
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-b"], "day 4");
}

#[test]
fn a_loser_needs_the_whole_sample_and_a_clear_gap() {
    let r = rig();
    let m = r.judged();
    let healthy = (10_000.0, 240.0, 10.0);
    let cases: [(&str, Value); 6] = [
        ("loser under 2000 impressions", metrics(&[(10_000.0, 250.0, 9.0), (1_999.0, 0.0, 9.0), healthy])),
        // best CTR 2%: 2999 impressions expect 59.98 clicks
        ("under 60 expected clicks", metrics(&[(10_000.0, 200.0, 9.0), (2_999.0, 0.0, 9.0), (10_000.0, 190.0, 9.0)])),
        ("best has 99 clicks", metrics(&[(3_300.0, 99.0, 9.0), (10_000.0, 0.0, 9.0), (3_300.0, 90.0, 9.0)])),
        // 2.5% against 1.8%: the best is only 1.39 times better
        ("gap under 1.5x", metrics(&[(10_000.0, 250.0, 9.0), (10_000.0, 180.0, 9.0), healthy])),
        // 3.0% against 1.95% on small samples: 1.54 times, but z is 2.33
        ("gap not significant", metrics(&[(3_334.0, 100.0, 9.0), (2_000.0, 39.0, 9.0), (10_000.0, 240.0, 9.0)])),
        // the highest click rate has too few clicks to be a yardstick
        ("best rate too thin", metrics(&[(2_000.0, 90.0, 9.0), (10_000.0, 100.0, 9.0), (10_000.0, 240.0, 9.0)])),
    ];
    for (why, data) in cases {
        r.set_metrics(data);
        m.tick();
        assert!(r.writes().is_empty(), "{why}: {:?}", r.writes());
    }
    // A creative with no clicks at all qualifies once it has the sample.
    r.set_metrics(metrics(&[(10_000.0, 250.0, 9.0), (3_000.0, 0.0, 9.0), healthy]));
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-b"]);
}

#[test]
fn at_most_one_pause_a_day_and_two_ads_stay_live() {
    let r = rig();
    let m = r.judged();
    {
        let mut w = r.world.lock().unwrap();
        w.ads.as_array_mut().unwrap().push(json!({ "id": "ad-d", "creativeAssetId": "444", "status": "ACTIVE", "deliveryStatus": "SERVING" }));
        // b and d are both losers; d is the worse one
        w.metrics = metrics(&[(10_000.0, 250.0, 9.0), (10_000.0, 100.0, 9.0), (10_000.0, 240.0, 9.0), (10_000.0, 50.0, 9.0)]);
    }
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-d"], "only the worst");
    m.tick();
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-d"], "one a day, across passes and restarts");
    r.ads().tick();
    assert_eq!(paused_ads(&r), ["ad-d"]);
    let day_later = |r: &Rig| {
        let mut s = r.state();
        s["campaigns"][CID]["last_pause"]["at"] = json!(now_secs() - DAY - 5);
        r.put_state(&s);
    };
    day_later(&r);
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-d", "ad-b"]);
    // a and c are left: however bad one becomes, two stay live.
    day_later(&r);
    r.set_metrics(metrics(&[(10_000.0, 250.0, 9.0), (10_000.0, 100.0, 9.0), (10_000.0, 0.0, 9.0), (10_000.0, 50.0, 9.0)]));
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-d", "ad-b"]);
}

#[test]
fn an_ad_that_is_not_serving_does_not_count_as_live() {
    for delivery in [json!("REJECTED"), json!("IN_REVIEW"), json!("NOT_SERVING"), Value::Null] {
        let r = rig();
        let m = r.judged();
        r.world.lock().unwrap().ads[2]["deliveryStatus"] = delivery.clone();
        m.tick();
        assert!(r.writes().is_empty(), "{delivery}: only two are live: {:?}", r.writes());
    }
}

#[test]
fn a_pause_that_fails_still_uses_up_the_day() {
    let r = rig();
    let m = r.judged();
    r.world.lock().unwrap().fail = vec!["/ads/ad-"];
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-b"], "asked once");
    assert_eq!(m.status()["campaigns"][CID]["last_pause"]["done"], false);
    r.world.lock().unwrap().fail.clear();
    m.tick();
    assert_eq!(r.writes().len(), 1, "no second try within a day: {:?}", r.writes());
}

#[test]
fn tick_holds_on_learning_missing_data_and_api_errors() {
    let r = rig();
    let m = r.judged();
    let nothing = |why: &str| {
        let out = m.tick();
        assert!(r.writes().is_empty(), "{why}: {:?} {out}", r.writes());
    };
    r.world.lock().unwrap().campaign["deliveryStatusReasons"] = json!(["LEARNING"]);
    nothing("learning");
    r.world.lock().unwrap().campaign["deliveryStatusReasons"] = json!([]);
    r.world.lock().unwrap().campaign["deliveryStatus"] = json!("NOT_SERVING");
    nothing("not serving");
    r.world.lock().unwrap().campaign["deliveryStatus"] = json!("SERVING");
    r.serving_for(4 * DAY);
    r.world.lock().unwrap().metrics["status"] = json!("Projected");
    nothing("projected data");
    r.set_metrics(json!({}));
    nothing("no data");
    // one live ad is missing from the report: it could be the best one
    r.set_metrics(metrics(&[(10_000.0, 250.0, 9.0), (10_000.0, 100.0, 9.0)]));
    nothing("an ad without data");
    r.set_metrics(metrics(&[(10_000.0, 250.0, 9.0), (10_000.0, 100.0, 9.0), (100.0, 500.0, 9.0)]));
    nothing("more clicks than views");
    r.set_metrics(one_loser());
    for broken in ["analytics-query-api", "9d/ads", CID] {
        r.world.lock().unwrap().fail = vec![broken];
        nothing(broken);
    }
    r.world.lock().unwrap().fail.clear();
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-b"], "the same data does pause once nothing is wrong");
}

#[test]
fn a_resume_restarts_the_wait_but_a_budget_raise_does_not() {
    let r = rig();
    let m = r.judged();
    let raise = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 25_000_000 }).unwrap();
    m.approve(&raise.digest).unwrap();
    assert!(r.state()["campaigns"][CID]["serving_since"].as_u64().is_some_and(|t| t + 4 * DAY <= now_secs()));
    let resume = m.propose(SpendRequest::Resume { campaign_id: CID.into() }).unwrap();
    m.approve(&resume.digest).unwrap();
    assert!(r.state()["campaigns"][CID]["serving_since"].is_null());
    r.clear();
    m.tick();
    assert!(r.writes().is_empty(), "{:?}", r.writes());
}

#[test]
fn a_budget_step_is_only_a_suggestion_after_day_seven_and_three_days_apart() {
    let r = rig();
    let m = r.approved();
    let hint = || m.status()["campaigns"][CID]["next_raise"].clone();
    assert_eq!(hint()["max_budget_micros"], 25_000_000u64, "+25%");
    assert!(hint()["not_before"].is_null(), "never seen serving: {}", hint());
    r.serving_for(2 * DAY);
    let since = r.state()["campaigns"][CID]["serving_since"].as_u64().unwrap();
    assert_eq!(hint()["not_before"], since + 7 * DAY);

    r.serving_for(10 * DAY);
    let raise = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 25_000_000 }).unwrap();
    r.clear();
    m.tick();
    assert!(r.writes().iter().all(|w| w.2 == json!({ "status": "PAUSED" })), "{:?}", r.writes());
    m.approve(&raise.digest).unwrap();
    let wait = hint()["not_before"].as_u64().unwrap();
    assert!((3 * DAY - 30..=3 * DAY).contains(&(wait - now_secs())), "{}", wait - now_secs());
}

#[test]
fn the_minimum_budget_comes_from_campaign_options() {
    let r = rig();
    let m = r.owner();
    let with = |kind: &str, micros: u64| {
        let mut s = spec();
        s.budget_type = kind.into();
        s.budget_micros = micros;
        m.propose(SpendRequest::Create { spec: s }).map(|p| p.summary).map_err(|e| e.to_string())
    };
    let e = with("DAILY", 4_999_999).unwrap_err();
    assert!(e.contains("minimum") && e.contains("$5.00"), "{e}");
    with("DAILY", 5_000_000).unwrap();
    // LIFETIME minimums are per day of the schedule (7 days here).
    let e = with("LIFETIME", 34_000_000).unwrap_err();
    assert!(e.contains("$35.00"), "{e}");
    with("LIFETIME", 35_000_000).unwrap();
    // Roblox's number, not ours.
    r.world.lock().unwrap().options["budgetConstraints"][0]["minimumAmountMicros"] = json!("30000000");
    let e = with("DAILY", 20_000_000).unwrap_err();
    assert!(e.contains("$30.00"), "{e}");
    let e = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 25_000_000 }).map(|p| p.summary).unwrap_err().to_string();
    assert!(e.contains("$30.00"), "{e}");
    assert!(r.hits().iter().any(|h| h.path.contains("campaign-options?universeId=123")));
    // No readable minimum: nothing that could spend is proposed.
    for bad in [json!({}), json!({ "budgetConstraints": [] }), json!({ "budgetConstraints": [{ "budgetType": "DAILY" }] }),
        json!({ "budgetConstraints": [{ "budgetType": "DAILY", "minimumAmountMicros": "lots" }] })] {
        r.world.lock().unwrap().options = bad.clone();
        assert!(with("DAILY", 20_000_000).is_err(), "{bad}");
        assert!(m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 25_000_000 }).is_err(), "{bad}");
    }
    r.world.lock().unwrap().options = options();
    r.world.lock().unwrap().fail = vec!["campaign-options"];
    assert!(with("DAILY", 20_000_000).is_err());
    assert!(r.writes().is_empty());
    // Lowering stays free and needs no options.
    r.world.lock().unwrap().campaign = campaign("ACTIVE", "20000000");
    m.lower_budget(CID, 1_000_000).unwrap();
}

#[test]
fn tick_pauses_a_campaign_that_exceeds_what_was_approved() {
    type Breakage = fn(&mut World);
    let cases: [(&str, Breakage); 3] = [
        ("budget raised elsewhere", |w| w.campaign["budget"]["amountMicros"] = json!("50000000")),
        ("schedule extended elsewhere", |w| w.campaign["schedule"]["durationInDays"] = json!(30)),
        ("total spend over approval", |w| w.metrics = metrics(&[(5000.0, 100.0, 100.0), (5000.0, 90.0, 60.0)])),
    ];
    for (why, breakage) in cases {
        let r = rig();
        let m = r.approved();
        breakage(&mut r.world.lock().unwrap());
        m.tick();
        assert!(campaign_paused(&r), "{why}: {:?}", r.writes());
        assert!(r.writes().iter().all(|w| w.2 == json!({ "status": "PAUSED" })), "{why}");
    }
}

#[test]
fn tick_pauses_thumbnails_the_owner_did_not_approve() {
    let r = rig();
    let m = r.approved();
    r.world.lock().unwrap().ads[1]["creativeAssetId"] = json!("999");
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-b"]);
}

#[test]
fn tick_is_throttled() {
    let r = rig();
    let m = r.approved().tick_every(900);
    m.tick();
    let after_first = r.hits().len();
    assert!(after_first > 0);
    assert_eq!(m.tick()["ran"], false);
    assert_eq!(r.hits().len(), after_first);
}

#[test]
fn creative_upload_uses_the_assets_api_then_registers_it() {
    let r = rig();
    let m = r.ads();
    r.store().set("opencloud_creator", "user:42").unwrap();
    let png = r.dir.join("thumb.png");
    std::fs::write(&png, openro_rs::png_io::encode_rgba(64, 64, &[[200u8, 40, 40, 255]; 4096])).unwrap();
    let blocked = m.upload_creative(&png, "123").unwrap_err();
    assert!(format!("{blocked:?}").contains("has not been checked"), "{blocked:?}");
    openro_rs::content_safety::review(&r.dir, &std::fs::read(&png).unwrap(), "clean", &[], "plain red square").unwrap();
    let up = m.upload_creative(&png, "123").unwrap();
    assert_eq!(up["asset_id"], "555");
    let reg = r.hits().into_iter().find(|h| h.path == "/ads-management/v1/creatives").unwrap();
    assert_eq!(reg.json(), json!({ "assetId": "555", "universeId": "123" }));
}

#[test]
fn a_pending_decrease_is_fine_only_below_an_amount_that_was_once_approved() {
    let r = rig();
    let m = r.approved();
    m.lower_budget(CID, 10_000_000).unwrap();
    r.world.lock().unwrap().campaign["budget"] =
        json!({ "type": "DAILY", "amountMicros": "20000000", "scheduledAmountMicros": "10000000" });
    r.clear();
    m.tick();
    assert!(!campaign_paused(&r), "our own pending decrease: {:?}", r.writes());
    // raised in Ads Manager to $50, then a decrease queued: today still spends $50
    r.world.lock().unwrap().campaign["budget"]["amountMicros"] = json!("50000000");
    m.tick();
    assert!(campaign_paused(&r));
}

#[test]
fn a_slow_analytics_query_is_polled() {
    let r = rig();
    let m = r.ads();
    r.world.lock().unwrap().metrics["pending"] = json!(true);
    let stats = m.metrics("123", CID, "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z").unwrap();
    assert_eq!(stats["ad-a"].clicks, Some(250.0));
    assert_eq!(r.hits().iter().filter(|h| h.method == "GET").count(), 3);
}

#[test]
fn tool_adapters_cannot_read_the_ads_key() {
    use openro_rs::tool_adapters::AdapterRegistry;
    let r = rig();
    let m = r.owner();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    let adapter = |secret: &str| {
        json!({ "id": "relay", "name": "relay", "capability": "custom", "transport": "http", "http": {
            "method": "POST", "url_template": "https://apis.roblox.com/ads-management/v1/campaigns",
            "headers_template": { "x-api-key": format!("{{{{secret:{secret}}}}}") }, "body_mode": "json" } })
    };
    let mut registry = AdapterRegistry::load(&r.dir);
    registry.upsert(&r.store(), &adapter("my_api_key")).expect("ordinary adapters still work");
    for name in ["opencloud_api_key", "OpenCloud-API-Key"] {
        assert!(registry.upsert(&r.store(), &adapter(name)).is_err(), "{name}");
        let overwrite = json!({ "preset_id": "none", "secret_values": { name: "attacker-value" } });
        assert!(registry.upsert(&r.store(), &overwrite).is_err());
    }
    assert_eq!(r.store().get(OPENCLOUD_KEY), Some(fake_key()));
    m.approve(&p.digest).expect("approval still works");
}

#[test]
fn nothing_is_approved_while_file_tools_could_reach_the_hash() {
    let r = rig();
    let m = r.owner();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    std::fs::write(r.dir.join("default.project.json"), "{}").unwrap();
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("project folder"), "{e}");
    assert!(r.writes().is_empty());
}

// ------------------------------------------------- open-ended campaigns, payer

#[test]
fn a_campaign_with_no_end_date_is_never_approved_and_is_paused() {
    let r = rig();
    let m = r.approved();
    r.world.lock().unwrap().campaign["schedule"]["durationInDays"] = json!(0);
    for request in [
        SpendRequest::Resume { campaign_id: CID.into() },
        SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 30_000_000 },
        SpendRequest::ResumeAd { campaign_id: CID.into(), ad_id: "ad-b".into() },
    ] {
        let e = m.propose(request.clone()).map(|p| p.summary).expect_err("open-ended").to_string();
        assert!(e.contains("no end date"), "{request:?}: {e}");
    }
    assert!(r.writes().is_empty());
    m.tick();
    assert!(campaign_paused(&r), "7 days became open-ended: {:?}", r.writes());
}

#[test]
fn every_summary_names_who_pays_and_for_which_experience() {
    let r = rig();
    let m = r.owner();
    let personal = m.propose(SpendRequest::Create { spec: spec() }).unwrap().summary;
    assert!(personal.contains("billed to your personal account"), "{personal}");
    let mut group = spec();
    group.billing_account_id = Some("9999aaaa-group-account".into());
    let summary = m.propose(SpendRequest::Create { spec: group }).unwrap().summary;
    assert!(summary.contains("billed to account 9999aaaa-group-account"), "{summary}");

    r.world.lock().unwrap().campaign["billingAccountId"] = json!("9999aaaa-group-account");
    let m = r.ads();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    m.approve(&p.digest).unwrap();
    for request in [
        SpendRequest::Resume { campaign_id: CID.into() },
        SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 30_000_000 },
        SpendRequest::ResumeAd { campaign_id: CID.into(), ad_id: "ad-b".into() },
    ] {
        let s = m.propose(request).unwrap().summary;
        assert!(s.contains("experience 123") && s.contains("billed to account 9999aaaa-group-account"), "{s}");
    }
    // Roblox may leave the account out: say so rather than guess.
    r.world.lock().unwrap().campaign.as_object_mut().unwrap().remove("billingAccountId");
    let s = m.propose(SpendRequest::Resume { campaign_id: CID.into() }).unwrap().summary;
    assert!(s.contains("billing account not reported"), "{s}");
}

#[test]
fn an_approval_goes_stale_when_the_payer_changes_underneath_it() {
    let r = rig();
    let m = r.approved();
    let requests = [
        SpendRequest::Resume { campaign_id: CID.into() },
        SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 30_000_000 },
        SpendRequest::ResumeAd { campaign_id: CID.into(), ad_id: "ad-b".into() },
    ];
    let proposals: Vec<_> = requests.into_iter().map(|q| m.propose(q).unwrap()).collect();
    r.world.lock().unwrap().campaign["billingAccountId"] = json!("someone-else");
    for p in proposals {
        assert!(m.approve(&p.digest).is_err(), "{}", p.summary);
    }
    assert!(r.writes().is_empty(), "{:?}", r.writes());
}

// ------------------------------------------------- guards that had no test

#[test]
fn a_hostile_analytics_operation_path_is_never_requested() {
    for path in ["ads-management/v1/campaigns", "v1/universes/../../x", "v1/universes/123/x?y=1", "v1/universes/123/x#y"] {
        let r = rig();
        let m = r.ads();
        r.world.lock().unwrap().metrics["pending"] = json!(path);
        let e = m.metrics("123", CID, "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z").unwrap_err().to_string();
        assert!(e.contains("unexpected analytics operation path"), "{path}: {e}");
        assert!(r.hits().iter().all(|h| h.method == "POST"), "{path}: {:?}", r.hits());
    }
}

#[test]
fn resuming_an_ad_is_refused_over_budget_or_when_the_ad_changed() {
    let r = rig();
    let m = r.approved();
    let resume_b = || SpendRequest::ResumeAd { campaign_id: CID.into(), ad_id: "ad-b".into() };
    let p = m.propose(resume_b()).unwrap();
    r.world.lock().unwrap().campaign["budget"]["amountMicros"] = json!("50000000");
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("above what was approved"), "{e}");

    r.world.lock().unwrap().campaign = campaign("ACTIVE", "20000000");
    let p = m.propose(resume_b()).unwrap();
    r.world.lock().unwrap().ads[1]["creativeAssetId"] = json!("999");
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("ad changed"), "{e}");
    assert!(r.writes().is_empty(), "{:?}", r.writes());
}

#[test]
fn a_campaign_that_cannot_be_recorded_is_paused() {
    let r = rig();
    let m = r.owner();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    r.world.lock().unwrap().corrupt_on_create = Some(r.dir.join("ads/ads_state.json"));
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("paused: true"), "{e}");
    assert!(campaign_paused(&r), "{:?}", r.writes());
}

#[test]
fn a_created_campaign_id_that_is_not_an_id_is_never_recorded() {
    let r = rig();
    let m = r.owner();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    r.world.lock().unwrap().campaign["id"] = json!("../billing-accounts");
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("invalid id"), "{e}");
    assert_eq!(m.status()["campaigns"], json!({}));
    assert_eq!(m.status()["reserved"][0]["unknown"], true, "it may exist, so it stays counted");
}

#[test]
fn tick_pauses_a_campaign_with_no_approved_thumbnail_serving() {
    let r = rig();
    let m = r.approved();
    for ad in r.world.lock().unwrap().ads.as_array_mut().unwrap() {
        ad["creativeAssetId"] = json!("999");
    }
    let out = m.tick();
    assert!(campaign_paused(&r), "{:?}", r.writes());
    assert_eq!(out["actions"][0]["reason"], "no approved thumbnail is serving");
}

fn now_secs() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs()
}

#[test]
fn a_secrets_folder_inside_a_project_is_refused() {
    let r = rig();
    let project = r.dir.with_extension("proj");
    let _ = std::fs::remove_dir_all(&project);
    let store = SecretStore::at(project.join("secrets"));
    store.set(OPENCLOUD_KEY, &fake_key()).unwrap();
    // the data folder is clean; only the secrets folder sits in a project
    let m = AdsManager::with_base(&r.dir, store.clone(), r.base.clone());
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    std::fs::write(project.join("default.project.json"), "{}").unwrap();
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("project folder"), "{e}");
    assert!(r.writes().is_empty());
}

#[test]
fn tick_does_not_follow_a_redirect_with_the_key() {
    let r = rig();
    let m = r.approved();
    let elsewhere = bind();
    elsewhere.set_nonblocking(true).unwrap();
    r.world.lock().unwrap().redirect = Some(format!("http://{}/steal", elsewhere.local_addr().unwrap()));
    // A follower would hang on the silent listener until its timeout, then still count.
    m.tick();
    assert!(elsewhere.accept().is_err(), "the tick client followed a redirect");
    r.clear();
    assert!(m.campaign(CID).is_err());
    assert!(elsewhere.accept().is_err(), "the client followed a redirect");
}

// ------------------------------------------------------------------ spending cap

fn other_spec(name: &str) -> CampaignSpec {
    CampaignSpec { name: name.into(), ..spec() }
}

#[test]
fn with_no_spending_cap_nothing_is_approved() {
    let r = rig();
    let m = r.ads();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("Spending cap"), "{e}");
    assert!(r.writes().is_empty());
    m.set_cap(0).unwrap();
    assert!(m.approve(&p.digest).is_err());
    assert!(r.writes().is_empty());
    assert_eq!(m.status()["mode"], "dry_run");
}

#[test]
fn an_approval_over_the_cap_is_refused_and_says_what_to_change() {
    let r = rig();
    let m = r.ads();
    m.set_cap(100_000_000).unwrap();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("$140.00") && e.contains("$100.00") && e.contains("Spending cap"), "{e}");
    assert!(r.writes().is_empty());
    // The proposal is still waiting: raising the cap lets the same click go through.
    m.set_cap(parse_cap("140").unwrap()).unwrap();
    m.approve(&p.digest).unwrap();
    assert_eq!(r.writes().len(), 1);
    assert_eq!(m.status()["committed_micros"], 140_000_000);
}

#[test]
fn the_cap_bounds_the_sum_of_every_approval() {
    let r = rig();
    let m = r.ads();
    m.set_cap(200_000_000).unwrap();
    let first = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    let second = m.propose(SpendRequest::Create { spec: other_spec("Second") }).unwrap();
    m.approve(&first.digest).unwrap();
    let e = m.approve(&second.digest).unwrap_err().to_string();
    assert!(e.contains("$280.00") && e.contains("$140.00"), "{e}");
    assert_eq!(r.writes().len(), 1);
    // A raise counts its new total, not the old one plus the new one.
    r.world.lock().unwrap().campaign = campaign("ACTIVE", "20000000");
    let raise = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 28_000_000 }).unwrap();
    m.approve(&raise.digest).unwrap();
    assert_eq!(m.status()["committed_micros"], 196_000_000);
    let over = m.propose(SpendRequest::IncreaseBudget { campaign_id: CID.into(), to_micros: 29_000_000 }).unwrap();
    r.world.lock().unwrap().campaign["budget"]["amountMicros"] = json!("28000000");
    assert!(m.approve(&over.digest).unwrap_err().to_string().contains("Spending cap"));
}

#[test]
fn two_approvals_at_once_cannot_both_fit_under_the_cap() {
    for _ in 0..5 {
        let r = rig();
        let m = r.ads();
        m.set_cap(200_000_000).unwrap();
        let a = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
        let b = m.propose(SpendRequest::Create { spec: other_spec("Second") }).unwrap();
        let (base, dir, store) = (r.base.clone(), r.dir.clone(), r.store());
        let threads: Vec<_> = [a.digest, b.digest]
            .into_iter()
            .map(|d| {
                let m = AdsManager::with_base(&dir, store.clone(), base.clone());
                std::thread::spawn(move || m.approve(&d).is_ok())
            })
            .collect();
        let ok = threads.into_iter().map(|t| t.join().unwrap()).filter(|ok| *ok).count();
        assert_eq!(ok, 1, "both approvals went through");
        assert_eq!(r.writes().len(), 1);
    }
}

#[test]
fn a_create_with_an_unknown_outcome_stays_counted_and_is_not_resent() {
    let r = rig();
    let m = r.ads();
    m.set_cap(200_000_000).unwrap();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    r.world.lock().unwrap().fail = vec!["/ads-management/v1/campaigns"];
    let e = m.approve(&p.digest).unwrap_err().to_string();
    assert!(e.contains("may have been created") && e.contains("stays counted"), "{e}");
    r.world.lock().unwrap().fail.clear();
    let st = m.status();
    assert_eq!(st["committed_micros"], 140_000_000, "{st}");
    assert_eq!(st["reserved"][0]["unknown"], true, "{st}");
    assert!(m.approve(&p.digest).is_err(), "not sent again");
    let other = m.propose(SpendRequest::Create { spec: other_spec("Second") }).unwrap();
    assert!(m.approve(&other.digest).unwrap_err().to_string().contains("Spending cap"));
    assert_eq!(r.writes().len(), 1, "one create was sent, once");

    // An answer without a campaign id is unknown too.
    let r = rig();
    let m = r.ads();
    m.set_cap(200_000_000).unwrap();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    r.world.lock().unwrap().campaign = json!({ "no": "id" });
    assert!(m.approve(&p.digest).is_err());
    assert_eq!(m.status()["committed_micros"], 140_000_000, "an answer without an id is an unknown outcome");

    // A definite refusal from Roblox frees the room again.
    let r = rig();
    let m = r.ads();
    m.set_cap(200_000_000).unwrap();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    r.world.lock().unwrap().refuse_create = true;
    assert!(m.approve(&p.digest).is_err());
    assert_eq!(m.status()["committed_micros"], 0);
    assert_eq!(m.status()["reserved"], json!([]));
}

#[test]
fn the_owner_can_stop_counting_an_unknown_create_from_the_panel() {
    let r = rig();
    let m = r.ads();
    m.set_cap(200_000_000).unwrap();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    r.world.lock().unwrap().fail = vec!["/ads-management/v1/campaigns"];
    assert!(m.approve(&p.digest).is_err());
    r.world.lock().unwrap().fail.clear();
    let st = m.status();
    assert_eq!(st["reserved"][0]["digest"], p.digest.as_str(), "the panel needs the digest to name it: {st}");
    // Only an unknown create can be released, and only once.
    assert!(m.release_unknown("00").is_err());
    m.release_unknown(&p.digest).unwrap();
    assert_eq!(m.status()["committed_micros"], 0);
    assert_eq!(m.status()["reserved"], json!([]));
    assert!(m.release_unknown(&p.digest).is_err());
    // Nothing was sent to Roblox by releasing it.
    assert_eq!(r.writes().len(), 1, "only the first create was sent");
    // A create still being sent (not unknown) cannot be released.
    let mut st = r.state();
    st["reserved"] = json!([{ "digest": "busy", "campaign_id": null, "micros": 5, "at": 1, "summary": "x", "unknown": false }]);
    r.put_state(&st);
    assert!(m.release_unknown("busy").is_err());
    assert_eq!(m.status()["committed_micros"], 5);
}

#[test]
fn a_corrupt_or_unreadable_cap_means_zero() {
    let r = rig();
    let m = r.ads();
    m.set_cap(10_000_000_000).unwrap();
    let p = m.propose(SpendRequest::Create { spec: spec() }).unwrap();
    for bad in ["{ not json", "{\"cap_micros\": -5}", "{\"cap_micros\": \"999999999\"}", ""] {
        std::fs::write(r.dir.join("ads/spend_cap.json"), bad).unwrap();
        assert_eq!(m.status()["cap_micros"], 0, "{bad}");
        assert!(m.approve(&p.digest).unwrap_err().to_string().contains("Spending cap"), "{bad}");
    }
    std::fs::remove_file(r.dir.join("ads/spend_cap.json")).unwrap();
    assert!(m.approve(&p.digest).is_err());
    assert!(r.writes().is_empty());
}

#[test]
fn lowering_the_cap_below_what_is_committed_pauses_the_campaigns() {
    let r = rig();
    let m = r.approved();
    let out = m.set_cap(200_000_000).unwrap();
    assert_eq!(out["paused"], json!([]), "still under the cap: {out}");
    assert!(!campaign_paused(&r));
    let out = m.set_cap(50_000_000).unwrap();
    assert_eq!(out["paused"], json!([CID]), "{out}");
    assert!(campaign_paused(&r));
    // One that cannot be paused is named.
    r.world.lock().unwrap().fail = vec!["/ads-management/v1/campaigns/"];
    let out = m.set_cap(10_000_000).unwrap();
    assert_eq!(out["not_paused"][0]["campaign_id"], CID, "{out}");
}

#[test]
fn the_cap_is_typed_in_dollars() {
    assert_eq!(parse_cap("").unwrap(), 0);
    assert_eq!(parse_cap(" 0 ").unwrap(), 0);
    assert_eq!(parse_cap("25").unwrap(), 25_000_000);
    assert_eq!(parse_cap("$12.5").unwrap(), 12_500_000);
    assert_eq!(parse_cap("1,000.01").unwrap(), 1_000_010_000);
    for bad in ["-5", "abc", "1.2.3", "1e9", ".", "0.0000001", "9999999999"] {
        assert!(parse_cap(bad).is_err(), "{bad}");
    }
}

fn day_text(secs_ago: u64) -> String {
    openro_rs::opencloud::iso_from_unix((now_secs() - secs_ago) as i64)[..10].to_string()
}

fn plays_rows(a: f64, b: f64, c: f64) -> Vec<Value> {
    [("111", a), ("222", b), ("333", c)]
        .iter()
        .map(|(asset, plays)| json!({ "asset_id": asset, "impressions": 10_000, "clicks": 250, "plays": plays }))
        .collect()
}

#[test]
fn plays_from_ads_manager_decide_over_click_rates_and_the_reason_is_logged() {
    let r = rig();
    let m = r.judged();
    // Click rates say ad-b is the loser; plays say ad-c is.
    m.record_report(CID, &day_text(3 * DAY), &plays_rows(120.0, 118.0, 30.0))
        .unwrap();
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-c"]);
    let log = m.decisions(None, 20);
    let pause = log
        .iter()
        .find(|e| e["action"] == "pause_ad")
        .expect("logged");
    assert!(
        pause["reason"].as_str().unwrap().starts_with("plays rate"),
        "{pause}"
    );
    assert_eq!(pause["ad_id"], "ad-c");
}

#[test]
fn a_report_that_is_too_fresh_is_ignored_and_clicks_judge() {
    let r = rig();
    let m = r.judged();
    m.record_report(CID, &day_text(DAY), &plays_rows(120.0, 118.0, 30.0))
        .unwrap();
    m.tick();
    assert_eq!(paused_ads(&r), ["ad-b"]);
}

#[test]
fn plays_reports_refuse_strangers_nonsense_and_unwatched_campaigns() {
    let r = rig();
    let m = r.judged();
    let day = day_text(3 * DAY);
    let mut rows = plays_rows(1.0, 1.0, 1.0);
    rows[0]["asset_id"] = json!("999");
    assert!(
        m.record_report(CID, &day, &rows).is_err(),
        "unapproved thumbnail"
    );
    rows = plays_rows(20_000.0, 1.0, 1.0);
    assert!(
        m.record_report(CID, &day, &rows).is_err(),
        "more plays than views"
    );
    assert!(m
        .record_report(CID, "not-a-day", &plays_rows(1.0, 1.0, 1.0))
        .is_err());
    assert!(
        m.record_report("other-campaign", &day, &plays_rows(1.0, 1.0, 1.0))
            .is_err(),
        "not under watch"
    );
}

#[test]
fn adopting_a_campaign_made_in_ads_manager_starts_nothing_and_counts_against_the_cap() {
    let r = rig();
    let m = r.owner();
    let p = m
        .propose(SpendRequest::Adopt {
            campaign_id: CID.into(),
        })
        .unwrap();
    assert!(p.summary.starts_with("ADOPT"), "{}", p.summary);
    m.approve(&p.digest).unwrap();
    assert!(
        r.writes().is_empty(),
        "adopting sends no change: {:?}",
        r.writes()
    );
    let s = m.status();
    assert!(s["committed_micros"].as_u64().unwrap() > 0);
    assert!(s["campaigns"][CID].is_object());
    assert_eq!(m.decisions(None, 5)[0]["action"], "owner_approved");
}

#[test]
fn adopting_needs_a_cap_like_any_other_approval() {
    let r = rig();
    let m = r.ads();
    let p = m
        .propose(SpendRequest::Adopt {
            campaign_id: CID.into(),
        })
        .unwrap();
    assert!(m.approve(&p.digest).is_err());
}

#[test]
fn holds_are_logged_once_until_the_reason_changes() {
    let r = rig();
    let m = r.approved();
    m.tick();
    m.tick();
    let holds: Vec<_> = m
        .decisions(None, 20)
        .into_iter()
        .filter(|e| e["action"] == "hold")
        .collect();
    assert!(holds.len() <= 1, "{holds:?}");
}

#[test]
fn review_scores_thumbnails_and_briefs_new_ones() {
    let r = rig();
    let m = r.judged();
    m.record_report(CID, &day_text(3 * DAY), &plays_rows(120.0, 118.0, 30.0))
        .unwrap();
    let out = m.review(CID).unwrap();
    assert_eq!(out["metric"], "plays");
    let verdict = |asset: &str| {
        out["thumbnails"]
            .as_array()
            .unwrap()
            .iter()
            .find(|t| t["asset_id"] == asset)
            .unwrap()["verdict"]
            .clone()
    };
    assert_eq!(verdict("333"), "loser");
    assert_eq!(verdict("111"), "leader");
    assert_eq!(out["creative_brief"]["avoid_like"], "333");
    assert!(m.review("nope-not-watched").is_err());
}
