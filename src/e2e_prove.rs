//! OpenRO v2.0.1 ("Studio Pipeline") Fail-Closed Visual Craft & E2E Game Proof Engine.
//!
//! Combines:
//! - `luau_for_world_craft_audit`: live Workspace & Lighting density/quality + 6 anti-primitive gates
//! - `audit_screenshot_pixels`: pure-Rust exposure/glare/void/contrast & Studio style benchmark
//! - `luau_for_functional_e2e_journey`: live Play Solo locomotion, prompts, gameplay delta,
//!   companion MeshPart check, statefulness, and console/asset error check
//! - 8-axis Visual Critic (`craft_score`, `craft_grade`, `visual_critic`, `critic_bounces`)
//! - `run_e2e_prove`: orchestrates live Play Solo proof and saves
//!   `build/reports/e2e-prove-latest.{json,html}` + `build/reports/e2e-prove-previews/*.jpg`.

use crate::opencloud::safe_rel;
use crate::playtest::build_live_ui_craft_report;
use crate::png_io::decode_rgba;
use crate::projects::ProjectRef;
use crate::server::Shared;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::time::Duration;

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

fn craft_baseline_stats(reference_paths: &[&Path]) -> (f64, f64, f64, usize) {
    let mut refs = Vec::new();
    for p in reference_paths {
        if let Ok(bytes) = std::fs::read(p) {
            if let Ok(st) = compute_image_stats(&bytes) {
                refs.push(st);
            }
        }
    }
    if refs.is_empty() {
        // Empirical Studio balanced AA exposure/contrast/saturation baseline
        return (120.77, 50.42, 0.457, 0);
    }
    let m = refs.len() as f64;
    let luma = refs.iter().map(|s| s.luma_mean).sum::<f64>() / m;
    let std = refs.iter().map(|s| s.luma_stddev).sum::<f64>() / m;
    let sat = refs.iter().map(|s| s.sat_mean).sum::<f64>() / m;
    (luma, std, sat, refs.len())
}

