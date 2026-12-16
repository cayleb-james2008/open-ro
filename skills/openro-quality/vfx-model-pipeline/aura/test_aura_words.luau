-- lune run skills/openro-quality/vfx-model-pipeline/aura/test_aura_words.luau
local Words = require("./AuraWords")

local function kinds(recipe)
    local out = {}
    for _, beam in recipe.beams or {} do
        out[beam.kind] = true
    end
    for _, circling in recipe.orbit or {} do
        out["orbit:" .. circling.tex] = true
    end
    return out
end

local tatsumaki = Words.compose(
    "A green telekinetic glow coils around her, broken rocks orbit her and rings pulse out from her hands.",
    4
)
local got = kinds(tatsumaki)
assert(got.spiral, "coils make spiral beams")
assert(got["orbit:rock"], "orbiting rocks circle")
assert(#tatsumaki.heard == 3, "three shapes heard: " .. table.concat(tatsumaki.heard, "; "))

local function rate(sentence)
    local total = 0
    for _, layer in Words.compose(sentence, 4).layers do
        total += layer.rate
    end
    return total
end
assert(rate("calm blue flames") < rate("fierce blue flames"), "calm is slower than fierce")

local red = Words.compose("red fire", 4).a
local dark = Words.compose("dark red fire", 4).a
assert(dark[1] < red[1], "dark red is darker")
local mixed = Words.compose("blue-violet aura", 4).a
assert(mixed[3] > mixed[2], "blue-violet mixes")

for name, entry in Words.shapes do
    local recipe = Words.compose(entry.words[1] .. " swirling", 4)
    assert(#recipe.layers > 0 or recipe.beams or recipe.orbit, name .. " makes something")
end
assert(#Words.compose("nothing anyone can name", 4).layers > 0, "an unreadable sentence still glows")
assert(
    #Words.compose("fire and lightning", 1).layers < #Words.compose("fire and lightning", 4).layers,
    "low levels are lighter"
)
print("aura words: ok")
