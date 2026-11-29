//! Universal Roblox Place-ID / URL analyzer (OpenRO v1.48.0).
//!
//! Turns any Roblox game URL (or a bare numeric Place ID) into a resolved
//! universe and a ReferenceDna descriptor that the taste layer can serialize
//! into taste.dna.json.
//!
//! Boundaries, deliberately:
//! - Pure parsing is offline and testable (parse_place_reference).
//! - All network goes through PlaceFetcher, so tests inject a fake and never
//!   touch the network. UreqPlaceFetcher only allows the three public Roblox
//!   hosts below and sends NO auth token, cookie or secret: public metadata only.
//! - Best effort metadata: the public games endpoint may return data: [] or
//!   empty strings. Empty stays empty (never invented), with a note.
//! - Since v1.49.0, `download_and_analyze` fetches bounded public-CDN PNGs into
//!   `<project>/art/reference/` through the injected fetcher, then runs OpenRO's
//!   real taste analyzer on those local bytes. `reference_thumbnail_path` remains
//!   the legacy metadata-only helper and never downloads anything.

use crate::taste::dna::TasteDna;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::fmt;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::Duration;

/// Place -> universe resolution (confirmed: place 114326934417838 -> universe 10765288803).
pub const PLACES_UNIVERSE_ENDPOINT: &str = "https://apis.roblox.com/universes/v1/places/";
pub const GAMES_ENDPOINT: &str = "https://games.roblox.com/v1/games?universeIds=";
pub const THUMBNAILS_ENDPOINT: &str =
    "https://thumbnails.roblox.com/v1/games/multiget/thumbnails?universeIds=";
pub const THUMBNAIL_QUERY: &str =
    "&countPerUniverse=6&defaults=true&size=768x432&format=Png&isCircular=false";
/// Version stamped into blueprint JSON so a serialized DNA can be traced back.
pub const ANALYZER_VERSION: &str = "openro-place-analyzer/1.48.0";
/// A taste::dna::Reference kind the existing schema already accepts.
pub const DNA_REFERENCE_KIND: &str = "roblox_universe";
/// Project-relative directory that receives downloaded public reference pixels.
pub const REFERENCE_ART_REL: &str = "art/reference";
/// Hard cap on bytes accepted from one image response (8 MiB).
pub const MAX_IMAGE_BYTES: usize = 8 * 1024 * 1024;
/// Hard cap on decoded pixels, so a small IHDR cannot allocate a huge buffer.
pub const MAX_IMAGE_PIXELS: u64 = 8_000_000;
/// Hard cap on images fetched in one run (icon + up to six thumbnails).
pub const MAX_IMAGE_COUNT: usize = 7;

/// Typed failures. Junk references are always InvalidReference; transport /
/// resolution failures stay distinct so a caller can retry or fail closed.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum AnalyzerError {
    InvalidReference(String),
    Resolution(String),
}

impl fmt::Display for AnalyzerError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            AnalyzerError::InvalidReference(m) => write!(f, "invalid Roblox reference: {m}"),
            AnalyzerError::Resolution(m) => write!(f, "Roblox resolution failed: {m}"),
        }
    }
}
impl std::error::Error for AnalyzerError {}

/// Which Roblox identifier a reference carried.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum ReferenceKind {
    Place,
    Universe,
}

/// Pure result of parsing a URL or bare Place ID.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ParsedReference {
    pub id: u64,
    pub kind: ReferenceKind,
}

/// Only these public, unauthenticated endpoints may be fetched. Anything else
/// is refused before a request is built (no SSRF, no credential-bearing URLs).
pub fn is_public_roblox_url(url: &str) -> bool {
    let Some(rest) = url.strip_prefix("https://") else {
        return false;
    };
    if rest.is_empty() || rest.starts_with("//") || rest.contains('@') {
        return false;
    }
    if rest.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return false;
    }
    let host = rest
        .split(|c| c == '/' || c == '?' || c == '#')
        .next()
        .unwrap_or("");
    matches!(
        host,
        "apis.roblox.com" | "games.roblox.com" | "thumbnails.roblox.com"
    )
}

