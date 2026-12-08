//! OpenRO v2.0.1 ("Studio Pipeline") — SmoothVoxel Biome Terrain Engine.
//!
//! Generates `--!strict` Roblox Luau SmoothVoxel `Terrain` sculptors
//! (`src/server/TerrainSculpt.server.luau`) for all 6 canonical Studio biomes:
//! `sanctuary`, `harbor`, `metro`, `citadel`, `valley`, `skyisland`.

use crate::opencloud::safe_rel;
use serde_json::{json, Value};
use std::path::Path;

pub const DEFAULT_TERRAIN_BIOME: &str = "sanctuary";

pub const TERRAIN_BIOMES: &[&str] = &[
    "sanctuary",
    "harbor",
    "metro",
    "citadel",
    "valley",
    "skyisland",
];

/// Map any legacy alias silently to the canonical Studio biome preset ID.
pub fn canonical_terrain_biome(raw: &str) -> String {
    match raw.trim().to_ascii_lowercase().as_str() {
        "olympus" => "sanctuary".to_string(),
        "aegean" => "harbor".to_string(),
        "helios" => "metro".to_string(),
        "tartarus" => "citadel".to_string(),
        "arcadia" => "valley".to_string(),
        "aether" => "skyisland".to_string(),
        other => other.to_string(),
    }
}

#[derive(Clone, Debug)]
pub struct BiomeTerrainSpec {
    pub id: &'static str,
    pub label: &'static str,
    pub base_material: &'static str,
    pub cliff_material: &'static str,
    pub accent_material: &'static str,
    pub plaza_material: &'static str,
    pub water_level: f64,
    pub hill_amp: f64,
    pub cliff_height: f64,
    pub has_water_basin: bool,
    pub floating_ridges: bool,
    pub grass_rgb: [u8; 3],
    pub rock_rgb: [u8; 3],
    pub sand_rgb: [u8; 3],
    pub ground_rgb: [u8; 3],
    pub slate_rgb: [u8; 3],
}

