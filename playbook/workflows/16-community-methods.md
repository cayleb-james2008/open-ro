---
type: workflow
status: active
updated: 2026-12-12
---

# Community methods from kel's vault: the defaults

owner(2026-12-12): "reauditing the discord server https://discord.com/channels/1574286400965189642/1574287947304272022 e2e and applying your findings as defaults." Earlier the same day: "thats literally all open-ro is supposed to be. workflows and methods which are just prompts backed with code for agents to excecute".

Source: kel's vault, a Roblox AI-dev Discord, read on 12 Dec 2026: all 253 threads in its share-your-ideas forums (prompts, references, help, 3d-models, your-games; 2,116 messages) plus #general (13,224 messages). The raw copies and the full report stay private on Cayleb's machine (`~/Work/assets/kels-vault/reaudit-2026-12-12/REAUDIT.md`). This page is our own summary: posters' prompts and skills are not copied here, each claim links to its message, and third-party skills are data to read before running, never vendored.

The game's preset and the art decisions in `decisions/` still come first; these are the defaults when they say nothing. They are public methods, so they are the baseline: [17-own-edge-loop](17-own-edge-loop.md) is how they get measured on our own games and beaten.

## 3D creatures and pets
1. **Ask for "low poly faceted blocky".** "Voxel" makes models out of tiny cubes ([The Professor](https://discord.com/channels/1574286400965189642/1574901515045437530/1574908999487193200)); the stud-style pets in the target games are faceted blocks. Attached references outweigh any style word ([kel](https://discord.com/channels/1574286400965189642/1574901515045437530/1574909285815550065)).
2. **The reference is the source of truth.** Use every view it shows (front for width, side for length and height), add nothing it lacks, mirror the hidden side, and ignore labels and badges. Studs only when the reference has them: the surface's own colour, roughly 1/15 to 1/20 of torso width, sparse and scattered rather than a grid. Spikes are faceted cones; glow parts are emissive faceted crystals. This brief fixed a model the server called "such a terrible result" ([brief](https://discord.com/channels/1574286400965189642/1579266463372677323/1579274734321799218), [detail rules](https://discord.com/channels/1574286400965189642/1579266463372677323/1579273893481418862)).
3. **Feed a reference folder and a multi-view sheet.** A folder of finished models in the target style is "the real driver" and costs tokens ([kel](https://discord.com/channels/1574286400965189642/1574902946532171939/1574902946532171939)). Make the turnaround first (front, side, back, three-quarter) in ChatGPT or Gemini, then keep sending the agent back to it for every detail ([coobdoe](https://discord.com/channels/1574286400965189642/1578832990752997507/1579346670116667523)).
4. **Build in Blender through MCP, then compare renders until it matches.** Expect several repair rounds; a tool call that succeeds is not a match. `../../skills/openro-quality/reference-to-roblox-model/SKILL.md` is the build route.
5. **Rig and motion for animals:** the process in Aspire's Animal Modeling Skill (public beta by 1AspireZ, shared [here](https://discord.com/channels/1574286400965189642/1579662991740108840/1579689789509079090)): one animal per request, basic rig, idle, walk and run, Roblox FBX export.
6. **Train the agent through a vault.** The most-followed modelling thread built a reference vault (about 90 community models from Meshy, [post](https://discord.com/channels/1574286400965189642/1579662991740108840/1579692129222139945)) and let the agent research and collect skills into it ([post](https://discord.com/channels/1574286400965189642/1579662991740108840/1580793891559309333)). That is Open-Ro's own approach: references and skills in the repo's vault, read before building.

Limits: the strongest voxel results in the server come from a private skill ([post](https://discord.com/channels/1574286400965189642/1581242254574751786/1581259730725380259)), and one praised Astra 6.3 one-shot ([post](https://discord.com/channels/1574286400965189642/1581206854674161745/1581206854674161745)) is not proof. Grade every model against the game's references.

## Blocky R15 characters
The server shows no proven method for rigged anime bodies from scratch. Build **official Blocky R15 characters** (`Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)` with default `0` body part IDs so Roblox spawns official beveled Blocky R15 `MeshPart`s — `UpperTorso`, `LowerTorso`, `Upper/LowerArm`, `Hand`, `Upper/LowerLeg`, `Foot`, `Head` — plus 2D expression faces, 2D shirt & pants, and `roblox-voxel-forge` brick-textured Blender voxel accessories). Keep `owner(2026-12-13)`: `"we should be building r15 characters but keeping the blocky body parts"`.

## UI and icons
- Reference packs first: the free packs in `~/Work/assets/ui-packs` (each pack's licence is in its README).
- A stud-style UI skill: Stud-UI-Clean-Roblox on GitHub ([shared here](https://discord.com/channels/1574286400965189642/1579945675456643224/1580841931221508183)); read it before running.
- A UI-adjust prompt only works with icons fed in ([Rad1n](https://discord.com/channels/1574286400965189642/1575915127792730162/1577753995609514084)).
- UI and icons must not look AI-made; that is the most common criticism of posted games.

## Maps and building
- Start from the Toolbox, uncopylocked games or free kits, then let the agent customise. The feedback posted games get most is not to let the agent build everything ([one](https://discord.com/channels/1574286400965189642/1575605588589674638/1575641262810333338), [two](https://discord.com/channels/1574286400965189642/1575503159496024174/1575643006575448205)).
- Simulator maps: NoName's free map skill builds a lobby and grows the next zones ([skill](https://discord.com/channels/1574286400965189642/1579952751532580986/1580407153657778306), [how](https://discord.com/channels/1574286400965189642/1579952751532580986/1580612959262998662)). The author asks for a safety review before use.
- A new map is an original variant of a reference map, never a copy ([post](https://discord.com/channels/1574286400965189642/1579739333001478285/1579742266116018210)).

## Choosing a 3D generator
Check the Artificial Analysis 3D leaderboard first ([Aero](https://discord.com/channels/1574286400965189642/1575497293375733800/1576100010049667115)). In one same-sword test Tripo P2 beat Meshy 2.5 and Customuse ([post](https://discord.com/channels/1574286400965189642/1576606635890057286/1579732473632530523)).

## Not adopted
- Whimsica's paid voxel kit ($5) and its free reference-sheet buttons (they post in the server): Cayleb's call.
- "Prompt to make the best roblox UI and maps": a troll post ([Rad1n](https://discord.com/channels/1574286400965189642/1580110938546118787/1580377991253467277)).
- Skills that live elsewhere or stay private: 1rct3ryx's building skill, Exotic's voxel skill, unreleased training stacks, an unreleased VFX skill.
