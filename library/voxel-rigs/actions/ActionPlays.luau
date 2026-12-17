--[[ Where each generic voxel action plays, as data (owner direction, 2026-12-17, mocap round).
     Consumed by client/MoveKit/Director.luau and client/MoveKit/MovePlayer.luau, only while
     `enabled` is set: with the flag off the game plays exactly as before (signature moves,
     bossIdle/bossDefeat, procedural flinch). The actions themselves live in Moves/Actions
     (Library.actions); contexts name the moment, values name the generic action to play there
     on a voxel-rigged figure (an A2 rig spec: CastBuilder rig parts, no Animator). ]]
return {
    enabled = true, -- owner decision 2026-12-17: rigged voxel figures play the generic set (standees/VoxMovePlayer cover the rest)
    contexts = {
        standIdle = "idle", -- a voxel card on a stand breathes in a loop
        packReveal = "reveal", -- pack reveal: intro pose first...
        thenIdle = "idle", -- ...then the idle loop takes over
        bossIdle = "idle", -- raid boss between attacks
        bossAttack = "attack", -- raid boss attack beats
        bossHurt = "hurt", -- raid boss flinch action when hit (replaces the procedural flinch)
        bossDefeat = "defeat", -- raid boss fall
        legendaryPull = "victory", -- Legendary+ card pulls/rewards with no signature move
    },
}
