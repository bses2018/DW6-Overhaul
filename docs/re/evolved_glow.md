# The energy flames of the evolved outfit

Setting `[Quality] evolved_aura`: 0 off, 1 lightning (default, `renbu_musou.md` §3.3), **2 energy flames (this file)**, 3 both. A player in outfit 8 (Strikeforce, evolved) stands in a dense cloud of burning energy: almost white at the outline, then the full colour, then dark and ragged. The model for the look is the fury form in pictures of Strikeforce. Shader and noise are our own.

**Orochi and Orochi X** have no evolved outfit. They have the aura in every outfit, with colours of their own (`kOwnAuras` in `evolved_aura.cpp`): Orochi violet flames and blood red lightning, Orochi X ice blue flames and white lightning. `mods/guests/<orochi or orochix>/aura.txt` replaces them. No other added officer has one. Both settings count for them as for the outfit. Tested offline (`OwnTest`), not seen in the game yet.

`evolved_aura_when`: 0 always (default), 1 only with a full Musou gauge (`+0x110 >= +0x10C`), during a Musou attack (action `+0x58` = 185-191, 194, 198-19A, 1A4, 1A5, 1C1-1C6) and while a Tome special attack runs (`+0xE0 > 0`). It counts for the lightning too. The flames come in 0.33 s and go in 0.67 s.

**State: played on 2026-12-25 on Lu Bu, "looks sick". One fault, the horse (section 1.1), is fixed but the fix has only been tested offline.**

| File | Part |
|---|---|
| `src/gfx/aura_glow_core.h`, `src/gfx/shaders/aura_glow.hlsl` | the drawing; knows nothing about the game |
| `src/gfx/aura_glow.cpp` | the hooks: which draws are the player's, and when the aura is drawn |
| `src/game/evolved_aura.cpp` | whose aura, where, colours (`EvolvedGlowPlayer`, `ParseAura`) |
| `tests/aura_glow_test.cpp`, `tests/evolved_aura_test.cpp` | offline tests |

## 1. Which draws are the player's [high, read in the code]

- Every model draw goes through `FUN_006654d0` (rigid) or `FUN_00665650` (cloth): thiscall (renderer, shader), `ret 8`. `this[2]` is the record of the draw, and record+0x18 is the **model object** that is drawn. `FUN_00502c50` and `FUN_0048d630` fill the records.
- The player's own object is `*(actor+0x34) + 0x30`; player n is `[[0x75C4BC or 0x75C4D0]+8] + 0xE30 + n*0x2F0`. The two are compared. The mesh (`this[0]`) is no identity: all officers with the same body share it. No shader address is used (`antialiasing.md` 7.8 shows why).
- The weapon, the horse, the mirages and all other units are other objects, so they stay out without a rule for each.
- Both functions end in an immediate `DrawIndexedPrimitive` (`FUN_00663dc0` → `FUN_00626a80` or `FUN_006268d0`, vtable +0x148), so a draw and its owner cannot get mixed up.
- Only draws between two calls in `FUN_0040b410` (the 3D scene of one view) count: `FUN_005060d0` at 0x40B478 (the characters) and `FUN_00584200` at 0x40B50B (the effects). The see-through characters (`FUN_00506160`, 0x40B4DF) lie between them. The shadow maps use the same draw functions, but outside of this part.

### 1.1 On horseback [high, read from the running game]

The first version shone through the horse, for two reasons:

- **The outline had no depth.** Hips and legs behind the rump were in it, so the bright edge was drawn over the horse.
- **The root bone of a rider is in the saddle**, one unit below the hips. The smoke took it for the ground and lay down towards the camera from there, over the rump.

Now `actor+0x26C` (the horse or vehicle, 0 on foot; `+0x34` = its model, as with every unit) gives a second object. Its draws go into the outline as well, with depth, so it hides what is behind it in whatever order the two are drawn. Neither edge nor smoke is drawn on it, and there is no bright line where rider and horse meet. The ground is the root bone of the horse.

The weapon and other units are still not in the outline: a weapon in front of the body gets the light of the body, and so does somebody who stands less than 75 units in front of it.

## 2. One picture

