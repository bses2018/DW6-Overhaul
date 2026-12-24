# SM5MOD audio (`src/audio/`): what it does, what it hooks, and whether DW6 Overhaul should adopt it

Scope: a static read of SM5MOD (`ext_sm5mod/repo`, MIT). Nothing in it was built or run.
- Read: `src/audio/*.c|h` (8,167 lines), its install order in `src/main.c:495-520`, the EN addresses in `src/addr/profiles/profile_en.c:530-598`, and the hook helpers in `src/core/sm5_hook.c`.
- Compared against our `src/game/loose_files.cpp`, `voice_bank.cpp`, `ps2content.cpp` and `docs/re/voices.md`.
- The bytes were checked against `DW6 Test\DW6_WIN.exe.pre-laa.bak` (TimeDateStamp 0x48B40000), the same file `sm5mod_review.md` used.
- The byte checks were one-off scripts (not kept), run with `python -I`.

**Headline.**
- **All 47 audio byte signatures in the EN profile match our stock exe.** Count: 11 BGM, 11 voice, 5 SE HAL and 20 combat-mix, which includes the 2 `.rdata` constants.
- The 3 rewritten call sites are also `E8` calls to the expected targets: 0x59C83A/0x59C8A6 → 0x4026A0 and 0x50DECF → 0x575CD0.
- **No game import and no COM vtable is hooked.**
  - The exe has no static `dsound` import (its imports are d3d9, d3dx9_36, DINPUT8, KERNEL32, USER32, GDI32, SHELL32, ole32, OLEAUT32, WINMM).
  - The game's KSL middleware gets DirectSound at run time: `dsound.dll` and `DirectSoundEnumerateA` appear as strings at file offsets 0x323180/0x32318C, and the exe imports `CoCreateInstance`.
  - SM5MOD loads its own copies of ole32/avrt/dsound for **its own** output (`audio_out.c:71-91`, `:741`). It does not touch the game's.
  - Everything else is an inline detour on KSL / CBGMManager / CVoiceManager / CSEManager functions. The game's DirectSound device is presumably still created but gets no BGM, voice or SE buffers [inferred]. Stock movie audio is not touched by `src/audio`.

---

## 1. What each part does for the player

| Module | Plain-words effect | Game problem it addresses |
|---|---|---|
| `audio_out.c` (no game hooks) | Its own sound output: a WASAPI shared-mode float32 render thread at the device's mix rate, with a DirectSound8 fallback (`:543-726`, `:739-860`). There are four buses: movie, BGM, voice and SE. A soft-knee limiter with a −0.5 dBFS ceiling stops clipping (`:445-468`). The output reconnects when the device is lost, e.g. headphones unplugged (`:666-670`, `:718-720`). | The 2008 DirectSound path. On Vista+ DirectSound is software-mixed into the shared engine anyway [general knowledge], so the gains are limiter, resampling and hot-swap, not a "new API". It is only the backend for the three modules below. |
| `audio_bgm.c` | Takes over battle and menu music (`:1-14`). Loops are gapless and sample-exact. Track changes crossfade (default 200 ms, `:38`). Music resumes at the exact sample after an in-battle cutscene (`:1076-1165`), and the BGM spooler is never paused for file IO (`:1297-1301`). Loose `bgm_overrides\bgmNN.{flac,wav,opus,ogg,mp3,m4a,mka}` files replace tracks (`:305-320`). There is an optional extra voice-ducking dB (default 0, `:40`). | Stock stop-then-start track changes, an approximate resume position, and a fixed 40-track pack. It decodes KOVS from the g1l itself (`:216-282`, up to 128 tracks). |
| `audio_voice.c` | Voices play on 2-8 slots (default 6) instead of 2 (`:47-62`). Officer shouts no longer cut each other off. Slot 0 stays reserved for dialogue and narration (`:11-13`). 3D voices get constant-power panning plus a "behind" low-pass (`:748-796`). There are loose `voice_overrides\voiceNNNN.*` files and a 6 MB decoded-clip cache. | The stock 2-channel voice manager (`FUN_0059f340` picks one of two channels). |
| `audio_sfx_hal.c` | Replaces the KslSeDriver's per-voice DirectSound buffers with its own mixer: 228 voices, HRTF binaural (Woodworth ITD + Brown-Duda ILD, per its comment `:59-60`) or speaker panning, and a Schroeder "battlefield reverb", 8% wet by default (`:47`, `:478-595`). It plays the PCM/IMA-ADPCM data the game has already loaded into memory (`:1376-1420`). There are loose `sfx_overrides\seNNNN.*` / `bankBB_progPP.*` files. | DirectSound3D lost hardware 3D after XP, so stock 3D sound effects are plain pans [inferred]. The reverb is an addition, not a fix. |
| `audio_combat_mix.c` | A "Battle SFX profile": 0 = vanilla, 1 = PS3 Empires, **2 = PS2 Special (default, `:150`)**. Profiles 1/2 swap SFX banks 3/5/10 for the console versions from `audio_sfx.portpak` (`:464-545`). They also (per its comments `:5-13` and the C at `:439-701`): raise the master cap 0.78→1.00 and drop BGM 0.563→0.398 (−3 dB relative); apply per-category dB gains (guard +6 dB and melee −3 dB on PS2); play the player's own melee hits in 2D; skip the random −3 dB dip on hit and guard sounds; dedupe hit sounds within 2 frames; promote guard sounds within 600 units to 2D. | The PC mix is "different from the console". Hits are quiet or 3D-attenuated next to the player, and crowds of hits clip. |
| `audio_volume.c` (no hooks) | Reads the in-game SE/BGM/Voice sliders (0-15) at `[0x75C600]+0xA8/0xAC/0xB0`, the master cap and the battle ducking floats (`[0x75C5A0]+0x648` dialogue 0.63, `+0x64C` pause 0.5, `sm5_offsets.h:163-165`). Their mixers follow the game's own sliders and ducking; there is **no new ducking by default**. | — |

