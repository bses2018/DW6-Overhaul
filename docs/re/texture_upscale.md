# Texture upscale: inventory, memory budget, delivery and run order

Goal: upscale every texture that gains from it, starting with the PS2-port art (select ring, loading banners, weapon cards, narration art). The upscaler is Real-ESRGAN ncnn-vulkan (`external/realesrgan`). Everything on the CPU side is built and was checked on a handful of textures. Nothing was run on the GPU, and the full export has not been done. Confidence is marked **[high]**, **[med]** or **[low]**. "Measured" means counted from the files; "assumed" means estimated.

Tools:
- `tools/upscale/upscale.py`: containers, manifest, budget, orchestration. Stdlib only.
- `tools/upscale/dw6tex.cpp`, built as `build/x86/Release/dw6tex.exe`: every per-pixel step.
- Generated tables: `extracted/upscale/budget.md`, from `upscale.py inventory`.

## 1. Inventory (measured)

Sources:
- `extracted/pc`: the stock archive, by path.
- `DW6 PC\mods`: the installed PS2 port. Read only; `mods\ps2\X` counts as archive path X.

Every G1T bank is found by its magic, including the banks inside `ui/*.lzp`, `effect/effg1t.bin` and `action/item/item.bin2`. A texture is accepted only if its span equals the 8-byte header plus its mip chain. All 7,489 stock textures pass this check.

| | textures | banks | unique (CRC32 of level 0) | stored size, with mips |
|---|---:|---:|---:|---:|
| stock | 7,489 | 614 | 3,592 | 1,233.9 MB (917.9 MB unique) |
| PS2 port, textures not identical to stock | 151 | — | 149 | 36.6 MB |

**Formats:**

| format | count |
|---|---:|
| DXT5 | 7,310 |
| DXT1 | 151 |
| RGBA8 | 97 |
| DXT3 | 82 |

- **DXT3:** all 82 are terrain blend-weight maps in `stage/ground` (pure R/G/B splats).
- **RGBA8:** UI only: text atlases, minimaps and the 256² narration portraits.
- **Sizes:** 8 to 2048 texels. Most are 256 (3,602) and 512 (1,642); 96 are 2048.

The exe's format table (0x70E2F0) is indexed by the G1T format byte (`FUN_00628A10` stores it at +0x1E): 0x01 → 21 = `D3DFMT_A8R8G8B8`, 0x06 DXT1, 0x07 DXT3, 0x08 DXT5. The fill streams file bytes straight into the locked level, so **G1T 0x01 is stored B,G,R,A**, not R,G,B,A as `ui.md` and `g1t_dump.py` assume.

Decoded as B,G,R,A, the `ui/chara` portraits get natural skin and sepia frames. Read as R,G,B,A, every kingdom's portrait is blue. The repo tools are self-consistent as long as they only copy stock colours, but anything that brings in new colours into an RGBA8 bank (for example the GDI name rows in `battle_banners.py`) should be checked. The upscale pipeline names the format `rgba8` in keys and passes `bgra8` to dw6tex.

The second header dword varies: 0x00211000 (6,454 textures), 0x00011000, 0x00111000, 0x00211111 and 0x00211010. The pipeline copies all 8 header bytes verbatim and only rewrites the size and mip nibbles.

Unique textures per category (`budget.md` has the same table with 2x and 4x sizes):

| category | contents | textures | unique | MB 1x | input MP | rec. scale LAA / no LAA | model |
|---|---|---:|---:|---:|---:|---|---|
| stage_obj | `stage/obj/SNN-Model.g1t` | 5,862 | 2,136 | 187.6 | 147.2 | 2 / 2 | x4plus |
| stage_ground | `stage/ground/stageNN*.g1t` | 414 | 358 | 313.8 | 246.9 | 2 / 2 (blend maps 1) | x4plus |
| stage_env | clouds, sun, moon, flare | 13 | 13 | 10.3 | 10.8 | 2 / 2 | x4plus |
| briefing | `stage/briefing` | 201 | 107 | 19.1 | 20.1 | 2 / 2 | x4plus |
| officer | `action/unit` P*, N* | 126 | 126 | 62.0 | 48.8 | 4 / 2 | x4plus |
| generic | `action/unit` G* | 36 | 36 | 24.0 | 18.9 | 2 / 2 | x4plus |
| crowd | `action/unit` S* | 38 | 38 | 12.7 | 10.0 | 2 / 1 | x4plus |
| mount_siege | `action/unit` H*, B*, A* | 40 | 40 | 8.8 | 6.9 | 2 / 2 | x4plus |
| weapon | `action/weapon` | 126 | 115 | 8.6 | 6.8 | 4 / 2 | x4plus |
| item | `item.bin2` | 18 | 17 | 0.7 | 0.6 | 2 / 2 | x4plus |
| effect | `effg1t.bin` | 123 | 123 | 9.4 | 9.9 | 4 / 2 (79 detailed sprites; 44 soft glows stay stock, `upscale.py effects`) | x4plus |
| ui_menu | `ui/*.lzp` menus and HUD | 267 | 265 | 148.3 | 152.4 | 2 / 1 | x4plus-anime |
| ui_font | `ascii.lzp`, `name_e.lzp` | 7 | 7 | 3.2 | 3.4 | 2 / 1 | x4plus-anime |
| ui_portrait | `ui/chara`, `ui/narration` | 123 | 123 | 61.5 | 56.4 | 2 / 1 | x4plus |
| ui_banner | `ui/battle` | 72 | 70 | 31.0 | 57.7 | 2 / 1 | x4plus |
| ui_minimap | `ui/minimap` | 23 | 23 | 16.7 | 4.4 | 2 / 1 | x4plus-anime |
| port | PS2 port, new textures | 151 | 149 | 36.5 | 37.7 | as their category | |

## 2. Memory

### 2.1 How the game holds a texture [high]

**Creation.** G1T textures are created by `FUN_00628A10`.
- At 0x628B57 it calls `IDirect3DDevice9::CreateTexture` through `[vtbl+0x5C]` with the arguments `(w, h, levels, usage 0, format, pool 1 = D3DPOOL_MANAGED, ppTex, NULL)`.
- The pool is the `push 0x1` at 0x628B17. The format comes from the table at 0x70E2F0.

**Filling.** `FUN_00628B70` fills each level.
- It calls `LockRect` (`[vtbl+0x4C]`, slot 19) with `(level, &rect, NULL, 0)`.
- The level's bytes are read from the loader stream straight into the locked memory, in one read when the pitch equals the packed row size and row by row otherwise.
- It then calls `UnlockRect`.

The other MANAGED creation site, 0x6297FC, is a generic path. 0x6298DB creates `D3DPOOL_DEFAULT` render targets (usage 1/2).

**What this costs:**
- MANAGED means the runtime keeps a system-memory copy of every texture inside the 32-bit address space, plus the VRAM copy.
- The entry's file buffer is also resident while the bank loads. Whether the loader frees it afterwards was not traced **[med]**.

### 2.2 Worst-case battle (measured banks, assumed unit counts)