1. **Outline.** After each draw of the player's body, the same draw comes again into a square picture of 2048 x 2048 with its own depth and stencil (1024 showed as small blocks at 4K). Shaders, textures, matrices and alpha test stay the game's, so cloth, hair and cut-out textures have the right outline. Nothing is written to the colour; the stencil gets one bit per player. See-through parts count where they cover about a third.
2. **Box.** Just before the game's effects, the outline goes into a "box": a square of 420 units that faces the camera, with its middle 45 units over the hips. All that follows has a fixed size, whatever the screen size is.
3. **Blur** at 128 x 128: a narrow one and a wide one.
4. **Smoke** at 256 x 256: the smoke of the last step is carried up and outwards by a turbulent wind, dies away (half after 0.32 s), and the outline feeds it. This makes tongues that tear off and curl. At the feet there is more of it, and it goes outwards more than up. The constants at the top of the shader set this shape. The box takes the smoke along for 70 % of the player's way, so that the smoke trails behind.
5. **Look** at 512 x 512: noise eats into smoke and blur, darker folds go between the clouds, and three colours go from the outline outwards.
6. **Onto the scene:** three sheets, 22 units apart, with the depth of the scene. Walls and people in front hide it, and at a wall there are three soft steps and no hard line. Below the feet the sheets follow the ground towards the camera. The body itself is left out. Blend: one, 1 - alpha; alpha is about half of the light, so the cloud also shows on a bright background.
7. **On the body:** a thin bright edge and a light wash of the colour, 75 units in front of the hips, with depth.

Then the game draws its effects (hit sparks lie over the aura) and its post effects, including the bloom.

**Why not a second, inflated body.** That way gives an even edge. It has no cloud, no tongues and no trail, needs normals and vertex shaders of its own for every vertex format, and breaks at hard edges of the mesh. It would be cheaper, but there is little to save (section 5).

## 3. Colours: `aura.txt`

```
color = FFD060
flame = FF2810
strength = 100
lightning = FFFFFF
lightning_strength = 100
```

- Only `color` is necessary. It is the outline. `strength` (10-100) scales everything.
- `flame` is the colour away from the body.
- `lightning` and `lightning_strength` are for the lightning only. Without them it takes `color` and `strength`.
- **A DLL before this version refuses a file with one of the three new names** and shows white, with a line in the log. So files and DLL go in together.
- Without `flame` the three steps come from `color`: paler at the outline, the pure hue in the middle (light blue becomes blue, yellow becomes orange), dark outside. A nearly pure red, green or blue gets some of the outline's colour in the middle, else it would be one flat area. White and grey are made weaker, else the cloud is one white area.
- **No file: white.** The cloud is then grey-white smoke with a white edge. It works, but on a bright sky it is hard to see.
- `strength` 70 gives a clearly thinner cloud than 100, still dense on a dark background and readable on a bright one.
- The file is read when the aura starts: a new battle, or two seconds without the outfit or the setting.

### The files

`tools/strikeforce/aura_colours.py <out folder>` writes a file for each of the 41 officers with an evolved look (00-40) and for Meng Huo, Jiang Wei and Da Qiao (41, 43, 44: the DLL reads theirs in `mods\outfits\<number>\8` too, their body is in `mods\guests\<name>\outfits\evolved`); the table of colours is in the tool. `aura_glow_test` can draw them, and `evolved_aura_test` checks them when it gets the folder.

- **Where the colours come from.** Strikeforce has one burst effect per officer (archive entries 5055-5096, in the officer order of `import_multiraid2.md` §2.1). The colours of its sprites were read: Wei blue to violet, Wu red to orange, Shu mixed (Zhao Yun blue, Liu Bei and Ma Chao green, Guan Yu and Guan Ping red, Zhang Fei yellow). The pairs follow them, chosen by eye on the evolved bodies. Zhang He is violet for his outfit; his burst is blue. The order is confirmed by the official pictures of Cao Pi and Sun Jian and the screenshot of Zhao Yun.
- **The lightning stays as it was without these files:** white at full strength, and Zhao Yun's 9FD8FF at 70. His flames have strength 100. The test compares the colours in the effect to the bit.

## 4. With the rest of the mod

| Case | Result |
|---|---|
| Aura off or lightning only | Nothing is hooked until the first picture with the flames on, and no memory is taken. Switched off later: the video memory is given back; the hooks stay and only hand the calls on |
| `scene_msaa` 0-8 | The aura is drawn inside the MSAA pass, so the edge of the body stays smooth. Its own pictures have no MSAA. Changes of target go through the hooks of `scene_msaa.cpp` [tested offline, 0, 2, 4 and 8] |
| `post_aa` | Runs later, on the finished picture. The repeated draws pass its hook but change nothing there |
| HDR add-on | The scene is FP16 then, and the shader works the same [tested offline]. The aura's own targets are square, and the add-on only changes targets with the shape of the screen. The aura adds at most 1.0 to a darkened scene, so little goes over SDR white [likely]. Not seen in HDR |
| Split screen | Each view draws both players, with a smoke of its own for each view and player |
| 60 and 120 pictures a second | Outline, place and camera are those of the interpolated picture. The smoke runs on the real clock and steps at most 80 times a second; between the steps it is only moved [tested offline at 30, 120 and 240] |
| Reset (resolution, lost device) | `OnBeforeReset` frees everything; it is made again at the next draw [tested offline] |
| A device error | One line in the log, no aura, the game goes on. Off and on in the menu tries again |
| Another game version | Signature check fails: one line in the log, no hooks |