/// Only public Roblox image CDNs may be fetched. A URL from the metadata API is
/// untrusted data: arbitrary hosts, credentials, fragments and control characters
/// are refused before any request is built. Only HTTPS is accepted.
pub fn is_public_roblox_asset_url(url: &str) -> bool {
    let Some(rest) = url.strip_prefix("https://") else {
        return false;
    };
    if rest.is_empty()
        || rest.starts_with("//")
        || rest.contains('@')
        || rest.contains('#')
        || rest.contains("..")
        || rest
            .chars()
            .any(|c| c.is_whitespace() || c.is_control())
    {
        return false;
    }
    let host = rest
        .split(|c| c == '/' || c == '?')
        .next()
        .unwrap_or("");
    matches!(
        host,
        "thumbnails.roblox.com" | "tr.rbxcdn.com" | "thumbnails.rbxcdn.com"
    ) || host.ends_with(".rbxcdn.com")
}

/// Defense-in-depth project-id gate used by the v1.49 routes before resolving a
/// project directory. Mirrors `server::is_valid_project_slug`: numeric/ASCII
/// slug only, so `..`, `/`, URL-encoding and absolute paths cannot reach a
/// filesystem lookup.
pub fn is_safe_project_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 96
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

/// Extract digits at the start of the input, requiring a positive u64. Returns
/// the parsed value and the untouched remainder so callers can enforce boundaries.
fn digits_prefix(s: &str) -> Option<(u64, &str)> {
    let n = s.bytes().take_while(|b| b.is_ascii_digit()).count();
    if n == 0 {
        return None;
    }
    let (digits, rest) = s.split_at(n);
    let id = digits.parse::<u64>().ok()?;
    (id > 0).then_some((id, rest))
}

/// A numeric segment must end at a real URL boundary, never at a letter:
/// '/games/123abc' is junk, not place 123.
fn path_boundary_ok(rest: &str) -> bool {
    rest.is_empty() || rest.starts_with('/') || rest.starts_with('#')
}

fn query_boundary_ok(rest: &str) -> bool {
    rest.is_empty()
        || rest.starts_with('&')
        || rest.starts_with('/')
        || rest.starts_with('?')
        || rest.starts_with('#')
}

/// Parse a Roblox game URL or a bare numeric Place ID. Pure and offline.
/// Accepts roblox.com / www.roblox.com, http(s), trailing slashes, extra path
/// segments, fragments and query params. A path place ID wins over query
/// params; otherwise placeId= then universeId= are honored.
pub fn parse_place_reference(raw: &str) -> Result<ParsedReference, AnalyzerError> {
    let invalid = |why: &str| {
        AnalyzerError::InvalidReference(format!("'{}' is not a Roblox place reference: {why}", raw))
    };
    let trimmed = raw.trim();
    if trimmed.is_empty() || trimmed.len() > 512 {
        return Err(invalid("must be 1..=512 characters"));
    }
    if trimmed.chars().any(|c| c.is_control()) {
        return Err(invalid("control characters are not allowed"));
    }
    // Bare numeric ID is a Place ID (the common "paste an ID" case).
    if trimmed.bytes().all(|b| b.is_ascii_digit()) {
        let id = trimmed.parse::<u64>().map_err(|_| invalid("ID exceeds u64"))?;
        return if id > 0 {
            Ok(ParsedReference {
                id,
                kind: ReferenceKind::Place,
            })
        } else {
            Err(invalid("ID must be greater than zero"))
        };
    }

    let without_scheme = if let Some(r) = trimmed.strip_prefix("https://") {
        r
    } else if let Some(r) = trimmed.strip_prefix("http://") {
        r
    } else {
        trimmed
    };
    if without_scheme.starts_with("//") {
        return Err(invalid("protocol-relative URLs are not accepted"));
    }
    let cut = without_scheme
        .find(|c| c == '/' || c == '?' || c == '#')
        .unwrap_or(without_scheme.len());
    let authority = &without_scheme[..cut];
    let tail = &without_scheme[cut..];
    if authority.is_empty()
        || authority.contains('@')
        || authority
            .chars()
            .any(|c| c.is_whitespace() || c.is_control())
    {
        return Err(invalid("missing or malformed Roblox host"));
    }
    // A numeric port is tolerated; any other authority suffix is not a Roblox host.
    let host = authority
        .rsplit_once(':')
        .filter(|(_, p)| p.bytes().all(|b| b.is_ascii_digit()))
        .map(|(h, _)| h)
        .unwrap_or(authority);
    if !matches!(host.to_ascii_lowercase().as_str(), "roblox.com" | "www.roblox.com") {
        return Err(invalid("host must be roblox.com or www.roblox.com"));
    }

    let (path_part, query_part) = match tail.find('?') {
        Some(i) => (&tail[..i], &tail[i + 1..]),
        None => (tail, ""),
    };
    let query = query_part.split('#').next().unwrap_or("");

    if let Some(idx) = path_part.find("/games/") {
        let after = &path_part[idx + "/games/".len()..];
        if let Some((id, rest)) = digits_prefix(after) {
            if path_boundary_ok(rest) {
                return Ok(ParsedReference {
                    id,
                    kind: ReferenceKind::Place,
                });
            }
            return Err(invalid("place ID in /games/ path is not a complete numeric segment"));
        }
    }
    for (needle, kind) in [
        ("placeId=", ReferenceKind::Place),
        ("universeId=", ReferenceKind::Universe),
    ] {
        if let Some(idx) = query.find(needle) {
            let after = &query[idx + needle.len()..];
            if let Some((id, rest)) = digits_prefix(after) {
                if query_boundary_ok(rest) {
                    return Ok(ParsedReference { id, kind });
                }
            }
        }
    }
    Err(invalid("no numeric place ID found in /games/ path or query params"))
}

