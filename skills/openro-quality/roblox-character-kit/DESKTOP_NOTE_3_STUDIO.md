# Desktop note 3: Brannoc Vell into Roblox Studio (paste to the coordinator when the cloud says the kit is ready)

Goal: prove the character kit works in real Roblox Studio and send back screenshots. Everything stays in a local place file: no upload, no publish, no Marketplace.

Files: `art/3d/brannoc-vell/` on branch `claude/hunyuan-smooth-model` (pull it first).

1. New Baseplate place. Avatar tab, **Import 3D**, pick `Brannoc_Body.fbx`. Rig type **R15**, keep "Import as rig". It should come in as a Model named Brannoc with a Humanoid, 15 MeshParts and their WrapTargets. Note any warning the importer shows, word for word.
2. **Import 3D** each garment (`Brannoc_Jacket.fbx`, `Brannoc_Pants.fbx`). Each should come in as a MeshPart with a WrapLayer (from its `_InnerCage` and `_OuterCage`). If the importer offers "Layered clothing" or an Accessory option, take it.
3. **Import 3D** each prop (`Brannoc_Glaive.fbx`, `Brannoc_HandAxe.fbx`, `Brannoc_ChainWeight.fbx`) as plain MeshParts.
4. Put the garment and prop MeshParts in a Folder `workspace.BrannocPieces`. Put `src/templates/CharacterKit.luau` and `art/3d/brannoc-vell/Brannoc_Kit.luau` in ReplicatedStorage as ModuleScripts, then run in the command bar:
   `local kit = require(game.ReplicatedStorage.CharacterKit) kit.Assemble(workspace.Brannoc, workspace.BrannocPieces, require(game.ReplicatedStorage.Brannoc_Kit))`
5. Screenshots (front and three-quarter, the whole character in frame):
   - the dressed character standing;
   - Play (F5) with Brannoc set as `StarterCharacter`, walking and jumping, so the clothes can be seen following the body.
6. Report back, one line each:
   - Did the 3D Importer accept the body as R15 with cages, and the garments with a WrapLayer? (This is the open question: Open-Ro uses its own cage layout, not Roblox's template.)
   - Does he face the camera's front, or is he turned 180 degrees? Is he about 6 studs tall?
   - Do the jacket and trousers stretch with the body when walking, or float, clip or tear?
   - Do the glaive (back), hand axe (his left hip) and chain weight (his right hip) sit where they should?
7. Commit the screenshots to `art/3d/brannoc-vell/studio/` and push.

If the importer refuses the cages, still take the screenshots of what did import and send back the exact error text: the cloud then switches the garments to Roblox's own template cage.
