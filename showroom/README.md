# Showroom

A place to walk around in. Every effect, model, menu, light, sound and song has its own numbered stand, and each of them can be copied into a game.

## For the person

Ask your AI to open the showroom. It appears in Roblox Studio. Walk with W, A, S and D. Every stand starts when you come close. Tell your AI the numbers you like.

## For the agent

```sh
./ro showroom                     # every stand: number, title, what it is
./ro showroom find magic glow     # the ones that fit some words
./ro showroom open                # in Studio, for the person to walk around in
./ro showroom see 8 113           # pictures of stands
./ro showroom copy 8 113          # into the game
```

| Numbers | What | Where a copy goes |
|---|---|---|
| 1 to 20 | Effects | `src/client/Effects` |
| 101 to 125 | Models, made of parts only | `src/shared/Props` |
| 201 to 210 | Menus | `src/client/Screens` |
| 301 to 308 | Light | one line in `GameConfig.luau` |
| 401 to 416 | Sounds | one line in `GameConfig.luau` |
| 451 to 463 | Songs | one line in `GameConfig.luau` |

`copy` prints how to call each piece. The same words are at the top of its file. A copy belongs to the game, so change it as you like: copying again never overwrites a file that was changed.

- An effect is called with a place, a part or a character, and with `color`, `size` and `seconds` if you want. Most end by themselves. Fire, a portal, an aura, a trail and a treasure glow stay until you call what they return.
- A model stands on its own middle: `model:PivotTo(CFrame.new(0, 0, -20))` puts it on the ground there.
- A menu gets its content from you and returns `open` and `close`.

## Add a stand

1. Put one file with everything it needs into `stands/effects`, `stands/props` or `stands/screens`. Its first comment says what it is and how to call it. Use only what comes with Roblox or is free for everybody.
2. Give it the next free number of its kind in `stands.json`. Numbers never change, because people remember them.
3. Make room for it: raise `count` in a row of `shared/Layout.luau`, or add its number to a row that lists them. An effect also needs a line in `shared/Scenes.luau`, a menu something to show in `client/Examples.luau`, and a sound or a song its number in `shared/GameConfig.luau`.
4. Take pictures with `./ro showroom see NUMBER` and look at them. Then run the test: `python3 -m unittest discover -s tests -p test_showroom.py`