/// Exact public place -> universe URL for a place ID.
pub fn place_universe_url(place_id: u64) -> String {
    format!("{PLACES_UNIVERSE_ENDPOINT}{place_id}/universe")
}

fn games_url(universe_id: u64) -> String {
    format!("{GAMES_ENDPOINT}{universe_id}")
}

fn thumbnails_url(universe_id: u64) -> String {
    format!("{THUMBNAILS_ENDPOINT}{universe_id}{THUMBNAIL_QUERY}")
}

/// The network boundary. Implementations return raw JSON; the analyzer never
/// sees a transport client and tests inject a deterministic fake.
pub trait PlaceFetcher {
    fn fetch_json(&self, url: &str) -> Result<Value, AnalyzerError>;

    /// Fetch bounded raw bytes for a public image URL. The default refuses so a
    /// metadata-only test fake never accidentally becomes a network client.
    fn fetch_bytes(&self, url: &str, max_bytes: usize) -> Result<Vec<u8>, AnalyzerError> {
        let _ = (url, max_bytes);
        Err(AnalyzerError::Resolution(
            "asset download is not supported by this fetcher".to_string(),
        ))
    }
}

/// Real public-endpoint fetcher. No token, cookie or Authorization header is
/// ever sent; only Accept and a plain User-Agent are set.
pub struct UreqPlaceFetcher {
    agent: ureq::Agent,
    /// Separate client with redirects disabled: a CDN 302 must not bypass the
    /// asset host allowlist.
    asset_agent: ureq::Agent,
}

impl Default for UreqPlaceFetcher {
    fn default() -> Self {
        Self::new(Duration::from_secs(12))
    }
}

impl UreqPlaceFetcher {
    pub fn new(timeout: Duration) -> Self {
        let builder = || {
            ureq::AgentBuilder::new()
                .timeout_connect(timeout.min(Duration::from_secs(5)))
                .timeout_read(timeout)
                .timeout(timeout)
        };
        let agent = builder().build();
        let asset_agent = builder().redirects(0).build();
        UreqPlaceFetcher {
            agent,
            asset_agent,
        }
    }
}

impl PlaceFetcher for UreqPlaceFetcher {
    fn fetch_json(&self, url: &str) -> Result<Value, AnalyzerError> {
        if !is_public_roblox_url(url) {
            return Err(AnalyzerError::Resolution(format!(
                "refusing non-public Roblox endpoint: {url}"
            )));
        }
        let response = self
            .agent
            .get(url)
            .set("Accept", "application/json")
            .set("User-Agent", concat!("OpenRO/", env!("CARGO_PKG_VERSION")))
            .call()
            .map_err(|e| AnalyzerError::Resolution(format!("GET {url} failed: {e}")))?;
        response
            .into_json()
            .map_err(|e| AnalyzerError::Resolution(format!("invalid JSON from {url}: {e}")))
    }

