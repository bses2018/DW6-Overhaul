// The memory of a battle's scene. The game gives everything a battle's 3D scene consists of (bodies, motion sets,
// objects) one block of 95 MB, cut from its main memory (FUN_00409980 -> FUN_0040D770, `mov eax,0x5F00000` at 0x409988).
// Stock fills about 80 of them. The added movesets are complete sets of 8 to 11 MB where the game's officers have 0 to 4:
// at Wu Zhang with six of them the block was full in the 21st of 27 sets, and the reader of a motion clip then
// dereferences the null pointer it gets (0x509BCD). Two changes (docs/engine_fixes.md 3.12):
//
// SIZE   0x409988  The block grows by up to 64 MB, by what the main memory has to spare. Never smaller than stock.
// CLIP   0x509BCD  A clip that got no memory stays empty. The game then treats it as one the set does not have: it takes the
//                  common clip of that action, else the first one of the set (FUN_0050A960); the release at the end
//                  skips it (EMPTY-FILE in engine_fixes.cpp). Logged.
#include "game/battle_memory.h"

#include <windows.h>

#include <cstdint>
#include <cstdlib>

#include "core/hooks.h"
#include "core/log.h"

namespace dw6::game {
namespace {

constexpr uint32_t kMega = 1u << 20;
constexpr uint32_t kStock = 0x5F00000;
constexpr uint32_t kMore = 64 * kMega;
// What stays in the main memory: about 10 MB of other things of a battle, a set's file while it is read (12 MB) and the
// evolved looks of two players (extra_outfits.cpp wants 16 MB free). The battle pool (24 MB, engine_fixes.cpp) is there
// since the start of the game. On the author's PC 213 to 223 MB are free here: 118 were left in a battle with 95.
constexpr uint32_t kRest = 40 * kMega;

template <typename T>
T& At(uintptr_t p) {
  return *reinterpret_cast<T*>(p);
}

// The main memory: +0 the first block, +8 the lowest free one, where every search begins. A block: +4 the next one
// (0 = the last), +8 its data (0 = free), +0xC its size.
uint32_t LargestFree() {
  const uintptr_t arena = At<uintptr_t>(0x75C3F0);
  if (!arena) return 0;
  uint32_t largest = 0;
  int left = 1 << 20;
  for (uintptr_t b = At<uintptr_t>(arena + 8); b && left; b = At<uintptr_t>(b + 4), --left)
    if (!At<uint32_t>(b + 8) && At<uint32_t>(b + 0xC) > largest) largest = At<uint32_t>(b + 0xC);
  return largest;
}

uint32_t __cdecl SceneBytes() {
  const uint32_t free = LargestFree();
  uint32_t bytes = kStock;
  if (free > kStock + kRest) {
    const uint32_t spare = (free - kStock - kRest) & ~(kMega - 1);
    bytes += spare < kMore ? spare : kMore;
  }
  LOG("battle memory: %u MB for the scene (stock 95), of %u MB free", bytes / kMega, free / kMega);
  return bytes;
}

__declspec(naked) void Hook_Size() {  // mov eax,0x5F00000; ecx is the callee's
  __asm {
    push ecx
    push edx
    call SceneBytes
    pop edx
    pop ecx
    ret
  }
}

volatile LONG g_lost = 0;
void __cdecl LostClip() {
  if (InterlockedIncrement(&g_lost) == 1) LOG("battle memory: FULL, a motion clip was left out");
}

__declspec(naked) void Hook_Clip() {  // mov eax,[esi+0xC]; mov cl,[eax+0xD]
  __asm {
    test esi, esi
    jz lost
    mov eax, dword ptr [esi+0xC]
    mov cl, byte ptr [eax+0xD]
    ret
  lost:
    call LostClip
    add esp, 4
    push 0x509C03  // the function's end; it returns esi
    ret
  }
}

// The scene's own memory lies in the block (scene+0x10: a lock and CMemoryAllocator). Its blocks: +4 the size, negative
// when in use; the next one follows it behind a header of [+0xC] bytes.
bool SceneFree(uint32_t* free, uint32_t* largest) {
  *free = *largest = 0;
  __try {
    const uintptr_t view = At<uintptr_t>(0x75C414), scene = view ? At<uintptr_t>(view + 0x30) : 0;
    if (!scene) return false;
    const uintptr_t heap = scene + 0x14, end = At<uintptr_t>(heap + 0x18);
    int left = 1 << 20;
    for (uintptr_t b = At<uintptr_t>(heap + 0x14); b < end; b += At<uint32_t>(heap + 0xC) + std::abs(At<int32_t>(b + 4))) {
      if (!--left) return false;
      const int32_t size = At<int32_t>(b + 4);
      if (size <= 0) continue;
      *free += size;
      if (static_cast<uint32_t>(size) > *largest) *largest = size;
    }
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

void __stdcall LoadMotionSets(void* manager) {
  uint32_t before = 0, after = 0, largest = 0;
  const bool ok = SceneFree(&before, &largest);
  g_lost = 0;
  reinterpret_cast<void(__stdcall*)(void*)>(0x4F0210)(manager);
  if (ok && SceneFree(&after, &largest))
    LOG("battle memory: the motion sets took %.1f MB, %.1f MB left for the scene (largest piece %.1f)%s",
        (before - after) / double(kMega), after / double(kMega), largest / double(kMega),
        g_lost ? "; CLIPS WERE LEFT OUT" : "");
}

bool Call(uintptr_t site, void* target, int bytes) {
  uint8_t code[8] = {0xE8, 0, 0, 0, 0, 0x90, 0x90, 0x90};
  At<int32_t>(reinterpret_cast<uintptr_t>(code + 1)) = static_cast<int32_t>(reinterpret_cast<uintptr_t>(target) - (site + 5));
  return hooks::WriteMemory(reinterpret_cast<void*>(site), code, bytes);
}

}  // namespace

bool InstallBattleMemory() {
  const auto is = [](uintptr_t va, const char* bytes, size_t n) { return hooks::Matches(va, reinterpret_cast<const uint8_t*>(bytes), n); };
  if (!is(0x409988, "\xB8\x00\x00\xF0\x05\xE8", 6) || !is(0x509BCD, "\x8B\x46\x0C\x8A\x48\x0D\xF6\xC1\x0F\x74", 10) ||
      !is(0x509C03, "\x8D\x4C\x24\x0C\xC7\x44\x24\x28", 8) || !is(0x4E8A6E, "\xE8\x9D\x77\x00\x00", 5)) {
    LOG("battle memory: NOT changed (bytes differ)");
    return false;
  }
  return Call(0x509BCD, reinterpret_cast<void*>(&Hook_Clip), 6) && Call(0x4E8A6E, reinterpret_cast<void*>(&LoadMotionSets), 5) &&
         Call(0x409988, reinterpret_cast<void*>(&Hook_Size), 5);
}

}  // namespace dw6::game
