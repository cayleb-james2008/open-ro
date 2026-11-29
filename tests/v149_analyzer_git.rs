//! OpenRO v1.49.0 Subagent C: measured reference downloads + clean-room git init.
//! Offline by construction: a mock fetcher serves synthetic PNG bytes and every
//! filesystem write stays under /home/cayleb/Work/scratch/ (never /tmp).

use openro_rs::png_io::encode_rgba;
use openro_rs::projects::{git_init, ProjectStore, GITIGNORE_CONTENT};
use openro_rs::taste::dna::TASTE_DNA_FILENAME;
use openro_rs::taste::place_analyzer::{
    download_and_analyze, is_public_roblox_asset_url, is_safe_project_id, AnalyzerError,
    PlaceFetcher, PublicGameMeta, ReferenceAnalysis, MAX_IMAGE_BYTES, REFERENCE_ART_REL,
};
use serde_json::Value;
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicU64, Ordering};

const PLACE: u64 = 114_326_934_417_838;
const UNIVERSE: u64 = 10_765_288_803;
const ICON: &str = "https://tr.rbxcdn.com/icon-hash";
const THUMB1: &str = "https://tr.rbxcdn.com/thumb-one";
const THUMB2: &str = "https://thumbnails.roblox.com/v2/assets?x=1";

fn scratch(tag: &str) -> PathBuf {
    static SEQ: AtomicU64 = AtomicU64::new(1);
    let n = SEQ.fetch_add(1, Ordering::Relaxed);
    let dir = PathBuf::from("/home/cayleb/Work/scratch")
        .join(format!("openro-v149-subc-{tag}-{}-{n}", std::process::id()));
    if dir.exists() {
        std::fs::remove_dir_all(&dir).expect("clear scratch dir");
    }
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir.canonicalize().expect("canonical scratch dir")
}

fn cleanup(dir: &Path) {
    let _ = std::fs::remove_dir_all(dir);
}

fn synthetic_png(w: u32, h: u32) -> Vec<u8> {
    let mut px = Vec::with_capacity((w as usize) * (h as usize));
    for y in 0..h {
        for x in 0..w {
            px.push([
                (x as u8).wrapping_mul(37).wrapping_add(11),
                (y as u8).wrapping_mul(53).wrapping_add(23),
                ((x + y) as u8).wrapping_mul(29).wrapping_add(41),
                255,
            ]);
        }
    }
    encode_rgba(w, h, &px)
}

#[derive(Default)]
struct MockFetcher {
    json: RefCell<BTreeMap<String, Value>>,
    pngs: RefCell<BTreeMap<String, Vec<u8>>>,
    calls: RefCell<Vec<String>>,
}

impl MockFetcher {
    fn with_png(self, url: &str, bytes: Vec<u8>) -> Self {
        self.pngs.borrow_mut().insert(url.to_string(), bytes);
        self
    }
}

impl PlaceFetcher for MockFetcher {
    fn fetch_json(&self, url: &str) -> Result<Value, AnalyzerError> {
        self.calls.borrow_mut().push(url.to_string());
        self.json
            .borrow()
            .get(url)
            .cloned()
            .ok_or_else(|| AnalyzerError::Resolution(format!("no fake JSON for {url}")))
    }

    fn fetch_bytes(&self, url: &str, max_bytes: usize) -> Result<Vec<u8>, AnalyzerError> {
        self.calls.borrow_mut().push(url.to_string());
        if !is_public_roblox_asset_url(url) {
            return Err(AnalyzerError::Resolution(format!("blocked host: {url}")));
        }
        let bytes = self
            .pngs
            .borrow()
            .get(url)
            .cloned()
            .ok_or_else(|| AnalyzerError::Resolution(format!("no fake PNG for {url}")))?;
        if bytes.len() > max_bytes {
            return Err(AnalyzerError::Resolution("asset exceeds byte cap".to_string()));
        }
        Ok(bytes)
    }
}

fn meta_of(urls: Vec<String>) -> PublicGameMeta {
    PublicGameMeta {
        name: "Reference Game".to_string(),
        description: "A measured reference".to_string(),
        genre: "All".to_string(),
        root_place_id: Some(PLACE),
        icon_url: urls.first().cloned(),
        thumbnail_urls: urls.into_iter().skip(1).collect(),
        notes: Vec::new(),
    }
}

