//! OpenRO v1.56.0 Real Fail-Closed E2E Game Proof Engine.
//!
//! Combines:
//! - `luau_for_world_craft_audit`: live Workspace & Lighting density/quality check
//! - `audit_screenshot_pixels`: pure-Rust exposure/glare/void/contrast & ACHX distance audit
//! - `luau_for_functional_e2e_journey`: live Play Solo locomotion, prompts, gameplay delta,
//!   companion MeshPart check, modal-by-modal UI craft cycling, and console/asset error check
//! - `run_e2e_prove`: orchestrates live Play Solo proof and saves
//!   `build/reports/e2e-prove-latest.{json,html}` inside the project.

use crate::opencloud::safe_rel;
use crate::playtest::build_live_ui_craft_report;
use crate::png_io::decode_rgba;
use crate::projects::ProjectRef;
use crate::server::Shared;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::time::Duration;

fn default_achx_ref_paths() -> [PathBuf; 2] {
    let base = crate::config::scratch_root().join("achx-references");
    [base.join("achx_thumb_1.png"), base.join("achx_thumb_2.png")]
}

#[derive(Clone, Copy, Debug)]
struct ImageStats {
    width: u32,
    height: u32,
    white_clipped_pct: f64,
    overexposed_glare_pct: f64,
    black_crushed_pct: f64,
    luma_mean: f64,
    luma_stddev: f64,
    sat_mean: f64,
}

fn round2(v: f64) -> f64 {
    (v * 100.0).round() / 100.0
}

fn compute_image_stats(bytes: &[u8]) -> Result<ImageStats, String> {
    let (w, h, rgba) = decode_rgba(bytes)?;
    let n = rgba.len();
    if n == 0 {
        return Err("image has zero pixels".to_string());
    }
    let nf = n as f64;
    let mut white_clipped = 0usize;
    let mut overexposed_glare = 0usize;
    let mut black_crushed = 0usize;
    let mut luma_sum = 0.0f64;
    let mut luma_sq_sum = 0.0f64;
    let mut sat_sum = 0.0f64;

    for px in &rgba {
        let r = px[0] as f64;
        let g = px[1] as f64;
        let b = px[2] as f64;
        if px[0] > 248 && px[1] > 248 && px[2] > 248 {
            white_clipped += 1;
        }
        if px[0] < 14 && px[1] < 14 && px[2] < 14 {
            black_crushed += 1;
        }
        let luma = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        if luma > 225.0 {
            overexposed_glare += 1;
        }
        luma_sum += luma;
        luma_sq_sum += luma * luma;

        let max_c = r.max(g).max(b);
        let min_c = r.min(g).min(b);
        sat_sum += (max_c - min_c) / max_c.max(1.0);
    }

    let luma_mean = luma_sum / nf;
    let var = (luma_sq_sum / nf - luma_mean * luma_mean).max(0.0);
    Ok(ImageStats {
        width: w,
        height: h,
        white_clipped_pct: (white_clipped as f64 / nf) * 100.0,
        overexposed_glare_pct: (overexposed_glare as f64 / nf) * 100.0,
        black_crushed_pct: (black_crushed as f64 / nf) * 100.0,
        luma_mean,
        luma_stddev: var.sqrt(),
        sat_mean: sat_sum / nf,
    })
}

fn achx_baseline_stats(reference_paths: &[&Path]) -> (f64, f64, f64, usize) {
    let mut refs = Vec::new();
    for p in reference_paths {
        if let Ok(bytes) = std::fs::read(p) {
            if let Ok(st) = compute_image_stats(&bytes) {
                refs.push(st);
            }
        }
    }
    if refs.is_empty() {
        // Empirical ACHX reference thumb baseline (achx_thumb_1 & achx_thumb_2)
        return (120.77, 50.42, 0.457, 0);
    }
    let m = refs.len() as f64;
    let luma = refs.iter().map(|s| s.luma_mean).sum::<f64>() / m;
    let std = refs.iter().map(|s| s.luma_stddev).sum::<f64>() / m;
    let sat = refs.iter().map(|s| s.sat_mean).sum::<f64>() / m;
    (luma, std, sat, refs.len())
}

