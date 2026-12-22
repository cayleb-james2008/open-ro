--!strict
-- PromptView (Open-Ro ui-systems): a game's own walk-up prompt in place of Roblox's grey one: a chunky coloured button
-- with a white key cap, like the simulator games' buy buttons, and the place's name floating over it. The engine still
-- does the keys and the gamepad; a tap or a click on the button does the same. A held prompt fills a bar under it.
-- Start it once from a LocalScript: require(path.to.PromptView).start(). Colour single prompts by name in COLORS.
-- Roblox hides a prompt whose part has no line of sight: hang it clear of every other part and photograph it.

local Players = game:GetService("Players")
local ProximityPromptService = game:GetService("ProximityPromptService")
local TweenService = game:GetService("TweenService")
local UserInputService = game:GetService("UserInputService")
local Workspace = game:GetService("Workspace")

local PromptView = {}

local INK = Color3.fromRGB(10, 12, 18)
local WHITE = Color3.new(1, 1, 1)
local GREEN = Color3.fromRGB(47, 191, 60) -- everything a player buys, opens or trains on
-- Prompt name -> button colour, for the few that are not green (a fight in red, a reset in orange).
PromptView.COLORS = {} :: { [string]: Color3 }

-- The billboard's box; anything outside it is never drawn.
local WIDTH, HEIGHT = 460, 150

local PADS: { [any]: string } = {
  [Enum.KeyCode.ButtonA] = "A",
  [Enum.KeyCode.ButtonB] = "B",
  [Enum.KeyCode.ButtonX] = "X",
  [Enum.KeyCode.ButtonY] = "Y",
}

-- What the key cap says; nil on a touch screen, where the button itself is the thing to tap.
local function keyText(prompt: ProximityPrompt, inputType: Enum.ProximityPromptInputType): string?
  if inputType == Enum.ProximityPromptInputType.Touch then
    return nil
  elseif inputType == Enum.ProximityPromptInputType.Gamepad then
    return PADS[prompt.GamepadKeyCode] or "X"
  end
  local typed = UserInputService:GetStringForKeyCode(prompt.KeyboardKeyCode)
  return if typed ~= "" then typed else prompt.KeyboardKeyCode.Name
end

local function make(class: string, parent: Instance, name: string): any
  local made = Instance.new(class) :: any
  made.Name, made.Parent = name, parent
  return made
end

local function round(on: Instance, radius: number, stroke: number)
  local corner = make("UICorner", on, "Corner")
  corner.CornerRadius = UDim.new(0, radius)
  local edge = make("UIStroke", on, "Edge")
  edge.Color, edge.Thickness, edge.ApplyStrokeMode = INK, stroke, Enum.ApplyStrokeMode.Border
end

-- A darker lip along the bottom, so it reads as something that presses down.
local function lip(on: Instance)
  local shade = make("UIGradient", on, "Lip")
  shade.Rotation = 90
  shade.Color = ColorSequence.new({
    ColorSequenceKeypoint.new(0, WHITE),
    ColorSequenceKeypoint.new(0.78, Color3.fromRGB(235, 235, 235)),
    ColorSequenceKeypoint.new(0.8, Color3.fromRGB(165, 165, 165)),
    ColorSequenceKeypoint.new(1, Color3.fromRGB(165, 165, 165)),
  })
end

local function words(parent: Instance, name: string, size: number, color: Color3, stroke: number): TextLabel
  local label = make("TextLabel", parent, name) :: TextLabel
  label.BackgroundTransparency, label.Font = 1, Enum.Font.FredokaOne
  label.TextSize = size
  label.TextColor3, label.Text = color, ""
  if stroke > 0 then
    local edge = make("UIStroke", label, "Edge")
    edge.Color, edge.Thickness = INK, stroke
  end
  return label
end