| In the game (expected, not seen) | Result |
|---|---|
| Horseback | The rider has the aura, the horse hides the part behind it. The horse has none |
| Musou | As in normal play. If the game hides or replaces the body, the aura is gone for that time |
| Cutscenes | Only where the event shows the player's own unit. An event figure is another object |
| Body hidden | Not drawn: no outline, no aura |
| Body fades near the camera | The strength fades with it (instance+0x52C + 0x10 * view). Nearer than 30 units there is none |
| Mirages | None: they are other objects |
| Pause | The flames go on while the picture is still |
| Player far away | Small, all the same. There is no distance limit |

## 5. Cost [measured offline, RTX 4090]

3840 x 2160, one player near the camera, a real evolved body (Zhao Yun 7 draws, Sun Jian 9), per picture:

| | Graphics card | Processor |
|---|---|---|
| Outline: the body's draws a second time, with two changes of target each | 0.02-0.04 ms | 0.02-0.04 ms |
| Aura, no MSAA | 0.15 ms | 0.03 ms |
| Aura, `scene_msaa` 8 | 0.19-0.22 ms | 0.02 ms |

The game's own shaders for the body (skin, cloth) are heavier than those of the test, so the outline costs a bit more in the game. Only the last two steps of section 2 depend on the screen size. `aura_glow_test cost <body>` measures it again. Video memory: about 11 MB, and 1 MB more per view and player.

## 6. Tests

- `aura_glow_test` (249 checks): the device's state is the same after it; a wall hides it; two players keep their own outlines; MSAA 0-8 in both formats; three frame rates give the same height of the flames; Reset; colours. With `picture` it draws a body file to a BMP, with settings for pose, camera, background, colour and movement.
- `evolved_aura_test`: `EvolvedGlowPlayer` on made-up units (who has it, place, camera, both views, one read of the file per start), the parser, and that no colour of the flames changes the lightning.
- **Not tested offline:** the two calls and the two detours in the running game, and the size of the box in all moves. The smoke is full up to 163 units to each side of the hips and gone at 210. Measured in the first frame of the stance, 40 of the 41 evolved bodies stay inside the 163 (Zhang Jiao 155, Pang Tong 147, all others below 120). Lu Bu reaches 172: his longest spike has the bright edge but no flames. In attacks more parts can reach the border. If an officer or a raised arm needs more room, the smoke fades out near the border of the box and is not cut.

**To check in the game:** log `aura_glow: energy flames ready`, `aura_glow: the first flames are drawn` and `evolved_aura: player 1, officer 10: energy flames 9FD8FF, strength 100`. Then: stand, run, attack; a horse; Musou; behind a wall; camera close to the back; the menu switch 0-3; split screen; a second battle in the same session. If a player should have the flames and 600 pictures go by without them, the log has `aura_glow: no flames in 600 pictures: ...` with the number of draws that were found: 0 means that the body was not recognised, or that it was not drawn.

## 7. History

**The shape, 2026-12-25.** The plume over the head was about a fifth higher and the feet had less, against the official pictures, which spread to the sides and along the ground. To go back, in `aura_glow.hlsl` (now / before): `kRise` 92 / 130, `kLife` 0.46 / 0.52, `kPush` 380 / 330, `kFeetPush` 260 / 0, `kFeetFuel` 0.7 / 0, `kFeetRise` 0.45 / 0.

The first try (2026-12-25, removed) used effect 249, the glowing front of a projectile, in slot type 11. The author saw "lines of light" and no cloud around the body. Facts from it that may be useful again [high]:

- World up is +y. An effect that is attached to a slot only gets a place, not axes (`FUN_005778D0` writes object+0x70); the axes are object+0x40.
- In the class word of `efffix.bin`, bit 2 tilts an effect with the ground at its start (`FUN_0058DEB0`), and bit 3 is the tint of the stage. No bit turns an effect to the camera.
- When all instances of an effect are in use, the game takes one that is in use, from number 0 on.
