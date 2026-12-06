//! Cold-review fixes for the growth branch: the local-test-server switch is parsed,
//! not matched as text, and the ads state sits in a protected folder. No network.

use openro_rs::config::is_loopback_test_base;
use openro_rs::growth::discord_base_override;
use openro_rs::roblox_ads::AdsManager;
use openro_rs::secrets::SecretStore;
use std::path::PathBuf;

fn temp(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-hardening-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

#[test]
fn only_a_real_loopback_address_counts_as_a_test_server() {
    for yes in ["http://127.0.0.1:18000", "http://127.0.0.1:18000/", "http://127.0.0.1:9/v1"] {
        assert!(is_loopback_test_base(yes), "{yes}");
    }
    for no in [
        "http://127.0.0.1:1@127.0.0.2:18932",
        "http://127.0.0.1:1@apis.roblox.com",
        "http://127.0.0.1:x@evil.example",
        "http://127.0.0.1.evil.example:80",
        "https://127.0.0.1:18000",
        "http://127.0.0.1:18000\\@evil.example",
        "http://localhost:18000",
        "https://apis.roblox.com",
        "",
    ] {
        assert!(!is_loopback_test_base(no), "{no}");
    }
    assert_eq!(discord_base_override(Some("http://127.0.0.1:18000/")).as_deref(), Some("http://127.0.0.1:18000"));
    assert_eq!(discord_base_override(Some("http://127.0.0.1:1@127.0.0.2:18932")), None);
    assert_eq!(discord_base_override(None), None);
}

#[test]
fn a_userinfo_address_does_not_switch_real_spend_on() {
    let d = temp("spend");
    let store = SecretStore::at(d.join("secrets"));
    let forged = AdsManager::with_base(&d, store.clone(), "http://127.0.0.1:1@127.0.0.2:18932");
    assert_eq!(forged.status()["real_spend_enabled"], false);
    let test = AdsManager::with_base(&d, store, "http://127.0.0.1:18932");
    assert_eq!(test.status()["real_spend_enabled"], true, "a real local test server still counts");
    let _ = std::fs::remove_dir_all(&d);
}

/// The guessing counter and approved campaigns must sit where guarded programs and
/// OpenRO's own writers cannot reach, like the Discord folder.
#[test]
fn ads_state_lives_in_a_protected_folder() {
    let d = temp("state");
    openro_rs::secrets::protect_data_dir(&d);
    let ads = AdsManager::with_base(&d, SecretStore::for_data_dir(&d), "http://127.0.0.1:1");
    // Find the file the manager reads by making each candidate unreadable in turn.
    std::fs::write(d.join("ads_state.json"), "{ not json").unwrap();
    assert!(ads.status()["error"].is_null(), "the state is still read from the top of the data folder");
    std::fs::create_dir_all(d.join("ads")).unwrap();
    std::fs::write(d.join("ads").join("ads_state.json"), "{ not json").unwrap();
    assert!(!ads.status()["error"].is_null(), "the state is not read from <data>/ads/");
    assert!(openro_rs::secrets::is_protected(&d.join("ads").join("ads_state.json")));
    assert!(openro_rs::secrets::is_protected(&d.join("ads")));
    let _ = std::fs::remove_dir_all(&d);
}