Largest stage bank:
- Stock: `S..-Model.g1t` at 31.5 MB.
- PS2 maps: S28 at 21.7 MB.

Battle composition:
- **Terrain:** the largest `stageNN.g1t` + `stageNNfar.g1t` (12.0 MB).
- **Units** [assumed]: 16 officers with one costume bank each, 6 generic officers, 12 soldier banks, 4 horse/siege banks and 22 weapons.
- **Always loaded:** all effects, all items, `station_e` (the global UI pack) + `ascii`, and one minimap.

Totals:

| | MB |
|---|---:|
| 1x (stock) | 97.5 |
| 2x everywhere | 390 |
| 4x everywhere | 1,560 |
| recommended mix with LAA (table in §1) | 526 |
| recommended mix without LAA | 292 |

The working set in battle is about 540 MB today (measured). The LAA bit is now set (2026-12-13), so the user space is 4 GB.

| delivery | added persistent VA | load peak | with LAA (primary) | without LAA |
|---|---:|---:|---|---|
| (b) bigger G1T through `mods\`, 2x everywhere | +293 MB | +126 MB | fits (~0.9 GB) | fits |
| (b), 4x everywhere | +1,463 MB | +504 MB | fits (~2.4 GB) | no |
| (b), recommended mix | +429 MB | +126 MB | fits (~1.1 GB) | fits, tight |
| (a) replacement hook, `D3DPOOL_DEFAULT` | ~0 **[assumed]** | 2 × largest DDS (≤ 64 MB) | fits | fits |

How the (b) rows are derived:
- Persistent VA = (s² − 1) × the resident bytes, for the larger MANAGED copies.
- Load peak = s² × the largest bank, for the loader buffer.
- Fit thresholds: 3.0 GB of the 4 GB, and 1.4 GB of the 2 GB. The rest is left for fragmentation and the runtime/driver.
- The 540 MB baseline is working set. Committed plus reserved VA is larger, probably 0.8–1 GB **[assumed]**. So without LAA, (b) is tight even at 2x.

VRAM, with (a) or (b) alike:

| | MB |
|---|---:|
| stock | 97.5 |
| recommended mix (2x + officers/weapons 4x) | 624 |
| 4x everywhere | ~1.6 GB |

None of these is a constraint on the user's RTX 4090 (24 GB).

### 2.3 Recommended scales

With the replacement hook (a):
- The address space stays flat, so the "LAA" column of the §1 table applies with or without the bit.
- The "no LAA" column is the fallback if DEFAULT-pool textures turn out to cost address space on the user's driver (§3.3, measure).

**Rationale per group:**
- **2x for world textures.** That is 2048 for the stage atlases, which already hold 1024s.
- **4x for officers and weapons.** They are small (256–1024) and seen up close.
- **2x for UI.** At 4K the 720p-authored UI is magnified 3x, so a 2x texture is still slightly magnified and 4x would be minified. Power-of-two sizes are kept.

**Kept at 1x:**
- **Effects:** soft additive sprites. A GAN adds noise and a filter adds nothing.
- **Terrain blend-weight maps** (DXT3): splat weights carry no detail.

**Plain Lanczos, not the model:**
- Textures of 16 texels or less (ramps, LUTs).
- Anything whose mean colour looks like a normal map (flagged at export).

## 3. Delivery

### 3.1 Why not the loose-file window [high]

`loose_files.cpp` serves a file no bigger than the original slot in place. A bigger one is appended past the BIN end, below `kVirtualLimit` = 0xFFFFF800 (0x7FFFF800 before 2026-12-24).

The latest log (`DW6 PC\dw6overhaul.log`, 163 overrides) ends its last virtual file at 0x782E9A30. That leaves **125.1 MB**. One stage bank at 2x is already 126 MB.

Bigger G1Ts also break the UI. The sprite descriptors carry the texture's w/h and address it in texels (`ui.md`, `story_select.md`), so a 2x UI bank would show the wrong quarter.

So the archive route is limited to same-size replacements. That covers the PS2-art hooks (§5), and `import --deliver g1t` at `--scale 1`, which re-encodes from a supersampled source.

### 3.2 Recommended: a D3D9 texture-replacement hook in the DLL (a) [design; built 2026-12-13 (§3.5), first run in game 2026-12-14 (§3.6)]

This is the standard texture-injection approach: hash a texture when the game fills it, and substitute a replacement at bind time.

**1. Hooks.** Hook the texture vtable from a dummy texture made in `HookDevice`: `IDirect3DTexture9::LockRect` (slot 19), `UnlockRect` (20) and `Release` (2), with `hooks::DetourVtable`. `SetTexture` (device slot 65) is already hooked in `d3d9_hooks.cpp`. No game code is patched.
- Alternative: hook the fill function 0x628B70 itself, where the G1T header is in hand. It takes its header pointer in `eax`, so it needs a naked thunk; the vtable route avoids that.

**2. Remembering the lock.** In `LockRect(level 0, pRect NULL)`, remember `(texture, pBits, Pitch)`. Use `GetLevelDesc(0)` to keep only textures that are:
- `D3DPOOL_MANAGED`, so `pBits` is the readable system-memory copy;
- DXT1/3/5 or 32-bit RGBA;
- of a size and format that occur in the replacement index (a set built at startup from the file names).

**3. Hashing.** In `UnlockRect(level 0)`, before calling the original:
- Compute CRC32 (IEEE, the zlib polynomial) over the level-0 bytes row by row: rows = ⌈h/4⌉ for DXT and h for RGBA, row length = the packed size, stepping by `Pitch`. These are exactly the bytes stored in the G1T, so the key equals the offline one.
- Key: `"%08x_%s_%ux%u"` (crc, dxt1|dxt3|dxt5|rgba8, w, h). The format name comes from the D3D format; A8R8G8B8 (G1T 0x01) is `rgba8`.
- The fill (0x628B70 up to its `UnlockRect` at 0x628CDD) does no per-pixel transform, so the locked bytes are the file bytes.
- Create the replacement in the original's `desc.Format` and copy the DDS payload verbatim. The importer writes 32-bit replacements as A8R8G8B8 (bytes B,G,R,A, the same as the file), so no swizzle is needed.
- Mip skipping: `FUN_00628880` can drop the top mip levels before creation; the fill then skips their bytes, apparently under a texture-quality setting **[med]**. D3D level 0 is then G1T level 1 or 2, and its CRC differs. `import` therefore writes `out/textures/aliases.txt` (`<key of G1T level 1/2>\t<key>`), and the hook looks keys up there as well.
- If `mods\textures\<key>.dds` exists, load it now, during the loading screen:
  1. read the file;
  2. `CreateTexture(D3DPOOL_SYSTEMMEM)` with the DDS format and mips, and copy the levels in;
  3. `CreateTexture(D3DPOOL_DEFAULT, usage 0)` and `UpdateTexture`;
  4. release the staging copy.
- Then store `original → replacement` in a map under an SRW lock.

**4. Substituting.**
- `SetTexture(stage, tex)`: if `tex` is in the map, pass the replacement. This is after `prompts::OnSetTexture` and `debug::OnSetTexture`, which keep seeing the original.
  - UVs stay right because sprites and meshes address normalized coordinates computed from the G1T's own w/h.
  - Sampler state is untouched. The AF override applies.
- `Release` returning 0 on an original: drop the entry and release the replacement, so an address reused by a new texture is never mapped to a stale replacement. Clear the entry again on any new level-0 lock of that pointer.

**5. Reset.** `Hook_Reset`, before `o_Reset`: DEFAULT-pool replacements must be released or `Reset` fails. Keep `original → key`, and reload all live keys after `Reset` succeeds. Resets happen only on mode changes.

**6. Setting.** `texture_replace` (Quality, 0/1, default 0) in `kFields` and appended to `DW6OV_Settings`, plus a log line per replacement. A setting off means no texture hooks at all.

**7. ScanMods.** `ScanMods` must skip `mods\textures\`, like `movie/` and `ps2/`. Otherwise it logs "does not match any LINKDATA path" for thousands of files.

**Costs:**
- **Hashing:** a hashed texture costs one CRC pass over its level 0. A stage bank (~30 MB) takes about 30 ms with a slicing-by-8 table, only on loading screens. Textures of a size and format with no replacement are not hashed.
- **Address space:** the replacement lives in VRAM only (DEFAULT pool). The stock texture stays as it is today. The persistent address-space cost is ~0 **[assumed]**; the transient cost is the DDS read plus the staging copy.

**Why (a):**
- It works for PS2-map virtual files too.
- It is independent of the 2 GB BIN window.
- Engine metadata keeps the stock sizes.
- Dropping DDS files in or out needs no rebuild of any archive.

### 3.3 Open points for the hook

1. **[med] DEFAULT-pool address space.** Some 32-bit D3D9 user-mode drivers do reserve address space for DEFAULT-pool textures. Measure private bytes and virtual size (Process Explorer) with and without replacements. If they do cost VA, use the "no LAA" scale column, or drop the originals' system copies. That last option is not possible for MANAGED textures without changing the pool the game asks for.
2. **[med] Point sampling in UI.** If some UI quads sample with POINT filtering, a 2x texture is minified with aliasing at 1080p. The AF hook only upgrades LINEAR. Check in game.
3. **[low] Re-locked textures.** A texture the game locks again later is re-hashed and re-mapped. As built (§3.5), a writable re-lock drops the replacement, so a re-fill with the same bytes costs one CRC pass plus a new DDS read and upload.

### 3.4 Not chosen: (b) a second virtual window or per-entry file handles

`loose_files` could keep a second window above the BIN, or serve big overrides through their own handles. That needs reads above 0x7FFFFFFF to work: the game passes the offset to `SetFilePointer` as a signed `LONG` (map_extension.md §5.1).

Even then, every upscaled bank would cost s² in MANAGED system copies plus the loader buffer (table §2.2), and UI banks could not grow at all. That makes (b) strictly worse than (a) for this purpose.

### 3.5 Implementation (2026-12-13) [built and host-tested; first in-game run 2026-12-14, see §3.6]

**Files:**
- `src/gfx/texture_replace.cpp/.h`: the hooks.
- `src/gfx/texture_replace_core.h`: key pack/format/parse, CRC32 (slicing-by-8), level sizes, DDS parser, `aliases.txt` parser. Pure code, shared with the host test `tests/texture_replace_test.cpp`.
- Wired from `d3d9_hooks.cpp`: `HookDevice`, `SetTexture`, `Present` and `Reset`. The CreateDevice log line now also prints the behaviour flags (0x4 = `D3DCREATE_MULTITHREADED`).
- `loose_files.cpp`: `ScanMods` skips `mods\textures\`.

**Settings** (`[Quality]`, appended to `DW6OV_Settings` after the bloom/HDR fields, ini only):

| key | values |
|---|---|
| `texture_replace` | 0 (default) or 1. Read when the device is created: 0 means no index scan, no texture hooks and one branch in `SetTexture`. While the game runs, setting it to 0 through `DW6OV_SetSetting` shows the stock textures again, and 1 brings the replacements back (an A/B switch; no menu is wired). Turning it on mid-session does nothing until a restart. |
| `texture_replace_log` | 0: the 30-second summary only. 1: also each key's first hit or miss. 2: also hashes every eligible texture whatever its size. Use 2 to discover keys: the miss lines name textures a file could be made for. |

**Flow as built:**
- **Index.** On the first device, `mods\textures\` is scanned recursively (names only; subfolders are allowed). Names that are not `<crc>_<fmt>_<w>x<h>.dds` are logged and ignored.
  - Every `aliases.txt` found is read; that is the only file read at start-up. An alias whose target is not installed is counted and dropped.
  - Log line: `texreplace: index N textures + A aliases (...) ... ms`.
  - An empty index (and log < 2) installs no hooks.
- **Hooks.** `LockRect` (19), `UnlockRect` (20) and `Release` (2), taken from a 1×1 MANAGED dummy texture created through the game's device (ReShade's proxy when it is installed).
  - ReShade does not wrap textures, so these are d3d9.dll's own functions, and the game's textures share them.
  - `texreplace: IDirect3DTexture9::LockRect at … in <module>` names the module that was hooked.
- **LockRect**, level 0, not `D3DLOCK_READONLY`, on a MANAGED DXT1/3/5 or A8R8G8B8 texture. MANAGED here includes pool 6, which MANAGED textures report under the HDR add-on's D3D9Ex device (the same check as `prompt_glyphs.cpp`):
  - Any existing mapping for that pointer is dropped, because the contents are about to change. This also covers a reused address and a re-filled texture.
  - `(bits, pitch)` are kept only for a full lock (`pRect` NULL) of a size and format that occur in the index (any size with log 2).
  - After 3 misses a pointer is not hashed again until it is released, so a texture the game re-fills every frame costs nothing.
  - The button-prompt atlas (`prompt_glyphs.cpp`) is painted through partial writable locks, so a replacement for it is dropped and the stock atlas with the painted glyphs stays. A replacement would hide the glyphs.
- **UnlockRect**, level 0: CRC over ⌈h/4⌉ or h rows of the packed row size, stepping by `Pitch`, before the original call. A hit stores `original → pending`. No device call is made here.
- **Device work on the render thread only.** This deviates from §3.2 step 3, which loads in `UnlockRect`. The thread that fills textures was not traced, and creating plus `UpdateTexture` from a loader thread is unsafe on a device without `D3DCREATE_MULTITHREADED`.
  - A pending entry is built at its first `SetTexture`.
  - It can also be built earlier, from `Present`: up to 4 ms per frame, and only while no fill is in progress. A loading screen that loads on a worker thread therefore uploads ahead.
  - Build steps: read the DDS; check that its format equals the original's; copy the levels into a SYSTEMMEM texture; create a DEFAULT texture (usage 0); `UpdateTexture`; release the staging copy.
  - Transient memory is one DDS file plus its staging copy.
  - `texreplace: first texture hashed on thread X (render thread Y)` shows which case applies.
- **SetTexture.** The replacement is passed down after `prompts::` and `debug::OnSetTexture`, which keep seeing the original, so the texture dump still writes stock textures.
- **Release.** When `Release` returns 0 on an original, its entry is dropped. The replacement is released on the render thread: directly, or at the next `Present` if the last release came from another thread. While bound, the device's internal reference keeps it alive.
- **Reset.** Before `o_Reset` every replacement is released, and its entry goes back to pending (failed entries too, in case the failure came from a lost device). Each is rebuilt at its next bind. §3.2 reloads all keys after `Reset`; rebuilding lazily gives the same result for bound textures and skips unbound ones. A new device drops all entries.
- **Thread safety.**
  - One SRW lock guards the maps, and no D3D call is made while it is held: the `Release` hook takes it, and our own staging and replacement textures pass through that hook.
  - Atomic counters give lock-free early-outs in `Release`, `UnlockRect` and `SetTexture`.
  - A thread-local flag makes the hooks ignore our own staging locks.
- **Failures.** An unreadable or malformed DDS, a format mismatch (for example an A8B8G8R8 DDS for an A8R8G8B8 texture) or a failed upload is logged, and the stock texture stays. The texture is retried only after a re-fill or a Reset.
- **Blank files** (added 2026-12-14, §3.6). A DDS whose level 0 is all zero bytes is a failed upscale, not art. It is logged (`level 0 is all zero bytes (a failed upscale, rebuild it)`, first 32), counted as failed and as blank, and the stock texture stays. The scan stops at the first non-zero 8 bytes, so a good file costs almost nothing.
- **Summary.** Every 30 s while counts change: `texreplace: hashed H (hits, misses), loaded, failed (blank), released, mapped (pending), MB live`. "MB live" is the DDS payload held in DEFAULT-pool textures, which is the VRAM added.

**Host test** (`cmake --build build/x86 --config Release --target texture_replace_test`, then `build\x86\Release\texture_replace_test.exe`). Run 2026-12-13; everything passed:
- **CRC32 = zlib.** Checked with the check value, a 1,000-byte buffer against Python's `zlib.crc32`, every alignment and split, and a padded pitch.
- **Keys.** The key string equals `key_of`; malformed names (bgra8, a missing size, a non-hex CRC, an extension) are rejected.
- **DDS.** dw6tex's header for DXT1/3/5 and A8R8G8B8 is accepted; A8B8G8R8, DX10 and truncated chains are rejected; a mip count of 0 is read as 1, and too many mips are clamped.
- **aliases.txt.** CRLF, comments and malformed lines are handled.
- **Real data:**
  - `--level0 <key>.bin…`: 7 stock level-0 extracts (dxt1, dxt3, dxt5 and rgba8; raw and LZP2 banks). The CRC through a padded pitch equals the manifest key.
  - `--dds` and `--aliases`: a stand-in `item` import of 4 textures (512×256 DXT5, 7 mips, 8 aliases), made with `OUT` redirected to a scratch folder. Everything parses. One of the 4, `815eb3bf_dxt5_256x128`, is also one of the level-0 extracts, so name and CRC agree end to end.

**In-game test plan** (main session):
1. **Functional, with stand-ins (CPU only):**

   ```
   python -I tools/upscale/upscale.py export --cat weapon
   python -I tools/upscale/upscale.py standin --cat weapon
   python -I tools/upscale/upscale.py import --cat weapon --up up_standin
   ```

   Copy `extracted/upscale/out/textures/*` (with `aliases.txt`) to `DW6 PC\mods\textures\`. Set `texture_replace=1` and `texture_replace_log=1`, then start a battle.

   Expected log:
   - the index line;
   - `LockRect … in <module>`: record which module it is. Expected is `SysWOW64\d3d9.dll`, but either module works with an inline detour;
   - `active`;
   - `hit` lines for weapon keys;
   - a summary with loaded close to hits and failed 0.

   Check that the weapons look right (alpha and specular, nothing black or garbled), and that the HUD and other textures are unchanged. Afterwards **delete the stand-in DDS files from `out/textures`**, so they are never taken for real upscales.
2. **Mip skipping:** set texture quality below HIGH in the game options and repeat. Hits should then come through the alias keys (log 1 shows `hit <alias key> -> <file>`).
3. **Reset:** change the resolution or window mode in the options. Expect `released N replacements before Reset`, and the textures come back on the next bind.
4. **Address space** (§3.3 point 1): use Process Explorer with the Private Bytes, Virtual Size and GPU Dedicated Bytes columns. Use the same battle, at the same spot, after the loading screen and again 2 minutes in, in three runs:
   - `texture_replace=0`;
   - `texture_replace=1` with an empty `mods\textures`, which should equal the first run;
   - `texture_replace=1` with the full set.

   Expected: Private Bytes and Virtual Size within a few MB of the first run, and GPU dedicated memory up by about the "MB live" figure. If Virtual Size grows by about "MB live", the driver maps DEFAULT-pool textures into the process; then use the "no LAA" scale column.
5. **Hitches:** read the first-hash thread line and the CreateDevice behaviour flags.
   - If textures are filled on the render thread, every replacement is built at its first bind, which could make the first battle frame long. Compare the time from the end of the loading screen to the first frame with the setting on and off.
   - If that is a problem, the fix is to build in `UnlockRect` when it runs on the render thread.
6. **UI point sampling** (§3.3 point 2): check menus with 2x UI replacements at 1080p.

### 3.6 First in-game run (2026-12-14): black main menu, bad data, not the hook [high]

**Symptom.** With `texture_replace=1` the main menu drew black except one character icon. The log of the 01:52 run showed the index (3,615 DDS + 5,760 aliases), the hooks on `system32\d3d9.dll`, and `hashed 270 (hits 228, misses 42), loaded 228, failed 0`. So the replacements loaded and were bound.

**Cause.** 287 of the installed DDS are `ui_menu` textures. All 270 that went through Real-ESRGAN are broken:
- The `ui_menu` GPU step (23:17, `extracted/upscale/jobs/full_run.log`, lines 91 to 11754) logged `vkQueueSubmit failed -4` / `vkWaitForFences failed -4` (VK_ERROR_DEVICE_LOST) from its first image, in both the RGB and the alpha pass.
- realesrgan-ncnn-vulkan still exited normally and wrote black PNGs. 270 images took 18 s, against about 100 s expected from the other categories.
- `import` encoded them without complaint (`287 job(s), 0 failed`).
- Result: 258 files have a level 0 of zero bytes (opaque black DXT1, transparent black DXT5/A8R8G8B8). Most of the other 12 are garbage (box-filtered against stock: 1 to 11 dB RGB).
- 44 of the 228 menu hits were blank: 24 of title_e's 25 tiles, 18 station_e and 2 staff_eUK textures.
- The 17 `ui_menu` textures in `plain` (filter only) are fine, and so are all other categories (below).

**The hook path is not implicated.** It was read end to end: SYSTEMMEM staging filled by `LockRect`, a DEFAULT texture with the full chain, `UpdateTexture`, and a pointer swap in `SetTexture`. Every other category's files match their stock textures. This is inferred statically and still needs the in-game check below.

**Audit of the install** (`upscale.py check --dir "DW6 PC\mods\textures"`, CPU only, results in `jobs/check_install_2026-12-14.csv`):
- Method: each DDS level 0, box-filtered to the stock size, against the stock level 0. RGB is weighted by stock alpha.
- Good files (3,345): RGB PSNR min 14.8 dB (p1 19.1, median 28.9), alpha min 18.8 dB. The low end is stage_ground and the white fonts, whose zeroed RGB under alpha 0 bleeds into the box filter.
- The 270 `ui_menu` model outputs: median 6.1 dB RGB.
- Thresholds: 12 dB RGB and 12 dB alpha. They reject 267 of the 270 and none of the good files. The other 3 (`020ea601`, `29322783`, `010c4f77`) pass the numbers but came from the same dead run.
- The list of all 270 is `jobs/ui_menu_failed_gpu_2026-12-13.txt`. The audit CSV was taken with the thresholds at 0, so its `rejected` column only marks the 258 blank files; go by the PSNR columns. The 01:52 log is kept as `jobs/dw6overhaul_texreplace_run_2026-12-14_0152.log`.

**Guards added:**
- **DLL** (`texture_replace.cpp` `Load`, `texrep::AllZero`): a blank level 0 is logged and ignored, and the stock texture stays (§3.5 Failures). Covered by `texture_replace_test`; `texture_replace_test --dds <files>` also flags blank files.
- **GPU script** (`gpu-script` → `run_gpu.ps1`): `Run-Model` stops the script on any `vk… failed` / `failed -N` line, a non-zero exit, or fewer outputs than inputs. Its message tells you to delete the `up` folder and rerun.
- **dw6tex `check`** and **`upscale.py check`**: the audit above.
- **`import`**: runs the same check on everything it built and deletes the rejected DDS before writing `aliases.txt`. Keys go to `jobs/import_check_rejected.txt`.

**Fix for the data.**
1. Interim: delete the 270 files in `jobs/ui_menu_failed_gpu_2026-12-13.txt` from `DW6 PC\mods\textures` (and `out\textures`). Their aliases resolve to nothing and are dropped at start-up.
2. Rebuild, with the game closed (GPU):
   - delete `work\ui_menu\up` and `up_alpha` if they exist;
   - `powershell -ExecutionPolicy Bypass -File extracted\upscale\run_gpu.ps1 -Only ui_menu -Tile 256`;
   - `python -I tools/upscale/upscale.py import --cat ui_menu` (it now checks its output);
   - `python -I tools/upscale/upscale.py check --cat ui_menu`;
   - copy `out\textures\*` to `mods\textures`.

## 4. Pipeline

### 4.1 Real-ESRGAN models

- **realesrgan-x4plus** for everything painted or rendered: world textures, characters, portraits, banners, PS2 art. It is trained on degraded natural images (blur, noise, JPEG), which matches 2008 DXT art and the PS2's 4-bit/8-bit palettised pictures.
- **realesrgan-x4plus-anime** for flat-colour UI: menus, fonts, minimaps, and every alpha channel sent through the model. It keeps clean edges and does not invent texture in flat areas.
- **realesr-animevideov3** (x2/x3/x4) is faster but made for video frames. Not used.

**Scale handling.** Always run at x4, then downsample in dw6tex to the target with Lanczos-3. For 2x that halves the model output: supersampling, which hides the model's tile seams and hallucinated noise.

**Tiling.**
- `-t 0` (automatic) suits a 24 GB GPU. Use `-t 256` if a 2048 input runs out of memory.
- `-j 2:2:2`.
- `-g` picks the GPU. The machine also exposes a "Trigger 6 External Graphics" adapter, so check the device name that the first run prints.

### 4.2 Alpha

Real-ESRGAN processes RGB only. Alpha is split off at export (`in_alpha/<key>.png`, grey as RGB). The alpha class is recorded in `alpha.json`.

**Two meanings of alpha:**
- **Coverage:** UI, and DXT1 1-bit. RGB under alpha 0 is invisible, so it is bled from neighbours before the model (no dark fringe). Filtering is premultiplied.
- **Data:** weapon and unit specular masks (`g1t_write.py` docstring), terrain blend heights, and the rest. RGB is left as is and filtered straight.
- A sample check found that treating terrain alpha (0..68) as coverage blacked out texels. That is why only UI and DXT1 are coverage.

**Routing:**
- UI categories send alpha through x4plus-anime.
- Other categories resample the stock alpha with Lanczos.

**Alpha modes in dw6tex:**

| mode | applies to | handling |
|---|---|---|
| `punch` | DXT1 | threshold at 128 after every resample and mip. Transparent texels use index 3 of a 3-colour block. Opaque DXT1 blocks never use 3-colour mode; a solid block uses index 0 only, which decodes the same in either mode. |
| `binary` | 0/255 only | premultiplied filter, then re-threshold |
| `smooth` | UI coverage | kept as is |
| `spec` | data | straight filtering |

### 4.3 dw6tex (C++, built by CMake: `cmake --build build/x86 --config Release --target dw6tex`)

Built with `/W4`, no warnings, 32-bit, `/LARGEADDRESSAWARE`. It uses only the Windows SDK: WIC (`windowscodecs`) for PNG.

| Area | What it does |
|---|---|
| BC1 encoder | Principal axis by power iteration, seeded from the largest covariance column. A fixed (1,1,1) seed is orthogonal to red↔blue and collapsed the terrain blend maps: 30 dB → 56 dB after the fix. Then range fit, an inset variant, and up to 3 least-squares refinements of the endpoints. |
| BC3 alpha | 8-value and 6-value modes, keeping the better one |
| BC2 alpha | 4-bit |
| Decoders | Same integer rounding as `g1t_dump.py` |
| Resampler | Streaming separable resampler (Lanczos-3, Mitchell, Catmull-Rom, box). Kernel widened on downscale, premultiplied or straight. Memory is about taps × width; an 8192² input fits. |
| Wrap padding | `--pad N`, for tiling categories, cropped off after upscaling |
| Mips | 2×2 box |
| Output | DDS (DXT1/3/5, A8R8G8B8 or A8B8G8R8) or raw level data |
| Batch mode | Tab-separated job lists |

### 4.4 upscale.py commands

| command | does |
|---|---|
| `inventory` | `manifest.json`, `inventory.csv`, `budget.md`. About 9 s; reads headers, LZP2-unwraps the UI banks and CRCs level 0. |
| `verify` | Checks on a handful of textures (§6) |
| `export --cat C[,C] [--limit N] \| --all \| --bench` | Unique textures → `work/<cat>/in` (RGB, bled when coverage, wrap-padded for stage categories), `in_alpha`, `plain` (Lanczos-only ones), `alpha.json`. `--bench` = 2 textures each of 256/512/1024 for calibration. |
| `gpu-script` | `extracted/upscale/run_gpu.ps1`: one timed Real-ESRGAN call per category (`-Only`, `-Bench`, `-Gpu`, `-Tile`), times appended to `work/gpu_times.csv`. Never run by the tools. Stops on a Vulkan error line, a non-zero exit or missing outputs (§3.6). |
| `check [--cat C] [--dir D] [--min-rgb DB] [--min-a DB]` | Read-only audit of built DDS (default `out/textures`) against stock: level 0 box-filtered to the stock size, PSNR with RGB weighted by stock alpha; reject below 12/12 dB or blank. Per-category table; `jobs/check.csv`, `jobs/check_rejected.txt` (§3.6). |
| `standin --cat C` | Lanczos x4 in place of the GPU, into `up_standin`, for a CPU-only dry run |
| `import --cat C [--up up] [--deliver dds\|g1t] [--scale S]` | Crop the padding, downsample to the target, rebuild mips (stock count + log2 s), encode in the stock format. Writes `out/textures/<key>.dds` (hook) or, with `g1t`, rebuilt banks (LZP2-wrapped like the original) under `out/g1t/<mods path>`. `dds` mode then checks every DDS it built (as `check`) and deletes the rejected ones (§3.6), and updates `out/textures/aliases.txt` (mip-skip keys, §3.2). g1t refuses UI at scale ≠ 1 unless `--force`; its bank writer is covered by `verify` at scale 1, but `import --deliver g1t` itself was not run. |
| `ps2art export` / `ps2art build [--standin]` | §5 |

## 5. PS2-port art first

Each piece already has a `--src` hook in `tools/ui`. The pipeline produces exactly the files those hooks read, at the **stock** sizes. So this part needs no DLL hook, costs no extra memory, and goes through `mods\` as today.

`ps2art export` writes the PS2 sources to `extracted/upscale/ps2art/orig` and the model inputs to `in` and `in_alpha`. After the GPU step, `ps2art build` writes the hook inputs to `ps2art/src/`:

| art | PS2 source | hook input | geometry |
|---|---|---|---|
| select ring (main-menu story wheel), rows 18–23 | entry 1439, 512² renders | `stsel/rowRR_1024.png` for `stsel_art.py --src` | `stsel_art`'s own bbox/offset fit, then the x4 output scaled to 1137² (2 × 1.11 × 512) and placed on a 1024² transparent canvas |
| loading banners, battles 25–29 | entry 22, 512×384 | `battle/btlNN_art.png` (1280×720, used as is) for `battle_banners.py build --src` | rows `CROP_Y`..+288 of the x4 picture → 1280×720 |
| weapon cards, 6 officers × 3 | entry 24, 128×88 | `cards/cCC_vV_256x168.png` for `weapon_cards.py --src` | top 84/88 of the x4 picture → 256×168 |
| Musou narration art | entry 1437, 256² | `narration/nCC_512x512.png` for `weapon_cards.py --narration --src` | x4 → 512². The `--src` option was added to `build_narration` for this. |

**Station banners** (`station_banners.py`, "Legend of …") are rendered GDI text with no PS2 source, so they are not upscaled. Re-render them larger instead if their bank is ever upscaled through the hook.

**Tested** with stand-in Lanczos sources:
- `weapon_cards.py --narration --chars 20 --src …`: 3 s.
- `weapon_cards.py --chars 20 --src …`: 23 s, 0 bytes changed outside the card cells.
- The stand-in select-ring figure lands where the stock bicubic build puts it (visual check).

`stsel_art`/`battle_banners` were not run: their pure-Python DXT encoders take minutes.

## 6. Verification (run 2026-12-13, `upscale.py verify`, all passed)

**Container round trip.** Parse → rebuild is byte-exact for every bank tried:
- `W093_Bachou0.g1t`
- `P10_Chouun_A.g1t`
- `ascii.lzp`
- `stsel_e.lzp` (37 textures)
- `mm00.lzp`
- `item.bin2` (18 embedded banks)

The LZP2 recompress → decompress round trip is identical. The compressor does not reproduce the stock LZP2 bytes; the game only needs a valid stream.

**CRC parity.** dw6tex's CRC equals `zlib.crc32` on every sample, so offline and in-DLL keys agree.

**DXT re-encode of stock textures** (decode → encode → decode, against the stock decode):

| texture | RGB PSNR | alpha | identical blocks | regenerated mips vs stock mips |
|---|---:|---:|---:|---:|
| `dictionary_e[6]` DXT1 1024×256 | 46.6 dB | — | 67 % | — |
| `stage00far[2]` DXT1 128² | exact | — | 100 % | 31 dB |
| `stage00[12]` DXT3 512² (blend map) | 56.3 dB | exact | 88 % | 26 dB |
| `N17_Kyocho_A[1]` DXT5 256×512 | 45.7 dB | 64.7 dB | 18 % | 41 dB |
| `S00-Model[1]` DXT5 512² | 70.8 dB | 60.9 dB | 95 % | 36 dB |
| `staff_eUK[21]` DXT5 512² | 63.0 dB | 58.2 dB | 91 % | — |
| `F000_Flag0[0]` DXT5 256² | 52.3 dB | 64.7 dB | 64 % | 32 dB |
| `ranking_e[0]` RGBA8 | exact | exact | — | — |

The lower mip PSNRs show that the stock mips were made with a different filter, not an error.

**DXT1 1-bit alpha.**
- None of the 141 unique stock and port DXT1 textures uses it: all decode opaque. So the punch-through path matters only for new content.
- It is tested synthetically instead: `staff_eUK[18]` (DXT5, 81 % transparent) encoded as DXT1 `punch`.

| scale | texels | mask mismatches | RGB of opaque texels |
|---|---|---:|---:|
| 1x | 256² | 0 | 50.1 dB |
| 2x, full mips | 512² | 0 | 44.6 dB |

**G1T delivery** (`write_banks`, scale 1, `F000_Flag0`): the rebuilt bank parses, has the stock size (87,420 bytes), and holds exactly the re-encoded data.

**Encoder against the repo's Python encoder** (`g1t_write.py`), 64×64 DXT5 crop: both 43.98 dB RGB, alpha exact. That is the same quality at C++ speed.

**Export/import identity path** (wrap pad 8 → crop, no scaling): equals the plain re-encode (46.65 / 99 / 45.66 dB). Padding introduces no offset.

**Stand-in x4 → 2x DDS** (`F000_Flag0`): 512², 8 mips, DXT5, 349,648 bytes, correct header.

**Sample export and import** (2 textures each of weapon, ui_menu, stage_ground, ui_portrait, stage_obj, with a Lanczos stand-in): all built. The decoded 2x terrain matches the stock texture.

## 7. Run order (next session; steps 3+ use the GPU)

1. Build the tool, if it is not built yet:

   ```
   cmake --build build/x86 --config Release --target dw6tex
   ```

2. Inventory and checks, CPU only (seconds):

   ```
   python -I tools/upscale/upscale.py inventory
   python -I tools/upscale/upscale.py verify
   ```

3. Calibrate (about a minute of GPU):

   ```
   python -I tools/upscale/upscale.py export --bench
   python -I tools/upscale/upscale.py gpu-script
   powershell -ExecutionPolicy Bypass -File extracted\upscale\run_gpu.ps1 -Bench
   ```

   Read `extracted/upscale/work/gpu_times.csv` (input MP / seconds per model), set `THROUGHPUT` in `upscale.py`, and re-run `inventory` for real time estimates.

   Also confirm that `work\bench\up_*` holds `<key>.png` with the input names. The importer relies on folder mode keeping the names.

4. PS2 art:

   ```
   python -I tools/upscale/upscale.py ps2art export
   powershell -ExecutionPolicy Bypass -File extracted\upscale\run_gpu.ps1 -Only ps2art
   python -I tools/upscale/upscale.py ps2art build
   ```

   Then run the four printed `tools/ui` commands with `--src extracted/upscale/ps2art/src/…`. Try each with `--out <scratch>` first and compare the previews. Install the resulting `mods\ui\…` files as before.

   **Then re-run `upscale.py inventory`.** The rebuilt port banks have new bytes and therefore new keys; the manifest reads the installed `DW6 PC\mods`.

5. Per category, in this order: officer, weapon, ui_portrait, ui_banner, ui_menu, ui_font, ui_minimap, stage_obj, stage_ground, generic, crowd, mount_siege, stage_env, briefing, item. For each category C:

   ```
   python -I tools/upscale/upscale.py export --cat C
   powershell -ExecutionPolicy Bypass -File extracted\upscale\run_gpu.ps1 -Only C
   python -I tools/upscale/upscale.py import --cat C
   ```

   Then delete `extracted/upscale/work/C/up*` (the x4 PNGs are 16× the pixels). Check a few decoded DDS against the stock texture.

6. The replacement hook (§3.2) is built behind `texture_replace` (default 0; §3.5). Copy `extracted/upscale/out/textures/*` (the `.dds` files and `aliases.txt`) to `DW6 PC\mods\textures\`, set `texture_replace=1`, and follow the §3.5 test plan: function, Reset, address space and VRAM.

**GPU time** (from `budget.md`; throughput **assumed**: x4plus 0.25–1.5 and x4plus-anime 1.0–4.0 input MP/s on the RTX 4090, to be replaced by step 3):

| category | input MP (incl. alpha via model) | minutes |
|---|---:|---:|
| stage_obj | 170.3 | 2–11 |
| stage_ground | 183.5 | 2–12 |
| ui_menu | 246.5 | 1–4 |
| ui_portrait | 128.6 | 1–5 |
| ui_banner | 78.2 | 1–5 |
| officer | 48.8 | 1–3 |
| the rest | < 21 each | < 1 each |
| **total** | **948** | **8–46** |

Add CPU time for PNG I/O. x4 output is about 15,200 MP, about 30 GB of PNGs if everything is kept at once. That is why the run order goes category by category and deletes as it goes. The PS2 art is 35 small pictures: seconds.

## 8. Decisions for the user

1. **Delivery (a), the DLL replacement hook (§3.2).** Needed for anything beyond same-size. Built in `gfx/texture_replace.cpp` (§3.5), default off, untested until it runs in game.
2. **Scales.** The defaults are the §1 "LAA" column: world 2x, officers and weapons 4x, UI 2x, effects and blend maps 1x. Raise stage_obj to 4x only if VRAM and disk allow: 3 GB of VRAM for all banks, 504 MB for the worst battle.
3. **LAA.** Already set. With the hook it matters only if §3.3 point 1 shows DEFAULT-pool textures costing address space.

## 9. The Renbu aura (`[Quality] renbu_aura`, 2026-12-14) [high for the code and data, in-game look unverified]

User report: "the Renbu aura looks tacky ... a high-quality upscale or remove it". Setting: 0 off, 1 stock, 2 enhanced (default). In the ini, the native overlay (Gameplay) and the ReShade page (Gameplay).

### 9.1 What draws it

- **Spawn.** `FUN_00576c50` runs every frame for each unit and walks the `.data` table at 0x756CE4, `{u32 slot type, predicate}[6]`. A true predicate opens an attached-effect slot of that type (`FUN_00574310`, 150 slots of 0x30 at manager+4, one per type and actor). Rows 0 and 1 are the aura:
  - type 4, `FUN_005794b0`: player (`actor+0xE8 & 3`) and Renbu level (`actor+0x11D`) 1 or 2;
  - type 5, `FUN_00579540`: player and Renbu level 3.
- **Update.** `FUN_00576920` calls a per-type table built on its stack (types 4/5 at 0x576950/0x576958). `FUN_00579440` (type 4) keeps effect 139 on actor frame 1 and effect 140 on frames 0x1F, 0x20, 0xB and 0xC (`FUN_00577df0`, frame table 0x756D14, scales 0x756D28); `FUN_005794e0` (type 5) does the same with 135 and 136. Both return the level test again; on false the game closes the slot with `FUN_00574140`, which stops the instances.
- **Textures.** In the G1FX sprite blocks (`a0 00 00 00 | 00 00 07 00 | 0 | 0 | u32 1 | u32 0x40 | u16 blend | u16 shape | u16 texture | ...`), the texture word is the one the emitter setup copies to `[obj+0xF0]` (`FUN_00636f50` and siblings); the word before it indexes the static shape table 0x6E5F68, not a texture. Over all 291 records the texture word spans 0..98, consistent with the 123 textures of `effg1t.bin`.
  - 139/140 (levels 1-2): two layers each, texture **64 = `6115c22d_dxt5_512x256`**, colour bytes `be ff f0 80/60`, sizes 70/60 and 50/40.
  - 135/136 (level 3): the same two layers (alpha `c8`/`80`, larger) plus texture **69 = `ce0e4ce0_dxt5_256x256`** (lightning arcs).
  - Texture 64 is also used by effects 42-45, 61, 62, 66, 67, 77, 78, 89, 100, 137, 165, 169, 170, 253, 254 and 260. Enhanced changes those too.
- **Not part of the setting:** the Renbu gauge (HUD), the level-up/level-down bursts (slot types 0x23/0x24 from `FUN_0057c920`, effects 133/134 and a sound), and the weapon glow variant at level 3 (`FUN_0058cce0`, weapons_hits_effects.md 7.1).

### 9.2 Off (`src/game/renbu_aura.cpp`)

The two predicate pointers in the table (0x756CE8, 0x756CF0) and the two update immediates (0x576954, 0x57695C) point at DLL wrappers. They are `__fastcall` with a dummy edx, which matches the game's `__thiscall`, one argument and `ret 4`. While `renbu_aura` is 0 they return false: no aura slot opens, and an open one is closed by the game's own path on the next frame. Otherwise they call the stock function. Signatures are checked (the table, the immediates and the four prologues). Log: `renbu aura: hooked`.

### 9.3 Enhanced (`upscale.py aura`, `texture_replace.cpp`)

- **Texture.** Texture 64 is a soft glow (detail 4.05), so the model pass leaves it stock. Its RGB is grey and a function of alpha. `upscale.py aura` (CPU only, about 25 s):
  1. bilateral filter at 1x to remove DXT5 alpha block noise;
  2. Catmull-Rom x4;
  3. unsharp mask with sigma = one stock texel, amount 1.5;
  4. RGB from the stock alpha-to-grey curve;
  5. DXT5 at 2048x1024 with 12 mips, written to `extracted/upscale/out/renbu_aura/6115c22d_dxt5_512x256.dds`.

  `check` against stock: RGB 35.2 dB, alpha 41.2 dB. `texture_replace_test --dds` passes. Previews (decoded from the DDS, additive over a dark and a grey background, stock on the left) are in `extracted/upscale/verify/renbu_aura/`.
- **Texture 69 (lightning)** is a detailed sprite. The general pipeline already upscaled it into `mods\textures` (`texture_replace=1`); the aura setting does not touch it.
- **Delivery.** `mods\renbu_aura\<key>.dds` is a second, gated folder of the replacement hook:
  - it is always indexed, and served only while `renbu_aura == 2`, whatever `texture_replace` says (live: 1 shows stock again);
  - with `texture_replace=0`, only that folder is indexed, so the hooks hash only 512x256 DXT5 textures;
  - if the hook was not installed at device creation, `OnPresent` installs it when the setting changes. The texture is hashed when `effg1t` is filled, so Enhanced shows from the next battle load;
  - a missing file means no index entry and the stock texture;
  - `ScanMods` skips `mods\renbu_aura\`.

### 9.4 What to check in game

1. Default (2) with `texture_replace=0`. Expect in the log: `renbu aura: hooked`, `texreplace: index 0 textures (texture_replace off ...) ... + 1 renbu_aura`, `active`, and in a battle `hashed N (hits 1 ...), loaded 1`. Build a combo to Renbu level 1 and 3: the wisps should be crisper, with the same shape and colour.
2. Switch to 1 mid-battle: stock wisps at once. Switch to 0: the aura disappears within a frame and the gauge stays. Raise the level again: no aura. Switch back to 1: it reappears.
3. Level 3 with 0: no lightning around the body either (it belongs to effects 135/136).
4. Shimmer: at 1080p the 4x texture is minified. If it sparkles, the effect sampler ignores mips; rebuild at 2x (`AURA_SCALE = 2`).

## Large portraits of the select screen at 4x

The select screen draws a portrait of 680 x 512 texels at 1.2 times its size on a screen of 1280 x 720 (0x5A8A2A to 0x5A8AAC, scale at 0x725404). At 3840 x 2160 that is 2448 x 1843 pixels, so the 2x sheets are stretched 1.8 times. `tools/upscale/select_portraits.py` writes textures 2 to 9 of `charasel_e.lzp` at 8192 x 4096 (32 MB each, 256 MB of video memory instead of 64).

- Stock officers: from the x4 pictures of the first run in `work/ui_menu`, no new GPU work.
- Added officers: their portraits were drawn 3 times larger than the source (Meng Huo 1.54), so the tool goes back to that size and sends it through Real-ESRGAN (a few seconds).
- **For players (2026-12-26):** `dw6manager portraits --game <folder>` does this for the added officers that are installed, on the player's own graphics card. It needs the two programs of the local texture run (`dw6tex.exe`, a separate download of ours, and `realesrgan-ncnn-vulkan` with its models) and says where to get the one that is missing; without it the portraits stay at 2x. Each portrait goes through once: the record remembers its checksum, and a portrait keeps its size when another officer is added. A ready-made download is no way: the pictures come from the player's Warriors Orochi 3, Empires and Dynasty Warriors 8, and a file is named by a sheet with up to six portraits, so it would fit only one choice of officers. Tested offline with a stand-in for Real-ESRGAN. The launcher has no button for it yet.
- Textures 2 to 7 (the game's own officers) at 4x are only on the author's PC: `tools/manifest.tsv`, and so the texture pack made by it, has them at 2x. They are made from the PC game like the rest of it, so the next version of the pack can hold them (six files of 32 MB).
- **The other pictures of an officer: see the next section.** `portraits` makes both.
- **Run it last after every new officer's kit.** `tools/newchars/art.py` only stretches a new portrait into the 4x sheet. From a sheet that holds finished officers too, take only the new cells: a second pass changes the others without a gain.
- The faces in the strip (texture 33, 43) stay at 2x: about one texel for each pixel at 4K.
- Not measured yet: how long the select screen takes to load them, and the address space while one is read (32 MB for the file and 32 MB for the copy).

## The officer's picture on the loading screen and after a battle (2026-12-26)

Both screens draw the first 720 x 720 texels of texture 0 of the player's menu pack (`chara<nn>.lzp`; sprite 0x713840, from `FUN_005AB390` and `FUN_0060A850`), 720 lines high on a screen of 720, for both players. The page in the station (`FUN_005FC750`) uses the same place. At 3840 x 2160 that is 2160 pixels from the 1440 of the 2x page, for every officer.

**Why the added officers looked soft.** Their 2x page was found and used (`texreplace: hit`), but `tools/newchars/art.py` draws a face of 296 x 384 into it, four times as large, with a plain filter. The 41 of the game went through Real-ESRGAN. Meng Huo's pack, his gauntlets' and the six packs with PS2 weapons (officers 20, 22, 23, 27, 30, 40, also their narration pictures) had no 2x page at all.

**`tools/upscale/officer_pictures.py`** puts it right: a stretched picture goes back to the size of its source, through `realesrgan-x4plus` (the model of the stock portraits; the anime one gives eyes and lips drawn outlines) and into the page again; a page without a 2x version goes through as a whole. The faces beside messages of officers 42 to 50 (`station_e.lzp` textures 30 and 42, stretched 1.92 times) get the same. A picture must not go through twice, and the file does not show whether it did.

| Place | Before | Now |
|---|---|---|
| Loading screen, after a battle, station page, players 1 and 2 | soft for ten added officers and six with PS2 weapons | like the stock officers |
| Face beside a message | a little soft for 42-50 | sharp |
| Narration pictures of the six | 1x | 2x |
| Select screen, large portrait | 4x (section above) | the same |
| Select screen strips, icons, name plates, result list | drawn at about their own size, or from a larger picture | not touched |

**In the installer** (`Mods.sharpen_pictures`): after an install with added officers or moveset sets, when `dw6tex.exe` and Real-ESRGAN are there, or by `dw6manager portraits`. Each officer's own pictures go through once and are kept in `mods_built/<id>/sharp` with the checksum of what they were made from. The shared sheets are put together from these, so it does not matter which of the ten are installed, and nobody goes through again when another one comes or goes. A new build of the officer makes new ones. The release has neither of the two programs, so without them the pictures stay as they were. Tried on 2026-12-26 with a copy of the PC game, Jiang Wei and Da Qiao, from the player's games to the finished sheets; the subsets are in `tests/installer_test.py`.

**A texture pack can carry them:** the page of a menu pack does not depend on who else is installed, so its checksum is the same for everybody with the same games and the texture pack (the name plate is drawn from the 2x letters, and comes out a little different without them). When a pack has a picture that a converter draws too, the pack's stays (`Mods.in_pack`); one made by Real-ESRGAN on the player's computer goes before both. The faces and the large portraits cannot be in a pack: their sheets are different for every choice of officers.
