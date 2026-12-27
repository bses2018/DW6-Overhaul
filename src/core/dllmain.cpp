// DW6 Overhaul entry point (built as dinput8.dll).
#include <windows.h>

#include "core/config.h"
#include "core/crash.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "core/restart.h"
#include "game/battle_memory.h"
#include "game/battle_sound.h"
#include "game/game.h"
#include "game/movesets.h"
#include "game/music_menu.h"
#include "game/full_stats.h"
#include "game/mythic_weapons.h"
#include "game/officer_texts.h"
#include "game/ps2content.h"
#include "game/slot42.h"
#include "game/slot42_voice.h"
#include "gfx/d3d9_hooks.h"
#include "input/gamepad.h"
#include "input/xinput_bridge.h"

namespace {

void Startup() {
  dw6::restart::WaitForOther();  // before anything reads or writes a file of the other copy
  // DW6 is not DPI-aware: on a scaled desktop Windows would report a shrunken
  // screen (2560x1440 at 150% -> 1707x960) and bitmap-stretch the game. Opt in
  // before the game creates its window so "Native" really is native.
  SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
  dw6::log::Init((dw6::config::GameDir() + L"dw6overhaul.log").c_str());
  LOG("DW6 Overhaul %s %s", __DATE__, __TIME__);
  dw6::crash::Install();
  dw6::config::Load();
  dw6::pacing::Init();
  dw6::hooks::Init();
  dw6::gfx::InstallD3D9Hooks();
  dw6::xinput_bridge::Install();
  if (dw6::game::IsSupportedBuild()) {
    dw6::game::InstallResolutionPatches();
    dw6::game::InstallLooseFileOverrides();
    dw6::game::InstallMovieOverrides();
    dw6::game::InstallQualityPatches();
    dw6::game::InstallRenbuAura();
    dw6::game::InstallRenbuMusou();
    dw6::game::InstallDrawDistance();
    dw6::game::InstallFrameRatePatches();
    dw6::game::InstallFrameInterp();
    dw6::game::InstallPs2Roster();
    dw6::game::InstallPs2WeaponNames();
    dw6::game::InstallMovesets();  // before InstallSlot42
    dw6::game::InstallVoiceBank();
    dw6::game::InstallUnitListWatch();
    dw6::game::InstallPs2Maps(dw6::config::Get().ps2_maps);  // before ps2content: Ps2MapPlayable
    // Battles 25-29 exist only on the new maps; without this their loading screen crashes.
    dw6::game::InstallPs2Battles(dw6::config::Get().ps2_maps);
    dw6::game::InstallPs2Content();
    dw6::game::InstallSlot42();  // follows the save hooks of roster.cpp and ps2content.cpp
    dw6::game::InstallOfficerTexts();
    dw6::game::InstallMovesetSounds(dw6::game::InstallSetSounds);  // after InstallSlot42, before InstallBattleSound
    dw6::game::InstallBattleSound();
    dw6::game::InstallPs2Hits(dw6::config::Get().ps2_content);
    dw6::game::InstallExtraOutfits();
    dw6::game::InstallEvolvedAura();  // after InstallRenbuMusou
    dw6::game::InstallLifeBars();
    dw6::game::InstallKingHorses();
    dw6::game::InstallMythicWeapons();  // after InstallSlot42
    dw6::game::InstallFullStats();
    dw6::game::InstallChallenges();
    dw6::game::InstallMusicMenu();  // after InstallPs2Content: the list follows the music pack
    dw6::game::InstallFeatureTests();
    dw6::game::InstallEngineFixes();
    dw6::game::InstallBattleMemory();
    dw6::game::InstallLoadingPatches();  // after framerate.cpp's Sleep / WaitForSingleObject hooks
  } else {
    LOG("game-specific patches disabled; only generic D3D9/input features are active");
  }
}

}  // namespace

BOOL WINAPI DllMain(HINSTANCE inst, DWORD reason, LPVOID reserved) {
  switch (reason) {
    case DLL_PROCESS_ATTACH:
      DisableThreadLibraryCalls(inst);
      Startup();
      break;
    case DLL_PROCESS_DETACH:
      if (!reserved) {  // FreeLibrary, not process exit
        dw6::gamepad::Stop();
        dw6::hooks::Shutdown();
      } else {
        dw6::gamepad::Abandon();
        dw6::log::Finish();
      }
      break;
  }
  return TRUE;
}