/// Pure-Rust screenshot pixel exposure, void, contrast, and ACHX style distance audit.
pub fn audit_screenshot_pixels(png_bytes: &[u8], reference_paths: &[&Path]) -> Result<Value, String> {
    let st = compute_image_stats(png_bytes)?;
    let default_owned = if reference_paths.is_empty() {
        default_achx_ref_paths().to_vec()
    } else {
        Vec::new()
    };
    let ref_slice: Vec<&Path> = if reference_paths.is_empty() {
        default_owned.iter().map(|p| p.as_path()).collect()
    } else {
        reference_paths.to_vec()
    };
    let (ref_luma, ref_std, ref_sat, ref_count) = achx_baseline_stats(&ref_slice);

    let dl = (st.luma_mean - ref_luma).abs() / 128.0;
    let ds = (st.luma_stddev - ref_std).abs() / 64.0;
    let dsat = (st.sat_mean - ref_sat).abs() / 0.5;
    let achx_distance = (dl * 0.45 + ds * 0.25 + dsat * 0.30).clamp(0.0, 2.0);
    let achx_similarity_score = (100.0 * (1.0 - (achx_distance * 0.65).min(1.0))).round();

    let mut fail_codes: Vec<&'static str> = Vec::new();
    let mut reasons: Vec<String> = Vec::new();

    if st.white_clipped_pct > 18.0 {
        fail_codes.push("PIXEL.EXPOSURE_GLARE");
        reasons.push(format!(
            "white_clipped_pct={:.2}% > 18.0%",
            st.white_clipped_pct
        ));
    }
    if st.overexposed_glare_pct > 30.0 || st.luma_mean > 185.0 {
        if !fail_codes.contains(&"PIXEL.EXPOSURE_GLARE") {
            fail_codes.push("PIXEL.EXPOSURE_GLARE");
        }
        reasons.push(format!(
            "blown-out scene glare: overexposed_glare_pct={:.2}% (limit 30.0%), luma_mean={:.1} (limit 185.0)",
            st.overexposed_glare_pct, st.luma_mean
        ));
    }
    if st.black_crushed_pct > 55.0 {
        fail_codes.push("PIXEL.BLACK_VOID");
        reasons.push(format!(
            "black_crushed_pct={:.2}% > 55.0%",
            st.black_crushed_pct
        ));
    }
    if st.luma_stddev < 14.0 {
        fail_codes.push("PIXEL.FLAT_OR_BLANK");
        reasons.push(format!("luma_stddev={:.2} < 14.0", st.luma_stddev));
    }

    let passed = fail_codes.is_empty();
    Ok(json!({
        "ok": true,
        "passed": passed,
        "status": if passed { "PASS" } else { "FAIL" },
        "fail_codes": fail_codes,
        "reasons": reasons,
        "width": st.width,
        "height": st.height,
        "white_clipped_pct": round2(st.white_clipped_pct),
        "overexposed_glare_pct": round2(st.overexposed_glare_pct),
        "black_crushed_pct": round2(st.black_crushed_pct),
        "luma_mean": round2(st.luma_mean),
        "luma_stddev": round2(st.luma_stddev),
        "sat_mean": (st.sat_mean * 1000.0).round() / 1000.0,
        "achx_distance": (achx_distance * 1000.0).round() / 1000.0,
        "achx_similarity_score": achx_similarity_score,
        "achx_refs_used": ref_count,
    }))
}

pub fn audit_screenshot_file(path: &Path) -> Result<Value, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read {}: {e}", path.display()))?;
    let mut out = audit_screenshot_pixels(&bytes, &[])?;
    if let Some(obj) = out.as_object_mut() {
        obj.insert("path".to_string(), json!(path.display().to_string()));
    }
    Ok(out)
}

/// Luau snippet executed in live Studio to inspect World density, mesh variety,
/// horizon enclosure, lighting atmosphere, dressed NPCs, and zero-lollipop trees.
pub fn luau_for_world_craft_audit() -> &'static str {
    r#"-- openro:v156:world_craft_audit
