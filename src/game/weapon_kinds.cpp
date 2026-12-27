#include "game/weapon_kinds.h"

#include <windows.h>

#include <array>
#include <cstdint>
#include <cstring>

#include "core/hooks.h"
#include "core/log.h"

namespace dw6::game {
namespace {

enum { kSunShangXiangGroup = 7, kLuBuGroup = 16, kXiaoQiaoGroup = 39, kLastGroup = 255 / 3 };
enum { kStock = static_cast<int>(WeaponKind::kStock), kTwoEnds = static_cast<int>(WeaponKind::kTwoEnds), kFans = static_cast<int>(WeaponKind::kFans) };
WeaponKind g_kind[kLastGroup + 1];

// What the nine places that look for joints in a weapon (HOOK_JOINTS) take for the row in actor + 0x1EA: the row itself,
// or for a group with joints that holds another weapon now the row of the same rank in group 0, which has no code of its
// own. Group 39 is here because the two hits of a fan are at its joint 2.
constinit std::array<uint8_t, 256> g_row = [] {
  std::array<uint8_t, 256> rows{};
  for (int i = 0; i < 256; ++i) rows[i] = static_cast<uint8_t>(i);
  return rows;
}();
constexpr int kJointed[] = {1, 2, 13, 15, 38, kXiaoQiaoGroup};

#define NAKED __declspec(naked) void

// FUN_0058b340 picks the builder of the trail: groups 1, 2, 13, 15, 16 and 38 have one of their own.
NAKED Hook_TRAILKIND() {  // lea eax,[edx+eax-1]; cmp eax,25h (then ja: the usual trail)
  __asm {
    lea eax, [edx + eax]
    cmp eax, kLastGroup
    ja done
    cmp byte ptr g_kind[eax], kStock
    je done
    cmp byte ptr g_kind[eax], kTwoEnds
    mov eax, kLuBuGroup
    je done
    mov eax, 0x7F
  done:
    sub eax, 1
    cmp eax, 0x25
    ret
  }
}
// cmp eax,10h; jne +`other`: EAX = group, and the way for the others needs it as it was
#define TWO_ENDS(name, other)                     \
  NAKED name() {                                  \
    __asm cmp eax, kLastGroup                     \
    __asm ja one                                  \
    __asm cmp byte ptr g_kind[eax], kTwoEnds      \
    __asm je two                                  \
    __asm cmp byte ptr g_kind[eax], kStock        \
    __asm jne one                                 \
    __asm cmp eax, kLuBuGroup                     \
    __asm je two                                  \
    __asm one:                                    \
    __asm add dword ptr [esp], other              \
    __asm two:                                    \
    __asm ret                                     \
  }
TWO_ENDS(Hook_REACHUNITS, 0x70)
TWO_ENDS(Hook_REACHOBJECTS, 0x4B)

NAKED Hook_FANTRAIL() {  // cmp eax,0x27; jne +3; lea edi,[eax-0x25]: EAX = group; the SSE registers are in use
  __asm {
    cmp eax, kLastGroup
    ja done
    cmp byte ptr g_kind[eax], kFans
    je yes
    cmp byte ptr g_kind[eax], kStock
    jne done
    cmp eax, kXiaoQiaoGroup
    jne done
  yes:
    mov edi, 2
  done:
    ret
  }
}

// movzx to,byte ptr [actor+1EAh]
#define ROW_OF(name, to, actor)                      \
  NAKED name() {                                     \
    __asm movzx to, byte ptr [actor + 0x1EA]         \
    __asm movzx to, byte ptr g_row[to]               \
    __asm ret                                        \
  }
ROW_OF(Hook_JOINTCLIP, ecx, edi)   // FUN_004e2330: which clip the joints play
ROW_OF(Hook_JOINTREACH, eax, esi)  // FUN_004e4110: extra reach by longer joints
ROW_OF(Hook_PLAINREACH, ecx, esi)  // FUN_004e42d0: no other extra reach then
ROW_OF(Hook_COPYCLIP, ecx, edi)    // FUN_00506a40: the same clip for the copies of an officer
ROW_OF(Hook_HELDBY, ecx, esi)      // FUN_00507990: Sima Yi's weapon hangs on the bones 31 and 32, all others on 41 and 42
ROW_OF(Hook_SPARKJOINT, ecx, eax)  // FUN_0051fdd0: where the light of a swing is
ROW_OF(Hook_HITJOINTS, edx, eax)   // FUN_00520120: the joints that hit
// cmp eax,1; jne +`other`: the two loops over who is hit. EAX and the SSE registers are in use.
#define CHAIN(name, other)                        \
  NAKED name() {                                  \
    __asm cmp eax, 1                              \
    __asm jne no                                  \
    __asm cmp byte ptr g_kind[1], kStock          \
    __asm je yes                                  \
    __asm no:                                     \
    __asm add dword ptr [esp], other              \
    __asm yes:                                    \
    __asm ret                                     \
  }
CHAIN(Hook_CHAINUNITS, 0x12C)
CHAIN(Hook_CHAINOBJECTS, 0x130)

struct Site {
  const char* name;
  uint32_t va;
  uint8_t len;
  const char* bytes;
  void* fn;
};
#define HOOK_ENDS(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Site kEnds[] = {
#include "game/slot42_content.inc"
};
#undef HOOK_ENDS
#define HOOK_WIDE(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Site kWide[] = {
#include "game/slot42_content.inc"
};
#undef HOOK_WIDE
#define HOOK_JOINTS(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Site kJoints[] = {
#include "game/slot42_content.inc"
};
#undef HOOK_JOINTS