fn standard_fetcher() -> MockFetcher {
    let png = synthetic_png(16, 10);
    MockFetcher::default()
        .with_png(ICON, png.clone())
        .with_png(THUMB1, png.clone())
        .with_png(THUMB2, png)
}

fn analyzed(dir: &Path) -> (ReferenceAnalysis, MockFetcher) {
    let fetcher = standard_fetcher();
    let meta = meta_of(vec![ICON.to_string(), THUMB1.to_string(), THUMB2.to_string()]);
    let analysis =
        download_and_analyze(dir, Some(PLACE), UNIVERSE, &meta, &fetcher).expect("measure reference");
    (analysis, fetcher)
}

fn git(dir: &Path, args: &[&str]) -> String {
    let out = Command::new("git")
        .arg("-C")
        .arg(dir)
        .args(args)
        .output()
        .expect("run git");
    assert!(
        out.status.success(),
        "git {args:?} failed: {}",
        String::from_utf8_lossy(&out.stderr)
    );
    String::from_utf8_lossy(&out.stdout).trim().to_string()
}

fn commit_count(dir: &Path) -> usize {
    git(dir, &["rev-list", "--count", "HEAD"])
        .parse()
        .expect("commit count")
}

#[test]
fn real_png_bytes_are_saved_under_art_reference() {
    let dir = scratch("bytes");
    let (analysis, fetcher) = analyzed(&dir);
    let expected = synthetic_png(16, 10);
    let names: Vec<&str> = analysis
        .downloaded
        .iter()
        .map(|d| d.rel_path.rsplit('/').next().unwrap())
        .collect();
    assert_eq!(names, vec!["icon.png", "thumb_01.png", "thumb_02.png"]);
    for item in &analysis.downloaded {
        assert!(item.rel_path.starts_with(&format!("{REFERENCE_ART_REL}/{UNIVERSE}/")));
        let saved = std::fs::read(dir.join(&item.rel_path)).expect("saved reference PNG");
        assert_eq!(saved, expected, "saved bytes must be the fetched bytes");
        assert_eq!(item.bytes, saved.len());
        assert_eq!(item.sha256.len(), 64);
        assert_eq!((item.width, item.height), (16, 10));
    }
    let calls = fetcher.calls.borrow();
    assert_eq!(calls.len(), 3, "three bounded downloads, no extra calls");
    assert!(calls.iter().all(|u| is_public_roblox_asset_url(u)));
    cleanup(&dir);
}

#[test]
fn measured_dna_is_written_to_the_project_dir() {
    let dir = scratch("dna");
    let (analysis, _) = analyzed(&dir);
    let path = dir.join(TASTE_DNA_FILENAME);
    assert!(path.is_file(), "taste.dna.json was not written");
    let text = std::fs::read_to_string(&path).expect("read taste.dna.json");
    let written: Value = serde_json::from_str(&text).expect("valid JSON");
    assert!(written["references"].as_array().is_some_and(|a| a.len() == 3));
    for r in written["references"].as_array().unwrap() {
        assert_eq!(r["sha256"].as_str().unwrap().len(), 64, "not measured bytes");
        assert_eq!(r["features"]["width"], 16);
        assert_eq!(r["features"]["height"], 10);
        assert!(r["features"]["dominant_hexes"].as_array().is_some());
    }
    assert!(analysis.dna.validate().is_empty(), "{:?}", analysis.dna.validate());
    assert!(analysis.dna.references.iter().any(|r| r.features["width"] == 16));
    cleanup(&dir);
}