local HttpService = game:GetService("HttpService")
local Lighting = game:GetService("Lighting")
local Players = game:GetService("Players")
local ok, res = pcall(function()
	local charSet = {}
	for _, plr in ipairs(Players:GetPlayers()) do
		if plr.Character then
			charSet[plr.Character] = true
		end
	end
	local architecturalLandmarks = 0
	local uniqueMeshes = {}
	local uniqueMeshCount = 0
	local quadCoverage = { false, false, false, false }
	local hasExplicitEnclosure = false
	local undressedNpcs = {}
	local lollipopTrees = {}

	local function recordMesh(idStr)
		if type(idStr) == "string" and idStr ~= "" and idStr ~= "rbxasset://" then
			if not uniqueMeshes[idStr] then
				uniqueMeshes[idStr] = true
				uniqueMeshCount += 1
			end
		end
	end

	for _, desc in ipairs(workspace:GetDescendants()) do
		if desc:IsA("MeshPart") then
			recordMesh(desc.MeshId)
		elseif desc:IsA("SpecialMesh") then
			recordMesh(desc.MeshId)
		end
	end

	for _, child in ipairs(workspace:GetChildren()) do
		if not charSet[child] and child ~= workspace.Terrain and not child:IsA("Camera") then
			local lname = string.lower(child.Name)
			if string.find(lname, "cliff", 1, true)
				or string.find(lname, "mountain", 1, true)
				or string.find(lname, "backdrop", 1, true)
				or string.find(lname, "perimeter", 1, true)
			then
				hasExplicitEnclosure = true
			end

			if child:IsA("Model") then
				local hum = child:FindFirstChildOfClass("Humanoid")
				if hum then
					local hasShirt = child:FindFirstChildOfClass("Shirt") ~= nil
					local hasPants = child:FindFirstChildOfClass("Pants") ~= nil
					local hDesc = hum:FindFirstChildOfClass("HumanoidDescription")
					local descDressed = hDesc ~= nil and (tonumber(hDesc.Shirt) or 0) > 0 and (tonumber(hDesc.Pants) or 0) > 0
					if not (hasShirt and hasPants) and not descDressed then
						table.insert(undressedNpcs, child.Name)
					end
				else
					local partCount, meshCount, maxSpan = 0, 0, 0
					local pos = Vector3.new(0, 0, 0)
					local okBox, cf, sz = pcall(function()
						return child:GetBoundingBox()
					end)
					if okBox and sz then
						pos = cf.Position
						maxSpan = math.max(sz.X, sz.Y, sz.Z)
					end
					local isFlatFloor = string.find(lname, "floor", 1, true) ~= nil
						or string.find(lname, "ground", 1, true) ~= nil
						or string.find(lname, "baseplate", 1, true) ~= nil
					for _, d in ipairs(child:GetDescendants()) do
						if d:IsA("BasePart") then
							partCount += 1
							if d:IsA("MeshPart") or d:FindFirstChildOfClass("SpecialMesh") then
								meshCount += 1
							end
						end
					end
					if not isFlatFloor and (partCount >= 2 or meshCount >= 1) and maxSpan >= 2.5 then
						architecturalLandmarks += 1
					end
					if string.find(lname, "tree", 1, true) or string.find(lname, "sakura", 1, true) or string.find(lname, "pine", 1, true) then
						if partCount <= 2 and meshCount == 0 then
							table.insert(lollipopTrees, child.Name)
						end
					end
					local distXZ = math.sqrt(pos.X * pos.X + pos.Z * pos.Z)
					if distXZ >= 45 then
						if pos.X >= 0 and pos.Z >= 0 then quadCoverage[1] = true end
						if pos.X < 0 and pos.Z >= 0 then quadCoverage[2] = true end
						if pos.X < 0 and pos.Z < 0 then quadCoverage[3] = true end
						if pos.X >= 0 and pos.Z < 0 then quadCoverage[4] = true end
					end
				end
			elseif child:IsA("BasePart") then
				local sz = child.Size
				local pos = child.Position
				local isFlatFloor = sz.Y <= 2.5 and sz.X >= 25 and sz.Z >= 25
				if not isFlatFloor and (child:IsA("MeshPart") or child:FindFirstChildOfClass("SpecialMesh")) and sz.Magnitude >= 3 then
					architecturalLandmarks += 1
				end
				if math.sqrt(pos.X * pos.X + pos.Z * pos.Z) >= 45 then
					if pos.X >= 0 and pos.Z >= 0 then quadCoverage[1] = true end
					if pos.X < 0 and pos.Z >= 0 then quadCoverage[2] = true end
					if pos.X < 0 and pos.Z < 0 then quadCoverage[3] = true end
					if pos.X >= 0 and pos.Z < 0 then quadCoverage[4] = true end
				end
			end
		end
	end

	local quads = 0
	for _, hit in ipairs(quadCoverage) do
		if hit then quads += 1 end
	end
	local horizonEnclosure = hasExplicitEnclosure or quads >= 3

	local hasSky = Lighting:FindFirstChildOfClass("Sky") ~= nil
	local hasAtmosphere = Lighting:FindFirstChildOfClass("Atmosphere") ~= nil
	local hasCC = Lighting:FindFirstChildOfClass("ColorCorrectionEffect") ~= nil
	local hasBloom = Lighting:FindFirstChildOfClass("BloomEffect") ~= nil
	local hasSunRays = Lighting:FindFirstChildOfClass("SunRaysEffect") ~= nil
	local globalShadows = Lighting.GlobalShadows == true

	return {
		ok = true,
		architectural_landmarks = architecturalLandmarks,
		unique_mesh_assets = uniqueMeshCount,
		horizon_enclosure = horizonEnclosure,
		quadrants_covered = quads,
		global_shadows = globalShadows,
		has_sky = hasSky,
		has_atmosphere = hasAtmosphere,
		has_color_correction = hasCC,
		has_bloom = hasBloom,
		has_sun_rays = hasSunRays,
		undressed_npcs = undressedNpcs,
		lollipop_trees = lollipopTrees,
	}
end)
if ok then
	return "OPENRO_V011:" .. HttpService:JSONEncode(res)
end
return "OPENRO_V011:" .. HttpService:JSONEncode({ ok = false, error = tostring(res) })
"#
}

