--!nonstrict
-- What every stand-in object can do: its family, attributes, tags, copies, and the place of parts and models.
local roblox = require("@lune/roblox")
local CFrame, Vector3 = roblox.CFrame, roblox.Vector3

return function(Objects, clock)
	local data = Objects.data
	local Base = {}
	Objects.methods.Instance = Base

	function Base:IsA(name)
		return data(self).class.is[name] == true
	end
	function Base:GetChildren()
		return table.clone(data(self).children)
	end
	function Base:GetDescendants()
		local found = {}
		local function visit(object)
			for _, child in data(object).children do
				table.insert(found, child)
				visit(child)
			end
		end
		visit(self)
		return found
	end
	local function search(self, deep, wanted)
		for _, child in if deep then self:GetDescendants() else data(self).children do
			if wanted(child) then
				return child
			end
		end
		return nil
	end
	function Base:FindFirstChild(name, deep)
		return search(self, deep, function(child)
			return child.Name == name
		end)
	end
	function Base:FindFirstChildOfClass(name)
		return search(self, false, function(child)
			return child.ClassName == name
		end)
	end
	function Base:FindFirstChildWhichIsA(name, deep)
		return search(self, deep, function(child)
			return child:IsA(name)
		end)
	end
	function Base:WaitForChild(name, seconds)
		local limit = clock.now + (seconds or 60)
		while not self:FindFirstChild(name) and clock.now < limit do
			clock.task.wait()
		end
		local found = self:FindFirstChild(name)
		assert(found or seconds, `WaitForChild("{name}") waits for ever in {self:GetFullName()}`)
		return found
	end
	function Base:FindFirstAncestorWhichIsA(name)
		local above = self.Parent
		while above and not above:IsA(name) do
			above = above.Parent
		end
		return above
	end
	function Base:IsDescendantOf(other)
		local above = self.Parent
		while above and above ~= other do
			above = above.Parent
		end
		return above ~= nil
	end
	function Base:GetFullName()
		return if self.Parent and self.Parent.ClassName ~= "DataModel"
			then `{self.Parent:GetFullName()}.{self.Name}`
			else self.Name
	end
	function Base:GetPropertyChangedSignal(key)
		assert(data(self).class.kinds[key], `{key} is not a property of {self.ClassName}`)
		return Objects.signal(self, `changed {key}`)
	end
	function Base:GetAttributeChangedSignal(key)
		return Objects.signal(self, `attribute {key}`)
	end
	function Base:GetAttribute(key)
		return data(self).attributes[key]
	end
	function Base:SetAttribute(key, value)
		assert(string.match(key, "^[%w_]+$"), `"{key}" cannot be the name of an attribute`)
		assert(type(value) ~= "table" and type(value) ~= "function", `an attribute cannot hold a {type(value)}`)
		if data(self).attributes[key] ~= value then
			data(self).attributes[key] = value
			Objects.version += 1
			Objects.fire(self, `attribute {key}`)
		end
	end
	function Base:AddTag(tag)
		if not data(self).tags[tag] then
			data(self).tags[tag] = true
			if Objects.moved then
				Objects.moved(self)
			end
		end
	end
	function Base:HasTag(tag)
		return data(self).tags[tag] == true
	end
	function Base:Destroy()
		local own = data(self)
		if own.destroyed then
			return
		end
		Objects.fire(self, "Destroying")
		for _, child in table.clone(own.children) do
			child:Destroy()
		end
		Objects.move(self, nil)
		own.destroyed = true
	end
	function Base:ClearAllChildren()
		for _, child in self:GetChildren() do
			child:Destroy()
		end
	end
	function Base:Clone()
		local own = data(self)
		local twin = Objects.new(own.class.name)
		data(twin).values, data(twin).attributes = table.clone(own.values), table.clone(own.attributes)
		data(twin).tags = table.clone(own.tags)
		for _, child in own.children do
			child:Clone().Parent = twin
		end
		return twin
	end

	-- Parts keep a CFrame. Position is the same thing seen from outside.
	Objects.getters.BasePart = {
		Position = function(self)
			return self.CFrame.Position
		end,
	}
	Objects.setters.BasePart = {
		Position = function(self, value)
			Objects.put(self, "CFrame", self.CFrame.Rotation + value)
		end,
	}
	-- An attachment is counted from its part.
	local function base(self)
		return if self.Parent and self.Parent:IsA("BasePart") then self.Parent.CFrame else CFrame.new()
	end
	Objects.getters.Attachment = {
		WorldPosition = function(self)
			return (base(self) * self.CFrame).Position
		end,
	}
	Objects.setters.Attachment = {
		WorldPosition = function(self, value)
			Objects.put(self, "CFrame", base(self):Inverse() * CFrame.new(value))
		end,
	}
	Objects.methods.PVInstance = {
		GetPivot = function(self)
			if self:IsA("BasePart") then
				return self.CFrame
			end
			local first = self.PrimaryPart or self:FindFirstChildWhichIsA("BasePart", true)
			return if first then first.CFrame else CFrame.new()
		end,
		PivotTo = function(self, target)
			local change = target * self:GetPivot():Inverse()
			for _, member in { self, table.unpack(self:GetDescendants()) } do
				if member:IsA("BasePart") then
					Objects.put(member, "CFrame", change * member.CFrame)
				end
			end
		end,
	}
	Objects.methods.Model = {
		GetScale = function(self)
			return data(self).attributes.Scale or 1
		end,
		ScaleTo = function(self, scale)
			assert(scale > 0, "ScaleTo needs more than 0")
			self:SetAttribute("Scale", scale)
		end,
		GetExtentsSize = function()
			return Vector3.one * 4
		end,
		GetBoundingBox = function(self)
			return self:GetPivot(), Vector3.one * 4
		end,
	}
	Objects.setters.Humanoid = {
		Health = function(self, value, own)
			local before = own.values.Health or 100
			Objects.put(self, "Health", math.clamp(value, 0, self.MaxHealth))
			if before > 0 and self.Health <= 0 then
				Objects.fire(self, "Died")
			end
		end,
	}
	Objects.getters.Humanoid = {
		Health = function(_, own)
			return own.values.Health or 100
		end,
	}
end