#[test]
fn blueprint_is_actionable_and_derived_from_measurements() {
    let dir = scratch("blueprint");
    let (analysis, _) = analyzed(&dir);
    let rendered = analysis.blueprint.to_string();
    assert!(!rendered.contains("placeholder"), "placeholder blueprint survived: {rendered}");
    assert!(!rendered.contains("unresolved"), "unresolved hint survived: {rendered}");
    assert_eq!(
        analysis.blueprint["measurement"],
        "real_public_png_bytes_ingested_by_openro_taste_analyzer"
    );
    assert_eq!(analysis.blueprint["core_loop"].as_array().unwrap().len(), 3);
    assert_eq!(analysis.blueprint["economy"].as_array().unwrap().len(), 2);
    assert_eq!(analysis.blueprint["ui"].as_array().unwrap().len(), 3);
    assert_eq!(analysis.blueprint["assets3d"].as_array().unwrap().len(), 3);
    assert!(analysis.blueprint["ui"][0]
        .as_str()
        .unwrap()
        .contains(&analysis.dna.color.accent));
    assert_eq!(analysis.blueprint["section_hints"]["color"]["status"], "measured");
    assert_eq!(
        analysis.blueprint["images"][0]["sha256"]
            .as_str()
            .unwrap()
            .len(),
        64
    );
    cleanup(&dir);
}

#[test]
fn non_png_oversized_and_bomb_assets_fail_closed() {
    let dir = scratch("failclosed");
    let meta = meta_of(vec![ICON.to_string()]);

    let jpeg = vec![0xFF, 0xD8, 0xFF, 0xE0, b'J', b'F', b'I', b'F', 0, 0];
    let fake = MockFetcher::default().with_png(ICON, jpeg);
    let err = download_and_analyze(&dir, Some(PLACE), UNIVERSE, &meta, &fake).unwrap_err();
    assert!(matches!(err, AnalyzerError::Resolution(_)));
    assert!(!dir.join(REFERENCE_ART_REL).join(UNIVERSE.to_string()).join("icon.png").exists());

    let huge = vec![0x41; MAX_IMAGE_BYTES + 1];
    let fake = MockFetcher::default().with_png(ICON, huge);
    let err = download_and_analyze(&dir, Some(PLACE), UNIVERSE, &meta, &fake).unwrap_err();
    assert!(err.to_string().contains("exceeds"), "wrong reason: {err}");

    // A tiny header claiming 100000x100000 must be rejected before decode.
    let mut bomb = b"\x89PNG\r\n\x1a\n".to_vec();
    bomb.extend_from_slice(&13u32.to_be_bytes());
    bomb.extend_from_slice(b"IHDR");
    bomb.extend_from_slice(&100_000u32.to_be_bytes());
    bomb.extend_from_slice(&100_000u32.to_be_bytes());
    let fake = MockFetcher::default().with_png(ICON, bomb);
    let err = download_and_analyze(&dir, Some(PLACE), UNIVERSE, &meta, &fake).unwrap_err();
    assert!(err.to_string().contains("pixel budget"), "wrong reason: {err}");
    cleanup(&dir);
}

#[test]
fn asset_url_allowlist_blocks_hosts_credentials_and_traversal() {
    for url in [
        ICON,
        THUMB1,
        THUMB2,
        "https://thumbnails.rbxcdn.com/hash",
        "https://some-cdn.rbxcdn.com/hash",
    ] {
        assert!(is_public_roblox_asset_url(url), "should allow {url}");
    }
    for url in [
        "http://tr.rbxcdn.com/hash",
        "https://evil.com/hash.png",
        "https://user@tr.rbxcdn.com/hash",
        "https://tr.rbxcdn.com/hash#fragment",
        "https://tr.rbxcdn.com/../../outside/file.txt",
        "https://tr.rbxcdn.com/hash with space",
        "",
    ] {
        assert!(!is_public_roblox_asset_url(url), "must block {url}");
    }
}

#[test]
fn planted_bug_project_id_traversal_is_rejected() {
    for bad in [
        "../etc",
        "a/b",
        "..",
        "",
        "a%2Fb",
        "/abs",
        "a b",
        &"x".repeat(97),
    ] {
        assert!(!is_safe_project_id(bad), "traversal/odd id accepted: {bad}");
    }
    for good in ["demo", "my-project_1", "ABC123"] {
        assert!(is_safe_project_id(good), "valid id rejected: {good}");
    }
}

