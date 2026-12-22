-- Runs one of the game's own functions. A mistake in it is reported, and saving and buying go on.
return function(where, work, ...)
	if not work then
		return true
	end
	return xpcall(work, function(problem)
		warn(debug.traceback(`{where} stopped with a mistake: {problem}`, 2))
		return problem
	end, ...)
end
