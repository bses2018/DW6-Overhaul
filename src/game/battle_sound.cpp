// A battle's sound loading that cannot take the game down (docs/engine_fixes.md 3.10).
//
// FUN_00598910 loads a battle's sounds in three steps: the bank with the general sounds, a voice bank for each voice
// group among the battle's units, and the stage's own sounds. Each step runs only if the one before went well, and
// nobody looks at the result. The game then reads the stage sounds in the first frame of the battle (0x59A61D). So
// one voice that could not be loaded crashes the battle (seen on 2026-12-25 with Orochi).
//
// Here every step runs. One that fails is tried again at once, and once more at the start of the battle, when the
// loading in the background is over. If it still fails, only that sound is missing. The log says what failed and why.
//
// One way for a loading to fail is closed as well: Hook_LINESTOP.
//
// The voices of the added officers lie at the port that is never emptied. They are closed at the end of a battle,
// like everybody's, or the sound memory fills up with each one that was played.
#include "game/battle_sound.h"

#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/slot42_guests.h"
#include "game/slot42_voice.h"

namespace dw6::game {
namespace {

constexpr uint32_t kGeneralBank = 12, kStageEntry = 0x385, kStageSounds = 0x98 / 4;
constexpr int kPorts = 6, kPlaces = 16;
struct SoundManager {
  uint32_t unused;
  void* player;
  const uint32_t* index;  // seidx.bin: per bank from +8 on, offset and size of its two files
  int32_t bank[kPorts][kPlaces];
};

uint32_t* Battle() { return *reinterpret_cast<uint32_t**>(0x75C5A0); }
SoundManager* Manager() { return *reinterpret_cast<SoundManager**>(0x75C5A8); }

// The sound pool, where every bank lies.
void* PoolAllocate(uint32_t size) {
  auto* pool = *reinterpret_cast<uint8_t**>(0x75A070) + 0xC;
  return (*reinterpret_cast<void*(__thiscall***)(void*, uint32_t)>(pool))[0x14 / 4](pool, size);
}
void PoolFree(void* p) {
  auto* pool = *reinterpret_cast<uint8_t**>(0x75A070) + 0xC;
  (*reinterpret_cast<void(__thiscall***)(void*, void*)>(pool))[0x28 / 4](pool, p);
}
uint32_t LargestFreeBlock() {
  uint32_t low = 0, high = 64u << 20;
  while (high - low > 0x8000) {
    const uint32_t middle = low + (high - low) / 2;
    void* p = PoolAllocate(middle);
    if (p) PoolFree(p), low = middle;
    else high = middle;
  }
  return low;
}

// Where a file of a bank is read from: the archive's sound file, or an added officer's.
struct Source {
  uint32_t entry, offset, size;
};
Source SourceOf(uint32_t bank, int which) {
  Source s = {2, 0, 0};
  if (VoiceBankSource(static_cast<int>(bank), which, &s.offset, &s.size)) {
    s.entry = 0x46F;
  } else if (bank < 13 + 54) {
    s.offset = Manager()->index[2 + bank * 4 + which * 2], s.size = Manager()->index[3 + bank * 4 + which * 2];
  }
  return s;
}
bool Reads(const Source& s, uint32_t* first) {  // the first 12 bytes, into a buffer of ours
  return reinterpret_cast<void*(__cdecl*)(uint32_t, void*, uint32_t, uint32_t)>(0x4026A0)(s.entry, first, s.offset, 12) != nullptr;
}

enum : uint32_t { kFailedGeneral = 1, kFailedVoice = 2, kFailedStage = 4 };
volatile uint32_t g_failed = 0;  // of the battle that is being loaded

const char* State(char (&text)[160]) {
  // The loading in the background: +0x18 = its function, +0x1D = told to stop. Every read fails then.
  const auto* job = *reinterpret_cast<const uint8_t* const*>(0x75C3E8);
  const auto* app = *reinterpret_cast<const uint8_t* const*>(0x75C408);
  const auto* arena = *reinterpret_cast<const uint8_t* const*>(0x75C3F0);
  const bool stopped = job && *reinterpret_cast<const uint32_t*>(job + 0x18) && job[0x1D];
  std::snprintf(text, sizeof(text), "loading told to stop: %s, game closing: %s, largest free sound memory %.2f MB, game memory %.1f MB",
                stopped ? "YES" : "no", app && app[0x48] ? "YES" : "no", LargestFreeBlock() / 1048576.0,
                arena ? *reinterpret_cast<const uint32_t*>(arena + 0x10) / 1048576.0 : 0.0);
  return text;
}

void ReportBank(uint32_t bank) {
  char state[160], port[2][64] = {};
  for (int p = 0; p < 2; ++p)
    for (int i = 0, at = 0; i < kPlaces; ++i)
      if (const int32_t b = Manager()->bank[4 + p][i]; b >= 0) at += std::snprintf(port[p] + at, sizeof(port[p]) - at, " %d", b);
  for (int which = 0; which < 2; ++which) {
    const Source s = SourceOf(bank, which);
    uint32_t first[3] = {};
    const bool reads = s.size && Reads(s, first);
    LOG("battle sound: bank %u %s: entry 0x%X, offset 0x%X, size %u, %s, starts with %08X %08X, says %u", bank,
        which ? "sounds" : "header", s.entry, s.offset, s.size, !s.size ? "not there" : reads ? "can be read" : "CANNOT be read",
        first[0], first[1], first[2]);
  }
  LOG("battle sound: bank %u did not load. %s; loaded at port 4:%s; port 5:%s", bank, State(state), port[0], port[1]);
}

// `call FUN_0059c9c0` for a voice bank of the battle: always goes on to the next one.
void __cdecl VoiceFailed(uint32_t bank) {
  ReportBank(bank);
}
void __cdecl VoiceSecondTry(uint32_t bank, uint32_t worked) {
  if (!worked) g_failed |= kFailedVoice;
  LOG("battle sound: bank %u, second try: %s", bank, worked ? "loaded" : "failed again - tried once more when the battle starts");
}
uintptr_t g_load_bank = 0x59C9C0;
__declspec(naked) void Hook_VOICE() {  // EDI = bank, argument: the manager; EBX and ESI are the caller's
  __asm {
    push dword ptr [esp + 4]
    call dword ptr [g_load_bank]
    test al, al
    jne done
    push edi
    call VoiceFailed
    add esp, 4
    push dword ptr [esp + 4]
    call dword ptr [g_load_bank]
    movzx eax, al
    push eax
    push edi
    call VoiceSecondTry
    add esp, 8
  done:
    mov al, 1
    ret 4
  }
}

bool LoadGeneral(uint32_t* battle) {  // FUN_00598bc0(EAX = battle)
  uint8_t ok;
  __asm {
    push ebx
    push esi
    push edi
    mov eax, battle
    mov ecx, 0x598BC0
    call ecx
    mov ok, al
    pop edi
    pop esi
    pop ebx
  }
  return ok != 0;
}
uint8_t LoadBank(uint32_t bank) {  // FUN_0059c9c0(manager), EDI = bank
  uint8_t ok;
  __asm {
    push ebx
    push esi
    push edi
    mov edi, bank
    push dword ptr ds:[0x75C5A8]
    mov ecx, 0x59C9C0
    call ecx
    mov ok, al
    pop edi
    pop esi
    pop ebx
  }
  return ok;
}
// The sounds of a moveset set (slot42_voice.cpp).
void LoadSetSounds() {
  if (uint32_t offset, size; !VoiceBankSource(kSetSoundBank, 0, &offset, &size)) return;
  const auto& loaded = Manager()->bank;
  if (std::find(loaded[0], loaded[0] + kPorts * kPlaces, kSetSoundBank) != loaded[0] + kPorts * kPlaces || LoadBank(kSetSoundBank)) return;
  ReportBank(kSetSoundBank);
  VoiceSecondTry(kSetSoundBank, LoadBank(kSetSoundBank));
}
bool LoadStage(uint32_t* battle) { return reinterpret_cast<uint8_t(__stdcall*)(uint32_t*)>(0x59A010)(battle) != 0; }

uint32_t __cdecl General(uint32_t* battle) {
  g_failed = 0;
  if (!battle) return 0;
  struct After {  // behind the general sounds, however they went
    ~After() { LoadSetSounds(); }
  } after;
  if (LoadGeneral(battle)) return 1;
  ReportBank(kGeneralBank);
  if (LoadGeneral(battle)) {
    LOG("battle sound: bank %u, second try: loaded", kGeneralBank);
  } else {
    g_failed |= kFailedGeneral;
  }
  return 1;
}
__declspec(naked) void Hook_GENERAL() {  // EAX = the battle's sound object, also in ESI
  __asm {
    push eax
    call General
    add esp, 4
    ret
  }
}

// The game's own form for a stage without sounds, with the two sets that a flooded stage asks for.
constexpr uint32_t kNoStageSounds[8] = {1, 12, 20, 2, 20, 0, 20, 0};
uint32_t __stdcall Stage(uint32_t* battle) {
  if (LoadStage(battle)) return 1;
  char state[160];
  const uint32_t map = *reinterpret_cast<const uint32_t*>(0x775018 + 0x6AC);
  LOG("battle sound: the sounds of stage %u did not load. %s", map, State(state));
  if (LoadStage(battle)) {
    LOG("battle sound: stage sounds, second try: loaded");
    return 1;
  }
  g_failed |= kFailedStage;
  void* none = PoolAllocate(sizeof(kNoStageSounds));  // from the pool: FUN_00598970 gives it back
  if (!none) return LOG("battle sound: the sound memory is full - this battle cannot start"), 0;
  battle[kStageSounds] = reinterpret_cast<uint32_t>(std::memcpy(none, kNoStageSounds, sizeof(kNoStageSounds)));
  return 1;
}

// `call FUN_00598b40` at the start of the battle (the players' voice banks), on the main thread, after the loading.
void LastTry() {
  const uint32_t failed = g_failed;
  uint32_t* const battle = Battle();
  if (!failed || !battle || !Manager()) return;
  const auto* job = *reinterpret_cast<const uint8_t* const*>(0x75C3E8);
  if (job && *reinterpret_cast<const uint32_t*>(job + 0x18)) {
    LOG("battle sound: the battle starts while the loader still works (0x%08X) - no last try", *reinterpret_cast<const uint32_t*>(job + 0x18));
    return;
  }
  LOG("battle sound: the battle starts, last try for:%s%s%s", failed & kFailedGeneral ? " general sounds" : "",
      failed & kFailedVoice ? " voices" : "", failed & kFailedStage ? " stage sounds" : "");
  g_failed = 0;
  if (failed & kFailedGeneral) {
    const bool ok = reinterpret_cast<uint8_t(__stdcall*)(void*, uint32_t, uint32_t, uint32_t)>(0x59C7B0)(Manager(), 3, 2, kGeneralBank) != 0;
    if (!ok) g_failed |= kFailedGeneral;
  }
  if (failed & kFailedVoice) {
    reinterpret_cast<void(__cdecl*)()>(0x598A70)();  // skips what is loaded
    LoadSetSounds();
  }
  if (failed & kFailedStage) {
    const uint32_t none = battle[kStageSounds];
    if (LoadStage(battle)) {
      PoolFree(reinterpret_cast<void*>(none));
      battle[0x650 / 4] = 0xFF;  // no set chosen yet
    } else {
      battle[kStageSounds] = none;
      g_failed |= kFailedStage;
    }
  }
  LOG("battle sound: last try: %s", g_failed ? "failed - this battle goes on without them" : "everything is loaded");
  g_failed = 0;
}
uint32_t __cdecl Hook_PLAYERS() {
  LastTry();
  return reinterpret_cast<uint8_t(__cdecl*)()>(0x598B40)();
}

bool CloseBank(uint32_t bank) {  // FUN_0059ca50(EAX = bank, EDI = manager)
  uint8_t ok;
  __asm {
    push ebx
    push esi
    push edi
    mov edi, dword ptr ds:[0x75C5A8]
    mov eax, bank
    mov ecx, 0x59CA50
    call ecx
    mov ok, al
    pop edi
    pop esi
    pop ebx
  }
  return ok != 0;
}
void __cdecl Hook_END() {  // `call FUN_00598970`: the end of a battle
  reinterpret_cast<void(__cdecl*)()>(0x598970)();
  for (int g = 0; g < kGuests; ++g)
    if (uint32_t offset, size; VoiceBankSource(13 + VoiceGroupOf(g), 0, &offset, &size)) CloseBank(13 + VoiceGroupOf(g));
  if (uint32_t offset, size; VoiceBankSource(kSetSoundBank, 0, &offset, &size)) CloseBank(kSetSoundBank);
}

// One loader works in the background, for a battle as well as for a spoken line. FUN_0059f160 stops a line that is
// still being loaded, and tells the loader to stop without asking whose work it does. In a battle's loading every
// read after that fails. Then the line is only marked as stopped, as after the wait for the loader.
enum : uint32_t { kBattleLoading = 0x409C20 };
void __cdecl LineKept() { LOG("battle sound: a spoken line that ended did not stop the loading of the battle"); }
uintptr_t g_stop_loader = 0x402AB0;
__declspec(naked) void Hook_LINESTOP() {  // `call FUN_00402ab0` at 0x59F18C; EBX is 0 afterwards
  __asm {
    mov eax, dword ptr ds:[0x75C3E8]
    test eax, eax
    je stop
    cmp dword ptr [eax + 0x18], kBattleLoading
    jne stop
    call LineKept
    xor ebx, ebx
    mov dword ptr [esp], 0x59F258
    ret
  stop:
    jmp dword ptr [g_stop_loader]
  }
}

// Who else tells the loader to stop while it loads a battle: only for the log. Leaving a battle and closing the game
// do so on purpose.
void __cdecl LoadingStopped(uint32_t from) { LOG("battle sound: the loading of the battle was told to stop, from 0x%08X", from); }
uintptr_t g_stop_rest = 0x402AB5;
__declspec(naked) void Hook_STOP() {  // the start of FUN_00402ab0: mov eax, [0x75C3E8]
  __asm {
    mov eax, dword ptr ds:[0x75C3E8]
    test eax, eax
    je go
    cmp dword ptr [eax + 0x18], kBattleLoading
    jne go
    pushad
    push dword ptr [esp + 0x20]
    call LoadingStopped
    add esp, 4
    popad
  go:
    jmp dword ptr [g_stop_rest]
  }
}

struct Call {
  uint32_t va, was;  // the called function
  void* now;
};
const Call kCalls[] = {
    {0x59893E, 0x598BC0, reinterpret_cast<void*>(Hook_GENERAL)}, {0x598B16, 0x59C9C0, reinterpret_cast<void*>(Hook_VOICE)},
    {0x598951, 0x59A010, reinterpret_cast<void*>(Stage)},        {0x40A65D, 0x598B40, reinterpret_cast<void*>(Hook_PLAYERS)},
    {0x40A18A, 0x598970, reinterpret_cast<void*>(Hook_END)},
    {0x59F18C, 0x402AB0, reinterpret_cast<void*>(Hook_LINESTOP)},
};

}  // namespace

bool InstallBattleSound() {
  for (const Call& c : kCalls) {
    uint8_t code[5] = {0xE8};
    const uint32_t rel = c.was - (c.va + 5);
    std::memcpy(code + 1, &rel, 4);
    if (!hooks::Matches(c.va, code, 5)) {
      LOG("battle sound: 0x%08X does not match - a sound that does not load can crash a battle", c.va);
      return false;
    }
  }
  constexpr uint32_t kStop = 0x402AB0;
  if (!hooks::Matches(kStop, reinterpret_cast<const uint8_t*>("\xA1\xE8\xC3\x75\x00"), 5)) {
    LOG("battle sound: 0x%08X does not match - a sound that does not load can crash a battle", kStop);
    return false;
  }
  uint8_t jump[5] = {0xE9};
  const uint32_t to = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(Hook_STOP)) - (kStop + 5);
  std::memcpy(jump + 1, &to, 4);
  bool ok = hooks::WriteMemory(reinterpret_cast<void*>(static_cast<uintptr_t>(kStop)), jump, 5);
  for (const Call& c : kCalls) ok &= hooks::WriteValue(c.va + 1, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(c.now)) - (c.va + 5));
  LOG("battle sound: %s", ok ? "a sound that does not load no longer stops the others" : "a write FAILED");
  return ok;
}

}  // namespace dw6::game
