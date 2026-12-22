--!strict
-- PromptView (Open-Ro ui-systems): a game's own walk-up prompt in place of Roblox's grey one, in the simulator games'
-- button style: the prompt's ObjectText as floating words over one black-edged button (ActionText) with a white key
-- cap. A held prompt darkens the button as it is held. The engine still does the keys and the gamepad; a tap or a
-- click on the button does the same. Start it once from a LocalScript: require(path.to.PromptView).start().
-- Colour single prompts by name in COLORS. Glossy button art goes in PLATES; without it the button is drawn.
-- Roblox hides a prompt whose part has no line of sight: hang it clear of every other part and photograph it.

local Players = game:GetService("Players")
local ProximityPromptService = game:GetService("ProximityPromptService")
local TweenService = game:GetService("TweenService")
local UserInputService = game:GetService("UserInputService")
local Workspace = game:GetService("Workspace")

local PromptView = {}

local INK = Color3.fromRGB(10, 12, 18)
local WHITE = Color3.new(1, 1, 1)
-- Prompt name -> button colour, for the few that are not green (a fight in red, a reset in yellow).
PromptView.COLORS = {} :: { [string]: string }
-- Colour -> 9-slice button image (256 x 128 with 46 px corners, a darker lip along the bottom). Empty draws one.
PromptView.PLATES = {} :: { [string]: string }

local FILLS: { [string]: Color3 } = {
  green = Color3.fromRGB(47, 191, 60), -- everything a player buys, opens or trains on
  red = Color3.fromRGB(226, 59, 59),
  purple = Color3.fromRGB(150, 76, 222),
  yellow = Color3.fromRGB(240, 176, 34),
}

-- The billboard's box; anything outside it is never drawn.
local WIDTH, HEIGHT = 460, 120
local INSET = 5 -- the plate's black edge, which the hold fill stays inside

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

local function skin(button: ImageButton, colour: string)
  button.BorderSizePixel = 0
  local art = PromptView.PLATES[colour]
  if art then
    button.BackgroundTransparency, button.Image, button.ScaleType = 1, art, Enum.ScaleType.Slice
    button.SliceCenter, button.SliceScale = Rect.new(46, 46, 210, 78), 0.4
  else
    button.BackgroundColor3 = FILLS[colour] or FILLS.green
    round(button, 14, 4)
    lip(button)
  end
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

-- One line of words, as wide as they are.
local function line(parent: Instance, name: string, order: number, size: number, height: number, stroke: number)
  local label = words(parent, name, size, WHITE, stroke)
  label.AutomaticSize, label.Size = Enum.AutomaticSize.X, UDim2.fromOffset(0, height)
  label.LayoutOrder = order
  return label
end

