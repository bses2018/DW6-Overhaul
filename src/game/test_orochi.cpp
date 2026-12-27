// [Tests] test_orochi_chain, second part: triangle after one of Lu Bu's first square hits gives the attack that belongs
// to that hit (Orochi's C2, C3, C4), not always the strong chain. docs/re/import_orochi.md, 2.4 and "Test build".
//
// The moves are data: mods\tests\orochi_chain\action\unit\motion\16Ryofu.bin (loose_files.cpp, tools/wo3u/orochi_chain.py).
// Stock data cannot reach them, because FUN_00511010 (triangle in an attack) always asks for slot 0x153. The jump
// below sits behind all of its conditions, where the time of the change is known. It looks for a strong attack whose
// parent is the current square hit and whose rank gate fits. Without one the stock code goes on: also with an older
// test file. Follow-ups need no code; FUN_005112c0 finds them.
//
// The added officers (slot42_guests.h) ask for the same two things with a flag in their row, so for them it is there
// without the test, and so it is for whoever fights with a moveset set (movesets.h).
//
// Only human players: a computer Lu Bu keeps the stock rule (0x153), so his strong chain comes from the same places.
//
// Spam protection: a triangle press in the last triangle attack that the rank allows (C4c, C3c ...), or too late for the
// follow-up, would book the start of the strong chain (0x153) for the end of the attack: a combo nobody asked for.  Lu
// Bu's own last attacks take no buttons at all; Orochi's do, so that square can cancel them.  Such a press is now
// dropped until the attack is over.  It also no longer wipes out a square that was pressed before it.
// The attack is over 9 frames after its hit can be cancelled, so whoever still taps then started the strong chain after
// all.  Taps that go on without a pause (kPause) after such an attack therefore start nothing, for kLongest at most.
// The first press after a pause, a square, or a press that did not follow a dropped one works at once: also in the
// attack itself from the frame on in which it can be cancelled, so a long end of an attack does not swallow it.
//
// Third part: Orochi's own weapon (tools/wo3u/orochi_weapon.py).  Three places in the exe know that Lu Bu's weapon
// (WeaponData row / 3 = 16) has a blade at both ends: the swing trail draws a second trail at the rear end, and extra
// reach goes half to each end.  With a test WeaponData.bin that takes the second piece away, all three treat it as
// every other weapon (weapon_kinds.cpp).
#include <windows.h>

#include <cstdint>
#include <filesystem>
#include <fstream>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/movesets.h"
#include "game/slot42_content.h"
#include "game/weapon_kinds.h"