pub fn biome_terrain_spec(preset: &str) -> Option<BiomeTerrainSpec> {
    let canonical = canonical_terrain_biome(preset);
    match canonical.as_str() {
        "sanctuary" => Some(BiomeTerrainSpec {
            id: "sanctuary",
            label: "Sunlit Sanctuary",
            base_material: "Grass",
            cliff_material: "Rock",
            accent_material: "Sandstone",
            plaza_material: "Marble",
            water_level: -10.0,
            hill_amp: 14.0,
            cliff_height: 34.0,
            has_water_basin: true,
            floating_ridges: false,
            grass_rgb: [92, 168, 88],
            rock_rgb: [158, 150, 138],
            sand_rgb: [224, 206, 170],
            ground_rgb: [142, 114, 84],
            slate_rgb: [118, 126, 140],
        }),
        "harbor" => Some(BiomeTerrainSpec {
            id: "harbor",
            label: "Coastal Harbor",
            base_material: "Sand",
            cliff_material: "Limestone",
            accent_material: "Grass",
            plaza_material: "Cobblestone",
            water_level: -3.5,
            hill_amp: 11.0,
            cliff_height: 30.0,
            has_water_basin: true,
            floating_ridges: false,
            grass_rgb: [84, 164, 96],
            rock_rgb: [198, 192, 178],
            sand_rgb: [236, 218, 174],
            ground_rgb: [154, 132, 98],
            slate_rgb: [104, 126, 146],
        }),
        "metro" => Some(BiomeTerrainSpec {
            id: "metro",
            label: "Twilight Metropolis",
            base_material: "Ground",
            cliff_material: "Basalt",
            accent_material: "Slate",
            plaza_material: "Slate",
            water_level: -8.0,
            hill_amp: 10.0,
            cliff_height: 28.0,
            has_water_basin: true,
            floating_ridges: false,
            grass_rgb: [72, 158, 116],
            rock_rgb: [92, 98, 122],
            sand_rgb: [186, 178, 168],
            ground_rgb: [84, 88, 108],
            slate_rgb: [54, 62, 86],
        }),
        "citadel" => Some(BiomeTerrainSpec {
            id: "citadel",
            label: "Obsidian Citadel",
            base_material: "Basalt",
            cliff_material: "Slate",
            accent_material: "CrackedLava",
            plaza_material: "Basalt",
            water_level: -12.0,
            hill_amp: 16.0,
            cliff_height: 38.0,
            has_water_basin: false,
            floating_ridges: false,
            grass_rgb: [78, 92, 86],
            rock_rgb: [52, 54, 68],
            sand_rgb: [94, 78, 72],
            ground_rgb: [46, 44, 58],
            slate_rgb: [34, 36, 48],
        }),
        "valley" => Some(BiomeTerrainSpec {
            id: "valley",
            label: "Highland Valley",
            base_material: "LeafyGrass",
            cliff_material: "Rock",
            accent_material: "Mud",
            plaza_material: "Cobblestone",
            water_level: -4.5,
            hill_amp: 13.0,
            cliff_height: 32.0,
            has_water_basin: true,
            floating_ridges: false,
            grass_rgb: [76, 162, 74],
            rock_rgb: [128, 124, 114],
            sand_rgb: [210, 194, 152],
            ground_rgb: [116, 92, 64],
            slate_rgb: [98, 108, 102],
        }),
        "skyisland" => Some(BiomeTerrainSpec {
            id: "skyisland",
            label: "Sky Islands",
            base_material: "Grass",
            cliff_material: "Marble",
            accent_material: "Glacier",
            plaza_material: "Marble",
            water_level: -14.0,
            hill_amp: 12.0,
            cliff_height: 34.0,
            has_water_basin: true,
            floating_ridges: true,
            grass_rgb: [108, 188, 156],
            rock_rgb: [212, 222, 238],
            sand_rgb: [232, 236, 246],
            ground_rgb: [164, 176, 202],
            slate_rgb: [148, 168, 206],
        }),
        _ => None,
    }
}

fn sanitize_biome(raw: Option<&str>) -> Result<String, String> {
    let Some(s) = raw.map(str::trim).filter(|s| !s.is_empty()) else {
        return Ok(DEFAULT_TERRAIN_BIOME.to_string());
    };
    let clean = canonical_terrain_biome(s);
    if !TERRAIN_BIOMES.contains(&clean.as_str()) {
        return Err(format!(
            "unknown terrain biome '{s}' (supported: {})",
            TERRAIN_BIOMES.join(", ")
        ));
    }
    Ok(clean)
}