    fn fetch_bytes(&self, url: &str, max_bytes: usize) -> Result<Vec<u8>, AnalyzerError> {
        if !is_public_roblox_asset_url(url) {
            return Err(AnalyzerError::Resolution(format!(
                "refusing non-public Roblox asset URL: {url}"
            )));
        }
        let response = self
            .asset_agent
            .get(url)
            .set("Accept", "image/png")
            .set("User-Agent", concat!("OpenRO/", env!("CARGO_PKG_VERSION")))
            .call()
            .map_err(|e| AnalyzerError::Resolution(format!("GET {url} failed: {e}")))?;
        let mut bytes = Vec::new();
        response
            .into_reader()
            .take(max_bytes.saturating_add(1) as u64)
            .read_to_end(&mut bytes)
            .map_err(|e| AnalyzerError::Resolution(format!("read {url} failed: {e}")))?;
        if bytes.len() > max_bytes {
            return Err(AnalyzerError::Resolution(format!(
                "asset from {url} exceeds the {max_bytes} byte limit"
            )));
        }
        Ok(bytes)
    }
}

/// Resolve a Place ID to its Universe ID. Fails closed on a missing, zero or
/// malformed universeId; no guess is ever substituted.
pub fn resolve_place_universe<F: PlaceFetcher + ?Sized>(
    fetcher: &F,
    place_id: u64,
) -> Result<u64, AnalyzerError> {
    let url = place_universe_url(place_id);
    let value = fetcher.fetch_json(&url)?;
    value
        .get("universeId")
        .and_then(Value::as_u64)
        .filter(|&id| id > 0)
        .ok_or_else(|| {
            AnalyzerError::Resolution(format!(
                "place {place_id} did not return a positive universeId"
            ))
        })
}

/// Best-effort public storefront metadata. Every field may stay empty; a note
/// records why, so downstream visual grading never mistakes absence for a fact.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct PublicGameMeta {
    pub name: String,
    pub description: String,
    pub genre: String,
    pub root_place_id: Option<u64>,
    pub icon_url: Option<String>,
    pub thumbnail_urls: Vec<String>,
    pub notes: Vec<String>,
}

/// Fetch public game name/description/thumbnails. Network errors and empty
/// payloads are tolerated (metadata-only reference), never fatal.
pub fn public_game_meta<F: PlaceFetcher + ?Sized>(fetcher: &F, universe_id: u64) -> PublicGameMeta {
    let mut meta = PublicGameMeta::default();
    match fetcher.fetch_json(&games_url(universe_id)) {
        Ok(value) => {
            if let Some(game) = value
                .get("data")
                .and_then(Value::as_array)
                .and_then(|a| a.first())
            {
                let text = |key: &str| {
                    game.get(key)
                        .and_then(Value::as_str)
                        .unwrap_or("")
                        .trim()
                        .to_string()
                };
                meta.name = text("name");
                meta.description = text("description");
                meta.genre = text("genre_l1");
                if meta.genre.is_empty() {
                    meta.genre = text("genre");
                }
                meta.root_place_id = game
                    .get("rootPlaceId")
                    .and_then(Value::as_u64)
                    .filter(|&id| id > 0);
            } else {
                meta.notes.push(format!(
                    "games endpoint returned no data for universe {universe_id}; name/description left empty"
                ));
            }
        }
        Err(e) => meta
            .notes
            .push(format!("games metadata unavailable: {e}")),
    }
    match fetcher.fetch_json(&thumbnails_url(universe_id)) {
        Ok(value) => {
            if let Some(items) = value
                .get("data")
                .and_then(Value::as_array)
                .and_then(|a| a.first())
                .and_then(|entry| entry.get("thumbnails"))
                .and_then(Value::as_array)
            {
                meta.thumbnail_urls = items
                    .iter()
                    .filter_map(|t| t.get("imageUrl").and_then(Value::as_str))
                    .filter(|u| u.starts_with("https://") || u.starts_with("http://"))
                    .map(ToString::to_string)
                    .collect();
            }
        }
        Err(e) => meta
            .notes
            .push(format!("thumbnails metadata unavailable: {e}")),
    }
    meta.icon_url = meta.thumbnail_urls.first().cloned();
    if meta.name.is_empty() {
        meta.notes.push(
            "public games endpoint returned an empty name; kept empty instead of inventing one"
                .to_string(),
        );
    }
    meta
}

/// Honest placeholder for a catalog the unauthenticated endpoints do not
/// enumerate. asset_id: None means "unknown", never a fabricated ID.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CatalogPlaceholder {
    pub catalog: String,
    pub asset_id: Option<u64>,
    pub name: String,
    pub status: String,
}

