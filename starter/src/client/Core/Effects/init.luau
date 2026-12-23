-- Small answers to what a player does: core.effects. Each one is quieter for somebody who chose less movement.
-- `where` is a position, a part, a model or something on the screen. Something too far away to be loaded is nil: then
-- nothing happens.
return {
	burst = require(script.Burst),
	floatUp = require(script.FloatUp),
	pop = require(script.Pop),
	shake = require(script.Shake),
}
