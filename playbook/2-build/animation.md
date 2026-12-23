# Make it move

**Open this when** somebody needs a move of their own: a swing, a throw, a cheer, a boss that stamps, a chest that opens.
**Done when** eight pictures of it in a row tell a stranger what happens, and nothing slides, snaps or bends the wrong way.

Players keep their own walk, run and jump. Others get theirs from [Roblox's numbers](characters.md#somebody-to-talk-to).

## 1. Write down the moves

One line for each: what it is, once or over and over, how many seconds, and what the player has to understand.

## 2. Find an example to look at

A clip of a person or an animal who does it. Good: one body, all of it in the picture, one to four seconds, and the camera stands still. From the side for walking and jumping, half from the front for hits and throws. Bad: it comes towards the camera, legs are hidden, it spins, or the picture cuts.

Put the file in `my-games/<game>/bar`. It is only for looking, never for the game or online. Write down when it starts, is furthest back, hits, stops and ends.

## 3. Five poses first

Start, furthest back, the hit, the stop, and back again. Get these right before you add anything between them.

| Move | Pulls back | Goes | Stops | Comes back |
| --- | --- | --- | --- | --- |
| Quick hit | 0.05 to 0.08 s | 0.03 s | 0.05 s | 0.2 s |
| Heavy hit | 0.4 s, and waits there a moment | 0.07 s | 0.1 s | 0.8 s |

| Over and over | One round | How |
| --- | --- | --- |
| Standing | 1.5 to 2.5 s | The chest goes up and down by a tenth of a stud |
| Walking, two steps | 0.7 to 0.8 s | Legs swing 25 to 35 degrees each way |
| Running, two steps | 0.5 s | Leans forward 12 to 20 degrees, the head stays level |

- **Fastest right before it hits, then a dead stop.** Soft only on the way back.
- **A little too far.** It goes about a tenth past its place and returns.
- **The body leads.** First the hips, then the chest, the arm and the hand, each 0.02 seconds after the other. The head comes last.
- **Turn the chest by 25 to 30 degrees in a hit.** Players see their character from behind, and an arm in front of the body cannot be seen.
- **Two hits closer than a quarter of a second look like one.** Give each its own flash and sound.
- **What goes round and round ends exactly as it began.**

## 4. Put it in the game

| What moves | How |
| --- | --- |
| A door, a chest, a creature made of parts | Code turns the pieces with `TweenService` |
| A Roblox character, for a short move | Code turns its joints on top of what the body is doing |
| A Roblox character, for a dance or a long scene | An animation out of Studio's editor |

**Short moves need no upload and fit every avatar.** On every frame, in `RunService.PreSimulation`, each device blends your pose into the joint: `joint.Transform = joint.Transform:Lerp(pose, share)`. The joints are in `RightUpperArm` and `UpperTorso`: `FindFirstChildWhichIsA("AnimationConstraint")`. New games have no `Motor6D` there. `share` climbs to 1 in 0.07 seconds and falls back to 0 at the end. The server only says "she swings now", because `Transform` is not sent to others.

**Long ones need the person once.** In Studio they open the **Avatar** tab, then **Clip Editor**, make or change the animation, press **⋯** and **Publish to Roblox**, and give you the number. The editor can also turn a video of one person, in one shot under 15 seconds, into an animation: [how that works](https://create.roblox.com/docs/animation/capture#body).

- Never move `HumanoidRootPart` to travel. The character jumps back when the move ends. A dash is a real push plus a move of the body.
- In an animation use the easing `CubicV2`. The older `Cubic` runs the wrong way round in the game.
- Test dying, leaving and pressing twice in the middle of it. It stops cleanly each time.

## 5. Put it next to the example

`./ro studio start`, then `./ro studio video --seconds 3`. Then make eight pictures in a row out of each clip with the free `ffmpeg` (from second 0.4):

```sh
ffmpeg -ss 0.4 -t 0.8 -i swing.mp4 -vf "fps=10,scale=320:-2,tile=8x1" -frames:v 1 theirs.png
```

Look at both ([how to](../1-idea/study.md)):

1. Is every pose like the one in theirs?
2. Do elbows and knees bend the right way? Do feet stay where they stand?
3. Is the biggest jump right before the hit?
4. Can you see it from behind, from where the player looks?

Fix the worst one and record again, up to three times. Then ask a fresh agent what happens in your row. If it cannot say, make the furthest-back pose and the hit bigger.

Only when it is clear without them, add a small flash, dust or a kick of the camera on the hit ([effects](effects.md)).

*The timings come from the animation notes of [fwjelaa](https://www.youtube.com/@fwjelaa), CC BY 4.0.*