/// Generate a deterministic, `--!strict` SmoothVoxel Roblox `Terrain` sculptor Luau script.
pub fn render_terrain_sculpt_luau(
    spec: &BiomeTerrainSpec,
    radius: f64,
    plaza_radius: f64,
    water_level: f64,
    seed: u64,
) -> String {
    let [gr, gg, gb] = spec.grass_rgb;
    let [rr, rg, rb] = spec.rock_rgb;
    let [sr, sg, sb] = spec.sand_rgb;
    let [dr, dg, db] = spec.ground_rgb;
    let [lr, lg, lb] = spec.slate_rgb;
    let floating = if spec.floating_ridges { "true" } else { "false" };
    let basin = if spec.has_water_basin { "true" } else { "false" };

    format!(
        r#"--!strict
-- OpenRO v2.0.0 SmoothVoxel Biome Terrain Sculptor ({id}: {label})
-- Auto-generated via `terrain_sculpt`; builds real undulating SmoothVoxel Terrain + MaterialColors.

local Terrain = workspace.Terrain

local CONFIG = {{
	Preset = "{id}",
	Radius = {radius:.1},
	PlazaRadius = {plaza_radius:.1},
	WaterLevel = {water_level:.2},
	HillAmplitude = {hill_amp:.2},
	CliffHeight = {cliff_height:.2},
	HasWaterBasin = {basin},
	FloatingRidges = {floating},
	Seed = {seed},
}}

if Terrain:GetAttribute("OpenRO_TerrainPreset") == CONFIG.Preset and Terrain:GetAttribute("OpenRO_TerrainBuilt") == true then
	return
end

local function applyBiomePalette()
	pcall(function()
		Terrain.WaterTransparency = 0.25
		Terrain.WaterReflectance = 0.65
		Terrain.WaterWaveSize = 0.18
		Terrain.WaterWaveSpeed = 8
	end)
	Terrain:SetMaterialColor(Enum.Material.Grass, Color3.fromRGB({gr}, {gg}, {gb}))
	Terrain:SetMaterialColor(Enum.Material.LeafyGrass, Color3.fromRGB({gr}, {gg}, {gb}))
	Terrain:SetMaterialColor(Enum.Material.Rock, Color3.fromRGB({rr}, {rg}, {rb}))
	Terrain:SetMaterialColor(Enum.Material.Limestone, Color3.fromRGB({rr}, {rg}, {rb}))
	Terrain:SetMaterialColor(Enum.Material.Sand, Color3.fromRGB({sr}, {sg}, {sb}))
	Terrain:SetMaterialColor(Enum.Material.Sandstone, Color3.fromRGB({sr}, {sg}, {sb}))
	Terrain:SetMaterialColor(Enum.Material.Ground, Color3.fromRGB({dr}, {dg}, {db}))
	Terrain:SetMaterialColor(Enum.Material.Slate, Color3.fromRGB({lr}, {lg}, {lb}))
	Terrain:SetMaterialColor(Enum.Material.Basalt, Color3.fromRGB({lr}, {lg}, {lb}))
end

local function smoothstep(edge0: number, edge1: number, x: number): number
	local t = math.clamp((x - edge0) / math.max(edge1 - edge0, 0.001), 0, 1)
	return t * t * (3 - 2 * t)
end

local function fbmHeight(wx: number, wz: number): (number, number)
	local dist = math.sqrt(wx * wx + wz * wz)
	local sOff = (CONFIG.Seed % 997) * 0.37
	local n1 = math.noise(wx * 0.012 + sOff, wz * 0.012 - sOff, 0.31)
	local n2 = math.noise(wx * 0.028 - sOff * 0.5, wz * 0.028 + sOff * 0.5, 1.73) * 0.45
	local n3 = math.noise(wx * 0.065 + 3.1, wz * 0.065 - 2.4, 4.11) * 0.18
	local ridgeNoise = 1 - math.abs(math.noise(wx * 0.015 + 7.2, wz * 0.015 - 5.9, 2.07))

	-- Keep the central spawn sanctuary smoothly graded so paths & landmarks seat cleanly without flat-slab sterility
	local plazaMask = smoothstep(CONFIG.PlazaRadius * 0.68, CONFIG.PlazaRadius * 1.25, dist)
	local rimMask = smoothstep(CONFIG.Radius * 0.62, CONFIG.Radius * 0.96, dist)

	local rolling = (n1 + n2 + n3) * CONFIG.HillAmplitude * plazaMask
	local cliffs = math.pow(math.clamp(ridgeNoise, 0, 1), 1.65) * CONFIG.CliffHeight * rimMask

	local basinCut = 0
	if CONFIG.HasWaterBasin and dist > CONFIG.PlazaRadius * 1.05 and dist < CONFIG.Radius * 0.72 then
		local angle = math.atan2(wz, wx)
		local coveWave = math.sin(angle * 2 + 0.85) * 0.5 + 0.5
		if coveWave > 0.72 and n1 < 0.08 then
			basinCut = -8.5 * smoothstep(0.72, 0.95, coveWave)
		end
	end

	local h = rolling + cliffs + basinCut
	return h, dist
end

local function sculptVoxelChunk(minX: number, maxX: number, minY: number, maxY: number, minZ: number, maxZ: number)
	local res = 4
	local sizeX = math.max(1, math.floor((maxX - minX) / res))
	local sizeY = math.max(1, math.floor((maxY - minY) / res))
	local sizeZ = math.max(1, math.floor((maxZ - minZ) / res))
	local region = Region3.new(Vector3.new(minX, minY, minZ), Vector3.new(minX + sizeX * res, minY + sizeY * res, minZ + sizeZ * res))

	local mats = table.create(sizeX)
	local occs = table.create(sizeX)
	for ix = 1, sizeX do
		local wx = minX + (ix - 0.5) * res
		local matY = table.create(sizeY)
		local occY = table.create(sizeY)
		for iy = 1, sizeY do
			local wy = minY + (iy - 0.5) * res
			local matZ = table.create(sizeZ, Enum.Material.Air)
			local occZ = table.create(sizeZ, 0)
			for iz = 1, sizeZ do
				local wz = minZ + (iz - 0.5) * res
				local surfY, dist = fbmHeight(wx, wz)
				local depth = surfY - wy
				if depth > -res * 0.5 then
					local occ = math.clamp((depth + res * 0.5) / res, 0, 1)
					occZ[iz] = occ
					if dist <= CONFIG.PlazaRadius * 0.78 then
						matZ[iz] = Enum.Material.{plaza}
					elseif depth < 3.2 and wy > CONFIG.WaterLevel + 1.5 then
						if surfY > CONFIG.HillAmplitude * 0.85 then
							matZ[iz] = Enum.Material.{cliff}
						else
							matZ[iz] = Enum.Material.{base}
						end
					elseif wy <= CONFIG.WaterLevel + 1.5 and wy >= CONFIG.WaterLevel - 3.5 then
						matZ[iz] = Enum.Material.{accent}
					else
						matZ[iz] = Enum.Material.{cliff}
					end
				elseif CONFIG.HasWaterBasin and wy <= CONFIG.WaterLevel and surfY < CONFIG.WaterLevel - 0.5 then
					occZ[iz] = 1
					matZ[iz] = Enum.Material.Water
				end
			end
			matY[iy] = matZ
			occY[iy] = occZ
		end
		mats[ix] = matY
		occs[ix] = occY
	end
	Terrain:WriteVoxels(region, res, mats, occs)
end

local function ensureTerrainBuilt()
	Terrain:Clear()
	applyBiomePalette()

	local r = math.floor(CONFIG.Radius / 64) * 64
	if r < 128 then
		r = 128
	end
	local step = 64
	local minY = -20
	local maxY = 44
	for cx = -r, r - step, step do
		for cz = -r, r - step, step do
			sculptVoxelChunk(cx, cx + step, minY, maxY, cz, cz + step)
		end
	end

	if CONFIG.FloatingRidges then
		for idx = 1, 4 do
			local ang = idx * math.pi * 0.5 + 0.4
			local fx = math.cos(ang) * (CONFIG.Radius * 0.58)
			local fz = math.sin(ang) * (CONFIG.Radius * 0.58)
			Terrain:FillCylinder(CFrame.new(fx, 26 + idx * 3, fz), 6, 18, Enum.Material.{cliff})
			Terrain:FillCylinder(CFrame.new(fx, 29.5 + idx * 3, fz), 3, 17, Enum.Material.{base})
		end
	end

	Terrain:SetAttribute("OpenRO_TerrainPreset", CONFIG.Preset)
	Terrain:SetAttribute("OpenRO_TerrainBuilt", true)
end

ensureTerrainBuilt()
"#,
        id = spec.id,
        label = spec.label,
        radius = radius,
        plaza_radius = plaza_radius,
        water_level = water_level,
        hill_amp = spec.hill_amp,
        cliff_height = spec.cliff_height,
        basin = basin,
        floating = floating,
        seed = seed,
        gr = gr,
        gg = gg,
        gb = gb,
        rr = rr,
        rg = rg,
        rb = rb,
        sr = sr,
        sg = sg,
        sb = sb,
        dr = dr,
        dg = dg,
        db = db,
        lr = lr,
        lg = lg,
        lb = lb,
        base = spec.base_material,
        cliff = spec.cliff_material,
        accent = spec.accent_material,
        plaza = spec.plaza_material,
    )
}

