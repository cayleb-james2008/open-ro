local Weather = {}

-- Rain fills the last `rainSeconds` of every period, so a new server starts clear.
function Weather.isRaining(elapsed, settings)
	return elapsed % settings.period >= settings.period - settings.rainSeconds
end

return Weather