impl CatalogPlaceholder {
    fn placeholder(catalog: &str) -> Self {
        CatalogPlaceholder {
            catalog: catalog.to_string(),
            asset_id: None,
            name: String::new(),
            status: "placeholder_public_api_not_enumerated".to_string(),
        }
    }
}

/// Rule-based hints grouped into the eight protected token sections of
/// TasteDna. These are prompts to verify visually, never measured facts.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DnaBlueprint {
    pub core_loop: Vec<String>,
    pub economy: Vec<String>,
    pub ui: Vec<String>,
    pub assets3d: Vec<String>,
    pub section_hints: BTreeMap<String, Value>,
}

/// Full descriptor for one analyzed Roblox reference.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct ReferenceDna {
    pub source_reference: String,
    pub reference_kind: String,
    pub place_id: Option<u64>,
    pub universe_id: u64,
    pub name: String,
    pub description: String,
    pub icon_url: Option<String>,
    pub thumbnail_urls: Vec<String>,
    pub badges: Vec<CatalogPlaceholder>,
    pub gamepasses: Vec<CatalogPlaceholder>,
    pub blueprint: DnaBlueprint,
    pub notes: Vec<String>,
}

impl ReferenceDna {
    /// A taste::dna::Reference-shaped entry: kind roblox_universe, a non-empty
    /// URI, empty SHA-256 (metadata-only) and measured features.
    pub fn to_reference_entry(&self) -> Value {
        let uri = if self.source_reference.is_empty() {
            format!("roblox://universe/{}", self.universe_id)
        } else {
            self.source_reference.clone()
        };
        json!({
            "kind": DNA_REFERENCE_KIND,
            "uri": uri,
            "sha256": "",
            "source": "reference",
            "features": {
                "universe_id": self.universe_id,
                "place_id": self.place_id.unwrap_or(0),
                "name": self.name,
                "description": self.description,
                "icon_url": self.icon_url.clone().unwrap_or_default(),
                "thumbnail_count": self.thumbnail_urls.len(),
            },
        })
    }

    /// Deterministic skeleton the lead can merge into taste.dna.json.
    /// Protected sections are explicit placeholders; no token value is guessed
    /// from public metadata alone.
    pub fn to_blueprint_json(&self) -> Value {
        json!({
            "analyzer": ANALYZER_VERSION,
            "artifact": "taste.dna.json",
            "references": [self.to_reference_entry()],
            "hints": {
                "core_loop": self.blueprint.core_loop,
                "economy": self.blueprint.economy,
                "ui": self.blueprint.ui,
                "assets3d": self.blueprint.assets3d,
            },
            "section_hints": self.blueprint.section_hints,
            "notes": self.notes,
        })
    }
}

/// Resolve a reference and build its descriptor. Pure parsing happens first;
/// network failures propagate as AnalyzerError::Resolution, while empty public
/// metadata is tolerated and recorded in notes.
pub fn analyze_reference<F: PlaceFetcher + ?Sized>(
    raw: &str,
    fetcher: &F,
) -> Result<ReferenceDna, AnalyzerError> {
    let parsed = parse_place_reference(raw)?;
    let source_reference = raw.trim().to_string();
    let (place_id, universe_id) = match parsed.kind {
        ReferenceKind::Place => (Some(parsed.id), resolve_place_universe(fetcher, parsed.id)?),
        ReferenceKind::Universe => (None, parsed.id),
    };
    let meta = public_game_meta(fetcher, universe_id);
    let place_id = place_id.or(meta.root_place_id);

    let mut section_hints = BTreeMap::new();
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
        section_hints.insert(
            section.to_string(),
            json!({ "status": "placeholder", "source": "public_metadata_only" }),
        );
    }
    let blueprint = DnaBlueprint {
        core_loop: vec!["observe_reference_gameplay_before_committing".to_string()],
        economy: vec!["economy_tokens_unresolved_from_public_api".to_string()],
        ui: vec!["save_thumbnails_locally_then_measure_palette_and_hit_sizes".to_string()],
        assets3d: vec!["3d_asset_quality_unresolved_from_public_api".to_string()],
        section_hints,
    };

    let mut notes = vec![
        "public Roblox endpoints only; no auth token or secret was sent".to_string(),
        "download reference thumbnails locally before visual grading".to_string(),
    ];
    notes.extend(meta.notes.clone());

    Ok(ReferenceDna {
        source_reference,
        reference_kind: DNA_REFERENCE_KIND.to_string(),
        place_id,
        universe_id,
        name: meta.name,
        description: meta.description,
        icon_url: meta.icon_url,
        thumbnail_urls: meta.thumbnail_urls,
        badges: vec![CatalogPlaceholder::placeholder("badge")],
        gamepasses: vec![CatalogPlaceholder::placeholder("gamepass")],
        blueprint,
        notes,
    })
}

