-- The moods Look can show. Copy one, give it a new name and change its numbers to make your own.
-- light = Lighting, air = Atmosphere (fog), sky = Sky, color = ColorCorrection, rays = SunRays.
local function rgb(red, green, blue)
	return Color3.fromRGB(red, green, blue)
end

local function mood(name, light, air, sky, bloom, color, rays, clouds)
	light.EnvironmentDiffuseScale = light.EnvironmentDiffuseScale or 0.7
	light.EnvironmentSpecularScale = 1
	light.ShadowSoftness = light.ShadowSoftness or 0.2
	return {
		name = name,
		light = light,
		air = air,
		sky = sky,
		bloom = bloom,
		color = color,
		rays = rays,
		clouds = clouds,
	}
end

local function light(clock, brightness, exposure, ambient, outdoor, top)
	return {
		ClockTime = clock,
		Brightness = brightness,
		ExposureCompensation = exposure,
		Ambient = ambient,
		OutdoorAmbient = outdoor,
		ColorShift_Top = top,
	}
end
local function air(density, haze, glare, color, decay, offset)
	return { Density = density, Offset = offset or 0.15, Haze = haze, Glare = glare, Color = color, Decay = decay }
end
local function sky(stars, sun, moon)
	return { StarCount = stars, SunAngularSize = sun, MoonAngularSize = moon, CelestialBodiesShown = sun + moon > 0 }
end
local function bloom(intensity, threshold)
	return { Intensity = intensity, Size = 24, Threshold = threshold }
end
local function color(brightness, contrast, saturation, tint)
	return { Brightness = brightness, Contrast = contrast, Saturation = saturation, TintColor = tint }
end
local function rays(intensity)
	return { Intensity = intensity, Spread = 0.7 }
end
local function clouds(cover, density, tint)
	return { Cover = cover, Density = density, Color = tint }
end

return {
	mood(
		"sunny",
		light(14, 2.5, 0, rgb(96, 108, 128), rgb(132, 146, 168), rgb(255, 246, 220)),
		air(0.32, 2.2, 0.25, rgb(212, 232, 252), rgb(168, 206, 246), 0),
		sky(0, 14, 9),
		bloom(0.35, 1.7),
		color(0.02, 0.08, 0.22, rgb(255, 253, 246)),
		rays(0.05),
		clouds(0.52, 0.4, rgb(255, 255, 255))
	),
	mood(
		"sunset",
		light(17.5, 2.4, 0, rgb(92, 66, 84), rgb(150, 108, 116), rgb(255, 176, 112)),
		air(0.26, 0.8, 0.8, rgb(255, 186, 140), rgb(255, 122, 96)),
		sky(400, 20, 9),
		bloom(0.6, 1.4),
		color(0.01, 0.1, 0.22, rgb(255, 238, 220)),
		rays(0.12),
		clouds(0.58, 0.45, rgb(255, 206, 190))
	),
	mood(
		"night",
		light(0.4, 2, 0.35, rgb(54, 62, 100), rgb(80, 92, 144), rgb(150, 176, 255)),
		air(0.32, 1.5, 0, rgb(76, 94, 156), rgb(46, 58, 108), 0.05),
		sky(5000, 0, 16),
		bloom(0.8, 1.1),
		color(0.02, 0.1, 0.1, rgb(222, 230, 255)),
		rays(0),
		clouds(0.35, 0.3, rgb(96, 110, 168))
	),
	mood(
		"spooky",
		light(23.4, 1.5, 0.25, rgb(66, 50, 84), rgb(98, 76, 124), rgb(176, 120, 255)),
		air(0.46, 3.6, 0, rgb(120, 88, 146), rgb(52, 72, 44)),
		sky(900, 0, 22),
		bloom(0.9, 1),
		color(0, 0.16, -0.05, rgb(232, 220, 255)),
		rays(0),
		clouds(0.8, 0.7, rgb(70, 56, 92))
	),
	mood(
		"candy",
		light(10.5, 2.8, 0.12, rgb(142, 108, 136), rgb(186, 150, 180), rgb(255, 214, 236)),
		air(0.3, 1.7, 0.1, rgb(255, 202, 230), rgb(172, 194, 255)),
		sky(0, 16, 9),
		bloom(0.55, 1.4),
		color(0.03, 0.05, 0.28, rgb(255, 243, 251)),
		rays(0.05),
		clouds(0.6, 0.5, rgb(255, 214, 238))
	),
	mood(
		"underwater",
		light(12, 2, 0.05, rgb(42, 100, 124), rgb(62, 134, 162), rgb(130, 232, 255)),
		air(0.6, 4, 0, rgb(46, 146, 184), rgb(10, 64, 112)),
		sky(0, 0, 0),
		bloom(0.7, 1.1),
		color(0, 0.06, 0.1, rgb(196, 238, 255)),
		rays(0.16),
		clouds(0, 0, rgb(160, 220, 240))
	),
	mood(
		"winter",
		light(11, 2.6, 0.08, rgb(118, 130, 154), rgb(158, 170, 194), rgb(236, 244, 255)),
		air(0.4, 2.6, 0.1, rgb(226, 236, 250), rgb(172, 192, 222)),
		sky(0, 11, 9),
		bloom(0.5, 1.5),
		color(0.02, 0.06, -0.05, rgb(241, 248, 255)),
		rays(0.03),
		clouds(0.78, 0.6, rgb(240, 245, 252))
	),
	mood(
		"space",
		light(0, 2.2, 0.3, rgb(72, 66, 112), rgb(98, 92, 152), rgb(196, 186, 255)),
		air(0, 0, 0, rgb(20, 18, 44), rgb(8, 8, 20)),
		sky(5000, 0, 0),
		bloom(1, 1),
		color(0, 0.12, 0.14, rgb(236, 230, 255)),
		rays(0),
		clouds(0, 0, rgb(80, 70, 120))
	),
}