struct Code {
  uint8_t b[12];
};
Code CallTo(const Site& s) {
  Code c;
  std::memset(c.b, 0x90, sizeof c.b);
  c.b[0] = 0xE8;
  const uint32_t rel = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(s.fn)) - (s.va + 5);
  std::memcpy(c.b + 1, &rel, 4);
  return c;
}

template <class Sites>
bool Known(const Sites& sites) {
  for (const Site& s : sites)
    if (!hooks::Matches(s.va, reinterpret_cast<const uint8_t*>(s.bytes), s.len) && !hooks::Matches(s.va, CallTo(s).b, s.len)) return false;
  return true;
}

template <class Sites>
bool Write(const Sites& sites) {
  bool there = true;
  for (const Site& s : sites) there &= hooks::Matches(s.va, CallTo(s).b, s.len);
  if (there) return true;  // from an earlier call
  for (const Site& s : sites)
    if (!hooks::Matches(s.va, reinterpret_cast<const uint8_t*>(s.bytes), s.len)) {
      LOG("weapons: 0x%08X does not match - trail, reach and joints stay those of the stock weapon", static_cast<unsigned>(s.va));
      return false;
    }
  bool ok = true;
  for (const Site& s : sites) ok &= hooks::WriteMemory(reinterpret_cast<void*>(static_cast<uintptr_t>(s.va)), CallTo(s).b, s.len);
  return ok;
}

// Sun Shang Xiang is number 7, as an officer, a motion set and a weapon group. FUN_0051f9e0 turns every bullet of her squares, of
// her attack out of the run, of the jump square and of her Musou into three to six arrows in a fan, whatever row the attack names;
// FUN_0051e240 lets the weapon of rank 2 shoot two. The waves of another weapon are none of that. 0xFF is a number nobody has.
struct Fan {
  uint32_t va;
  uint8_t len, was[3], now[3];
};
constexpr Fan kFan[] = {{0x51F9E3, 2, {0x3C, 7}, {0x3C, 0xFF}},                // cmp al,7
                        {0x51E2A7, 3, {0x83, 0xF8, 7}, {0x83, 0xF8, 0xFF}}};   // cmp eax,7
bool WriteNoFan() {
  for (const Fan& f : kFan)
    if (!hooks::Matches(f.va, f.was, f.len) && !hooks::Matches(f.va, f.now, f.len)) {
      LOG("weapons: 0x%08X does not match - Sun Shang Xiang's other weapon makes a fan of arrows out of its waves", static_cast<unsigned>(f.va));
      return false;
    }
  bool ok = true;
  for (const Fan& f : kFan)
    if (!hooks::Matches(f.va, f.now, f.len)) ok &= hooks::WriteMemory(reinterpret_cast<void*>(static_cast<uintptr_t>(f.va)), f.now, f.len);
  return ok;
}

}  // namespace

bool CanChangeWeaponKind(int group) {
  for (const int g : kJointed)
    if (g == group) return Known(kEnds) && Known(kWide) && Known(kJoints);
  return true;
}

void SetWeaponKind(int group, WeaponKind kind) {
  if (group < 0 || group > kLastGroup) return;
  g_kind[group] = kind;
  for (const int g : kJointed)
    if (g == group)
      for (int rank = 0; rank < 3; ++rank) {
        const bool own = kind == WeaponKind::kStock || (g == kXiaoQiaoGroup && kind == WeaponKind::kFans);
        g_row[3 * g + rank] = static_cast<uint8_t>(own ? 3 * g + rank : rank);
      }
}

bool InstallWeaponKinds() {
  bool ends = false, wide = false, joints = false;
  for (int g = 0; g <= kLastGroup; ++g) {
    if (g_kind[g] == WeaponKind::kStock) continue;
    // The groups with a builder of their own, by the switch in FUN_0058b340.
    const bool own = g == 1 || g == 2 || g == 13 || g == 15 || g == kLuBuGroup || g == 38;
    ends |= own || g_kind[g] == WeaponKind::kTwoEnds;
    wide |= g == kXiaoQiaoGroup || g_kind[g] == WeaponKind::kFans;
    joints |= g_row[3 * g] != 3 * g;
  }
  bool ok = true;
  if (joints) ok &= Write(kJoints);
  if (ends) ok &= Write(kEnds);
  if (wide) ok &= Write(kWide);
  if (g_kind[kSunShangXiangGroup] != WeaponKind::kStock) ok &= WriteNoFan();
  return ok;
}

}  // namespace dw6::game