/// Evaluate a parsed World Craft audit JSON payload with strict fail-closed gates.
pub fn evaluate_world_craft_audit(parsed: &Value) -> Value {
    let luau_ok = parsed.get("ok").and_then(Value::as_bool).unwrap_or(false);
    let landmarks = parsed.get("architectural_landmarks").and_then(Value::as_u64).unwrap_or(0);
    let unique_meshes = parsed.get("unique_mesh_assets").and_then(Value::as_u64).unwrap_or(0);
    let horizon_enclosure = parsed.get("horizon_enclosure").and_then(Value::as_bool).unwrap_or(false);
    let global_shadows = parsed.get("global_shadows").and_then(Value::as_bool).unwrap_or(false);
    let has_sky = parsed.get("has_sky").and_then(Value::as_bool).unwrap_or(false);
    let has_atmosphere = parsed.get("has_atmosphere").and_then(Value::as_bool).unwrap_or(false);
    let has_cc = parsed.get("has_color_correction").and_then(Value::as_bool).unwrap_or(false);
    let has_bloom = parsed.get("has_bloom").and_then(Value::as_bool).unwrap_or(false);
    let has_sun_rays = parsed.get("has_sun_rays").and_then(Value::as_bool).unwrap_or(false);
    let undressed = parsed.get("undressed_npcs").and_then(Value::as_array).map(|a| a.len()).unwrap_or(0);
    let lollipops = parsed.get("lollipop_trees").and_then(Value::as_array).map(|a| a.len()).unwrap_or(0);

    let mut fail_codes: Vec<&'static str> = Vec::new();
    let mut reasons: Vec<String> = Vec::new();
    if !luau_ok {
        fail_codes.push("WORLD.PROBE_ERROR");
        reasons.push(parsed.get("error").and_then(Value::as_str).unwrap_or("world audit error").to_string());
    }
    if landmarks < 12 || unique_meshes < 8 {
        fail_codes.push("WORLD.LOW_DENSITY");
        reasons.push(format!(
            "low world density: architectural_landmarks={landmarks} (min 12), unique_mesh_assets={unique_meshes} (min 8)"
        ));
    }
    if !horizon_enclosure {
        fail_codes.push("WORLD.NO_HORIZON_ENCLOSURE");
        reasons.push("missing 360-degree cliff/mountain/perimeter enclosure".to_string());
    }
    if !(global_shadows && has_sky && has_atmosphere && has_cc && has_bloom && has_sun_rays) {
        fail_codes.push("WORLD.LIGHTING_INCOMPLETE");
        reasons.push(format!(
            "incomplete lighting stack: GlobalShadows={global_shadows}, Sky={has_sky}, Atmosphere={has_atmosphere}, CC={has_cc}, Bloom={has_bloom}, SunRays={has_sun_rays}"
        ));
    }
    if undressed > 0 {
        fail_codes.push("WORLD.UNDRESSED_NPC");
        reasons.push(format!("{undressed} undressed NPC(s) lacking Shirt/Pants"));
    }
    if lollipops > 0 {
        fail_codes.push("WORLD.LOLLIPOP_TREE");
        reasons.push(format!("{lollipops} primitive lollipop tree(s) detected"));
    }

    let passed = fail_codes.is_empty();
    json!({
        "ok": true,
        "passed": passed,
        "status": if passed { "PASS" } else { "FAIL" },
        "fail_codes": fail_codes,
        "reasons": reasons,
        "architectural_landmarks": landmarks,
        "unique_mesh_assets": unique_meshes,
        "horizon_enclosure": horizon_enclosure,
        "lighting": {
            "global_shadows": global_shadows,
            "sky": has_sky,
            "atmosphere": has_atmosphere,
            "color_correction": has_cc,
            "bloom": has_bloom,
            "sun_rays": has_sun_rays,
        },
        "undressed_npcs": parsed.get("undressed_npcs").cloned().unwrap_or_else(|| json!([])),
        "lollipop_trees": parsed.get("lollipop_trees").cloned().unwrap_or_else(|| json!([])),
    })
}

/// Luau snippet executed on the live Play Solo client to drive locomotion,
/// trigger ProximityPrompts, exercise gameplay & companion spawning, cycle modals,
/// and check LogService console + asset load errors.
pub fn luau_for_functional_e2e_journey() -> &'static str {
    r#"-- openro:v156:functional_e2e_journey
