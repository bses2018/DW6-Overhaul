// Offline test of game/life_bars.cpp: runs the game's own FUN_00562000 before and after the patch.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\life_bars_test.cpp
//       /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   life_bars_test.exe <DW6_WIN.exe>
#include "game_exe.h"

#include <cstdarg>

#include "game/life_bars.cpp"

static DW6OV_Settings g_settings = {};
static int g_lines = 0;
namespace dw6::config {
DW6OV_Settings& Get() { return g_settings; }
}  // namespace dw6::config
namespace dw6::log {
void Write(const char*, ...) { ++g_lines; }
}  // namespace dw6::log
namespace dw6::hooks {
bool Matches(uintptr_t at, const uint8_t* want, size_t n) { return !std::memcmp(reinterpret_cast<void*>(at), want, n); }
bool WriteMemory(void* at, const void* data, size_t n) { return std::memcpy(at, data, n), true; }
}  // namespace dw6::hooks

static int g_checks = 0, g_failed = 0;
static void Check(bool ok, const char* what) {
  ++g_checks;
  if (!ok) ++g_failed, std::printf("FAIL: %s\n", what);
}

static uint8_t g_bars[0x7A80], g_units[2 * 0x2F0 + 0x1000];
static uint32_t g_battle[4];

// One frame of a player with these buttons; false if a register that a callee keeps has changed.
static bool Frame(uint32_t player, uint32_t buttons) {
  At<uint32_t>(g_bars, 0) = player;
  At<uint32_t>(g_units, player * 0x2F0 + 0xEC8) = buttons;
  uint32_t kept = 0;
  __asm {
    push ebx
    push edi
    push ebp
    mov esi, offset g_bars
    mov ebx, 11111111h
    mov edi, 22222222h
    mov ebp, 33333333h
    mov eax, 562000h
    call eax
    xor ebx, 11111111h
    xor edi, 22222222h
    xor ebp, 33333333h
    or ebx, edi
    or ebx, ebp
    mov eax, esi
    sub eax, offset g_bars
    or eax, ebx
    pop ebp
    pop edi
    pop ebx
    mov kept, eax
  }
  return kept == 0;
}

int main(int argc, char** argv) {
  if (argc < 2) return std::printf("usage: life_bars_test <DW6_WIN.exe>\n"), 2;
  if (std::strcmp(argv[argc - 1], "child") != 0) return RunChild();
  if (!MapExe(argv[1])) return 2;
  g_battle[2] = reinterpret_cast<uint32_t>(g_units);
  *reinterpret_cast<uint32_t**>(0x75C4BC) = g_battle;
  uint8_t& shown = g_bars[0x7A4C];
  int32_t& clock = At<int32_t>(g_bars, 0x7A58);

  for (int run = 0; run < 3; ++run) {  // the stock code, the patch with the setting off, the patch with it on
    g_settings.keep_life_bars = run == 2;
    if (run == 1) {
      const uint8_t first = *reinterpret_cast<uint8_t*>(0x562022);
      *reinterpret_cast<uint8_t*>(0x562022) = 0x90;
      dw6::game::InstallLifeBars();
      Check(*reinterpret_cast<uint8_t*>(0x562022) == 0x90, "changed code is left alone");
      *reinterpret_cast<uint8_t*>(0x562022) = first;
      dw6::game::InstallLifeBars();
      Check(*reinterpret_cast<uint8_t*>(0x562022) == 0xE9, "patched");
    }
    for (uint32_t player = 0; player < 2; ++player) {
      shown = 1, clock = 58;
      for (const uint32_t buttons : {0x200u, 0u, 0xFFFFFDFFu, 0xFFFFFFFFu, 0x200u, 0x200u, 0u}) {
        const uint8_t before = shown;
        const int32_t t = clock;
        Check(Frame(player, buttons), "registers");
        Check(shown == (run == 2 ? 1 : before ^ (buttons >> 9 & 1)), "the switch");
        Check(clock == (t + 1) % 60, "the clock behind it");
      }
    }
  }
  shown = 0;  // hidden, then the setting is switched on
  Check(Frame(0, 0) && shown == 1, "shown again without a button");
  Check(g_lines > 0, "logged");
  std::printf("%s: %d checks, %d failed\n", g_failed ? "FAILED" : "ok", g_checks, g_failed);
  return g_failed != 0;
}
