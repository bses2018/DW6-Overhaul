#pragma once
#include <cstdint>
#include <string>

// Addresses and signatures for DW6_WIN.exe (PC, UK/EN, built 2008-08-26,
// PE timestamp 0x48B40000). Every game-specific patch checks IsSupportedBuild()
// first so an unknown exe only gets the generic (D3D9 / DirectInput) features.
namespace dw6::game {

constexpr uint32_t kPeTimestamp = 0x48B40000;

namespace addr {
// Resolution handling (see docs/re/display.md)
constexpr uintptr_t FillResolutionTable = 0x004081D0;  // __stdcall(cfg*, IDirect3D9*), ret 8
constexpr uintptr_t ResolutionWidth = 0x0060D830;      // EAX = options*, returns width
constexpr uintptr_t ResolutionViewH = 0x0060D8A0;      // EAX = options*, returns 16:9 viewport height
constexpr uintptr_t ResolutionHeight = 0x0060D910;     // EAX = options*, returns back buffer height
constexpr uintptr_t ResolutionLabels = 0x00750A38;     // char* [11] shown in the display menu
constexpr uintptr_t OptionsSingleton = 0x007B2A88;     // options object returned by FUN_0060e550
constexpr uint32_t OptResolutionIndex = 0xD0;
constexpr uint32_t OptWindowed = 0xD4;

// LINKDATA streaming (see docs/formats/linkdata.md)
constexpr uintptr_t LinkReadEntry = 0x00402270;
constexpr uintptr_t LinkArchive = 0x00775808;      // archive singleton (DAT_0075c3e4 points here)
constexpr uint32_t LinkTableOffset = 0x240;         // LinkEntry[LinkEntryCount], stride 0x14, built by FUN_00401c80
constexpr uint32_t LinkEntryCount = 1572;
constexpr uintptr_t LinkNameTable = 0x00750C20;     // const char* [LinkEntryCount], archive paths
constexpr uintptr_t Lzp2Decode = 0x00520E80;
}  // namespace addr

bool IsSupportedBuild();

// Console button layout (see controls.cpp). Idempotent; cheap when unchanged.
void ApplyConsoleLayout(bool enable);

// Called after every pad poll (FUN_00616a50): feeds the right stick to the
// game's unbound second stick (pause map rotate/zoom). See controls.cpp.
void AfterPadPoll();
// Live battle gameplay: the current scene ([[0x75C408]+0x30]) is the battle
// scene (vtable 0x7175A4) in sub-state 0, i.e. not the preparation/pause menu,
// results or another in-battle screen. Cheap; call from the game thread. controls.cpp.
bool InLiveBattle();
// The camp/pause menu ([0x75C5EC]) shows its top page, the one with the map
// that rotates/zooms with the second stick (FUN_005fab20 -> FUN_005FA0F0). controls.cpp.
bool PauseMapActive();
// For the frame-time log (core/pacing.cpp): the battle scene's sub-state (-1
// outside the battle scene) and, in sub-states 1-2, the camp menu's mode
// [[0x75C5EC]+0xC] (0 preparation, 1/2 pause; docs/re/pause_map.md), else -1.
int BattleScreenState(int* menu_mode);

// Installed from DllMain when the build matches.
void InstallResolutionPatches();
// Serve <game>\mods\<archive path> in place of LINKDATA entries (loose_files.cpp).
void InstallLooseFileOverrides();
// Serve a file past the BIN end without replacing an entry. Call before the
// BIN is first opened; returns an id or -1. VirtualFileRange is valid after
// the first BIN open: the virtual byte offset and size to point an entry at.
int RegisterVirtualFile(const std::wstring& path);
bool VirtualFileRange(int id, uint32_t* offset, uint32_t* size);
// True once the BIN was opened and virtual files were placed (or refused for lack of space).
bool VirtualFilesPlaced();
// `call` runs once, when the virtual files have their places and before the game reads anything from the archive.
void OnArchiveOpened(void (*call)());
// Play <game>\mods\movie\movieNNN.mp4 or .wmv in place of movie\movieNNN.wmv (movies.cpp).
void InstallMovieOverrides();
// Shadow map size and other quality ceilings (quality.cpp).
void InstallQualityPatches();
// Stable battle shadows (shadow_stable.cpp); called by InstallQualityPatches.
void InstallShadowStabiliser();
// High refresh rate ([Display] high_refresh; framerate.cpp, docs/re/framerate.md 11): in live
// battle the simulation keeps its 60 Hz tick and rendering runs faster, blended by frame_interp.cpp.
void InstallFrameRatePatches();
// True while the 60 Hz update / free render split runs (live battle with high_refresh on).
bool FrameDecoupleActive();
// For the Present hook's limiter: true while the split runs; *cap = render frames per second.
bool HighRefreshPacing(uint32_t* cap);
// For the menu: 0 off, 1 on but the game must restart first, 2 ready (runs in live battle),
// 3 cannot run (60 Hz display with "match the display", or the blend hooks failed), 4 running now.
int HighRefreshStatus(uint32_t* cap);
// Set by the update hook after every executed update, cleared by the render hook.
extern volatile uint8_t g_tick_since_render;
// Skip the main loop's update (render keeps running) while the overhaul menu is open
// over live battle. Takes effect only if the frame-rate hooks are installed.
void SetMenuPause(bool pause);
// Render-frame interpolation for high_refresh (frame_interp.cpp).
void InstallFrameInterp();
// The render and palette hooks are installed and no fault has switched the blend off.
bool InterpReady();
// Forget every snapshot (the split starts or stops).
void InterpReset();
void InterpOnDecide(double acc_entry);
void __cdecl InterpAfterUpdate(float ticks);
extern volatile uint8_t g_interp_on;
// PS2 starting roster in new and loaded saves (roster.cpp).
void InstallPs2Roster();
// PS2 names for weapons whose PS2 model is installed (weapon_names.cpp).
void InstallPs2WeaponNames();
// Lifts the voice id bound to a larger loose voice bank (voice_bank.cpp).
void InstallVoiceBank();
// [Audio] voice_language=1 and a valid mods\sound\voice_jp\ bank: serve it in place of
// sound/voice/voiceidx.bin + voice.bin. Decided once, at the first call (voice_bank.cpp).
bool UseJapaneseVoices();
// The same setting and a valid mods\sound\se_jp\ bank: serve it in place of sound/se/seidx.bin + se.bin,
// the battle shouts and grunts. Independent of the dialogue bank (voice_bank.cpp).
bool UseJapaneseSoundBank();
// Debug: hardware write watch on the battle unit list header ([Debug] watch_unit_list=1).
void InstallUnitListWatch();
// PS2 maps 23-27 as PC maps 24-28 (ps2maps.cpp, docs/re/map_extension.md).
// Stage 0 off, 1 verify sites only, 2 patch. Call from DllMain: it registers
// virtual files, which must happen before the BIN is first opened. Not wired yet.
void InstallPs2Maps(uint32_t stage);
// True when InstallPs2Maps patched the exe and every required file of `map`
// (24-28) is present; ps2content's ScenarioPlayable map gate should ask this.
bool Ps2MapPlayable(int map);
// PS2 battles 24-28 as PC battle ids 25-29: banners, Free Mode names, narration
// (ps2battles.cpp, docs/re/battle_ids.md). Stage 0 off, 1 verify sites only,
// 2 patch. Registers virtual files: call from DllMain. Not wired yet.
void InstallPs2Battles(uint32_t stage);
// PS2 three-box hit chain for Ling Tong's sectional staff (ps2hits.cpp,
// docs/re/weapons_hits_effects.md section 9.6). Stage = [Content] ps2_content:
// 0 off, 1-2 verify sites only, 3 patch (only with the PS2 W084 installed).
void InstallPs2Hits(uint32_t stage);
// Renbu aura on/off ([Quality] renbu_aura, renbu_aura.cpp); live, read every frame.
void InstallRenbuAura();
// Up to nine outfits per officer ([Content] extra_outfits, outfit_unlock; extra_outfits.cpp, outfit_diamonds.cpp,
// docs/re/more_outfits.md). Patches nothing when it is off at start. Call after InstallSlot42.
void InstallExtraOutfits();
// Coloured auras around a player in the evolved outfit ([Quality] evolved_aura, live; evolved_aura.cpp,
// docs/re/renbu_musou.md 3.3, docs/re/evolved_glow.md). Call after InstallRenbuMusou, which checks the same table entries.
void InstallEvolvedAura();
// Keeps the names and life bars above units on screen ([Display] keep_life_bars, live; life_bars.cpp).
void InstallLifeBars();
// True king horses: speed 600, gold card, the record itself (king_horses.cpp, docs/re/king_horses.md).
void InstallKingHorses();
// The end of a won battle: logs what it was like and adds rewards to the game's drop lists (challenges.cpp).
void InstallChallenges();
// Once a frame, with BattleScreenState: what the rules of the challenges need to know from the battle itself.
void ChallengesFrame(int battle_screen);
// Tests of planned features ([Tests], all off by default; only the horse and the weapon of test_true_horse and test_mythic_weapon, in challenges.cpp, are saved).
// Each part checks its own bytes and logs one line; the settings are read live unless game.h says otherwise.
void InstallFeatureTests();       // feature_tests.cpp: calls the one below
void InstallTestOrochi();         // test_orochi.cpp, docs/re/import_orochi.md; read at start
// Musou-full glow, Tome enraged aura, Renbu hold ([Quality] musou_glow, tome_aura,
// [Gameplay] renbu_mode; renbu_musou.cpp, docs/re/renbu_musou.md); live.
void InstallRenbuMusou();
// Draw distance / LOD ([Quality] draw_distance, crowd_detail, fog_scale; draw_distance.cpp).
void InstallDrawDistance();

// Stock engine bug fixes adopted from SM5MOD (engine_fixes.cpp, docs/re/sm5mod_review.md). Runs last: it
// leaves sites another installer already patched alone.
void InstallEngineFixes();

// Fast loading ([Loading] fast_loading) and load-time logging (loading.cpp).
void InstallLoadingPatches();

struct DisplayMode {
  uint32_t width, height;  // back buffer
  uint32_t view_height;    // 16:9 viewport inside the back buffer (letterboxed)
  char label[32];
};
constexpr int kModeCount = 11;  // the game's menu has exactly 11 slots
const DisplayMode& Mode(int index);
// Back buffer size the game is currently configured for (from its options).
bool CurrentMode(DisplayMode* out);

}  // namespace dw6::game