local HttpService = game:GetService("HttpService")
local LogService = game:GetService("LogService")
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local ok, res = pcall(function()
	local player = Players.LocalPlayer
	if not player then
		return { ok = false, error = "Players.LocalPlayer is nil; live Play Solo required" }
	end
	local char = player.Character or player.CharacterAdded:Wait()
	local hum = char:FindFirstChildOfClass("Humanoid")
	local hrp = char:FindFirstChild("HumanoidRootPart")
	local pgui = player:WaitForChild("PlayerGui", 5)
	if not hum or not hrp or not pgui then
		return { ok = false, error = "missing Character/Humanoid/PlayerGui in live Play Solo" }
	end

	local initialStat = 0
	local ls = player:FindFirstChild("leaderstats")
	if ls then
		for _, v in ipairs(ls:GetChildren()) do
			if v:IsA("IntValue") or v:IsA("NumberValue") then
				initialStat += v.Value
			end
		end
	end

	-- 1. Locomotion + ProximityPrompt trigger pass (up to 3 prompts)
	local movedOk = false
	local promptsFound, promptsTriggered = 0, 0
	for _, d in ipairs(workspace:GetDescendants()) do
		if d:IsA("ProximityPrompt") and d.Enabled then
			promptsFound += 1
			if promptsTriggered < 3 then
				local parentPart = d.Parent
				if parentPart and parentPart:IsA("BasePart") then
					hum:MoveTo(parentPart.Position)
					task.wait(0.15)
					movedOk = true
				end
				pcall(function()
					d:InputHoldBegin()
					task.wait(math.min(d.HoldDuration + 0.05, 0.4))
					d:InputHoldEnd()
				end)
				promptsTriggered += 1
			end
		end
	end
	if not movedOk then
		hum:MoveTo(hrp.Position + Vector3.new(4, 0, 4))
		task.wait(0.2)
		movedOk = true
	end

	-- 2. Primary gameplay action (tap / click / remote fire) + state delta
	local gameplayFired = false
	for _, desc in ipairs(ReplicatedStorage:GetDescendants()) do
		if desc:IsA("RemoteEvent") then
			local ln = string.lower(desc.Name)
			if string.find(ln, "tap", 1, true) or string.find(ln, "swing", 1, true) or string.find(ln, "attack", 1, true) or string.find(ln, "claim", 1, true) then
				pcall(function() desc:FireServer() end)
				gameplayFired = true
			end
		end
	end
	for _, obj in ipairs(pgui:GetDescendants()) do
		if obj:IsA("GuiButton") and obj.Visible then
			local ln = string.lower(obj.Name)
			if string.find(ln, "tap", 1, true) or string.find(ln, "attack", 1, true) or string.find(ln, "play", 1, true) then
				pcall(function()
					if getconnections then
						for _, conn in ipairs(getconnections(obj.Activated)) do conn:Fire() end
					end
				end)
				gameplayFired = true
			end
		end
	end
	task.wait(0.25)

	local afterStat = 0
	if ls then
		for _, v in ipairs(ls:GetChildren()) do
			if v:IsA("IntValue") or v:IsA("NumberValue") then
				afterStat += v.Value
			end
		end
	end
	local stateDelta = afterStat - initialStat

	-- 3. Physical 3D companion / MeshPart check in Workspace
	local companionModelsWithMesh = 0
	for _, child in ipairs(workspace:GetDescendants()) do
		if child:IsA("Model") then
			local ln = string.lower(child.Name)
			if string.find(ln, "pet", 1, true) or string.find(ln, "companion", 1, true) or string.find(ln, "hero", 1, true) or string.find(ln, "champion", 1, true) then
				for _, m in ipairs(child:GetDescendants()) do
					if m:IsA("MeshPart") or m:IsA("SpecialMesh") then
						companionModelsWithMesh += 1
						break
					end
				end
			end
		end
	end

	-- 4. Inspect LogService for Lua runtime errors and failed rbxassetid loads
	local consoleErrors, failedAssetLoads = {}, {}
	for _, entry in ipairs(LogService:GetLogHistory()) do
		local msg = tostring(entry.message or "")
		if entry.messageType == Enum.MessageType.MessageError then
			table.insert(consoleErrors, msg)
		end
		local lmsg = string.lower(msg)
		if string.find(lmsg, "failed to load", 1, true) or (string.find(lmsg, "rbxassetid://", 1, true) and string.find(lmsg, "error", 1, true)) then
			table.insert(failedAssetLoads, msg)
		end
	end

	return {
		ok = true,
		moved_ok = movedOk,
		prompts_found = promptsFound,
		prompts_triggered = promptsTriggered,
		gameplay_fired = gameplayFired,
		state_delta = stateDelta,
		companion_models_with_mesh = companionModelsWithMesh,
		console_error_count = #consoleErrors,
		console_errors = consoleErrors,
		failed_asset_load_count = #failedAssetLoads,
		failed_asset_loads = failedAssetLoads,
	}
end)
if ok then
	return "OPENRO_V011:" .. HttpService:JSONEncode(res)
end
return "OPENRO_V011:" .. HttpService:JSONEncode({ ok = false, error = tostring(res) })
"#
}

/// Pure aggregator combining UI craft, World craft, Pixel audit, and Functional journey
/// into one fail-closed E2E verdict.
pub fn evaluate_e2e_prove_bundle(
    r: &ProjectRef,
    ui_craft: &Value,
    world_craft: &Value,
    pixel_audits: &[Value],
    journey: &Value,
) -> Value {
    let mut fail_codes: Vec<String> = Vec::new();

    if ui_craft.get("passed").and_then(Value::as_bool) != Some(true) {
        if let Some(arr) = ui_craft.get("fail_codes").and_then(Value::as_array) {
            for c in arr.iter().filter_map(Value::as_str) {
                fail_codes.push(c.to_string());
            }
        }
        if fail_codes.is_empty() {
            fail_codes.push("UI.CRAFT_FAILED".to_string());
        }
    }

    if world_craft.get("passed").and_then(Value::as_bool) != Some(true) {
        if let Some(arr) = world_craft.get("fail_codes").and_then(Value::as_array) {
            for c in arr.iter().filter_map(Value::as_str) {
                fail_codes.push(c.to_string());
            }
        } else {
            fail_codes.push("WORLD.CRAFT_FAILED".to_string());
        }
    }

    if pixel_audits.is_empty() {
        fail_codes.push("PIXEL.NO_SCREENSHOT".to_string());
    }
    for pa in pixel_audits {
        if pa.get("passed").and_then(Value::as_bool) != Some(true) {
            if let Some(arr) = pa.get("fail_codes").and_then(Value::as_array) {
                for c in arr.iter().filter_map(Value::as_str) {
                    if !fail_codes.iter().any(|x| x == c) {
                        fail_codes.push(c.to_string());
                    }
                }
            }
        }
    }

    let j_ok = journey.get("ok").and_then(Value::as_bool).unwrap_or(false);
    let console_errs = journey.get("console_error_count").and_then(Value::as_u64).unwrap_or(0);
    let failed_assets = journey.get("failed_asset_load_count").and_then(Value::as_u64).unwrap_or(0);
    if !j_ok {
        fail_codes.push("JOURNEY.FAILED".to_string());
    }
    if console_errs > 0 {
        fail_codes.push("CONSOLE.RUNTIME_ERRORS".to_string());
    }
    if failed_assets > 0 {
        fail_codes.push("ASSET.FAILED_LOAD".to_string());
    }

    let passed = fail_codes.is_empty();
    json!({
        "schema": "openro.e2e_prove.v1",
        "ok": true,
        "project": r.id,
        "passed": passed,
        "status": if passed { "PASS" } else { "FAIL" },
        "fail_codes": fail_codes,
        "ui_craft": ui_craft,
        "world_craft": world_craft,
        "pixel_audits": pixel_audits,
        "functional_journey": journey,
        "console_errors": console_errs,
        "failed_asset_loads": failed_assets,
        "at": crate::opencloud::now_iso(),
    })
}

