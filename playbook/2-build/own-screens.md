# Screens of your own

**Open this when** you need a screen that `core.ui` has no part for, or the person shows you a picture and says "like this".
**Done when** the screen has the same layout as your drawing, on a phone and on a computer, and a fresh agent finds nothing wrong with it.

Try `core.ui` first. It can build most things and already fits every device. On a screen of your own you have to think of all that yourself.

## 1. Draw it first

Make two flat pictures before you write any code: a phone, 844 by 390, and a computer, 1920 by 1080. A small web page or an SVG is enough.

- Use the real words, the real prices and the real pictures. A gray box that says "icon" hides every problem.
- Is it a new style? Draw three different ones and let the person pick.
- They sent a picture of another game? Follow the layout: the order, the sizes, where things are. Make the pictures, the logo and the sounds yourself. Using theirs is what its makers report.

## 2. Build what you drew

The same places, the same sizes, the same words. The old screen in new colors is not a new screen.

A window in the middle is for a place you go to, such as the shop. A list people look at while they play, such as pets or tasks, slides in from one side, and they can keep walking.

## 3. Sizes on a phone

| What | How large |
| --- | --- |
| Text | Never under 11 pixels. 14 for what matters |
| A button | At least 44 by 44, and 8 between two of them |
| The X | 44 by 44, inside the window, at its top right |
| Small text on its background | A contrast of 4.5 to 1. Large text: 3 to 1 |
| Words over the world | A dark edge of 1 to 2 pixels |

Do you scale the whole screen with one `UIScale`? Then people see the size you wrote times the scale: text of 17 at a scale of 0.65 is 11 pixels. Start from the smallest size you allow and divide.

## 4. Where Roblox surprises you

- `UIScale` grows and shrinks around the `AnchorPoint`. A button that is anchored in its corner slides away from the finger when it shrinks, and a press near its edge does nothing. Put the anchor in the middle, or move the button's face down instead of shrinking it.
- `UIGradient` on a `TextButton` also colors its words. Put the color in `BackgroundColor3`, and let the gradient go from white to light gray only.
- `UIListLayout` with `AutomaticSize` adds up every child, also a decoration that is as wide as the whole button. The row then runs off the screen. Put what belongs in the row in a frame of its own.
- The dark layer behind a window needs [`Active = true`](https://create.roblox.com/docs/reference/engine/classes/GuiObject#Active). Otherwise a tap goes through it into the game.
- The strip at the top belongs to Roblox, and its height depends on the device. Read [`GuiService.TopbarInset`](https://create.roblox.com/docs/reference/engine/classes/GuiService#TopbarInset) while the game runs. Never write 36 or 58 into the code.
- A 3D model in a menu is a `ViewportFrame`. It stays empty until it has a `CurrentCamera`. Put the model straight into it, all parts anchored, and the camera one and a half times as far away as its longest side.
- A popup at the top of a phone covers the prompt you walk up to. Let it wait while `ProximityPromptService` shows one.
- A message that answers a press must show with the menu open. If it waits until the menu closes, the button looks dead.

The first three and the popup were seen in Studio in December 2026. You will not find them in Roblox's guides.

## 5. Judge it

1. Take a picture of every screen you changed, on both devices. Show the state people forget: somebody who has played for ten minutes, with long names and large numbers.
2. Write down each mistake: cut off, on top of each other, off the screen, an empty half, a wall of text.
3. Fix them and take the pictures again, until the list is empty. `./ro studio screen` finds small text and small buttons on your own screens too.
4. Give a fresh agent only the drawing and the pictures. Ask: "Is this the same layout? What is wrong with it?" You made it, so you cannot see it any more.

**Next:** [does it feel good?](../3-check/feel.md)