-- One shown prompt. Returns the function that takes it down again.
function PromptView.show(prompt: ProximityPrompt, inputType: Enum.ProximityPromptInputType, parent: Instance): () -> ()
  local touch = inputType == Enum.ProximityPromptInputType.Touch
  local gui = make("BillboardGui", parent, "Prompt")
  gui.Adornee, gui.AlwaysOnTop, gui.Active, gui.LightInfluence = prompt.Parent, true, true, 0
  gui.Size, gui.ZIndexBehavior = UDim2.fromOffset(WIDTH, HEIGHT), Enum.ZIndexBehavior.Sibling
  -- A positive UIOffset.Y lifts the default prompt off its anchor. The billboard itself moves, never the words in it.
  gui.SizeOffset = Vector2.new(prompt.UIOffset.X / WIDTH, prompt.UIOffset.Y / HEIGHT)

  local root = make("Frame", gui, "Root")
  root.BackgroundTransparency, root.AnchorPoint = 1, Vector2.new(0.5, 0.5)
  root.Position, root.Size = UDim2.fromScale(0.5, 0.5), UDim2.fromScale(1, 1)
  local pop = make("UIScale", root, "Pop")

  local card = make("Frame", root, "Card")
  card.BackgroundTransparency, card.Size = 1, UDim2.fromScale(1, 1)
  card.AnchorPoint, card.Position = Vector2.new(0.5, 0.5), UDim2.fromScale(0.5, 0.5) -- so scaling grows evenly
  -- A big screen gets a bigger button; a phone's is already large for its screen.
  local camera = Workspace.CurrentCamera
  local size = make("UIScale", card, "Size")
  size.Scale = if not touch and camera and camera.ViewportSize.Y >= 800 then 1.25 else 1
  local rows = make("UIListLayout", card, "List")
  rows.FillDirection, rows.SortOrder = Enum.FillDirection.Vertical, Enum.SortOrder.LayoutOrder
  rows.HorizontalAlignment, rows.VerticalAlignment = Enum.HorizontalAlignment.Center, Enum.VerticalAlignment.Center
  local title = line(card, "Title", 1, 17, 20, 2.5)

  local tall = if touch then 58 else 56 -- small enough on a phone to leave the thing it is about in view
  local button = make("ImageButton", card, "Button") :: ImageButton
  button.AutoButtonColor, button.LayoutOrder = false, 2
  button.AutomaticSize, button.Size = Enum.AutomaticSize.X, UDim2.fromOffset(120, tall)
  skin(button, PromptView.COLORS[prompt.Name] or "green")

  -- A held prompt darkens the button from the left as the hold goes on, or a tap looks like nothing happened.
  local fill: Frame? = nil
  if prompt.HoldDuration > 0 then
    local held = make("Frame", button, "Fill") :: Frame
    held.BackgroundColor3, held.BackgroundTransparency, held.BorderSizePixel = INK, 0.6, 0
    held.Position, held.Size, held.ZIndex = UDim2.fromOffset(INSET, INSET), UDim2.fromOffset(0, tall - 2 * INSET), 1
    make("UICorner", held, "Corner").CornerRadius = UDim.new(0, 10)
    fill = held
  end

  local content = make("Frame", button, "Content")
  content.BackgroundTransparency, content.ZIndex = 1, 2
  content.AutomaticSize, content.Size = Enum.AutomaticSize.X, UDim2.fromOffset(0, tall)
  local list = make("UIListLayout", content, "List")
  list.FillDirection, list.SortOrder = Enum.FillDirection.Horizontal, Enum.SortOrder.LayoutOrder
  list.VerticalAlignment, list.Padding = Enum.VerticalAlignment.Center, UDim.new(0, 11)
  local pad = make("UIPadding", content, "Pad")
  pad.PaddingLeft, pad.PaddingRight, pad.PaddingBottom = UDim.new(0, 10), UDim.new(0, 20), UDim.new(0, 6)
  local key = keyText(prompt, inputType)
  if key then
    local cap = make("Frame", content, "KeyCap")
    cap.BackgroundColor3, cap.Size, cap.LayoutOrder = WHITE, UDim2.fromOffset(36, 36), 1
    round(cap, 9, 2.5)
    lip(cap)
    local letter = words(cap, "Key", 23, INK, 0)
    letter.Size, letter.Text = UDim2.new(1, 0, 1, -5), key
  else
    pad.PaddingLeft = UDim.new(0, 20)
  end
  local action = line(content, "Action", 2, if touch then 25 else 24, 32, 3)

  local function relabel()
    local held = if prompt.HoldDuration > 0 then "HOLD" else ""
    local about = prompt.ObjectText
    title.Text = if held ~= "" and about ~= "" then held .. " · " .. about else held .. about
    title.Visible = title.Text ~= ""
    -- Capitals, except the rate's "/s".
    action.Text = (string.upper(prompt.ActionText):gsub("%$/S", "$/s"))
  end
  local filling: Tween? = nil
  local function hold(down: boolean)
    if filling then
      filling:Cancel()
      filling = nil
    end
    if fill and down then
      local wide = button.AbsoluteSize.X / (pop.Scale * size.Scale) - 2 * INSET
      local info = TweenInfo.new(prompt.HoldDuration, Enum.EasingStyle.Linear)
      local rise = TweenService:Create(fill, info, { Size = UDim2.fromOffset(wide, tall - 2 * INSET) })
      rise:Play()
      filling = rise
    elseif fill then
      fill.Size = UDim2.fromOffset(0, tall - 2 * INSET)
    end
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
      hold(true) -- before the press shrinks the card it measures
      press(true)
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