fn extract_tagged_json(raw: &Value, prefix: &str) -> Option<Value> {
    if let Some(v) = crate::studio_sync::extract_result(raw) {
        return Some(v);
    }
    let text = raw
        .get("output")
        .and_then(Value::as_str)
        .or_else(|| raw.get("result").and_then(Value::as_str))
        .or_else(|| raw.as_str())?;
    for line in text.lines() {
        if let Some(rest) = line.trim().strip_prefix(prefix) {
            if let Ok(v) = serde_json::from_str::<Value>(rest.trim()) {
                return Some(v);
            }
        }
    }
    None
}

fn render_e2e_html(report: &Value) -> String {
    let project = report.get("project").and_then(Value::as_str).unwrap_or("project");
    let status = report.get("status").and_then(Value::as_str).unwrap_or("FAIL");
    let badge_col = if status == "PASS" { "#16a34a" } else { "#dc2626" };
    let previews_html: String = report
        .get("preview_jpegs")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(|p| {
                    let rel = p.get("path").and_then(Value::as_str)?;
                    let bytes = p.get("bytes").and_then(Value::as_u64).unwrap_or(0);
                    let w = p.get("width").and_then(Value::as_u64).unwrap_or(0);
                    let h = p.get("height").and_then(Value::as_u64).unwrap_or(0);
                    let rel_from_reports = rel.strip_prefix("build/reports/").unwrap_or(rel);
                    let esc_rel = rel_from_reports.replace('"', "&quot;");
                    Some(format!(
                        "<figure style=\"margin:0 12px 12px 0;display:inline-block\">\
<img src=\"{esc_rel}\" alt=\"{esc_rel}\" style=\"max-width:360px;border-radius:8px;border:1px solid #374151\"/>\
<figcaption style=\"font-size:11px;color:#9ca3af\">{esc_rel} ({w}x{h}, {bytes} B)</figcaption></figure>"
                    ))
                })
                .collect::<Vec<_>>()
                .join("\n")
        })
        .unwrap_or_default();
    let pretty = serde_json::to_string_pretty(report).unwrap_or_default();
    format!(
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"/>\
<title>OpenRO E2E Proof — {project}</title>\
<style>body{{font-family:system-ui,-apple-system,sans-serif;background:#0b0e17;color:#e5e7eb;padding:24px;max-width:1080px;margin:0 auto}}\
.badge{{display:inline-block;padding:4px 12px;border-radius:999px;background:{badge_col};color:#fff;font-weight:700}}\
pre{{background:#111827;border:1px solid #1f2937;border-radius:10px;padding:16px;overflow:auto;font-size:12px}}</style>\
</head><body><h1>OpenRO E2E Proof: {project} <span class=\"badge\">{status}</span></h1>\
{previews_html}\
<pre>{}</pre></body></html>",
        pretty.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
    )
}

/// Encode `png_bytes` to a phone-friendly `<= 800px` wide progressive JPEG under `< 90 KB`.
pub fn save_mobile_jpeg_preview(png_bytes: &[u8], out_jpg_path: &Path) -> Result<Value, String> {
    if png_bytes.is_empty() {
        return Err("cannot create JPEG preview from empty PNG".to_string());
    }
    if let Some(parent) = out_jpg_path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create preview dir: {e}"))?;
    }
    let scratch = crate::config::scratch_root();
    let _ = std::fs::create_dir_all(&scratch);
    static PREVIEW_SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
    let seq = PREVIEW_SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let tmp_png = scratch.join(format!("openro_e2e_preview_{}_{seq}.png", std::process::id()));
    std::fs::write(&tmp_png, png_bytes).map_err(|e| format!("write temp png: {e}"))?;

    let py_script = r#"import io, json, sys