---

## 2. Hook sites (EN profile; all MATCH our exe)

"Detour" = `sm5_hook_install_detour`: JMP + NOPs over the first N bytes, and the stolen bytes go into a trampoline (`sm5_hook.c:432-470`). "Replace" = the stub never calls the trampoline, so the stock body no longer runs.

**BGM** (`audio_bgm.c:1393-1428`; all replaced except the two noted):

| VA | Bytes | Stock function (their name) | Hook |
|---|---|---|---|
| 0x59B700 | `6A FF 68 ????` (7) | CBGMManager::LoadLink | detour; calls the original, then indexes the g1l |
| 0x59B870 | `57 8B F8 8B 47 04` | Release | detour; stops its decks, then runs the original |
| 0x59B8E0 | `83 EC 34 53 55` | Tick (request → play, restart) | replace |
| 0x59BC50 / 0x59BCD0 | `53 55 8B 6F 04` / `83 EC 08 53 55` | StopAndReset / WaitIdle | replace |
| 0x59BD70 / 0x59BE60 | `83 EC 64 53 55 56` / `51 8B 46 40 85 C0` | Suspend / Resume for movie | replace |
| 0x59BEE0 | `81 EC 98 00 00 00` | PauseSpoolerForFileIO | replace (`xor eax,eax; ret 4`) |
| 0x621990 / 0x621690 | `53 55 56 8B F0 57` / `53 8B 5C 24 0C 57` | KslStrDriver GetStatus / SetMasterVolume | filtered: theirs only for the BGM driver |
| 0x59B310 | `53 8B 5C 24 08` | ApplyBusGainMultipliers (ducking) | detour; calls the original, then mirrors the ducking |
| 0x59B79E (read only) | `68 CC 20 72 00` → `".\bgm\BGMLink.g1l"` | the g1l path push | they **read** this immediate to find the pack (`:284-303`) |

**Voice** (`audio_voice.c:1725-1808`): 0x59E8E0 LoadBank (detour, original runs) and 0x59EBA0 ReleaseBank (detour) keep the stock code. These are replaced: 0x59EC50 UpdateSlots, 0x59EFE0 StopSlot, 0x59F040 StopAll, 0x59F0B0 SetMasterVol, 0x59F160 CancelAsync, 0x59F370 SubmitStream, 0x59F4E0 Play2D, 0x59F540 Play3D. 0x61B420 (KslImsPlayer status) is filtered. Play2D/Play3D also check that the operand `[0x75C5B0]` = CVoiceManager* (`:1740-1741`; `8B 35 B0 C5 75 00` MATCH).

**SE HAL** (`audio_sfx_hal.c:1853-1881`, all-or-nothing prologue check):
- Replaced: 0x61ED60 CommitVoiceParams (`55 8B EC 83 E4 F8`), 0x61C200 CommitAndFlush (`51 56 8B F0 57`), 0x61EDF0 UpdateVoiceStates (`53 8B 5C 24 08 56`) and 0x61C420 StopBankVoices (`53 8A 5C 24 0C 56`).
- Detoured: 0x61BB50 ReleaseBuffers (`51 53 33 DB 39 5F 0C`).
- Called: 0x61ECD0 (ReleaseVoice).

