//! Static remote wiring: RemoteFunctions with no OnServerInvoke, names the client
//! uses that were never registered, and server events nobody listens to. Names
//! travel through registry tables and wrapper functions, the way generated games
//! write them.

use openro_rs::luau_check::analyze_place;
use openro_rs::playtest::evaluate_publish_guard;
use serde_json::Value;
use std::collections::BTreeMap;

const REMOTES: &str = r#"
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Remotes = {}
local EVENT_NAMES: { string } = {
	"StateSync",
	"HatchResult",
}
local FUNCTION_NAMES: { string } = {
	"GetSnapshot",
	"HatchCapsule",
	"SetAutoFarm",
}
function Remotes.EnsureAll()
	local folder = ReplicatedStorage:FindFirstChild("Remotes")
	for _, name in ipairs(EVENT_NAMES) do
		local ev = Instance.new("RemoteEvent")
		ev.Name = name
		ev.Parent = folder
	end
	for _, name in ipairs(FUNCTION_NAMES) do
		local fn = Instance.new("RemoteFunction")
		fn.Name = name
		fn.Parent = folder
	end
end
function Remotes.GetEvent(name: string): RemoteEvent
	local inst = ReplicatedStorage.Remotes:WaitForChild(name)
	if inst and inst:IsA("RemoteEvent") then
		return inst
	end
	error("RemoteEvent missing: " .. name)
end
function Remotes.GetFunction(name: string): RemoteFunction
	return ReplicatedStorage.Remotes:WaitForChild(name)
end
return Remotes
"#;

const SERVER: &str = r#"
local Remotes = require(game:GetService("ReplicatedStorage").Remotes)
Remotes.EnsureAll()
Remotes.GetFunction("GetSnapshot").OnServerInvoke = function(player: Player)
	return {}
end
local hatchFn = Remotes.GetFunction("HatchCapsule")
hatchFn.OnServerInvoke = function(player: Player, count: any)
	Remotes.GetEvent("HatchResult"):FireClient(player, {})
	return true
end
game:GetService("Players").PlayerAdded:Connect(function(player)
	Remotes.GetEvent("StateSync"):FireClient(player, {})
end)
"#;

const CLIENT_STATE: &str = r#"
local Remotes = require(game:GetService("ReplicatedStorage").Remotes)
local ClientState = {}
function ClientState.InvokeAction(remoteName: string, ...: any): (boolean, any)
	local args = table.pack(...)
	return pcall(function()
		local fn = Remotes.GetFunction(remoteName)
		return fn:InvokeServer(table.unpack(args, 1, args.n))
	end)
end
function ClientState.InvokeActionAsync(remoteName: string, ...: any)
	local args = table.pack(...)
	task.spawn(function()
		ClientState.InvokeAction(remoteName, table.unpack(args, 1, args.n))
	end)
end
function ClientState.SetAutoFarm(enabled: boolean)
	ClientState.InvokeActionAsync("ToggleAutoFarm", enabled)
end
function ClientState.Init()
	local function bindEvent(name: string, handler: (...any) -> ())
		task.spawn(function()
			local ok, ev = pcall(Remotes.GetEvent, name)
			if ok and ev then
				ev.OnClientEvent:Connect(handler)
			end
		end)
	end
	bindEvent("StateSync", function(payload: any) end)
	ClientState.InvokeAction("HatchCapsule", 1)
end
return ClientState
"#;

fn place(server: &str, client: &str) -> BTreeMap<String, String> {
    let mut scripts = BTreeMap::new();
    scripts.insert("ReplicatedStorage.Remotes".to_string(), REMOTES.to_string());
    scripts.insert("ServerScriptService.Main".to_string(), server.to_string());
    scripts.insert(
        "StarterPlayer.StarterPlayerScripts.ClientState".to_string(),
        client.to_string(),
    );
    scripts
}

fn wiring(scripts: &BTreeMap<String, String>) -> Vec<String> {
    analyze_place(scripts, &BTreeMap::new())
        .diagnostics
        .into_iter()
        .filter(|d| d.code == "REMOTE_WIRING")
        .map(|d| d.message)
        .collect()
}