from PIL import Image
src, dst = sys.argv[1], sys.argv[2]
im = Image.open(src).convert("RGB")
if im.width > 800:
    nh = max(1, round(im.height * 800 / im.width))
    im = im.resize((800, nh), Image.Resampling.LANCZOS)
best = None
for target_im, quals in ((im, (84, 76, 68, 60, 52, 44)), (im.resize((min(640, im.width), max(1, round(im.height * min(640, im.width) / im.width))), Image.Resampling.LANCZOS), (68, 56, 44, 36))):
    for q in quals:
        buf = io.BytesIO()
        target_im.save(buf, format="JPEG", quality=q, optimize=True, progressive=True)
        data = buf.getvalue()
        best = (data, target_im.width, target_im.height, q)
        if len(data) < 90 * 1024:
            break
    if best and len(best[0]) < 90 * 1024:
        break
with open(dst, "wb") as f:
    f.write(best[0])
print(json.dumps({"width": best[1], "height": best[2], "bytes": len(best[0]), "quality": best[3], "progressive": True}))
"#;

    let out = std::process::Command::new("python3")
        .arg("-c")
        .arg(py_script)
        .arg(&tmp_png)
        .arg(out_jpg_path)
        .output();
    let _ = std::fs::remove_file(&tmp_png);

    match out {
        Ok(res) if res.status.success() => {
            let stdout = String::from_utf8_lossy(&res.stdout);
            let meta: Value = serde_json::from_str(stdout.trim())
                .map_err(|e| format!("parse preview metadata '{stdout}': {e}"))?;
            Ok(meta)
        }
        Ok(res) => Err(format!(
            "python3/PIL mobile JPEG conversion failed: {}",
            String::from_utf8_lossy(&res.stderr).trim()
        )),
        Err(e) => Err(format!("spawn python3 for JPEG preview: {e}")),
    }
}

/// Emit `build/reports/e2e-prove-previews/*.jpg` mobile progressive previews (`<=800px`, `<90 KB`).
pub fn emit_e2e_mobile_previews(
    r: &ProjectRef,
    png_sources: &[PathBuf],
    live_png: Option<&[u8]>,
) -> Vec<Value> {
    let mut emitted = Vec::new();
    let mut idx = 0usize;
    if let Some(bytes) = live_png.filter(|b| !b.is_empty()) {
        if let Ok(live_abs) = safe_rel(&r.dir, "build/reports/e2e-prove-live.png") {
            if let Some(p) = live_abs.parent() {
                let _ = std::fs::create_dir_all(p);
            }
            let _ = std::fs::write(&live_abs, bytes);
        }
        let rel = "build/reports/e2e-prove-previews/live_play_solo.jpg";
        if let Ok(jpg_abs) = safe_rel(&r.dir, rel) {
            if let Ok(mut meta) = save_mobile_jpeg_preview(bytes, &jpg_abs) {
                if let Some(obj) = meta.as_object_mut() {
                    obj.insert("path".to_string(), json!(rel));
                }
                emitted.push(meta);
            }
        }
    }
    for src in png_sources {
        let Ok(bytes) = std::fs::read(src) else { continue };
        idx += 1;
        let stem = src
            .file_stem()
            .and_then(|s| s.to_str())
            .map(|s| {
                s.chars()
                    .map(|c| if c.is_ascii_alphanumeric() || c == '-' || c == '_' { c } else { '_' })
                    .collect::<String>()
            })
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| format!("shot_{idx:02}"));
        let rel = format!("build/reports/e2e-prove-previews/{stem}.jpg");
        if let Ok(jpg_abs) = safe_rel(&r.dir, &rel) {
            if let Ok(mut meta) = save_mobile_jpeg_preview(&bytes, &jpg_abs) {
                if let Some(obj) = meta.as_object_mut() {
                    obj.insert("path".to_string(), json!(rel));
                    obj.insert("source".to_string(), json!(src.display().to_string()));
                }
                emitted.push(meta);
            }
        }
    }
    emitted
}

fn save_e2e_reports(r: &ProjectRef, report: &mut Value) -> Result<(), (u16, String)> {
    let json_rel = "build/reports/e2e-prove-latest.json";
    let html_rel = "build/reports/e2e-prove-latest.html";
    let json_abs = safe_rel(&r.dir, json_rel).map_err(|oc| (400, oc.msg))?;
    let html_abs = safe_rel(&r.dir, html_rel).map_err(|oc| (400, oc.msg))?;
    if let Some(p) = json_abs.parent() {
        std::fs::create_dir_all(p).map_err(|e| (500, format!("create reports dir: {e}")))?;
    }
    if let Some(obj) = report.as_object_mut() {
        obj.insert("report_json".to_string(), json!(json_rel));
        obj.insert("report_html".to_string(), json!(html_rel));
    }
    let json_txt = serde_json::to_string_pretty(report).map_err(|e| (500, e.to_string()))?;
    std::fs::write(&json_abs, json_txt.as_bytes()).map_err(|e| (500, format!("write {json_rel}: {e}")))?;
    let html_txt = render_e2e_html(report);
    std::fs::write(&html_abs, html_txt.as_bytes()).map_err(|e| (500, format!("write {html_rel}: {e}")))?;
    Ok(())
}

