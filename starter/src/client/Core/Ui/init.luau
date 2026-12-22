-- Everything a game puts on the screen: core.ui. README.md lists every maker and its options.
local Basics = require(script.Basics)
local Button = require(script.Button)
local Controls = require(script.Controls)
local Icons = require(script.Icons)
local Menu = require(script.Menu)
local Messages = require(script.Messages)
local Spots = require(script.Spots)
local Strip = require(script.Strip)
local Theme = require(script.Theme)
local short = require(script.short)

local Ui = {
	text = Basics.text,
	button = Button.make,
	panel = Basics.panel,
	row = Basics.row,
	column = Basics.column,
	grid = Basics.grid,
	card = Basics.card,
	icon = Basics.icon,
	bar = Basics.bar,
	toggle = Controls.toggle,
	stepper = Controls.stepper,

	counter = Strip.counter,
	hudButton = Strip.button,
	menu = Menu,
	toast = Messages.toast,
	banner = Messages.banner,
	place = Spots,
	short = short,

	theme = Theme.now,
	themes = Theme.names,
	icons = Icons.names,
	color = Theme.color,
	settings = nil, -- the two ready-made menus, put here when the core starts
	shop = nil,
}

function Ui.setTheme(name)
	Theme.set(name)
	Ui.theme = Theme.now
end

return Ui