namespace dw6::game {
uint64_t (*g_tap_clock)() = [] { return uint64_t{GetTickCount64()}; };  // ms; the offline tests set their own

namespace {

constexpr uintptr_t kSite = 0x51116E;        // mov esi,[edi+4] / mov ebx,[esi]: edi = holder, [esp+0Ch] = time
constexpr uintptr_t kStock = 0x511173;       // the rest of the way to 0x153
constexpr uintptr_t kReturnTrue = 0x5111AA;  // mov al,1, epilogue
constexpr uintptr_t kMotionData = 0x4E1D40;  // actor (ecx) -> motion data; +0x18 = attack records
constexpr uint8_t kSig[] = {
    0x8D, 0x74, 0x24, 0x0C, 0x8B, 0xC7, 0xE8, 0xF2, 0xF4, 0xFF, 0xFF, 0x8B, 0x77, 0x04, 0x8B, 0x1E, 0x6A, 0x01, 0x68,
    0x53, 0x01, 0x00, 0x00, 0x8B, 0xC7, 0xE8, 0x2F, 0xF5, 0xFF, 0xFF, 0xD9, 0x44, 0x24, 0x10, 0x8B, 0x93, 0xB0, 0x00,
    0x00, 0x00, 0x83, 0xEC, 0x0C, 0xF3, 0x0F, 0x11, 0x44, 0x24, 0x08, 0xD9, 0x5C, 0x24, 0x04, 0xD9, 0x05, 0xC0, 0x48,
    0x72, 0x00, 0x8B, 0xCE, 0xD9, 0x1C, 0x24, 0x68, 0x53, 0x01, 0x00, 0x00, 0xFF, 0xD2, 0xB0, 0x01, 0x5F, 0x5E, 0x5B,
    0x8B, 0xE5, 0x5D, 0xC3};  // from 0x511163
constexpr uint8_t kSigData[] = {0x56, 0x8B, 0xF1, 0xF6, 0x86, 0xE8, 0x00, 0x00, 0x00, 0x20};

// FUN_00510df0 (triangle on the ground) asks FUN_005112c0 for a follow-up first; without one it ends in its only call
// of FUN_00511010.  Holder in eax and edi, result in al.
constexpr uintptr_t kNoFollowUp = 0x510FCF;
constexpr uintptr_t kNewTriangle = 0x511010;
constexpr uint8_t kNoFollowUpSig[] = {0x6A, 0x00, 0x68, 0x00, 0x01, 0x00, 0x00, 0x8B, 0xCE, 0xE8, 0xF0, 0x41,
                                      0xF6, 0xFF, 0x84, 0xC0, 0x74, 0x09, 0xE8, 0xF7, 0x02, 0x00, 0x00, 0x84,
                                      0xC0, 0x75, 0xBE, 0x8B, 0xC7, 0xE8, 0x3C, 0x00, 0x00, 0x00, 0x5F, 0x5E,
                                      0x8B, 0xE5, 0x5D, 0xC3};  // from 0x510FB2

constexpr uintptr_t kTriangleFirst = 0x510DF0, kTriangleRest = 0x510DF6;
constexpr uint8_t kTriangleSig[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x56, 0x57, 0x8B, 0xF8, 0x8B, 0x77, 0x04};

constexpr uint8_t kLuBu = 16;  // motion set, actor +0x0C
bool g_lu_bu = false;  // the test is on, with its file

constexpr int kFirst = 0x140, kLast = 0x1FE;
constexpr int kJumpLanding = 0x167;  // the end of the jump attack: triangle goes on from there, as in stock
constexpr uint32_t kSquare = 1u << 4, kStrong = 1u << 6;

struct Attack {
  uint32_t flags;  // bits 0-3: rank gate
  uint32_t flags2;
  uint16_t parent;
  uint8_t strong_cut, cut;
  uint8_t rest[0x34];
};
static_assert(sizeof(Attack) == 0x40);

template <typename T>
T At(const uint8_t* p, uint32_t off) {
  return *reinterpret_cast<const T*>(p + off);
}

// FUN_004e1930: 0-3; Musou and Swift Attack count as the highest rank.
int Rank(const uint8_t* actor) {
  if ((At<float>(actor, 0xE0) > 0.0f && At<int32_t>(actor, 0x150) == 1) || At<float>(actor, 0xD8) > 0.0f) return 3;
  return At<int8_t>(actor, 0x11D);
}

uint32_t MovesOf(const uint8_t* actor) {  // slot42_guests.h
  const uint8_t set = At<uint8_t>(actor, 0x0C);
  return g_lu_bu && set == kLuBu ? kMovesTriangleBranch | kMovesTriangleDropLast : GuestMoves(set) | MovesetMoves(set);
}

// The taps of a player: the last one that was dropped, and when the attack was last seen (ms).
struct Taps {
  const uint8_t* actor;
  uint64_t tap, attack;
  uint64_t press, before;  // the last press of triangle or square, and the one before it
};
Taps g_taps[4] = {};                           // by player bits, +0xE8 & 3
constexpr uint64_t kPause = 250, kLongest = 500;  // fast tapping: 120-200 ms between two presses

const Attack* AttackOf(const uint8_t* actor, int slot) {
  const uint8_t* data = reinterpret_cast<const uint8_t*(__fastcall*)(const uint8_t*)>(kMotionData)(actor);
  return &At<const Attack*>(data, 0x18)[slot - kFirst];
}

// Comes first in FUN_00510df0, in every frame, pressed or not.  The last attack of the strong chain takes no buttons at
// all, so the game does not get as far as DropPress in it.
void __cdecl NoteTap(const uint8_t* holder) {
  const uint8_t* actor = At<const uint8_t*>(holder, 4);
  if (!(MovesOf(actor) & kMovesTriangleDropLast) || !(At<uint8_t>(actor, 0xE8) & 3)) return;
  Taps& taps = g_taps[At<uint8_t>(actor, 0xE8) & 3];
  if (taps.actor != actor) taps = {actor};
  if (At<uint32_t>(actor, 0x98) & 3) taps.before = taps.press, taps.press = g_tap_clock();
  const int slot = At<int16_t>(actor, 0x58);
  if (slot < kFirst) return;
  if (slot > kLast || slot == kJumpLanding || !(AttackOf(actor, slot)->flags & kStrong)) {
    taps.tap = 0;
    return;
  }
  taps.attack = g_tap_clock();
  if (At<uint32_t>(actor, 0x98) & 2) taps.tap = taps.attack;
}

__declspec(naked) void Hook_TriangleFirst() {
  __asm {
    push eax
    push ecx
    push edx
    push eax
    call NoteTap
    add esp, 4
    pop edx
    pop ecx
    pop eax
    push ebp  // the bytes under the jump
    mov ebp, esp
    and esp, 0FFFFFFF8h
    push kTriangleRest
    ret
  }
}

// Has a human player pressed triangle in a triangle attack that has no follow-up now, or does the player still tap after
// one?  Then forget the press.
bool __cdecl DropPress(const uint8_t* holder) {
  uint8_t* actor = At<uint8_t*>(holder, 4);
  if (!(MovesOf(actor) & kMovesTriangleDropLast) || !(At<uint8_t>(actor, 0xE8) & 3)) return false;
  const int slot = At<int16_t>(actor, 0x58);
  Taps& taps = g_taps[At<uint8_t>(actor, 0xE8) & 3];
  if (slot < kFirst) {  // standing, walking, running
    if (!taps.tap || !(At<uint32_t>(actor, 0x98) & 2 || At<uint32_t>(actor, 0xE8) & 0x4000)) return false;
    const uint64_t now = g_tap_clock();
    if (now - taps.tap >= kPause || now - taps.attack >= kLongest) {
      taps.tap = 0;
      return false;
    }
    taps.tap = now;
    *reinterpret_cast<uint32_t*>(actor + 0xE8) &= ~0x4000u;
    return true;
  }
  if (slot > kLast || slot == kJumpLanding) return false;
  const Attack* attack = AttackOf(actor, slot);
  if (!(attack->flags & kStrong)) return false;
  // A new press after a pause of both buttons, when the attack can be cancelled: that is meant.  Right after a square it
  // is not: it would take the square's cancel away.
  if (At<uint32_t>(actor, 0x98) & 2 && taps.press - taps.before >= kPause && attack->cut != 0xFF &&
      At<float>(actor, 0x48) >= attack->cut) {
    taps.tap = 0;
    return false;
  }
  *reinterpret_cast<uint32_t*>(actor + 0xE8) &= ~0x4000u;  // a remembered triangle
  return true;
}

__declspec(naked) void Hook_NoFollowUp() {
  __asm {
    push eax
    push ecx
    push eax
    call DropPress
    add esp, 4
    test al, al
    pop ecx
    pop eax
    jnz dropped
    push kNewTriangle
    ret
  dropped:
    xor eax, eax
    ret
  }
}

// The slot of the branch attack, or 0.
int FindBranch(const Attack* attacks, int slot, int rank) {
  if (slot < kFirst || slot > kLast || rank < 0 || rank > 3) return 0;
  if (!(attacks[slot - kFirst].flags & kSquare)) return 0;
  for (int s = kFirst; s <= kLast; ++s) {
    const Attack& a = attacks[s - kFirst];
    if (a.parent == slot && (a.flags & kStrong) && (a.flags >> rank & 1)) return s;
  }
  return 0;
}

// `time`: the frame of the current attack at which the next one starts (its cut, or now if that is over).
bool __cdecl StartBranch(const uint8_t* holder, float time) {
  uint8_t* actor = At<uint8_t*>(holder, 4);
  if (!(MovesOf(actor) & kMovesTriangleBranch) || !(At<uint8_t>(actor, 0xE8) & 3)) return false;
  const uint8_t* data = reinterpret_cast<const uint8_t*(__fastcall*)(const uint8_t*)>(kMotionData)(actor);
  const auto* attacks = At<const Attack*>(data, 0x18);
  const int slot = At<int16_t>(actor, 0x58);
  const int branch = FindBranch(attacks, slot, Rank(actor));
  if (!branch) return false;
  // At the cut the poses meet, as in the square chain: no blend. Later: the blend of the action record.
  const float blend = time <= attacks[slot - kFirst].cut ? 0.0f : -1.0f;
  using Change = void(__fastcall*)(uint8_t*, void*, int slot, float blend, float time, float start, int flag);
  reinterpret_cast<Change>(At<const uint8_t* const*>(actor, 0)[0xB0 / 4])(actor, nullptr, branch, blend, time, 0.0f, 1);
  return true;
}

__declspec(naked) void Hook_Triangle() {
  __asm {
    push dword ptr [esp + 0Ch]
    push edi
    call StartBranch
    add esp, 8
    test al, al
    jnz done
    mov esi, [edi + 4]
    mov ebx, [esi]
    push kStock
    ret
  done:
    push kReturnTrue
    ret
  }
}

// Does the test folder take the second weapon piece from all of Lu Bu's rows?
bool OnePieceTable(const std::filesystem::path& file) {
  constexpr size_t kRows = 174, kRow = 16, kFamily = 16;
  uint8_t data[kRows * kRow + 1];
  std::ifstream f(file, std::ios::binary);
  f.read(reinterpret_cast<char*>(data), sizeof data);
  if (f.gcount() != kRows * kRow) return false;
  for (size_t row = kFamily * 3; row < kFamily * 3 + 3; ++row)
    if (data[row * kRow] != 0xFF || data[row * kRow + 1] == 0xFF) return false;
  return true;
}

void InstallOnePieceWeapon() {
  if (!OnePieceTable(config::GameDir() + L"mods\\tests\\orochi_chain\\action\\weapon\\model\\WeaponData.bin")) return;
  SetWeaponKind(kLuBu, WeaponKind::kPlain);
  if (!InstallWeaponKinds()) return;
  LOG("test_orochi_chain: Lu Bu's weapon is one piece, with trail and reach as for other weapons");
}

}  // namespace

void InstallTestOrochi() {
  std::error_code ec;
  const std::filesystem::path file = config::GameDir() + L"mods\\tests\\orochi_chain\\action\\unit\\motion\\16Ryofu.bin";
  g_lu_bu = config::Get().test_orochi_chain && std::filesystem::is_regular_file(file, ec);  // loose_files.cpp logs it
  bool guest = false;
  for (int g = 0; g < kGuests; ++g)
    guest |= Slot42GuestActive(OfficerOf(g)) && (kGuestTable[g].moves & (kMovesTriangleBranch | kMovesTriangleDropLast));
  if (!g_lu_bu && !guest && !AnyMoveset()) return;
  if (g_lu_bu) InstallOnePieceWeapon();
  if (!hooks::Matches(0x511163, kSig, sizeof kSig) || !hooks::Matches(kMotionData, kSigData, sizeof kSigData)) {
    LOG("test_orochi_chain: the triangle code is not the expected one, no triangle attacks after square hits");
    return;
  }
  uint8_t jump[5] = {0xE9};
  *reinterpret_cast<uint32_t*>(jump + 1) = reinterpret_cast<uint32_t>(&Hook_Triangle) - (kSite + 5);
  if (!hooks::WriteMemory(reinterpret_cast<void*>(kSite), jump, sizeof jump)) return;
  LOG("orochi: triangle after a square hit looks for that hit's own attack (%s)", g_lu_bu ? "test on Lu Bu" : "guests and moveset sets");
  if (!hooks::Matches(0x510FB2, kNoFollowUpSig, sizeof kNoFollowUpSig)) {
    LOG("test_orochi_chain: the follow-up code is not the expected one, no protection against extra triangle presses");
    return;
  }
  const uint32_t to = reinterpret_cast<uint32_t>(&Hook_NoFollowUp) - (kNoFollowUp + 5);
  if (!hooks::WriteMemory(reinterpret_cast<void*>(kNoFollowUp + 1), &to, sizeof to)) return;
  LOG("orochi: triangle presses in the last triangle attack are dropped");
  if (!hooks::Matches(kTriangleFirst, kTriangleSig, sizeof kTriangleSig)) {
    LOG("test_orochi_chain: the start of the triangle code is not the expected one, taps after an attack count as presses");
    return;
  }
  *reinterpret_cast<uint32_t*>(jump + 1) = reinterpret_cast<uint32_t>(&Hook_TriangleFirst) - (kTriangleFirst + 5);
  if (!hooks::WriteMemory(reinterpret_cast<void*>(kTriangleFirst), jump, sizeof jump)) return;
  LOG("orochi: triangle taps that go on after a triangle attack start nothing");
}

}  // namespace dw6::game