/// Write `TerrainSculpt.server.luau` into `project_dir` (`src/server/TerrainSculpt.server.luau`).
pub fn terrain_sculpt(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let raw_preset = args
        .get("preset")
        .or_else(|| args.get("realm"))
        .or_else(|| args.get("realm_preset"))
        .or_else(|| args.get("biome"))
        .or_else(|| args.get("theme"))
        .and_then(Value::as_str);
    let preset = sanitize_biome(raw_preset)?;
    let spec = biome_terrain_spec(&preset)
        .ok_or_else(|| format!("missing biome spec for '{preset}'"))?;

    let radius = args
        .get("radius")
        .and_then(Value::as_f64)
        .unwrap_or(220.0)
        .clamp(80.0, 600.0);
    let plaza_radius = args
        .get("plaza_radius")
        .and_then(Value::as_f64)
        .unwrap_or(52.0)
        .clamp(20.0, (radius * 0.45).max(24.0));
    let water_level = args
        .get("water_level")
        .and_then(Value::as_f64)
        .unwrap_or(spec.water_level)
        .clamp(-32.0, 32.0);
    let seed = args.get("seed").and_then(Value::as_u64).unwrap_or(42);

    let rel_path = args
        .get("script_path")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("src/server/TerrainSculpt.server.luau")
        .replace('\\', "/");
    if !rel_path.starts_with("src/") || !rel_path.ends_with(".luau") {
        return Err("terrain_sculpt script_path must be a .luau file under src/".to_string());
    }
    let abs = safe_rel(project_dir, &rel_path).map_err(|oc| oc.msg)?;
    if let Some(parent) = abs.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create dir for {rel_path}: {e}"))?;
    }

    let luau = render_terrain_sculpt_luau(&spec, radius, plaza_radius, water_level, seed);
    let tmp = abs.with_extension("luau.tmp-openro");
    std::fs::write(&tmp, luau.as_bytes())
        .and_then(|_| std::fs::rename(&tmp, &abs))
        .map_err(|e| format!("write {rel_path}: {e}"))?;

    Ok(json!({
        "ok": true,
        "preset": spec.id,
        "label": spec.label,
        "script_path": rel_path,
        "radius": radius,
        "plaza_radius": plaza_radius,
        "water_level": water_level,
        "seed": seed,
        "voxel_terrain": true,
        "decoration_grass": true,
        "materials": {
            "base": spec.base_material,
            "cliff": spec.cliff_material,
            "accent": spec.accent_material,
            "plaza": spec.plaza_material,
        },
        "bytes": luau.len(),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn terrain_sculpt_generates_all_six_studio_biomes_cleanly() {
        let root = crate::config::scratch_root()
            .join(format!("openro-terrain-unit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(root.join("src/server")).unwrap();

        for biome in TERRAIN_BIOMES {
            let out = terrain_sculpt(
                &root,
                &json!({ "preset": biome, "script_path": format!("src/server/Terrain_{biome}.server.luau") }),
            )
            .expect("terrain sculpt succeeds");
            assert_eq!(out["ok"], json!(true));
            assert_eq!(out["preset"], json!(biome));
            let luau = std::fs::read_to_string(root.join(format!("src/server/Terrain_{biome}.server.luau"))).unwrap();
            assert!(luau.contains("Terrain:WriteVoxels"));
            assert!(!luau.contains(".Decoration ="), "scripts may not write Terrain.Decoration; it crashes in play");
            assert!(luau.contains("Terrain:SetMaterialColor"));
            assert!(luau.contains(biome));
        }
        assert!(terrain_sculpt(&root, &json!({ "preset": "invalid_biome" })).is_err());
        let _ = std::fs::remove_dir_all(&root);
    }
}