// --------------------------------------------------------- v1.49 measure the pixels

/// One verified PNG saved inside the project.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct DownloadedReference {
    pub rel_path: String,
    pub source_url: String,
    pub bytes: usize,
    pub sha256: String,
    pub width: u32,
    pub height: u32,
}

/// Result of a measured reference run: real DNA on disk plus an actionable
/// blueprint derived from measured tokens, never a metadata-only guess.
#[derive(Clone, Debug)]
pub struct ReferenceAnalysis {
    pub dna: TasteDna,
    pub downloaded: Vec<DownloadedReference>,
    pub blueprint: Value,
    pub warnings: Vec<String>,
}

/// Bound free text from a public API before it reaches an artifact or a reply.
pub fn brief_public(s: &str, max: usize) -> String {
    let t = s.trim();
    if t.chars().count() <= max {
        return t.to_string();
    }
    format!("{}...", t.chars().take(max).collect::<String>())
}

fn png_header_dims(bytes: &[u8]) -> Result<(u32, u32), AnalyzerError> {
    let bad = |why: &str| {
        AnalyzerError::Resolution(format!("downloaded asset is not a usable PNG: {why}"))
    };
    if bytes.len() < 24 || &bytes[..8] != b"\x89PNG\r\n\x1a\n" || &bytes[12..16] != b"IHDR" {
        return Err(bad("bad signature or IHDR"));
    }
    let w = u32::from_be_bytes([bytes[16], bytes[17], bytes[18], bytes[19]]);
    let h = u32::from_be_bytes([bytes[20], bytes[21], bytes[22], bytes[23]]);
    if w == 0 || h == 0 {
        return Err(bad("zero dimension"));
    }
    if (w as u64).saturating_mul(h as u64) > MAX_IMAGE_PIXELS {
        return Err(bad("dimensions exceed the decoded pixel budget"));
    }
    Ok((w, h))
}

fn write_png(path: &Path, bytes: &[u8]) -> Result<(), AnalyzerError> {
    if std::fs::symlink_metadata(path).is_ok_and(|m| m.file_type().is_symlink()) {
        return Err(AnalyzerError::Resolution(
            "refusing to write a reference through a symlink".to_string(),
        ));
    }
    let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("asset.png");
    let tmp = path.with_file_name(format!(".{name}.openro-tmp.{}", std::process::id()));
    if std::fs::symlink_metadata(&tmp).is_ok() {
        return Err(AnalyzerError::Resolution(
            "refusing to reuse a reference temp file".to_string(),
        ));
    }
    std::fs::write(&tmp, bytes)
        .map_err(|e| AnalyzerError::Resolution(format!("write reference: {e}")))?;
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(AnalyzerError::Resolution(format!("commit reference: {e}")));
    }
    Ok(())
}

