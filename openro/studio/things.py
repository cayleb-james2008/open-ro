"""Put things into the open game: a free model from the store, or one that Roblox's own generator makes from words."""

from __future__ import annotations

import json

from .. import store
from . import session

BEFORE = """
local ids = {}
for _, item in workspace:GetChildren() do
	table.insert(ids, item:GetDebugId(20))
end
return table.concat(ids, " ")
"""

# Whatever is new in Workspace becomes one model with the name that was asked for. The scene maker leaves its own script
# behind, which has done its work by then.
GATHER = """
local known, fresh = {}, {}
for id in string.gmatch(%s, "%%S+") do
	known[id] = true
end
for _, item in workspace:GetChildren() do
	if known[item:GetDebugId(20)] then
		continue
	elseif item:IsA("LuaSourceContainer") then
		item:Destroy()
	elseif item:IsA("PVInstance") or item:IsA("Folder") then
		table.insert(fresh, item)
	end
end
assert(#fresh > 0, "nothing new arrived in Workspace")
local model = fresh[1]
if #fresh > 1 or not model:IsA("Model") then
	model = Instance.new("Model")
	for _, item in fresh do
		item.Parent = model
	end
	model.Parent = workspace
end
model.Name = %s
return "ok"
"""

PLACE = """
local model = workspace:FindFirstChild(%s)
assert(model and model:IsA("PVInstance"), "it did not arrive in Workspace")
local high, at = %s, %s
if high and model:IsA("Model") then
	model:ScaleTo(model:GetScale() * high / math.max(model:GetExtentsSize().Y, 0.01))
end
local parts = 0
for _, part in model:GetDescendants() do
	if part:IsA("BasePart") then
		part.Anchored = true
		parts += 1
	end
end
if at and model:IsA("Model") then
	local box, size = model:GetBoundingBox()
	model:PivotTo(model:GetPivot() + (at + Vector3.yAxis * size.Y / 2 - box.Position))
end
local size = if model:IsA("Model") then model:GetExtentsSize() else model.Size
return string.format("%%s stands in Workspace: %%.0f x %%.0f x %%.0f studs, %%d parts", model.Name, size.X, size.Y, size.Z, parts)
"""


def tidy(name: str) -> str:
    return "".join(ch for ch in name if ch.isalnum() or ch in "-_") or "Model"


def _place(studio: session.Studio, name: str, at: list | None, high: float | None) -> None:
    spot = f"Vector3.new({at[0]}, {at[1]}, {at[2]})" if at else "nil"
    print(studio.luau(PLACE % (json.dumps(name), high or "nil", spot)))
    print(f"Look at it: ./ro studio shot. If it fits, keep it: ./ro studio keep Workspace.{name}. If not, delete it again: "
          f"echo \"workspace.{name}:Destroy()\" | ./ro studio luau")


def free(studio: session.Studio, name: str) -> None:
    if "yes" in studio.luau(f"return workspace:FindFirstChild({json.dumps(name)}) and 'yes' or 'no'"):
        raise store.Stop(f"There already is a {name} in Workspace. Pick another name, or delete that one first.")


def insert(studio: session.Studio, asset: int, name: str, at: list | None, high: float | None) -> None:
    name = tidy(name)
    studio.stop()
    free(studio, name)
    studio.tool("insert_asset", 180, assetId=str(asset), assetName=name, assetType="Model", datamodel_type=session.EDIT)
    _place(studio, name, at, high)


def make(studio: session.Studio, name: str, words: str, at: list | None, size: list | None, moving: str, scene: bool) -> None:
    """One thing takes about a minute, a whole landscape a few."""
    name = tidy(name)
    if scene and not (at and size):
        raise store.Stop("A whole scene needs a place and a size: --at X Y Z --size WIDE HIGH DEEP")
    studio.stop()
    free(studio, name)
    before = studio.luau(BEFORE)
    ask: dict = {"textPrompt": words}
    if scene:
        middle = [at[0], at[1] + size[1] / 2, at[2]]
        ask.update(boundingBoxPosition=dict(zip("xyz", middle)), boundingBoxSize=dict(zip("xyz", size)))
    else:
        ask.update(maxTriangles=5000, segmentation="explicit" if moving else "none")
        if moving:
            ask["partNames"] = moving
        if size:
            ask["size"] = dict(zip("xyz", size))
    print("Roblox is making it. This takes a minute or more.", flush=True)
    studio.tool("generate_scene" if scene else "generate_mesh", 900, **ask)
    studio.luau(GATHER % (json.dumps(before), json.dumps(name)))
    _place(studio, name, at, None if scene else (size[1] if size else None))
    print("Its colors can need another minute to show up.")