#[test]
fn symlinked_reference_directory_is_refused() {
    let dir = scratch("symlink");
    let outside = scratch("symlink-out");
    std::fs::write(outside.join("outside.txt"), "outside").expect("outside file");
    let ref_dir = dir.join(REFERENCE_ART_REL);
    std::fs::create_dir_all(&ref_dir).expect("art/reference");
    std::os::unix::fs::symlink(&outside, ref_dir.join(UNIVERSE.to_string())).expect("symlink");
    let fetcher = standard_fetcher();
    let meta = meta_of(vec![ICON.to_string()]);
    let err = download_and_analyze(&dir, Some(PLACE), UNIVERSE, &meta, &fetcher).unwrap_err();
    assert!(err.to_string().contains("symlink"), "wrong reason: {err}");
    assert_eq!(
        std::fs::read_to_string(outside.join("outside.txt")).expect("outside intact"),
        "outside"
    );
    cleanup(&dir);
    cleanup(&outside);
}

#[test]
fn git_init_creates_main_branch_gitignore_and_initial_commit() {
    let dir = scratch("git");
    std::fs::create_dir_all(dir.join("src")).expect("src");
    std::fs::write(dir.join("src/Main.server.luau"), "ready\n").expect("luau");
    let result = git_init(&dir).expect("git init");
    assert!(result.initialized);
    assert_eq!(result.branch, "main");
    assert!(result.commit.is_some());
    assert!(result.gitignore_written);
    assert_eq!(git(&dir, &["rev-parse", "--abbrev-ref", "HEAD"]), "main");
    assert_eq!(commit_count(&dir), 1);
    let tracked = git(&dir, &["ls-files"]);
    assert!(tracked.contains(".gitignore") && tracked.contains("src/Main.server.luau"));
    let ignore = std::fs::read_to_string(dir.join(".gitignore")).expect(".gitignore");
    for needle in ["*.rbxlx", "art/reference", "build", "scratch"] {
        assert!(ignore.contains(needle), "missing ignore rule {needle}");
    }
    assert_eq!(ignore, GITIGNORE_CONTENT);
    assert!(git_init(&dir).is_ok());
    cleanup(&dir);
}

#[test]
fn git_init_is_idempotent_and_never_forces() {
    let dir = scratch("idem");
    std::fs::write(dir.join("README.md"), "first\n").expect("readme");
    let first = git_init(&dir).expect("first init");
    let second = git_init(&dir).expect("second init");
    assert!(first.initialized);
    assert!(!second.initialized);
    assert!(second.commit.is_none());
    assert!(second.already_ready);
    assert_eq!(commit_count(&dir), 1);
    std::fs::write(dir.join("README.md"), "second\n").expect("edit");
    let third = git_init(&dir).expect("third init");
    assert_eq!(commit_count(&dir), 2);
    assert!(third.commit.is_some());
    assert!(!third.already_ready);
    cleanup(&dir);
}

#[test]
fn git_init_refuses_linked_or_parent_repositories() {
    let dir = scratch("linked");
    let parent = scratch("parent-repo");
    git(&parent, &["init", "-q", "-b", "main"]);
    std::os::unix::fs::symlink(parent.join(".git"), dir.join(".git")).expect("git symlink");
    let err = git_init(&dir).unwrap_err();
    assert!(err.contains("symlink"), "wrong reason: {err}");
    std::fs::remove_file(dir.join(".git")).expect("remove symlink");
    std::fs::write(dir.join(".git"), "unsupported\n").expect("git file");
    let err = git_init(&dir).unwrap_err();
    assert!(err.contains("file"), "wrong reason: {err}");
    let parent_head = Command::new("git")
        .arg("-C")
        .arg(&parent)
        .args(["rev-parse", "--verify", "HEAD"])
        .output()
        .expect("check parent HEAD");
    assert!(!parent_head.status.success(), "parent repo gained a commit");
    cleanup(&dir);
    cleanup(&parent);
}

#[test]
fn new_project_create_auto_initialises_git() {
    let data = scratch("create");
    let mut store = ProjectStore::load(Some(&data));
    let project = store
        .create("Fresh Game", None, None, None)
        .expect("create project");
    assert!(project.dir.join(".git").is_dir());
    assert_eq!(git(&project.dir, &["rev-parse", "--abbrev-ref", "HEAD"]), "main");
    assert_eq!(commit_count(&project.dir), 1);
    let ignore = std::fs::read_to_string(project.dir.join(".gitignore")).expect(".gitignore");
    assert!(ignore.contains("*.rbxlx"));
    cleanup(&data);
}