**Combat mix** (`audio_combat_mix.c:1047-1199`):

| VA | Stock bytes | Stock role | Patch |
|---|---|---|---|
| 0x59C83A, 0x59C8A6 | `E8` → 0x4026A0 | Sound_LoadBankRange: header / data loads of LINKDATA entry 2 | call retargeted. Their stub loads VID 3500-3525 from their **portpak shadow archive** instead (`:495-545`) |
| 0x7264D8 (.rdata) | `00000080C2F5E83F` (0.78) | master cap | written in place = 1.0. **6 readers**, by address all in audio code (0x59B34B-0x59B462, 0x59E654-0x59E6D8) [inferred, not disassembled] |
| 0x724860 (.rdata) | `C520103F` (0.563f) | BGM base volume | written in place = 0.398 (−8 dB absolute, −3 dB against stock). **32 readers.** I disassembled 6: 5 are stores into CBGMManager's pending request, volume at `+0x28` and track id at `+0x24` (= their `SM5_OFF_BGM_PEND_VOL`/`_ID`, `sm5_offsets.h:176-177`). 0x609AC2 is a different pattern. The other 26 are [unverified] |
| 0x50DECF | `E8` → 0x575CD0 | EmitHit → PlayActorHitSE | call retargeted: player-on-enemy hits → 0x5999D0 PlayHitSE (2D) |
| 0x59CCC0 | `3D 3E 05 00 00` | Get3DDistanceLimits | detour: raises min_dist for hits / guards / props |
| 0x599A0A, 0x59988E | `8B 0D 80 AB 75 00 74 54` | `mov ecx,[LCG]; je` around the random −3 dB dip | replaced by a branch with the same exits (0x599A12/0x599A66, 0x599896/0x5998EA) |
| 0x59C290, 0x59C490 | `83 EC 30 53 8B 5C 24 38` / `83 EC 50 55 8B 6C 24 58` | CSEManager PlaySE 2D / 3D | detours that scale `f_volume` per SE category; 3D guard → 2D |
| 0x6176F9 | `85 C0 7E 0B 33 C0` | lin→mB: `if (mb > 0) return 0` (the 0 dB cap) | NOP ×6, so gains above 1.0 give **positive mB**. Through stock DirectSound (SE HAL off) `SetVolume` > 0 is out of range [unverified what the driver then does] |
| 0x59CB90 (+ jge 0x59B20C, 0x59B2C3) | `8B 54 24 04 83 EC 0C`, `7D 74`, `7D 10` | ResolveSeIdToPortSlot | only when content registers extra SE ids |
| 0x574BF4 … 0x59E42A | caps `0xF4/0xF5`, tables `[x*4+0x712440]` | Action-SE table (245 dwords) | only with registered extra actions. Note: the table is dword-indexed (`8B 1C 85`), while our `story_end.md:81` calls 0x712440 a "u16 list" [check] |

**Outside `src/audio`, same subject.** `content_scenario.c` patches exactly our own sites, with the same purpose:
- `va_bgm_ext_sites` = 0x59B79D, 0x59B7C6, 0x59B7D8, 0x59B7EF, 0x59B813, 0x59B8F2, 0x59BE68, 0x4322AE, 0x43339C and 0x43340E (`profile_en.c:1340-1343`, `content_scenario.c:2120-2129`) = our B-BGMPATH1/2, B-BGMHDR1-3, B-BGMMAX, B-BGMRESUME, B-BGMNONE1/2 and B-BGMPARK (ps2content.cpp:698-711).
- `va_voice_limits` includes 0x59F385, 0x59F2D8, 0x59F359 and 0x59ECA7 (`profile_en.c:1336-1339`) = our `voice_bank.cpp:43-46` bounds. They also patch 0x59E160, 0x59E200, 0x5E6B1F, 0x52899F and 0x5461B6, which voices.md:149-152 lists as "leave" or "optional".

So two teams independently found the same BGM and voice extension points. This is part of their content port, not of the mixer.

---

## 3. Overlap with our code