/// Turn measured DNA tokens into an executable blueprint. Every number and hex
/// here came from real downloaded PNG bytes; rules that pixels cannot reveal
/// (economy, game loop) are explicit playtest actions, not invented facts.
pub fn measured_blueprint(
    universe_id: u64,
    place_id: Option<u64>,
    meta: &PublicGameMeta,
    dna: &TasteDna,
    downloaded: &[DownloadedReference],
    warnings: &[String],
) -> Value {
    let vp = dna.scale.reference_viewport;
    let core_loop = vec![
        "Public thumbnails cannot reveal rules: playtest the reference before committing a loop."
            .to_string(),
        format!(
            "Build one short observable loop (start, reward, reset) on the measured {}x{} HUD viewport.",
            vp[0], vp[1]
        ),
        format!(
            "Give every primary action a >= {}px hit target and wire it to the measured hover/press tweens.",
            dna.scale.min_hit_px
        ),
    ];
    let economy = vec![
        "Economy values are not measurable from public images: confirm by playtest, do not invent prices."
            .to_string(),
        format!(
            "Reuse the measured {} rarity tiers as reward language; keep each tier fill/stroke/glow distinct.",
            dna.color.rarity.len()
        ),
    ];
    let ui = vec![
        format!(
            "Set palette from measured pixels: surface {}, ink {}, accent {}.",
            dna.color.surface, dna.color.ink, dna.color.accent
        ),
        format!(
            "Apply measured button geometry: radius {}px, stroke {}px, depth {}px, min hit {}px.",
            dna.button_geometry.corner_radius_px,
            dna.button_geometry.stroke_px,
            dna.button_geometry.depth_px,
            dna.scale.min_hit_px
        ),
        format!(
            "Use the measured per-viewport UIScale factors and {}px body type; verify at {}x{} first.",
            dna.typography.size_scale_px.get("body").copied().unwrap_or(16.0),
            vp[0], vp[1]
        ),
    ];
    let assets3d = vec![
        format!(
            "Model to the measured floor: >= {} triangles, >= {} connected components, >= {} unique normals.",
            dna.model3d.min_triangles,
            dna.model3d.min_connected_components,
            dna.model3d.min_unique_normals
        ),
        format!(
            "Turntable across {} angles; keep bevel ratio >= {} and hull/AABB within [{}, {}].",
            dna.model3d.turntable_angles.len(),
            dna.model3d.min_bevel_ratio,
            dna.model3d.min_hull_aabb_ratio,
            dna.model3d.max_hull_aabb_ratio
        ),
        format!(
            "Match measured material targets: roughness {}, specular {}, {} texels/unit.",
            dna.model3d.target_roughness,
            dna.model3d.target_specular,
            dna.model3d.texels_per_unit
        ),
    ];

    let mut section_hints = BTreeMap::new();
    section_hints.insert(
        "scale",
        json!({ "status": "measured", "reference_viewport": vp, "min_hit_px": dna.scale.min_hit_px, "uiscale_by_viewport": dna.scale.uiscale_by_viewport }),
    );
    section_hints.insert(
        "color",
        json!({ "status": "measured", "surface": dna.color.surface, "ink": dna.color.ink, "accent": dna.color.accent, "min_text_contrast": dna.color.min_text_contrast }),
    );
    section_hints.insert(
        "button_geometry",
        json!({ "status": "measured", "corner_radius_px": dna.button_geometry.corner_radius_px, "stroke_px": dna.button_geometry.stroke_px, "depth_px": dna.button_geometry.depth_px }),
    );
    section_hints.insert(
        "typography",
        json!({ "status": "measured", "display_font": dna.typography.display_font, "min_body_px": dna.typography.min_body_px }),
    );
    section_hints.insert(
        "model3d",
        json!({ "status": "measured", "min_triangles": dna.model3d.min_triangles, "min_unique_normals": dna.model3d.min_unique_normals }),
    );

    json!({
        "analyzer": ANALYZER_VERSION,
        "artifact": crate::taste::dna::TASTE_DNA_FILENAME,
        "measurement": "real_public_png_bytes_ingested_by_openro_taste_analyzer",
        "source": {
            "universe_id": universe_id,
            "place_id": place_id.unwrap_or(0),
            "name": brief_public(&meta.name, 120),
            "genre": brief_public(&meta.genre, 60),
        },
        "core_loop": core_loop,
        "economy": economy,
        "ui": ui,
        "assets3d": assets3d,
        "section_hints": section_hints,
        "images": downloaded.iter().map(|d| json!({
            "path": d.rel_path,
            "width": d.width,
            "height": d.height,
            "bytes": d.bytes,
            "sha256": d.sha256,
        })).collect::<Vec<_>>(),
        "notes": warnings.iter().take(12).map(|w| brief_public(w, 200)).collect::<Vec<_>>(),
    })
}