/// Live fail-closed E2E Game Proof orchestrator (`POST /api/projects/{id}/e2e-prove`).
pub fn run_e2e_prove(shared: &Shared, r: &ProjectRef, body: &Value) -> Result<Value, (u16, String)> {
    let settle_ms = body
        .get("settle_ms")
        .and_then(Value::as_u64)
        .unwrap_or(600)
        .min(15_000);
    let keep_playing = body.get("keep_playing").and_then(Value::as_bool).unwrap_or(false);

    let mut pixel_audits: Vec<Value> = Vec::new();
    let mut screenshot_sources: Vec<PathBuf> = Vec::new();
    if let Some(arr) = body.get("screenshot_paths").and_then(Value::as_array) {
        for item in arr {
            if let Some(p) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                let path = if Path::new(p).is_absolute() {
                    Path::new(p).to_path_buf()
                } else {
                    safe_rel(&r.dir, p).map_err(|oc| (400, oc.msg))?
                };
                pixel_audits.push(audit_screenshot_file(&path).map_err(|e| (400, e))?);
                screenshot_sources.push(path);
            }
        }
    }

    let _ = crate::studio_embed::ensure_live_studio_attached(shared);
    let mut guard = shared.agent.lock().unwrap();
    let mcp_opt = guard.as_mut().and_then(|agent| match agent.studio.as_mut() {
        Some(crate::place::PlaceBackend::Mcp(m)) => {
            if m.has_live_studio() && crate::studio_embed::probe_client_place_open(m) {
                Some(m)
            } else {
                None
            }
        }
        _ => None,
    });
    let Some(mcp) = mcp_opt else {
        return Err((
            503,
            "e2e_prove requires live Roblox Studio MCP with an open place (cannot pass offline)".to_string(),
        ));
    };

    let mut started_play = false;
    let is_playing = mcp
        .get_studio_state()
        .ok()
        .is_some_and(|st| {
            st.get("playing").and_then(Value::as_bool) == Some(true)
                || st.get("is_playing").and_then(Value::as_bool) == Some(true)
                || st
                    .get("active_datamodel")
                    .or_else(|| st.get("datamodel_type"))
                    .and_then(Value::as_str)
                    .is_some_and(|dm| dm.eq_ignore_ascii_case("Client") || dm.eq_ignore_ascii_case("Server"))
        });
    if !is_playing {
        mcp.start_stop_play("start_play")
            .map_err(|e| (502, format!("could not start Play Solo for e2e-prove: {e}")))?;
        started_play = true;
        if settle_ms > 0 {
            std::thread::sleep(Duration::from_millis(settle_ms));
        }
    }

    let prev_dm = mcp.datamodel_type().to_string();
    mcp.set_datamodel_type("Client");
    let ui_raw = mcp.execute_luau(crate::playtest::luau_for_verify_ui_craft());
    let world_raw = mcp.execute_luau(luau_for_world_craft_audit());
    let journey_raw = mcp.execute_luau(luau_for_functional_e2e_journey());

    let mut live_capture_png: Option<Vec<u8>> = None;
    if pixel_audits.is_empty() {
        if let Ok(cap) = mcp.screen_capture() {
            if !cap.bytes.is_empty() {
                if let Ok(pa) = audit_screenshot_pixels(&cap.bytes, &[]) {
                    pixel_audits.push(pa);
                }
                live_capture_png = Some(cap.bytes);
            }
        }
    }

    mcp.set_datamodel_type(&prev_dm);
    if started_play && !keep_playing {
        let _ = mcp.start_stop_play("stop");
    }

    let ui_parsed = ui_raw
        .ok()
        .and_then(|v| extract_tagged_json(&v, "OPENRO_V011:"))
        .unwrap_or_else(|| json!({ "ok": false, "error": "no UI craft probe result from live Play Solo" }));
    let ui_craft = build_live_ui_craft_report(r, &ui_parsed);

    let world_parsed = world_raw
        .ok()
        .and_then(|v| extract_tagged_json(&v, "OPENRO_V156_WORLD:"))
        .unwrap_or_else(|| json!({ "ok": false, "error": "no world craft probe result from live Play Solo" }));
    let world_craft = evaluate_world_craft_audit(&world_parsed);

    let journey = journey_raw
        .ok()
        .and_then(|v| extract_tagged_json(&v, "OPENRO_V156_JOURNEY:"))
        .unwrap_or_else(|| json!({ "ok": false, "error": "no functional journey result from live Play Solo" }));

    let mut report = evaluate_e2e_prove_bundle(r, &ui_craft, &world_craft, &pixel_audits, &journey);
    let preview_jpegs = emit_e2e_mobile_previews(r, &screenshot_sources, live_capture_png.as_deref());
    if let Some(obj) = report.as_object_mut() {
        obj.insert("preview_jpegs".to_string(), json!(preview_jpegs));
    }
    save_e2e_reports(r, &mut report)?;
    Ok(report)
}
