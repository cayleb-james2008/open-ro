# Job: draw one pixel character in code

You make ONE character. You write `character.json`: what this character has on top of the shared chibi body. The runner draws it, animates it with the shared idle, attack, hit and death clips, and shows you `render.png` (idle, wind-up, strike, hit, lying down). No image model is used: every pixel comes from your shapes.

## Read first

Everything you need is the attached picture and the two files below. Read them once, then write `character.json` straight away, whole, and improve it from the render later. Do not search other folders, run code or count the picture's pixels: you cannot, and the time limit is short.

- `sprite.base.example.json`: the shared body (bones, parts, colours, faces). Do not copy its parts into your file.
- `sprite.character.example.json`: a finished character built on it. Match this level of detail.

## Coordinates

One unit is one pixel. The character faces RIGHT. x grows right, y grows DOWN. The soles rest on y=139. The head spans about x 29..62, y 41..75; hair goes up to about y 25. The torso is x 24..55, y 75..111. The eye starts at (45,56). Draw every shape in this standing rest pose; the runner moves it with its bone.

## File

```json
{"name": "snake_case", "base": "chibi", "attack": "punch | slash | cast", "drop": ["hair"],
 "colors": {"hair": ["#dark", "#mid", "#light"]},
 "parts": [{"bone": "head", "group": "hair", "z": 50, "color": "hair", "poly": [[x, y], ...]}]}
```

- Shapes: `"poly": [[x,y],...]` (3 to 200 points), `"ellipse": [cx,cy,rx,ry]`, `"line": [[x,y],...], "w": width`, or `"stamp": {"at": [x,y], "rows": ["kk..","wwk."], "key": {"k": "#14101c", "w": "#ffffff"}}` for small pixel details such as eyes, marks and badges.
- `bone`: head, torso, arm_n, fore_n, hand_n (the near arm and hand, which punches and holds the weapon), arm_f, fore_f, hand_f, thigh_b, shin_b, foot_b, thigh_f, shin_f, foot_f.
- `z`: paint order. Legs 14-19, torso 30, clothes over the torso 31-39, face 40-47, hair 48-55, near arm 60-65, things held in the near hand 66-70.
- `group`: parts of one group get no line between them. Add `"clip": "<group>"` to keep a fold or a highlight inside that group's shape.
- `tone`: 0, 1 or 2 paints one flat tone (folds, streaks, patterns). Without it the runner shades the part; `shade` (0-12) sets the width of the shadow.
- `colors`: override any base colour (skin, hair, hair2, cloth, pants, accent, shoe, gold, steel, white) or add your own, always three tones dark to light.
- `drop`: base groups to remove (usually `"hair"`).
- A blade or staff: parts on `hand_n`, z 66-70, extending up and forward from the hand at about (24,111). Use `"attack": "slash"` with it.

## What a good character has

1. Recognisable at a glance from the reference: the hair silhouette first, then the outfit's two or three main colours, then one signature detail.
2. Hair is one large jagged or shaped polygon plus a few `clip` streaks of tone 0 and tone 2. Never a smooth blob.
3. The outfit has folds, a collar, a belt or seams as flat-tone lines. No large empty area.
4. Colours as dark or light as the reference, the three tones of one colour close together. A few short fold lines, never a glossy or striped body.
5. Fully clothed. No blood, gore, smoking, alcohol, or revealing outfits. No text or logos.
