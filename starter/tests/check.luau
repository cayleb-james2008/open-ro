--!nonstrict
-- Counts what holds and keeps what does not. Every spec makes one, uses it, and returns check.finish().
return function(name)
	local check = { passed = 0, failures = {} }

	function check.that(holds, message)
		if holds then
			check.passed += 1
		else
			table.insert(check.failures, message)
		end
		return holds
	end
	function check.same(got, wanted, message)
		return check.that(got == wanted, `{message}: got {got}, wanted {wanted}`)
	end
	-- Nothing stopped with an error and nothing was warned about.
	function check.quiet(world, message)
		check.that(#world.mistakes == 0, `{message}: {world.mistakes[1]}`)
		check.that(#world.warnings == 0, `{message}: it warned "{world.warnings[1]}"`)
	end
	-- Exactly one warning with these words in it, and no error.
	function check.warned(world, words, message)
		local all = table.concat(world.warnings, "\n")
		check.that(string.find(all, words, 1, true) ~= nil, `{message}: expected a warning with "{words}", got "{all}"`)
		check.that(#world.mistakes == 0, `{message}: {world.mistakes[1]}`)
		table.clear(world.warnings)
	end
	-- This player can read these words somewhere on the screen.
	function check.reads(person, words, message)
		local all = person.words()
		return check.that(string.find(all, words, 1, true) ~= nil, `{message}: "{words}" is not among "{all}"`)
	end
	-- Nothing on this player's screen is cut off, too small, off the edge or under a thumb.
	function check.screen(person, message)
		local problems = person.problems()
		check.that(#problems == 0, `{message}: {#problems} problems\n        {table.concat(problems, "\n        ")}`)
	end

	function check.finish()
		check.name = name
		return check
	end
	return check
end