| SM5MOD part | Same bytes as ours? | Our patch inside a function they replace? | Would it break our feature? |
|---|---|---|---|
| BGM LoadLink detour (0x59B700, 7 B) | No. Our path/header patches are at 0x59B79D-0x59B817, inside the body, and the original still runs | — | **No.** They take the g1l path from the push immediate at 0x59B79E, i.e. our `.\mods\bgm\BGMLink.g1l` (ps2content.cpp:826, :2520-2546), and index up to 128 tracks. Our KOVS loop field (+8, `tools/bgm/g1l.py:6`) is the field they read (`audio_bgm.c:266-273`) |
| BGM Tick / Resume replace | No (detour bytes 0x59B8E0-E4, 0x59BE60-65) | **Yes:** B-BGMMAX 0x59B8F2 and C-BGMRESTART 0x59BABE are in Tick (0x59B8E0-0x59BBBF by CC padding); B-BGMRESUME 0x59BE68 is in Resume (to 0x59BEDF) | **No, but ours becomes dead code.** Their bounds come from the live g1l count (`:914`, `:1138`), so tracks 40-42 play. Their tick never restarts a stopped stream, so the C-BGMRESTART behaviour is moot. K-EVENTBGM (0x540196) and B-BGMPARK/NONE are outside, unaffected |
| Voice replace (UpdateSlots, SubmitStream, Play2D/3D …) | No | **Yes:** 0x59ECA9 (in UpdateSlots) and 0x59F386 (in SubmitStream). 0x59F2DA/0x59F35B are in FUN_0059f2d0/0x59f340, which they don't hook, but their replaced SubmitStream presumably no longer calls them [callers unverified] | The bound itself still works: theirs is `voice_id < index count` (`audio_voice.c:1200`, `:1247`), read from the game-loaded voiceidx (our loose one). **The clip data does not work.** See below |
| **Voice clip reads (I/O bypass)** | — | — | **Yes, this breaks our voices.** `open_archive_handles` (`audio_voice.c:485-536`) opens LINKDATA_UK.BIN with its own `CreateFileA`. `load_and_decode_voice` (`:594-648`) then reads at `entry.offset + clip offset` with `sm5_io_pread_exact` (`sm5_io.c:55-76`, plain `ReadFile`). That bypasses our exe-IAT hooks (loose_files.cpp:346-361), the same class of problem as FastLoad F2 in `sm5mod_review.md:87`. **(a) Stock English ids 0-4015:** correct, because our bank keeps those clips byte-for-byte at the same offsets (voices.md:101). **(b) PS2 ids 4016-4940:** offsets lie past the real BIN end (grown in place, voices.md:114). `ReadFile` returns 0 bytes, the read fails, and the clip is **silent**. **(c) Japanese bank:** JP clips sit at JP offsets inside a BIN slot that holds the English voice.bin, so the decoder gets English bytes. Expect **silence or garbage** [which one is unverified]. A port must read clips through our override layer (e.g. the game's own handle via ReadFile on a BIN handle, or our `FindOverride`) |
| SE HAL | No | No (we don't touch KslSeDriver) | No. Bank PCM is read from game memory, so a bank replaced by a loose file would still be heard |
| Combat mix | No | No (we patch no SE code) | No byte conflict. But A-H1 bank swaps need **their** VFS (VIDs ≥ 3500 in a 4096-slot shadow archive, `vfs_portpak.c`). For us they would be virtual files (`RegisterVirtualFile`) at about 32 MiB of address space left (voices.md:115) |
| `audio_out` | — | — | No hooks. Our movies (movies.cpp) keep the game's own movie audio; their movie bus is used only by their video module |

General: as packaged, both mods load as `dinput8.dll` (their README:46-50, `proxy/dinput8.c`). Their `launcher/sm5launch.c:210-399` can also inject `sm5mod.dll` into a suspended game process, so running both together is technically possible. That combination would hit the voice break above, plus the same-byte content patches. Not tested. The rest of this section is about porting their code into ours.

---

## 4. Dependencies

- **`sm5codecs.dll`.** About 8 MB of statically linked FFmpeg, built from `codecs/codecs_ffmpeg.c` against `third_party/ffmpeg32` (Makefile:23-31). BGM and voice hard-fail without it (`audio_bgm.c:1373`, `audio_voice.c:1720`). The SE HAL needs it only for loose overrides; the game's ADPCM/PCM is decoded in C (`audio_sfx_hal.c:598-668`). Our release already carries a GPL FFmpeg (`bin\ffmpeg.exe`). Bundling a static libav* DLL brings LGPL/GPL obligations of its own [license config unverified]. A port could decode KOVS with stb_vorbis instead (KOVS = Ogg with an XOR-256 header, `audio_bgm.c:9`).
- **`host64/`.** DLSS/DLAA only (`dlss_host64.cpp:1-5`); no audio.
- **Game data from other releases.** Only combat-mix profiles 1/2 need it: `audio_sfx.portpak`, built by `tools/port_assets/build_common_audio_sfx.py` from **PS3 Empires CHT** and **PS2 Special CHT** files (`common_constants.py:21-25`). Without the pack, profile 2 falls back to 1, and then to "engine mix only". The cap/BGM rewrite (A-H2) and the hit/guard changes **still install by default** (`audio_combat_mix.c:1009-1130`). Our PS2 ISO is not the CHT *Special* release, so whether its banks 3/5/10 have the same layout is [unverified]. Their 43-track BGM (`build_common_bgm.py`) comes from PS3 ATRAC3plus; ours comes from the PS2.
- Everything else is plain Win32 (ole32, avrt and dsound are loaded lazily).

---

## 5. Recommendation

| Item | Verdict | Effort / risk | Verify in game |
|---|---|---|---|
| **Voice slots 2 → 6** (`audio_voice.c`) | **Adopt later, rewritten.** It is the most player-visible gain (shouts stop cutting each other off). It cannot be dropped in as is: clip I/O must go through our loose-file layer, or PS2 and JP voices go silent | About 1,900 lines C + 11 asm stubs, plus a decoder (FFmpeg DLL or stb_vorbis) and the mixer below. **High**: it replaces 8 game functions and writes CVoiceManager slot fields by offset (`sm5_offsets.h:193+`) | PS2 ids ≥ 4016 and the JP bank audible; Musou narration (slot 0) not interrupted; dialogue BGM ducking intact; Gallery voice test |
| **WASAPI mixer + limiter** (`audio_out.c`) | Only as the backend of the voice port | About 1,300 lines, low risk alone (no hooks). It runs a second audio stream next to the game's DirectSound | Device unplug/replug; exclusive-mode apps; latency against the subtitles |
| **BGM takeover** (`audio_bgm.c`) | **Adopt later (low priority).** It works with our 43-stream pack as is (reads our path and KOVS loop field). The gains are crossfade, exact resume after cutscenes and no IO pause | About 1,500 lines + 11 stubs + decoder. Medium. Makes our B-BGMMAX/RESUME/C-BGMRESTART dead code (keep them for the "off" case) | Tracks 40-42; cutscene resume point; event BGM (K-EVENTBGM); battle-end fade; menu → battle switch |
| **Console mix balance** (A-H2: master 0.78→1.0, BGM 0.563→0.398) | **Try first, behind an ini switch, default off.** Their own name is `SyncPs3MixBalance` (`audio_combat_mix.c:130`, `:295-296`), so the numbers are PS3 Empires-derived. That it matches the PS2 mix is [unverified]. Installs for any profile > 0 | Tiny: two 4/8-byte values, but **not in place**. 0x724860 has 32 readers (draw_distance.md:322 rule), so redirect the disp32s or scale in the BGM request path. The master-cap readers look audio-only [inferred], so an in-place write is defensible there | A/B against PS2 footage: music under dialogue, slider 15 not clipping |
| **Hit/guard tweaks** (skip the −3 dB random dip, player hits 2D, guard near-2D, hit dedup) | **Adopt later, individually, default off.** Plausibly "PS2-like", but that claim is theirs; we have not checked it on PS2 | Small (5 sites). The rand-dip branches are 8-byte replaces with known exits. **Do not** take the 0x6176F9 cap NOP without a mixer of our own: above-unity gains on stock DirectSound are [unverified] | Hit loudness next to the player; no clipping in big crowds |
| **SE HAL (HRTF + reverb)** | **Skip.** A remaster flavour (reverb, binaural), not a fidelity fix. It is the biggest replace (4 of 5 hooks replace the stock code) | About 1,900 lines, high | — |
| **PS2/PS3 SFX bank swap** (A-H1) | **Skip for now.** Needs CHT Special/Empires data and their VFS | — | — |

Porting note: every stub is GCC `__asm__` Intel syntax (36 across the four hooked modules). Ours are MSVC `__declspec(naked)`, so each one is a transcription, not a copy. The glue (`sm5_hook`, `sm5_io`, `sm5_param`, `sm5_va`) would be replaced by our hooks, config and addr code. Their loose `*_overrides` folders are not needed: we have `mods\`.

**What I could not verify statically:** the HRTF/reverb/dedup internals (I describe them from their comments); the 26 unsampled readers of 0x724860; the callers of 0x59F2D0/0x59F340; what DirectSound does with positive mB; whether the JP case is silence or garbage; the layout of PS2 CHT banks against our PS2 ISO.
