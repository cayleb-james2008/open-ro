--!strict
-- SkillTreeKit: Dual Per-Unit (10-node) + Base Player (17-node) Skill Tree Resolver & Constellation Builder.
-- Supports Core/Origin hubs, 3-4 specialization branches, Keystones, server-authoritative refunds,
-- and unit combat aura evolution flags (offenseCapUnlocked, vitalityCapUnlocked, keystoneUnlocked).

export type BranchId = "Core" | "Offense" | "Vitality" | "Technique" | "Keystone"
export type PlayerBranchId = "Origin" | "Fortune" | "Warlord" | "Prosperity" | "Mastery"

export type SkillNodeDef = {
	id: string,
	branch: string,
	title: string,
	desc: string,
	prereqs: { string },
	costYen: number,
	costShards: number,
	posX: number,
	posY: number,
	isKeystone: boolean?,
	statBonus: { [string]: number }?,
}

export type AuraEvolutionFlags = {
	offenseCapUnlocked: boolean,
	vitalityCapUnlocked: boolean,
	keystoneUnlocked: boolean,
	unlockedCount: number,
}

local SkillTreeKit = {}

function SkillTreeKit.arePrereqsMet(unlocked: { [string]: boolean }, node: SkillNodeDef): boolean
	for _, reqId in ipairs(node.prereqs) do
		if unlocked[reqId] ~= true then
			return false
		end
	end
	return true
end

function SkillTreeKit.canUnlock(
	unlocked: { [string]: boolean },
	node: SkillNodeDef,
	yen: number,
	shards: number
): (boolean, string?)
	if unlocked[node.id] == true then
		return false, "AlreadyUnlocked"
	end
	if not SkillTreeKit.arePrereqsMet(unlocked, node) then
		return false, "MissingPrereqs"
	end
	if yen < node.costYen or shards < node.costShards then
		return false, "InsufficientFunds"
	end
	return true, nil
end

function SkillTreeKit.computeRefund(
	nodesById: { [string]: SkillNodeDef },
	unlocked: { [string]: boolean }
): (number, number)
	local yenRefund = 0
	local shardRefund = 0
	for nodeId, active in pairs(unlocked) do
		if active == true then
			local def = nodesById[nodeId]
			if def ~= nil then
				yenRefund += def.costYen
				shardRefund += def.costShards
			end
		end
	end
	return yenRefund, shardRefund
end

function SkillTreeKit.getAuraFlags(unlocked: { [string]: boolean }): AuraEvolutionFlags
	local count = 0
	for _, active in pairs(unlocked) do
		if active == true then
			count += 1
		end
	end
	return {
		offenseCapUnlocked = unlocked["off_cap"] == true,
		vitalityCapUnlocked = unlocked["def_cap"] == true,
		keystoneUnlocked = unlocked["keystone"] == true,
		unlockedCount = count,
	}
end

function SkillTreeKit.buildEdgeConnector(
	parent: GuiObject,
	x1: number,
	y1: number,
	x2: number,
	y2: number,
	active: boolean,
	activeColor: Color3,
	idleColor: Color3
): Frame
	local dx, dy = x2 - x1, y2 - y1
	local len = math.sqrt(dx * dx + dy * dy)
	local line = Instance.new("Frame")
	line.Name = "ConstellationEdge"
	line.AnchorPoint = Vector2.new(0.5, 0.5)
	line.Position = UDim2.fromOffset((x1 + x2) * 0.5, (y1 + y2) * 0.5)
	line.Size = UDim2.fromOffset(math.max(2, math.round(len)), if active then 3 else 2)
	line.Rotation = math.deg(math.atan2(dy, dx))
	line.BorderSizePixel = 0
	line.BackgroundColor3 = if active then activeColor else idleColor
	line.BackgroundTransparency = if active then 0.1 else 0.6
	line.Parent = parent
	return line
end

return SkillTreeKit