#[test]
fn finds_unhandled_unregistered_and_unheard_remotes_through_wrappers() {
    let found = wiring(&place(SERVER, CLIENT_STATE));
    let joined = found.join("\n");
    assert_eq!(found.len(), 3, "{joined}");
    assert!(
        joined.contains("ReplicatedStorage.Remotes:11: RemoteFunction 'SetAutoFarm'"),
        "{joined}"
    );
    assert!(
        joined.contains("StarterPlayer.StarterPlayerScripts.ClientState:18: remote 'ToggleAutoFarm'"),
        "{joined}"
    );
    assert!(
        joined.contains("ServerScriptService.Main:9: server fires RemoteEvent 'HatchResult'"),
        "{joined}"
    );
    assert!(!analyze_place(&place(SERVER, CLIENT_STATE), &BTreeMap::new()).is_ok());
}

#[test]
fn fully_wired_place_passes() {
    let server = format!(
        "{SERVER}\nRemotes.GetFunction(\"SetAutoFarm\").OnServerInvoke = function(player) return true end\n"
    );
    let client = CLIENT_STATE
        .replace("\"ToggleAutoFarm\"", "\"SetAutoFarm\"")
        .replace(
            "bindEvent(\"StateSync\"",
            "bindEvent(\"HatchResult\", function() end)\n\tbindEvent(\"StateSync\"",
        );
    assert_eq!(wiring(&place(&server, &client)), Vec::<String>::new());
}

#[test]
fn dynamic_names_never_fail() {
    // Handlers, listeners and registrations through names the checker cannot read
    // must silence their category instead of guessing.
    let server = format!(
        "{SERVER}\nlocal HANDLERS = require(script.Handlers)\nfor name, h in pairs(HANDLERS) do\n\tRemotes.GetFunction(name).OnServerInvoke = h\nend\n"
    );
    let client = CLIENT_STATE.replace(
        "bindEvent(\"StateSync\", function(payload: any) end)",
        "for _, n in ipairs(require(script.Names)) do bindEvent(n, print) end",
    );
    let found = wiring(&place(&server, &client));
    // Only the unregistered literal name is still certain.
    assert_eq!(found.len(), 1, "{}", found.join("\n"));
    assert!(found[0].contains("'ToggleAutoFarm'"));

    let mut scripts = place(&server, &client);
    scripts.insert(
        "ServerScriptService.Extra".to_string(),
        "local function make(className, n) local r = Instance.new(className) r.Name = n end\nmake(\"RemoteEvent\", script.Name)\n".to_string(),
    );
    assert_eq!(wiring(&scripts), Vec::<String>::new());
}

#[test]
fn publish_guard_blocks_unwired_remotes() {
    let mut scripts = BTreeMap::new();
    for (k, v) in place(SERVER, CLIENT_STATE) {
        let rel = match k.as_str() {
            "ReplicatedStorage.Remotes" => "src/shared/Remotes.luau",
            "ServerScriptService.Main" => "src/server/Main.server.luau",
            _ => "src/client/ClientState.luau",
        };
        scripts.insert(rel.to_string(), v);
    }
    let dep = serde_json::json!({});
    let report = evaluate_publish_guard(&scripts, &dep, true, true, None);
    let issues: Vec<&Value> = report["issues"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|i| i["id"].as_str().unwrap_or("").starts_with("guard:remotes:wiring:"))
        .collect();
    assert_eq!(issues.len(), 3, "{report:#}");
    assert!(issues.iter().all(|i| i["severity"] == "error"));
    assert!(issues
        .iter()
        .any(|i| i["file"] == "src/shared/Remotes.luau" && i["line"] == 11));
    assert_eq!(report["checks"]["remotes"], false);
}

/// Run against a real generated project: `OPENRO_WIRING_PROJECT=/path/to/project`.
#[test]
fn real_project_when_given() {
    let Ok(dir) = std::env::var("OPENRO_WIRING_PROJECT") else { return };
    let mut scripts = BTreeMap::new();
    let mut stack = vec![std::path::PathBuf::from(&dir).join("src")];
    while let Some(cur) = stack.pop() {
        for ent in std::fs::read_dir(&cur).unwrap().flatten() {
            let p = ent.path();
            if p.is_dir() {
                stack.push(p);
            } else if p.extension().is_some_and(|e| e == "luau" || e == "lua") {
                let rel = p.strip_prefix(&dir).unwrap().to_string_lossy().to_string();
                scripts.insert(rel, std::fs::read_to_string(&p).unwrap());
            }
        }
    }
    let report = evaluate_publish_guard(&scripts, &serde_json::json!({}), true, true, None);
    for i in report["issues"].as_array().unwrap() {
        if i["id"].as_str().unwrap_or("").starts_with("guard:remotes:wiring:") {
            println!("{}", i["detail"].as_str().unwrap());
        }
    }
}