-- One shown prompt. Returns the function that takes it down again.
function PromptView.show(prompt: ProximityPrompt, inputType: Enum.ProximityPromptInputType, parent: Instance): () -> ()
  local touch = inputType == Enum.ProximityPromptInputType.Touch
  local gui = make("BillboardGui", parent, "Prompt")
  gui.Adornee, gui.AlwaysOnTop, gui.Active, gui.LightInfluence = prompt.Parent, true, true, 0
  gui.Size = UDim2.fromOffset(WIDTH, HEIGHT)
  -- A positive UIOffset.Y lifts the default prompt off its anchor. The billboard itself moves, never the words in it.
  gui.SizeOffset = Vector2.new(prompt.UIOffset.X / WIDTH, prompt.UIOffset.Y / HEIGHT)

  local root = make("Frame", gui, "Root")
  root.BackgroundTransparency, root.AnchorPoint = 1, Vector2.new(0.5, 0.5)
  root.Position, root.Size = UDim2.fromScale(0.5, 0.5), UDim2.fromScale(1, 1)
  local pop = make("UIScale", root, "Pop")

  local title = words(root, "Title", 18, WHITE, 2.5)
  title.Size, title.Position = UDim2.new(1, 0, 0, 24), UDim2.fromOffset(0, 34)

  local button = make("TextButton", root, "Button") :: TextButton
  button.AutoButtonColor, button.Text, button.BorderSizePixel = false, "", 0
  button.BackgroundColor3 = PromptView.COLORS[prompt.Name] or GREEN
  button.AnchorPoint, button.Position = Vector2.new(0.5, 0), UDim2.new(0.5, 0, 0, 62)
  button.AutomaticSize, button.Size = Enum.AutomaticSize.X, UDim2.fromOffset(120, if touch then 58 else 52)
  round(button, 14, 3)
  lip(button)
  local pad = make("UIPadding", button, "Pad")
  pad.PaddingLeft, pad.PaddingRight = UDim.new(0, 8), UDim.new(0, 18)
  local row = make("UIListLayout", button, "Row")
  row.FillDirection, row.VerticalAlignment = Enum.FillDirection.Horizontal, Enum.VerticalAlignment.Center
  row.HorizontalAlignment, row.SortOrder = Enum.HorizontalAlignment.Center, Enum.SortOrder.LayoutOrder
  row.Padding = UDim.new(0, 11)

  local key = keyText(prompt, inputType)
  if key then
    local cap = make("Frame", button, "KeyCap")
    cap.BackgroundColor3, cap.Size, cap.LayoutOrder = WHITE, UDim2.fromOffset(36, 36), 1
    round(cap, 8, 2)
    lip(cap)
    local letter = words(cap, "Key", 22, INK, 0)
    letter.Size, letter.Text = UDim2.new(1, 0, 1, -5), key
  else
    pad.PaddingLeft = UDim.new(0, 20)
  end
  local action = words(button, "Action", if touch then 26 else 24, WHITE, 2.5)
  action.AutomaticSize, action.Size = Enum.AutomaticSize.X, UDim2.fromOffset(0, 36)
  action.LayoutOrder = 2

  -- A held prompt shows how far the hold has got, or a tap on it looks like nothing happened.
  local fill: Frame? = nil
  if prompt.HoldDuration > 0 then
    local track = make("Frame", root, "Hold") :: Frame
    track.BackgroundColor3, track.BorderSizePixel = INK, 0
    track.AnchorPoint, track.Position = Vector2.new(0.5, 0), UDim2.new(0.5, 0, 0, 126)
    track.Size = UDim2.fromOffset(170, 18)
    round(track, 9, 2)
    local bar = make("Frame", track, "Fill") :: Frame
    bar.BackgroundColor3, bar.BorderSizePixel, bar.Size = button.BackgroundColor3, 0, UDim2.fromScale(0, 1)
    make("UICorner", bar, "Corner").CornerRadius = UDim.new(0, 9)
    local hint = words(track, "Hint", 13, WHITE, 1.5)
    hint.Size, hint.Text, hint.ZIndex = UDim2.fromScale(1, 1), "HOLD", 2
    fill = bar
  end
  local filling: Tween? = nil
  local function hold(down: boolean)
    if filling then
      filling:Cancel()
      filling = nil
    end
    if fill and down then
      local info = TweenInfo.new(prompt.HoldDuration, Enum.EasingStyle.Linear)
      local rise = TweenService:Create(fill, info, { Size = UDim2.fromScale(1, 1) })
      rise:Play()
      filling = rise
    elseif fill then
      fill.Size = UDim2.fromScale(0, 1)
    end
  end

  local function relabel()
    -- Capitals, except the rate's "/s".
    action.Text = (string.upper(prompt.ActionText):gsub("%$/S", "$/s"))
    title.Text = prompt.ObjectText
  end
  local function press(down: boolean)
    local info = TweenInfo.new(0.08, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)
    TweenService:Create(pop, info, { Scale = if down then 0.92 else 1 }):Play()
  end
  relabel()
  local links = {
    prompt:GetPropertyChangedSignal("ActionText"):Connect(relabel),
    prompt:GetPropertyChangedSignal("ObjectText"):Connect(relabel),
    prompt.PromptButtonHoldBegan:Connect(function()
      press(true)
      hold(true)
    end),
    prompt.PromptButtonHoldEnded:Connect(function()
      press(false)
      hold(false)
    end),
    prompt.Triggered:Connect(function()
      press(true)
      task.delay(0.1, press, false)
    end),
  }
  local function pressed(input: InputObject)
    return input.UserInputType == Enum.UserInputType.Touch or input.UserInputType == Enum.UserInputType.MouseButton1
  end
  button.InputBegan:Connect(function(input)
    -- A finger that slides onto the button reports a change, not a press.
    if pressed(input) and input.UserInputState ~= Enum.UserInputState.Change then
      prompt:InputHoldBegin()
    end
  end)
  button.InputEnded:Connect(function(input)
    if pressed(input) then
      prompt:InputHoldEnd()
    end
  end)

  pop.Scale = 0.6
  TweenService:Create(pop, TweenInfo.new(0.18, Enum.EasingStyle.Back, Enum.EasingDirection.Out), { Scale = 1 }):Play()

  return function()
    for _, link in links do
      link:Disconnect()
    end
    gui:Destroy()
  end
end

-- Every prompt in the world wears this look, on this screen only; if this script never runs, Roblox's own shows.
function PromptView.start()
  local player = Players.LocalPlayer
  local screen = make("ScreenGui", player:WaitForChild("PlayerGui"), "WalkUpPrompts")
  screen.ResetOnSpawn = false

  local function claim(found: Instance)
    if found:IsA("ProximityPrompt") then
      found.Style = Enum.ProximityPromptStyle.Custom
    end
  end
  Workspace.DescendantAdded:Connect(claim)
  for _, found in Workspace:GetDescendants() do
    claim(found)
  end

  ProximityPromptService.PromptShown:Connect(function(prompt, inputType)
    if prompt.Style == Enum.ProximityPromptStyle.Custom then
      local close = PromptView.show(prompt, inputType, screen)
      prompt.PromptHidden:Once(close)
    end
  end)
end

return PromptView