/// Download bounded public CDN PNGs into the project, run OpenRO's real taste
/// analyzer on the saved bytes, and return measured DNA plus an actionable
/// blueprint. All paths are derived from numeric IDs and fixed indices; no
/// request-supplied filesystem path is ever used.
pub fn download_and_analyze<F: PlaceFetcher + ?Sized>(
    project_dir: &Path,
    place_id: Option<u64>,
    universe_id: u64,
    meta: &PublicGameMeta,
    fetcher: &F,
) -> Result<ReferenceAnalysis, AnalyzerError> {
    if !project_dir.is_dir() {
        return Err(AnalyzerError::Resolution(
            "project directory does not exist".to_string(),
        ));
    }
    let rel_dir = format!("{REFERENCE_ART_REL}/{universe_id}");
    let art_dir = crate::projects::safe_join(project_dir, &rel_dir)
        .map_err(AnalyzerError::Resolution)?;

    // Metadata URLs are untrusted: allowlist, de-duplicate and bound the count.
    let mut urls: Vec<String> = Vec::new();
    if let Some(u) = &meta.icon_url {
        urls.push(u.clone());
    }
    urls.extend(meta.thumbnail_urls.iter().cloned());
    urls.retain(|u| is_public_roblox_asset_url(u));
    urls.dedup();
    urls.truncate(MAX_IMAGE_COUNT);
    if urls.is_empty() {
        return Err(AnalyzerError::Resolution(
            "no public Roblox image URLs available to download".to_string(),
        ));
    }
    std::fs::create_dir_all(&art_dir)
        .map_err(|e| AnalyzerError::Resolution(format!("create reference directory: {e}")))?;

    let mut downloaded: Vec<DownloadedReference> = Vec::new();
    let mut refs: Vec<Value> = Vec::new();
    for (idx, url) in urls.iter().enumerate() {
        let file = if idx == 0 {
            "icon.png".to_string()
        } else {
            format!("thumb_{idx:02}.png")
        };
        let rel = format!("{rel_dir}/{file}");
        let path = crate::projects::safe_join(project_dir, &rel)
            .map_err(AnalyzerError::Resolution)?;
        let bytes = fetcher.fetch_bytes(url, MAX_IMAGE_BYTES)?;
        let (w, h) = png_header_dims(&bytes)?;
        crate::png_io::decode_rgba(&bytes)
            .map_err(|e| AnalyzerError::Resolution(format!("downloaded PNG failed to decode: {e}")))?;
        write_png(&path, &bytes)?;
        let sha256 = crate::projects::sha256_hex(&bytes);
        downloaded.push(DownloadedReference {
            rel_path: rel.clone(),
            source_url: url.clone(),
            bytes: bytes.len(),
            sha256,
            width: w,
            height: h,
        });
        refs.push(json!({
            "kind": if idx == 0 { "palette_image" } else { "thumbnail" },
            "path": rel,
            "uri": url,
        }));
    }

    let slug = project_dir
        .file_name()
        .and_then(|n| n.to_str())
        .map(crate::projects::slug)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "project".to_string());
    // Reuse the repo analyzer route: it measures real bytes, accumulates
    // references, honours the canonical-token guard and writes taste.dna.json.
    let outcome = crate::taste::analyze_route(project_dir, &slug, &json!({ "references": refs }));
    if outcome.get("ok").and_then(Value::as_bool) != Some(true) {
        return Err(AnalyzerError::Resolution(format!(
            "taste analyzer rejected the measured DNA: {}",
            brief_public(&outcome.to_string(), 240)
        )));
    }
    let dna: TasteDna = serde_json::from_value(outcome.get("dna").cloned().unwrap_or(Value::Null))
        .map_err(|e| {
            AnalyzerError::Resolution(format!("taste analyzer returned no valid DNA: {e}"))
        })?;
    let mut warnings: Vec<String> = outcome
        .get("warnings")
        .and_then(Value::as_array)
        .map(|a| {
            a.iter()
                .filter_map(|v| v.as_str().map(|s| brief_public(s, 200)))
                .collect()
        })
        .unwrap_or_default();
    warnings.extend(meta.notes.iter().cloned());
    let blueprint = measured_blueprint(universe_id, place_id, meta, &dna, &downloaded, &warnings);
    Ok(ReferenceAnalysis {
        dna,
        downloaded,
        blueprint,
        warnings,
    })
}

/// Project-relative path for a locally saved reference thumbnail. The IDs are
/// numeric, so this is traversal-free by construction (CWE-22/59 safe).
pub fn reference_thumbnail_rel_path(universe_id: u64, index: usize) -> String {
    format!("refs/{universe_id}/thumb_{:02}.png", index + 1)
}

/// Absolute path where a caller MUST save the downloaded thumbnail for visual
/// grading. This helper never downloads anything.
pub fn reference_thumbnail_path(project_dir: &Path, universe_id: u64, index: usize) -> PathBuf {
    project_dir.join(reference_thumbnail_rel_path(universe_id, index))
}