/// Pure-Rust screenshot pixel exposure, void, contrast, and Studio visual benchmark audit.
pub fn audit_screenshot_pixels(png_bytes: &[u8], reference_paths: &[&Path]) -> Result<Value, String> {
    let st = compute_image_stats(png_bytes)?;
    let (ref_luma, ref_std, ref_sat, ref_count) = craft_baseline_stats(reference_paths);

    let dl = (st.luma_mean - ref_luma).abs() / 128.0;
    let ds = (st.luma_stddev - ref_std).abs() / 64.0;
    let dsat = (st.sat_mean - ref_sat).abs() / 0.5;
    let style_distance = (dl * 0.45 + ds * 0.25 + dsat * 0.30).clamp(0.0, 2.0);
    let craft_pixel_score = (100.0 * (1.0 - (style_distance * 0.65).min(1.0))).round();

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
        "craft_pixel_score": craft_pixel_score,
        "craft_style_distance": (style_distance * 1000.0).round() / 1000.0,
        "craft_refs_used": ref_count,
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
/// horizon enclosure, lighting atmosphere, dressed/3D-hair NPCs, zero-lollipop trees,
/// spawn sightline, terrain richness, PBR fidelity, and live VFX/Sound activity.
pub fn luau_for_world_craft_audit() -> &'static str {
    r#"-- openro:v200:world_craft_audit
local HttpService = game:GetService("HttpService")
local Lighting = game:GetService("Lighting")
local Players = game:GetService("Players")
local SoundService = game:GetService("SoundService")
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
	local baldMannequinNpcs = {}
	local lollipopTrees = {}
	local archMeshCount, archPbrCount = 0, 0
	local bakedMeshPartCount = 0
	local npcCount = 0
	local animatorCount = 0
	local animationCount = 0
	local pathfindingUsageCount = 0
	local giantPlasticPerimeterWalls = 0
	local texturedGroundParts = 0
	local flatPlasticGroundParts = 0
	local vfxCount, soundCount = 0, 0

	local function recordMesh(idStr)
		if type(idStr) == "string" and idStr ~= "" and idStr ~= "rbxasset://" then
			if not uniqueMeshes[idStr] then
				uniqueMeshes[idStr] = true
				uniqueMeshCount += 1
			end
		end
	end

	for _, desc in ipairs(workspace:GetDescendants()) do
		if desc:IsA("ParticleEmitter") or desc:IsA("Beam") or desc:IsA("Trail") then
			vfxCount += 1
		elseif desc:IsA("Sound") then
			soundCount += 1
		elseif desc:IsA("Animator") then
			local inPlayerChar = false
			for ch, _ in pairs(charSet) do
				if desc:IsDescendantOf(ch) then
					inPlayerChar = true
					break
				end
			end
			if not inPlayerChar then
				animatorCount += 1
			end
		elseif desc:IsA("Animation") then
			if type(desc.AnimationId) == "string" and desc.AnimationId ~= "" and desc.AnimationId ~= "rbxassetid://" then
				animationCount += 1
			end
		elseif desc:IsA("MeshPart") then
			recordMesh(desc.MeshId)
			local inPlayerChar = false
			for ch, _ in pairs(charSet) do
				if desc:IsDescendantOf(ch) then
					inPlayerChar = true
					break
				end
			end
			if not inPlayerChar and type(desc.MeshId) == "string" and desc.MeshId ~= "" and desc.MeshId ~= "rbxasset://" then
				bakedMeshPartCount += 1
			end
			if not charSet[desc.Parent] and desc.Size.Magnitude >= 3.0 then
				archMeshCount += 1
				if desc:FindFirstChildOfClass("SurfaceAppearance") ~= nil or (type(desc.TextureID) == "string" and desc.TextureID ~= "") then
					archPbrCount += 1
				end
			end
		elseif desc:IsA("SpecialMesh") then
			recordMesh(desc.MeshId)
			if desc.Parent and desc.Parent:IsA("BasePart") and not charSet[desc.Parent.Parent] and desc.Parent.Size.Magnitude >= 3.0 then
				archMeshCount += 1
				if type(desc.TextureId) == "string" and desc.TextureId ~= "" then
					archPbrCount += 1
				end
			end
		end
	end
	for _, s in ipairs(SoundService:GetDescendants()) do
		if s:IsA("Sound") then
			soundCount += 1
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
					npcCount += 1
					if hum:FindFirstChildOfClass("Animator") ~= nil then
						-- counted via workspace descendants too; ensure non-zero if attached directly
						if animatorCount == 0 then
							animatorCount = 1
						end
					end
					local hasShirt = child:FindFirstChildOfClass("Shirt") ~= nil
					local hasPants = child:FindFirstChildOfClass("Pants") ~= nil
					local hDesc = hum:FindFirstChildOfClass("HumanoidDescription")
					local descDressed = hDesc ~= nil and (tonumber(hDesc.Shirt) or 0) > 0 and (tonumber(hDesc.Pants) or 0) > 0
					if not (hasShirt and hasPants) and not descDressed then
						table.insert(undressedNpcs, child.Name)
					end
					local hasHair = false
					for _, acc in ipairs(child:GetChildren()) do
						if acc:IsA("Accessory") then
							if acc.AccessoryType == Enum.AccessoryType.Hair or string.find(string.lower(acc.Name), "hair", 1, true) then
								hasHair = true
								break
							end
						elseif (acc:IsA("MeshPart") or acc:IsA("BasePart")) and string.find(string.lower(acc.Name), "hair", 1, true) then
							hasHair = true
							break
						end
					end
					local head = child:FindFirstChild("Head")
					local hasFaceDecal = false
					if head then
						for _, dec in ipairs(head:GetChildren()) do
							if dec:IsA("Decal") and type(dec.Texture) == "string" and dec.Texture ~= "" then
								hasFaceDecal = true
								break
							end
						end
					end
					if not ((hasShirt and hasPants) or descDressed) or not hasHair or not hasFaceDecal then
						table.insert(baldMannequinNpcs, child.Name)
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
							local isPlainPlastic = (d.Material == Enum.Material.Plastic or d.Material == Enum.Material.SmoothPlastic)
								and not d:IsA("MeshPart")
								and d:FindFirstChildOfClass("Texture") == nil
								and d:FindFirstChildOfClass("SurfaceAppearance") == nil
							if isPlainPlastic and math.max(d.Size.X, d.Size.Z) >= 40 and d.Size.Y >= 8 and d.Transparency < 0.9 then
								giantPlasticPerimeterWalls += 1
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
				local isFlatFloor = sz.Y <= 3.0 and sz.X >= 25 and sz.Z >= 25
				local isPlainPlastic = (child.Material == Enum.Material.Plastic or child.Material == Enum.Material.SmoothPlastic)
					and not child:IsA("MeshPart")
					and child:FindFirstChildOfClass("Texture") == nil
					and child:FindFirstChildOfClass("SurfaceAppearance") == nil
				if isFlatFloor then
					if isPlainPlastic then
						flatPlasticGroundParts += 1
					else
						texturedGroundParts += 1
					end
				elseif isPlainPlastic and math.max(sz.X, sz.Z) >= 40 and sz.Y >= 8 and child.Transparency < 0.9 then
					giantPlasticPerimeterWalls += 1
				end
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

	-- Forward spawn camera sightline check (< 18 studs solid obstacle check)
	local spawnObstructed = false
	local spawnRayHit = nil
	local spawnOrigin = Vector3.new(0, 4, 28)
	local lookDir = Vector3.new(0, 0, -1)
	local spawnLoc = workspace:FindFirstChildOfClass("SpawnLocation")
	if spawnLoc then
		spawnOrigin = spawnLoc.Position + Vector3.new(0, 4.5, 0)
		lookDir = Vector3.new(spawnLoc.CFrame.LookVector.X, 0, spawnLoc.CFrame.LookVector.Z)
	elseif Players.LocalPlayer and Players.LocalPlayer.Character and Players.LocalPlayer.Character:FindFirstChild("HumanoidRootPart") then
		local hrp = Players.LocalPlayer.Character.HumanoidRootPart
		spawnOrigin = hrp.Position + Vector3.new(0, 2.0, 0)
		lookDir = Vector3.new(hrp.CFrame.LookVector.X, 0, hrp.CFrame.LookVector.Z)
	end
	if lookDir.Magnitude < 0.05 then
		lookDir = Vector3.new(0, 0, -1)
	else
		lookDir = lookDir.Unit
	end
	local rparams = RaycastParams.new()
	rparams.FilterType = Enum.RaycastFilterType.Exclude
	local excl = { workspace.Terrain }
	for ch, _ in pairs(charSet) do
		table.insert(excl, ch)
	end
	rparams.FilterDescendantsInstances = excl
	local rayHit = workspace:Raycast(spawnOrigin, lookDir * 18, rparams)
	if rayHit and rayHit.Instance and rayHit.Instance:IsA("BasePart") and rayHit.Instance.CanCollide and rayHit.Distance < 18 then
		spawnObstructed = true
		spawnRayHit = rayHit.Instance:GetFullName()
	end

	local terrainCells = 0
	pcall(function()
		terrainCells = workspace.Terrain:CountCells()
	end)
	local flatPlasticSlab = giantPlasticPerimeterWalls > 0 or (terrainCells == 0 and flatPlasticGroundParts > 0 and texturedGroundParts == 0)
	local pbrRatio = if archMeshCount > 0 then (archPbrCount / archMeshCount) else 1.0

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

	local ReplicatedStorage = game:GetService("ReplicatedStorage")
	for _, rsDesc in ipairs(ReplicatedStorage:GetDescendants()) do
		if rsDesc:IsA("Animation") and type(rsDesc.AnimationId) == "string" and rsDesc.AnimationId ~= "" and rsDesc.AnimationId ~= "rbxassetid://" then
			animationCount += 1
		elseif rsDesc:IsA("LuaSourceContainer") then
			pcall(function()
				local s = rsDesc.Source
				if type(s) == "string" and (string.find(s, "PathfindingService", 1, true) or string.find(s, "CreatePath", 1, true)) then
					pathfindingUsageCount += 1
				end
			end)
		end
	end
	pcall(function()
		local sss = game:GetService("ServerScriptService")
		for _, srvDesc in ipairs(sss:GetDescendants()) do
			if srvDesc:IsA("LuaSourceContainer") then
				local s = srvDesc.Source
				if type(s) == "string" and (string.find(s, "PathfindingService", 1, true) or string.find(s, "CreatePath", 1, true)) then
					pathfindingUsageCount += 1
				end
			end
		end
	end)
	if workspace:GetAttribute("OpenROPathfindingActive") == true or workspace:GetAttribute("OpenROPathfinding") == true then
		pathfindingUsageCount = math.max(pathfindingUsageCount, 1)
	end

	return {
		ok = true,
		architectural_landmarks = architecturalLandmarks,
		unique_mesh_assets = uniqueMeshCount,
		baked_meshpart_count = bakedMeshPartCount,
		npc_count = npcCount,
		animator_count = animatorCount,
		animation_count = animationCount,
		pathfinding_usage_count = pathfindingUsageCount,
		horizon_enclosure = horizonEnclosure,
		quadrants_covered = quads,
		global_shadows = globalShadows,
		has_sky = hasSky,
		has_atmosphere = hasAtmosphere,
		has_color_correction = hasCC,
		has_bloom = hasBloom,
		has_sun_rays = hasSunRays,
		undressed_npcs = undressedNpcs,
		bald_mannequin_npcs = baldMannequinNpcs,
		lollipop_trees = lollipopTrees,
		spawn_obstructed = spawnObstructed,
		spawn_ray_hit = spawnRayHit,
		terrain_cells = terrainCells,
		flat_plastic_slab = flatPlasticSlab,
		arch_mesh_count = archMeshCount,
		arch_pbr_count = archPbrCount,
		pbr_fidelity_ratio = pbrRatio,
		vfx_instance_count = vfxCount,
		sound_instance_count = soundCount,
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
    let bald_mannequins = parsed
        .get("bald_mannequin_npcs")
        .and_then(Value::as_array)
        .map(|a| a.len())
        .unwrap_or(0);
    let lollipops = parsed.get("lollipop_trees").and_then(Value::as_array).map(|a| a.len()).unwrap_or(0);
    let spawn_obstructed = parsed
        .get("spawn_obstructed")
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let flat_plastic_slab = parsed
        .get("flat_plastic_slab")
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let arch_mesh_count = parsed.get("arch_mesh_count").and_then(Value::as_u64);
    let baked_meshpart_count = parsed.get("baked_meshpart_count").and_then(Value::as_u64);
    let npc_count = parsed.get("npc_count").and_then(Value::as_u64).unwrap_or(0);
    let animator_count = parsed.get("animator_count").and_then(Value::as_u64);
    let animation_count = parsed.get("animation_count").and_then(Value::as_u64);
    let pathfinding_usage_count = parsed.get("pathfinding_usage_count").and_then(Value::as_u64);
    let pbr_fidelity_ratio = parsed.get("pbr_fidelity_ratio").and_then(Value::as_f64);
    let vfx_count = parsed.get("vfx_instance_count").and_then(Value::as_u64);
    let sound_count = parsed.get("sound_instance_count").and_then(Value::as_u64);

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
    if bald_mannequins > 0 {
        fail_codes.push("WORLD.BALD_MANNEQUIN_NPC");
        reasons.push(format!(
            "{bald_mannequins} NPC(s) missing 3D hair Accessory, custom face decal, or clothing"
        ));
    }
    if lollipops > 0 {
        fail_codes.push("WORLD.LOLLIPOP_TREE");
        reasons.push(format!("{lollipops} primitive lollipop tree(s) detected"));
    }
    if spawn_obstructed {
        fail_codes.push("WORLD.SPAWN_OBSTRUCTED");
        let hit = parsed.get("spawn_ray_hit").and_then(Value::as_str).unwrap_or("solid obstacle");
        reasons.push(format!("forward spawn camera raycast blocked <18 studs by {hit}"));
    }
    if flat_plastic_slab {
        fail_codes.push("WORLD.FLAT_PLASTIC_SLAB");
        reasons.push("flat untextured Plastic/SmoothPlastic ground slab or giant box perimeter wall detected without sculpted Terrain".to_string());
    }
    if let Some(ratio) = pbr_fidelity_ratio {
        if arch_mesh_count.unwrap_or(1) > 0 && ratio < 0.35 {
            fail_codes.push("WORLD.LOW_PBR_FIDELITY");
            reasons.push(format!(
                "low architectural PBR coverage: {:.1}% < 35.0%",
                ratio * 100.0
            ));
        }
    }
    if vfx_count == Some(0) || sound_count == Some(0) {
        fail_codes.push("VFX.NO_LIVE_FEEL");
        reasons.push(format!(
            "missing live audio/VFX feel: vfx_instance_count={:?}, sound_instance_count={:?}",
            vfx_count, sound_count
        ));
    }
    if baked_meshpart_count == Some(0) {
        fail_codes.push("WORLD.NO_BAKED_MESHPARTS");
        reasons.push("zero baked MeshPart instances with non-empty MeshId in Workspace".to_string());
    }
    if npc_count > 0 && (animator_count == Some(0) || animation_count == Some(0)) {
        fail_codes.push("WORLD.NO_ANIMATIONS");
        reasons.push(format!(
            "world has {npc_count} NPC(s) but lacks active Animator/Animation rigs (animator_count={animator_count:?}, animation_count={animation_count:?})"
        ));
    }
    if npc_count > 0 && pathfinding_usage_count == Some(0) {
        fail_codes.push("WORLD.NO_PATHFINDING");
        reasons.push(format!(
            "world has {npc_count} NPC(s) with 0 PathfindingService / CreatePath usage"
        ));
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
        "baked_meshpart_count": baked_meshpart_count,
        "npc_count": npc_count,
        "animator_count": animator_count,
        "animation_count": animation_count,
        "pathfinding_usage_count": pathfinding_usage_count,
        "horizon_enclosure": horizon_enclosure,
        "spawn_obstructed": spawn_obstructed,
        "flat_plastic_slab": flat_plastic_slab,
        "pbr_fidelity_ratio": pbr_fidelity_ratio.unwrap_or(1.0),
        "vfx_instance_count": vfx_count,
        "sound_instance_count": sound_count,
        "lighting": {
            "global_shadows": global_shadows,
            "sky": has_sky,
            "atmosphere": has_atmosphere,
            "color_correction": has_cc,
            "bloom": has_bloom,
            "sun_rays": has_sun_rays,
        },
        "undressed_npcs": parsed.get("undressed_npcs").cloned().unwrap_or_else(|| json!([])),
        "bald_mannequin_npcs": parsed.get("bald_mannequin_npcs").cloned().unwrap_or_else(|| json!([])),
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
	local char = player.Character
	local deadline = time() + 5
	while not char and time() < deadline do
		task.wait(0.1)
		char = player.Character
	end
	if not char then
		return { ok = false, error = "Character did not spawn within 5 seconds; this journey requires a playable character" }
	end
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

	-- 4. Inspect active modal card lists & zone header responsiveness (UI.STALE_OR_EMPTY_STATE)
	local uiStaleOrEmpty = false
	for _, guiObj in ipairs(pgui:GetDescendants()) do
		if (guiObj:IsA("ScrollingFrame") or guiObj:FindFirstChildOfClass("UIGridLayout")) and guiObj.Visible then
			local anc = guiObj
			local modalOpen = false
			while anc and anc ~= pgui do
				local an = string.lower(anc.Name)
				if (string.find(an, "modal", 1, true) or string.find(an, "shop", 1, true) or string.find(an, "store", 1, true) or string.find(an, "pets", 1, true) or string.find(an, "collection", 1, true) or string.find(an, "worlds", 1, true)) and anc:IsA("GuiObject") and anc.Visible then
					modalOpen = true
					break
				end
				anc = anc.Parent
			end
			if modalOpen then
				local cardItems = 0
				for _, ch in ipairs(guiObj:GetChildren()) do
					if ch:IsA("GuiObject") and ch.Visible and not ch:IsA("UIListLayout") and not ch:IsA("UIGridLayout") then
						cardItems += 1
					end
				end
				if cardItems == 0 then
					uiStaleOrEmpty = true
				end
			end
		end
	end

	-- 5. Inspect LogService for Lua runtime errors and failed rbxassetid loads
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
		ui_stale_or_empty = uiStaleOrEmpty,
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

/// Route fail codes directly to owning Studio departments for targeted bounce loops.
pub fn map_fail_codes_to_bounces(fail_codes: &[String]) -> Vec<Value> {
    let mut bounces: Vec<Value> = Vec::new();
    let mut seen: Vec<(&'static str, String)> = Vec::new();
    for code in fail_codes {
        let depts: &[&str] = match code.as_str() {
            "WORLD.SPAWN_OBSTRUCTED"
            | "WORLD.FLAT_PLASTIC_SLAB"
            | "WORLD.NO_HORIZON_ENCLOSURE"
            | "WORLD.LOW_DENSITY" => &["architect", "lookdev"],
            "WORLD.LOW_PBR_FIDELITY" => &["sculptor", "lookdev"],
            "WORLD.NO_BAKED_MESHPARTS" | "WORLD.STRETCHED_NEURAL_ARCHITECTURE" => {
                &["sculptor", "architect"]
            }
            "WORLD.BALD_MANNEQUIN_NPC"
            | "WORLD.UNDRESSED_NPC"
            | "WORLD.LOLLIPOP_TREE" => &["lookdev", "sculptor"],
            "WORLD.COLOR_WASHED_CHARACTER" => &["sculptor", "lookdev"],
            "WORLD.NO_ANIMATIONS" => &["lookdev", "juice"],
            "WORLD.NO_PATHFINDING" => &["engineer"],
            "WORLD.VISUAL_COMPARE_FAILED" => &["lookdev", "sculptor", "artisan"],
            "WORLD.LIGHTING_INCOMPLETE" => &["lookdev"],
            "VFX.NO_LIVE_FEEL" | "VFX.FLAT_IMPACT" | "VFX.NO_SHAKE" | "VFX.SINGLE_LAYER"
            | "VFX.STATIC_FRAMES" | "VFX.WEAK_REWARD" => &["juice"],
            "UI.PROCEDURAL_FALLBACK_SLOP" => &["artisan"],
            "UI.STALE_OR_EMPTY_STATE" => &["artisan", "engineer"],
            c if c.starts_with("UI.") => &["artisan"],
            c if c.starts_with("PIXEL.") => &["lookdev"],
            c if c.starts_with("SCENE.") => &["architect"],
            _ => &["engineer"],
        };
        for &dept in depts {
            let key = (dept, code.clone());
            if !seen.contains(&key) {
                seen.push(key);
                bounces.push(json!({
                    "department": dept,
                    "reason_code": code,
                    "action": format!("Fix {code} and re-submit for Critic verification"),
                }));
            }
        }
    }
    bounces
}

/// Deterministic 8-axis Studio craft rubric (`0..=100`, grade `S|A|B|C|F`).
pub fn evaluate_visual_critic(
    ui_craft: &Value,
    world_craft: &Value,
    pixel_audits: &[Value],
    journey: &Value,
    fail_codes: &[String],
    vlm_critic: Option<&Value>,
) -> Value {
    let has_code = |c: &str| fail_codes.iter().any(|x| x == c);

    let landmarks = world_craft
        .get("architectural_landmarks")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let meshes = world_craft
        .get("unique_mesh_assets")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let pbr_ratio = world_craft
        .get("pbr_fidelity_ratio")
        .and_then(Value::as_f64)
        .unwrap_or(1.0);
    let terrain_cells = world_craft
        .get("terrain_cells")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let vfx_count = world_craft
        .get("vfx_instance_count")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let sound_count = world_craft
        .get("sound_instance_count")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let npc_count = world_craft
        .get("npc_count")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let animator_count = world_craft
        .get("animator_count")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let ui_images = ui_craft
        .get("ui_images_bound")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let slice_chrome = ui_craft
        .get("slice_chrome_active")
        .and_then(Value::as_u64)
        .unwrap_or(0);

    let mut geometry_fidelity = if has_code("WORLD.LOW_PBR_FIDELITY")
        || has_code("WORLD.LOW_DENSITY")
        || has_code("WORLD.NO_BAKED_MESHPARTS")
        || has_code("WORLD.STRETCHED_NEURAL_ARCHITECTURE")
    {
        38.0
    } else {
        (74.0 + (meshes.min(20) as f64) * 0.7 + pbr_ratio * 10.0).min(96.0)
    };
    let mut terrain_richness = if has_code("WORLD.FLAT_PLASTIC_SLAB") {
        20.0
    } else if terrain_cells > 0 {
        (78.0 + ((terrain_cells.min(12_000) as f64) / 12_000.0) * 14.0).min(94.0)
    } else {
        84.0
    };
    let mut composition_sightlines = if has_code("WORLD.SPAWN_OBSTRUCTED") || has_code("WORLD.NO_HORIZON_ENCLOSURE") {
        32.0
    } else {
        (78.0 + (landmarks.min(24) as f64) * 0.6).min(95.0)
    };
    let pixel_avg = if pixel_audits.is_empty() {
        70.0
    } else {
        pixel_audits
            .iter()
            .filter_map(|p| p.get("craft_pixel_score").and_then(Value::as_f64))
            .sum::<f64>()
            / pixel_audits.len() as f64
    };
    let mut lighting_atmosphere = if has_code("WORLD.LIGHTING_INCOMPLETE")
        || has_code("PIXEL.EXPOSURE_GLARE")
        || has_code("PIXEL.BLACK_VOID")
    {
        35.0
    } else {
        (pixel_avg * 0.45 + 48.0).min(95.0)
    };
    let mut character_craft = if has_code("WORLD.BALD_MANNEQUIN_NPC")
        || has_code("WORLD.UNDRESSED_NPC")
        || has_code("WORLD.NO_ANIMATIONS")
        || has_code("WORLD.NO_PATHFINDING")
        || has_code("WORLD.COLOR_WASHED_CHARACTER")
    {
        30.0
    } else if npc_count > 0 {
        (78.0 + ((animator_count.min(npc_count) as f64) / (npc_count as f64)) * 12.0).min(94.0)
    } else {
        85.0
    };
    let mut ui_polish = if ui_craft.get("passed").and_then(Value::as_bool) != Some(true)
        || has_code("UI.STALE_OR_EMPTY_STATE")
        || has_code("UI.PROCEDURAL_FALLBACK_SLOP")
    {
        34.0
    } else {
        (76.0 + (ui_images.min(16) as f64) * 0.8 + (slice_chrome.min(8) as f64) * 0.6).min(95.0)
    };
    let mut vfx_juice = if has_code("VFX.NO_LIVE_FEEL") {
        28.0
    } else {
        (74.0 + ((vfx_count + sound_count).min(20) as f64) * 0.8).min(94.0)
    };
    let mut anti_primitive = if has_code("WORLD.LOLLIPOP_TREE")
        || has_code("WORLD.FLAT_PLASTIC_SLAB")
        || has_code("WORLD.SPAWN_OBSTRUCTED")
        || has_code("WORLD.LOW_PBR_FIDELITY")
        || has_code("WORLD.NO_BAKED_MESHPARTS")
        || has_code("WORLD.STRETCHED_NEURAL_ARCHITECTURE")
        || has_code("WORLD.COLOR_WASHED_CHARACTER")
        || has_code("WORLD.BALD_MANNEQUIN_NPC")
    {
        24.0
    } else {
        (78.0 + pbr_ratio * 12.0).min(95.0)
    };

    let det_mean = (geometry_fidelity
        + terrain_richness
        + composition_sightlines
        + lighting_atmosphere
        + character_craft
        + ui_polish
        + vfx_juice
        + anti_primitive)
        / 8.0;

    let vlm_score_100: Option<f64> = vlm_critic.and_then(|vlm| {
        if let Some(cs) = vlm.get("craft_score").and_then(Value::as_f64) {
            Some(if cs <= 10.0 { cs * 10.0 } else { cs }.clamp(0.0, 100.0))
        } else {
            vlm.get("score_10")
                .and_then(Value::as_f64)
                .map(|s10| (s10.clamp(0.0, 10.0) * 10.0))
        }
    });

    if let Some(v100) = vlm_score_100 {
        let axis_cap = (v100 + 10.0).clamp(0.0, 100.0);
        geometry_fidelity = geometry_fidelity.min(axis_cap);
        terrain_richness = terrain_richness.min(axis_cap);
        composition_sightlines = composition_sightlines.min(axis_cap);
        lighting_atmosphere = lighting_atmosphere.min(axis_cap);
        character_craft = character_craft.min(axis_cap);
        ui_polish = ui_polish.min(axis_cap);
        vfx_juice = vfx_juice.min(axis_cap);
        anti_primitive = anti_primitive.min(axis_cap);
    }

    let mut final_score = det_mean;
    if let Some(v100) = vlm_score_100 {
        final_score = det_mean * 0.55 + v100 * 0.45;
    }
    if !fail_codes.is_empty() {
        final_score = final_score.min(68.0);
    }
    if journey.get("ok").and_then(Value::as_bool) != Some(true) {
        final_score = final_score.min(52.0);
    }
    let rounded = final_score.round().clamp(0.0, 100.0) as u64;
    let grade = if !fail_codes.is_empty() {
        if rounded >= 55 {
            "C"
        } else {
            "F"
        }
    } else if rounded >= 92 {
        "S"
    } else if rounded >= 82 {
        "A"
    } else if rounded >= 70 {
        "B"
    } else if rounded >= 55 {
        "C"
    } else {
        "F"
    };

    json!({
        "rubric": "studio_craft_8axis_v1",
        "craft_score": rounded,
        "craft_grade": grade,
        "axes": {
            "geometry_fidelity": geometry_fidelity.round(),
            "terrain_richness": terrain_richness.round(),
            "composition_sightlines": composition_sightlines.round(),
            "lighting_atmosphere": lighting_atmosphere.round(),
            "character_craft": character_craft.round(),
            "ui_polish": ui_polish.round(),
            "vfx_juice": vfx_juice.round(),
            "anti_primitive": anti_primitive.round(),
        },
        "vlm_vision": vlm_critic.cloned().unwrap_or(Value::Null),
    })
}

/// Pure aggregator combining UI craft, World craft, Pixel audit, Functional journey,
/// and 8-axis Visual Critic + targeted department bounces into one fail-closed E2E verdict.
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
    let ui_stale = journey.get("ui_stale_or_empty").and_then(Value::as_bool) == Some(true);
    if !j_ok {
        fail_codes.push("JOURNEY.FAILED".to_string());
    }
    if ui_stale {
        fail_codes.push("UI.STALE_OR_EMPTY_STATE".to_string());
    }
    if console_errs > 0 {
        fail_codes.push("CONSOLE.RUNTIME_ERRORS".to_string());
    }
    if failed_assets > 0 {
        fail_codes.push("ASSET.FAILED_LOAD".to_string());
    }

    if !crate::ui_kit::detect_procedural_ui_slop(&r.dir).is_empty()
        && !fail_codes.iter().any(|c| c == "UI.PROCEDURAL_FALLBACK_SLOP")
    {
        fail_codes.push("UI.PROCEDURAL_FALLBACK_SLOP".to_string());
    }

    let passed = fail_codes.is_empty();
    let visual_critic = evaluate_visual_critic(ui_craft, world_craft, pixel_audits, journey, &fail_codes, None);
    let craft_score = visual_critic["craft_score"].as_u64().unwrap_or(0);
    let craft_grade = visual_critic["craft_grade"].as_str().unwrap_or("F");
    let critic_bounces = map_fail_codes_to_bounces(&fail_codes);

    json!({
        "schema": "openro.e2e_prove.v2",
        "ok": true,
        "project": r.id,
        "passed": passed,
        "status": if passed { "PASS" } else { "FAIL" },
        "fail_codes": fail_codes,
        "craft_score": craft_score,
        "craft_grade": craft_grade,
        "visual_critic": visual_critic,
        "critic_bounces": critic_bounces,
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

    let out = crate::spawn::host("python3")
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

/// Lightweight Client Play Solo probe for `pure_2d: true` games (verifies active ScreenGuis,
/// interactive controls, and 0 client console errors without requiring a 3D world or humanoid).
pub fn luau_for_pure_2d_journey() -> &'static str {
    r#"
local Players = game:GetService("Players")
local HttpService = game:GetService("HttpService")
local LogService = game:GetService("LogService")
local ok, res = pcall(function()
    local lp = Players.LocalPlayer
    local pg = lp and lp:FindFirstChildOfClass("PlayerGui")
    local screens = {}
    local buttons = 0
    local visibleNodes = 0
    if pg then
        for _, child in ipairs(pg:GetChildren()) do
            if child:IsA("ScreenGui") and child.Enabled then
                table.insert(screens, child.Name)
                for _, d in ipairs(child:GetDescendants()) do
                    if d:IsA("GuiObject") and d.Visible then
                        visibleNodes += 1
                        if d:IsA("TextButton") or d:IsA("ImageButton") then
                            buttons += 1
                        end
                    end
                end
            end
        end
    end
    local errs = 0
    local failedAssets = 0
    local okLog, hist = pcall(function() return LogService:GetLogHistory() end)
    if okLog and type(hist) == "table" then
        for _, entry in ipairs(hist) do
            if entry.messageType == Enum.MessageType.MessageError then
                errs += 1
            end
            local msg = tostring(entry.message or "")
            if string.find(msg, "Failed to load", 1, true) or string.find(msg, "Unable to fetch", 1, true) then
                failedAssets += 1
            end
        end
    end
    return {
        ok = (#screens > 0) and (visibleNodes > 0),
        mode = "pure_2d",
        screen_guis = screens,
        visible_gui_nodes = visibleNodes,
        interactive_buttons = buttons,
        ui_stale_or_empty = (#screens == 0 or visibleNodes == 0),
        console_error_count = errs,
        failed_asset_load_count = failedAssets,
    }
end)
if ok then
    return "OPENRO_V011:" .. HttpService:JSONEncode(res)
end
return "OPENRO_V011:" .. HttpService:JSONEncode({ ok = false, mode = "pure_2d", error = tostring(res) })
"#
}

/// Live fail-closed E2E Game Proof orchestrator (`POST /api/projects/{id}/e2e-prove`).
pub fn run_e2e_prove(shared: &Shared, r: &ProjectRef, body: &Value) -> Result<Value, (u16, String)> {
    let manifest = crate::projects::manifest(&r.dir).map_err(|error| (400, error))?;
    let pure_2d = manifest["pure_2d"].as_bool() == Some(true);
    let settle_ms = body
        .get("settle_ms")
        .and_then(Value::as_u64)
        .unwrap_or(600)
        .min(15_000);
    let keep_playing = body.get("keep_playing").and_then(Value::as_bool).unwrap_or(false);

    let mut pixel_audits: Vec<Value> = Vec::new();
    let mut ui_quality_audits: Vec<Value> = Vec::new();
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
                if pure_2d {
                    if let Ok(bytes) = std::fs::read(&path) {
                        if let Ok((w, h, rgba)) = crate::png_io::decode_rgba(&bytes) {
                            let mut qa = crate::ui_quality::audit_rgba(w, h, &rgba);
                            qa["path"] = json!(path.display().to_string());
                            ui_quality_audits.push(qa);
                        }
                    }
                }
                screenshot_sources.push(path);
            }
        }
    }

    let _ = crate::studio_embed::ensure_live_studio_attached(shared);
    let mut guard = shared.agent.lock().unwrap_or_else(|e| e.into_inner());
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

    let (ui_raw, world_raw, journey_raw, live_capture_png) =
        capture_live_e2e_probes(mcp, pure_2d, settle_ms, keep_playing, &mut pixel_audits, &mut ui_quality_audits)?;
    drop(guard);

    finalize_e2e_prove_report(
        Some(shared),
        None,
        r,
        body,
        pure_2d,
        ui_raw,
        world_raw,
        journey_raw,
        pixel_audits,
        ui_quality_audits,
        screenshot_sources,
        live_capture_png,
    )
}

/// Run `e2e_prove_game` directly against an already-borrowed `McpClient` + `ModelClient`
/// (used by `Agent` when `shared.agent` is already locked on this thread, avoiding deadlock).
pub fn run_e2e_prove_on_mcp(
    mcp: &mut crate::mcp::McpClient,
    model: &crate::model::ModelClient,
    r: &ProjectRef,
    body: &Value,
) -> Result<Value, (u16, String)> {
    let manifest = crate::projects::manifest(&r.dir).map_err(|error| (400, error))?;
    let pure_2d = manifest["pure_2d"].as_bool() == Some(true);
    let settle_ms = body
        .get("settle_ms")
        .and_then(Value::as_u64)
        .unwrap_or(600)
        .min(15_000);
    let keep_playing = body.get("keep_playing").and_then(Value::as_bool).unwrap_or(false);

    let mut pixel_audits: Vec<Value> = Vec::new();
    let mut ui_quality_audits: Vec<Value> = Vec::new();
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
                if pure_2d {
                    if let Ok(bytes) = std::fs::read(&path) {
                        if let Ok((w, h, rgba)) = crate::png_io::decode_rgba(&bytes) {
                            let mut qa = crate::ui_quality::audit_rgba(w, h, &rgba);
                            qa["path"] = json!(path.display().to_string());
                            ui_quality_audits.push(qa);
                        }
                    }
                }
                screenshot_sources.push(path);
            }
        }
    }
    if !mcp.has_live_studio() || !crate::studio_embed::probe_client_place_open(mcp) {
        return Err((
            503,
            "e2e_prove requires live Roblox Studio MCP with an open place (cannot pass offline)".to_string(),
        ));
    }
    let (ui_raw, world_raw, journey_raw, live_capture_png) =
        capture_live_e2e_probes(mcp, pure_2d, settle_ms, keep_playing, &mut pixel_audits, &mut ui_quality_audits)?;
    finalize_e2e_prove_report(
        None,
        Some(model),
        r,
        body,
        pure_2d,
        ui_raw,
        world_raw,
        journey_raw,
        pixel_audits,
        ui_quality_audits,
        screenshot_sources,
        live_capture_png,
    )
}

#[allow(clippy::type_complexity)]
fn capture_live_e2e_probes(
    mcp: &mut crate::mcp::McpClient,
    pure_2d: bool,
    settle_ms: u64,
    keep_playing: bool,
    pixel_audits: &mut Vec<Value>,
    ui_quality_audits: &mut Vec<Value>,
) -> Result<(Result<Value, String>, Option<Result<Value, String>>, Result<Value, String>, Option<Vec<u8>>), (u16, String)> {
    let mut started_play = false;
    if !crate::playtest::studio_is_playing(mcp) {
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
    let world_raw = if pure_2d {
        None
    } else {
        Some(mcp.execute_luau(luau_for_world_craft_audit()))
    };
    let journey_raw = if pure_2d {
        mcp.execute_luau(luau_for_pure_2d_journey())
    } else {
        mcp.execute_luau(luau_for_functional_e2e_journey())
    };

    let mut live_capture_png: Option<Vec<u8>> = None;
    if pixel_audits.is_empty() {
        if let Ok(cap) = mcp.screen_capture() {
            if !cap.bytes.is_empty() {
                if let Ok(pa) = audit_screenshot_pixels(&cap.bytes, &[]) {
                    pixel_audits.push(pa);
                }
                if pure_2d {
                    if let Ok((w, h, rgba)) = crate::png_io::decode_rgba(&cap.bytes) {
                        ui_quality_audits.push(crate::ui_quality::audit_rgba(w, h, &rgba));
                    }
                }
                live_capture_png = Some(cap.bytes);
            }
        }
    }

    mcp.set_datamodel_type(&prev_dm);
    if started_play && !keep_playing {
        let _ = mcp.start_stop_play("stop");
    }
    Ok((ui_raw, world_raw, journey_raw, live_capture_png))
}

#[allow(clippy::too_many_arguments)]
fn finalize_e2e_prove_report(
    shared: Option<&Shared>,
    direct_model: Option<&crate::model::ModelClient>,
    r: &ProjectRef,
    body: &Value,
    pure_2d: bool,
    ui_raw: Result<Value, String>,
    world_raw: Option<Result<Value, String>>,
    journey_raw: Result<Value, String>,
    pixel_audits: Vec<Value>,
    ui_quality_audits: Vec<Value>,
    screenshot_sources: Vec<PathBuf>,
    live_capture_png: Option<Vec<u8>>,
) -> Result<Value, (u16, String)> {

    let ui_parsed = ui_raw
        .ok()
        .and_then(|v| extract_tagged_json(&v, "OPENRO_V011:"))
        .unwrap_or_else(|| json!({ "ok": false, "error": "no UI craft probe result from live Play Solo" }));
    let ui_craft = build_live_ui_craft_report(r, &ui_parsed);

    let world_craft = if pure_2d {
        json!({
            "passed": true,
            "skipped": true,
            "mode": "pure_2d",
            "fail_codes": [],
        })
    } else {
        let world_parsed = world_raw
            .and_then(Result::ok)
            .and_then(|v| extract_tagged_json(&v, "OPENRO_V011:"))
            .unwrap_or_else(|| json!({ "ok": false, "error": "no world craft probe result from live Play Solo" }));
        evaluate_world_craft_audit(&world_parsed)
    };

    let journey = journey_raw
        .ok()
        .and_then(|v| extract_tagged_json(&v, "OPENRO_V011:"))
        .unwrap_or_else(|| json!({ "ok": false, "error": "no functional journey result from live Play Solo" }));

    let preview_jpegs = emit_e2e_mobile_previews(r, &screenshot_sources, live_capture_png.as_deref());
    let mut report = evaluate_e2e_prove_bundle(r, &ui_craft, &world_craft, &pixel_audits, &journey);
    if pure_2d {
        let mut codes: Vec<String> = report["fail_codes"]
            .as_array()
            .map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
            .unwrap_or_default();
        // Enforce deterministic `ui_quality` and saved UI overlap report checks for pure_2d projects.
        for qa in &ui_quality_audits {
            if qa.get("passed").and_then(Value::as_bool) == Some(false)
                && !codes.iter().any(|c| c == "UI.QUALITY_AUDIT_FAILED")
            {
                codes.push("UI.QUALITY_AUDIT_FAILED".to_string());
            }
        }
        for rel in ["ops/ui/studio-ui-craft-verify.json", "build/reports/ui-overlap.json"] {
            let p = r.dir.join(rel);
            if p.is_file() {
                if let Ok(raw) = std::fs::read_to_string(&p) {
                    if let Ok(doc) = serde_json::from_str::<Value>(&raw) {
                        if crate::quality_gate::check_text_overlap_report(&doc).is_err()
                            && !codes.iter().any(|c| c == "UI.TEXT_OVERLAP")
                        {
                            codes.push("UI.TEXT_OVERLAP".to_string());
                        }
                    }
                }
            }
        }
        let bounces = map_fail_codes_to_bounces(&codes);
        let overall = codes.is_empty();
        if let Some(obj) = report.as_object_mut() {
            obj.insert("mode".to_string(), json!("pure_2d"));
            obj.insert("ui_quality_audits".to_string(), json!(ui_quality_audits));
            obj.insert("passed".to_string(), json!(overall));
            obj.insert("status".to_string(), json!(if overall { "PASS" } else { "FAIL" }));
            obj.insert("fail_codes".to_string(), json!(codes));
            obj.insert("critic_bounces".to_string(), json!(bounces));
        }
    } else if let Some(obj) = report.as_object_mut() {
        obj.insert("mode".to_string(), json!("3d"));
    }

    let (world_refs_abs, ui_refs_abs) = collect_split_visual_references(r, body);
    let effective_world_refs: &[PathBuf] = if pure_2d { &[] } else { &world_refs_abs };
    let reference_abs = collect_visual_reference_paths(r, body);
    let visual_compare_required = body
        .get("visual_compare_required")
        .and_then(Value::as_bool)
        .unwrap_or(true);
    let allow_vision = body.get("vision").and_then(Value::as_bool).unwrap_or(visual_compare_required);
    let mut visual_compare_meta = json!({
        "visual_compare_required": visual_compare_required,
        "world_reference_count": effective_world_refs.len(),
        "ui_reference_count": ui_refs_abs.len(),
        "world_reference_paths": effective_world_refs.iter().map(|p| p.display().to_string()).collect::<Vec<_>>(),
        "ui_reference_paths": ui_refs_abs.iter().map(|p| p.display().to_string()).collect::<Vec<_>>(),
        "reference_paths": reference_abs.iter().map(|p| p.display().to_string()).collect::<Vec<_>>(),
        "vlm_ran": false,
    });
    if allow_vision && !preview_jpegs.is_empty() {
        let preview_abs: Vec<PathBuf> = preview_jpegs
            .iter()
            .filter_map(|p| p.get("path").and_then(Value::as_str))
            .filter_map(|rel| safe_rel(&r.dir, rel).ok())
            .collect();
        let vlm_opt = if let Some(srv) = shared {
            crate::teamwork::run_visual_critic_split(
                srv,
                r,
                &preview_abs,
                effective_world_refs,
                &ui_refs_abs,
            )
        } else if let Some(model) = direct_model {
            crate::teamwork::run_visual_critic_split_with_client(
                model,
                r,
                &preview_abs,
                effective_world_refs,
                &ui_refs_abs,
            )
        } else {
            None
        };
        if let Some(vlm) = vlm_opt {
            if let Some(m) = visual_compare_meta.as_object_mut() {
                m.insert("vlm_ran".to_string(), json!(true));
                m.insert("vlm_passed".to_string(), vlm["passed"].clone());
            }
            let mut fail_codes_vec: Vec<String> = report["fail_codes"]
                .as_array()
                .map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
                .unwrap_or_default();
            let vlm_passed = vlm.get("passed").and_then(Value::as_bool).unwrap_or(true);
            let vlm_s10 = vlm.get("score_10").and_then(Value::as_u64).unwrap_or(10);
            let compare_fail_code = if pure_2d {
                "UI.VISUAL_COMPARE_FAILED"
            } else {
                "WORLD.VISUAL_COMPARE_FAILED"
            };
            if (!vlm_passed || vlm_s10 < 8) && !fail_codes_vec.iter().any(|c| c == compare_fail_code) {
                fail_codes_vec.push(compare_fail_code.to_string());
            }
            if let Some(arr) = vlm.get("fail_codes").and_then(Value::as_array) {
                for code in arr.iter().filter_map(Value::as_str) {
                    if !fail_codes_vec.iter().any(|c| c == code) {
                        fail_codes_vec.push(code.to_string());
                    }
                }
            }
            let visual_critic = evaluate_visual_critic(
                &ui_craft,
                &world_craft,
                &pixel_audits,
                &journey,
                &fail_codes_vec,
                Some(&vlm),
            );
            let critic_bounces = map_fail_codes_to_bounces(&fail_codes_vec);
            let overall_passed = fail_codes_vec.is_empty();
            if let Some(obj) = report.as_object_mut() {
                obj.insert("passed".to_string(), json!(overall_passed));
                obj.insert("status".to_string(), json!(if overall_passed { "PASS" } else { "FAIL" }));
                obj.insert("fail_codes".to_string(), json!(fail_codes_vec));
                obj.insert("craft_score".to_string(), visual_critic["craft_score"].clone());
                obj.insert("craft_grade".to_string(), visual_critic["craft_grade"].clone());
                obj.insert("visual_critic".to_string(), visual_critic);
                obj.insert("critic_bounces".to_string(), json!(critic_bounces));
            }
        }
    }

    // Juice gate: every moment the juice critic judged must pass (score_10 >= 8).
    for juice in crate::juice_critic::MOMENTS.iter().filter_map(|m| {
        std::fs::read(r.dir.join(crate::juice_critic::report_rel(m)))
            .ok()
            .and_then(|b| serde_json::from_slice::<Value>(&b).ok())
    }) {
        let extra = crate::juice_critic::gate_codes(&juice);
        if !extra.is_empty() {
            let mut codes: Vec<String> = report["fail_codes"]
                .as_array()
                .map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
                .unwrap_or_default();
            for c in extra {
                if !codes.contains(&c) {
                    codes.push(c);
                }
            }
            let bounces = map_fail_codes_to_bounces(&codes);
            if let Some(obj) = report.as_object_mut() {
                obj.insert("passed".to_string(), json!(false));
                obj.insert("status".to_string(), json!("FAIL"));
                obj.insert("fail_codes".to_string(), json!(codes));
                obj.insert("critic_bounces".to_string(), json!(bounces));
                obj.insert("juice_critic".to_string(), juice);
            }
        }
    }
    if let Some(obj) = report.as_object_mut() {
        obj.insert("visual_compare".to_string(), visual_compare_meta);
        obj.insert("preview_jpegs".to_string(), json!(preview_jpegs));
    }
    save_e2e_reports(r, &mut report)?;
    let goal_critic = report
        .pointer("/visual_critic/score_10")
        .and_then(Value::as_f64)
        .or_else(|| report.get("craft_score").and_then(Value::as_f64).map(|s| s / 10.0));
    crate::goal_loops::record_verification_tick(&r.dir, &format!("Verify {}", r.id), goal_critic);
    Ok(report)
}

fn is_ref_image_file(p: &Path) -> bool {
    p.is_file()
        && matches!(
            p.extension()
                .and_then(|e| e.to_str())
                .map(|s| s.to_ascii_lowercase())
                .as_deref(),
            Some("png" | "jpg" | "jpeg" | "webp")
        )
}

fn push_unique_ref_dir(dir: &Path, dst: &mut Vec<PathBuf>, cap: usize) {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    let mut entries: Vec<PathBuf> = rd.flatten().map(|e| e.path()).filter(|p| is_ref_image_file(p)).collect();
    entries.sort();
    for p in entries.into_iter().take(cap) {
        if !dst.contains(&p) {
            dst.push(p);
        }
    }
}

/// Collect separate World and UI craft references (`(world_refs, ui_refs)`) from
/// `.openro/visual_refs/world/`, `.openro/visual_refs/ui/`, request arrays, and top-level `.openro/visual_refs/`.
pub fn collect_split_visual_references(r: &ProjectRef, body: &Value) -> (Vec<PathBuf>, Vec<PathBuf>) {
    let mut world_refs = Vec::new();
    let mut ui_refs = Vec::new();

    for (key, target) in [
        ("world_reference_paths", &mut world_refs),
        ("ui_reference_paths", &mut ui_refs),
    ] {
        if let Some(arr) = body.get(key).and_then(Value::as_array) {
            for item in arr {
                if let Some(p) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                    let resolved = if Path::new(p).is_absolute() {
                        Some(PathBuf::from(p))
                    } else {
                        safe_rel(&r.dir, p).ok()
                    };
                    if let Some(path) = resolved.filter(|x| is_ref_image_file(x)) {
                        if !target.contains(&path) {
                            target.push(path);
                        }
                    }
                }
            }
        }
    }

    push_unique_ref_dir(&r.dir.join(".openro/visual_refs/world"), &mut world_refs, 4);
    push_unique_ref_dir(&r.dir.join(".openro/visual_refs/ui"), &mut ui_refs, 4);

    let classify_as_ui = |p: &Path| -> bool {
        let name = p
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("")
            .to_ascii_lowercase();
        name.contains("ui")
            || name.contains("hud")
            || name.contains("shop")
            || name.contains("modal")
            || name.contains("menu")
            || name.contains("screen")
            || name.contains("inventory")
            || name.contains("collection")
    };

    if let Some(arr) = body.get("reference_paths").and_then(Value::as_array) {
        for item in arr {
            if let Some(p) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                let resolved = if Path::new(p).is_absolute() {
                    Some(PathBuf::from(p))
                } else {
                    safe_rel(&r.dir, p).ok()
                };
                if let Some(path) = resolved.filter(|x| is_ref_image_file(x)) {
                    let dst = if classify_as_ui(&path) {
                        &mut ui_refs
                    } else {
                        &mut world_refs
                    };
                    if !dst.contains(&path) {
                        dst.push(path);
                    }
                }
            }
        }
    }

    for rel_dir in [".openro/visual_refs", ".openro/references"] {
        let mut flat = Vec::new();
        push_unique_ref_dir(&r.dir.join(rel_dir), &mut flat, 6);
        for p in flat {
            let dst = if classify_as_ui(&p) {
                &mut ui_refs
            } else {
                &mut world_refs
            };
            if !dst.contains(&p) {
                dst.push(p);
            }
        }
    }

    (world_refs, ui_refs)
}

/// Collect target craft reference frames from `body.reference_paths` plus `.openro/visual_refs/`.
pub fn collect_visual_reference_paths(r: &ProjectRef, body: &Value) -> Vec<PathBuf> {
    let (world_refs, ui_refs) = collect_split_visual_references(r, body);
    let mut out = Vec::new();
    for p in world_refs.into_iter().chain(ui_refs.into_iter()) {
        if !out.contains(&p) {
            out.push(p);
        }
    }
    out
}
