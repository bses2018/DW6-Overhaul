// Offline test of game/weapon_kinds.cpp: another weapon for the officers whose own weapon has joints in the exe (weapon
// groups 1, 2, 13, 15, 38: chain, threads, whip; 39: fans). Runs the game's own code at every place that asks for one of
// these numbers, for all 58 groups and 3 ranks, before and after: nobody else may notice, and the group with another
// weapon must come out like a group with one stiff blade (or like Lu Bu's with two ends). docs/re/moveset_sets.md, 10.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\weapon_kinds_test.cpp
//      src\game\weapon_kinds.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   weapon_kinds_test.exe <DW6_WIN.exe>
#include <windows.h>

#include <algorithm>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "core/hooks.h"
#include "core/log.h"
#include "game/weapon_kinds.h"

using dw6::game::WeaponKind;

static int g_fail = 0, g_checks = 0, g_writes = 0;
static std::string g_log;
#define CHECK(c) \
  do { \
    ++g_checks; \
    if (!(c)) { if (++g_fail < 20) std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);
constexpr size_t kImage = 0x3F4000;
static uint8_t* At(uint32_t va) { return kExe + (va - 0x400000); }

namespace dw6::log {
void Write(const char* fmt, ...) {
  char line[1024];
  va_list a;
  va_start(a, fmt);
  std::vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  g_log += line;
  g_log += '\n';
}
}
namespace dw6::hooks {
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return std::memcmp(reinterpret_cast<void*>(a), e, n) == 0; }
bool WriteMemory(void* a, const void* d, size_t n) {
  ++g_writes;
  std::memcpy(a, d, n);
  return true;
}
}

template <typename T>
static T& Ref(void* p, uint32_t off) { return *reinterpret_cast<T*>(static_cast<uint8_t*>(p) + off); }
static uint32_t U(const void* p) { return reinterpret_cast<uint32_t>(p); }

// ---- a jump into the exe with chosen registers, and out again at chosen places
constexpr size_t kTop = 3000;
struct Regs { uint32_t eax, ecx, edx, ebx, esi, edi, ebp; };
static Regs g_in, g_out;
static uint32_t g_target, g_esp, g_sp, g_exit, g_out_sp, g_stack[4096];
__declspec(naked) static void WayOut() {  // on top of the stack: the number of the way out
  __asm {
    mov g_out.eax, eax
    pop g_exit
    mov g_out_sp, esp
    mov g_out.ecx, ecx
    mov g_out.edx, edx
    mov g_out.ebx, ebx
    mov g_out.esi, esi
    mov g_out.edi, edi
    mov g_out.ebp, ebp
    mov esp, g_esp
    popad
    ret
  }
}
__declspec(naked) static void Returned() { __asm { push 0FFh
    jmp WayOut } }
__declspec(naked) static void WayIn() {
  __asm {
    pushad
    mov g_esp, esp
    mov esp, g_sp
    xorps xmm0, xmm0
    mov eax, g_in.eax
    mov ecx, g_in.ecx
    mov edx, g_in.edx
    mov ebx, g_in.ebx
    mov esi, g_in.esi
    mov edi, g_in.edi
    mov ebp, g_in.ebp
    jmp g_target
  }
}
static void Jump(uint32_t from, const void* to) {
  At(from)[0] = 0xE9;
  Ref<uint32_t>(At(from), 1) = U(to) - (from + 5);
}
// push n; jmp WayOut: 7 bytes in the exe, put back afterwards
struct WaysOut {
  std::vector<std::pair<uint32_t, std::vector<uint8_t>>> was;
  explicit WaysOut(const std::vector<uint32_t>& at) {
    for (uint32_t i = 0; i < at.size(); ++i) was.push_back({at[i], {At(at[i]), At(at[i]) + 7}});
    for (uint32_t i = 0; i < at.size(); ++i) At(at[i])[0] = 0x6A, At(at[i])[1] = static_cast<uint8_t>(i), Jump(at[i] + 2, &WayOut);
  }
  ~WaysOut() { for (const auto& [va, bytes] : was) std::memcpy(At(va), bytes.data(), bytes.size()); }
};
static void Call(uint32_t va, const Regs& in, std::initializer_list<uint32_t> args) {
  std::memset(g_stack, 0, sizeof g_stack);
  g_sp = U(&g_stack[kTop]);
  g_stack[kTop] = U(&Returned);
  size_t i = kTop + 1;
  for (const uint32_t a : args) g_stack[i++] = a;
  g_in = in, g_target = va, g_exit = 0xEE;
  WayIn();
}

// ---- an officer and his weapon
static uint8_t g_actor[0x300], g_piece[2][0x100], g_hit[0xC0], g_copy[0x600], g_actions[512 * 0x40], g_attacks[0x3000];
static uint32_t g_vtable[0x40], g_piece_vtable[0x40], g_data[16], g_count;
static float g_extra, g_scale;
static uint32_t g_played[6], g_plays;  // no allocation here: ESP is in g_stack
static void __cdecl Played(uint32_t piece, uint32_t clip, uint32_t slot) {
  if (g_plays < 2) g_played[3 * g_plays] = piece, g_played[3 * g_plays + 1] = clip, g_played[3 * g_plays + 2] = slot;
  ++g_plays;
}
__declspec(naked) static void Play() {  // ECX = piece; (clip, slot, speed)
  __asm {
    push dword ptr [esp + 8]
    push dword ptr [esp + 8]
    push ecx
    call Played
    add esp, 12
    ret 12
  }
}
__declspec(naked) static void Three() { __asm { mov eax, 3
    ret } }
// FUN_004751b0(bits, 0): with Renbu 1 (10h, 2010h), without the higher ones (1E00h, 5E00h)
__declspec(naked) static void HasState() {
  __asm {
    mov eax, [esp + 4]
    shr eax, 4
    and eax, 1
    ret 8
  }
}
constexpr uint32_t kMark = 0xCDCDCDCD;

static void NewActor(int row, bool long_reach) {
  std::memset(g_actor, 0, sizeof g_actor);
  std::memset(g_attacks, 0, sizeof g_attacks);
  std::memset(g_hit, 0xCD, sizeof g_hit);
  std::memset(g_copy, 0xCD, sizeof g_copy);
  Ref<uint32_t*>(g_actor, 0) = g_vtable;
  Ref<uint32_t>(g_actor, 0xE8) = 1u << 5;
  Ref<int16_t>(g_actor, 0x58) = 0x141;
  Ref<uint32_t*>(g_actor, 0x15C) = g_data;
  g_actor[0x1EA] = static_cast<uint8_t>(row);
  Ref<uint32_t>(g_attacks, 0x40) = long_reach ? 1u << 27 : 0;
  g_data[5] = U(g_actions), g_data[6] = U(g_attacks);
  for (int s = 0; s < 512; ++s) Ref<uint32_t>(g_actions, s * 64 + 0x14) = 0xA000 + s, Ref<uint32_t>(g_actions, s * 64 + 0x18) = 0xB000 + s;
  for (int i = 0; i < 2; ++i) {
    std::memset(g_piece[i], 0xCD, sizeof g_piece[i]);
    Ref<uint32_t*>(g_piece[i], 0) = g_piece_vtable;
    Ref<uint32_t>(g_piece[i], 0x44) = 0xC000 + i, Ref<uint32_t>(g_piece[i], 0x48) = 0x3F800000;
    Ref<uint8_t*>(g_actor, 0x264 + 4 * i) = g_piece[i];
  }
  g_count = kMark, g_scale = g_extra = -1.0f, g_plays = 0;
}

using Result = std::vector<uint32_t>;
static void Add(Result* to, const void* p, size_t bytes) {
  const auto* w = static_cast<const uint32_t*>(p);
  to->insert(to->end(), w, w + bytes / 4);
}
static void Left(Result* to, uint32_t popped) {  // out by its own `ret`, with this many bytes of arguments
  CHECK(g_exit == 0xFF && g_out_sp == g_sp + 4 + popped);
  to->push_back(g_out.ebx), to->push_back(g_out.ebp);
}

// The nine places, and the trail, whose switch is in weapon_kinds.cpp too.
static const char* const kPlaces[] = {"joints that hit", "light", "clip", "reach by joints", "reach", "copies", "hand", "hits on units", "hits on objects", "trail"};
constexpr int kPlaceCount = static_cast<int>(std::size(kPlaces)), kTrail = 9;
static Result Ask(int place, int row) {
  Result r;
  switch (place) {
    case 0:
      for (const uint32_t whole : {0u, 1u}) {
        NewActor(row, false);
        Call(0x520120, {U(g_actor), U(g_hit), 0, 7, 8, U(&g_count), 9}, {whole});
        Left(&r, 4), r.push_back(g_out.eax), r.push_back(g_count), Add(&r, g_hit, sizeof g_hit);
        CHECK(g_out.esi == 8 && g_out.edi == U(&g_count) && g_out.ecx == U(g_hit));
      }
      break;
    case 1:
      for (const uint32_t type : {0u, 5u, 6u, 7u, 0x1Bu}) {
        NewActor(row, false);
        Call(0x51FDD0, {type, 5, 6, 7, U(g_hit), 8, 9}, {U(g_actor)});
        Left(&r, 4), r.push_back(g_out.eax & 0xFF), Add(&r, g_hit, sizeof g_hit);
      }
      break;
    case 2:
      for (const bool on : {true, false}) {
        NewActor(row, false);
        if (!on) Ref<uint32_t>(g_actor, 0xE8) = 0;
        Call(0x4E2330, {4, 5, 6, 7, 8, U(g_actor), 9}, {0x141, 0x3F800000});
        Left(&r, 8), Add(&r, g_played, sizeof g_played);
        CHECK(g_plays == 2 && g_out.esi == 8);
      }
      break;
    case 3:
    case 4:
      for (const bool far_ : {false, true})
        for (uint32_t type = 0; type < (place == 4 ? 10u : 1u); ++type) {
          NewActor(row, far_);
          if (place == 3) {
            Call(0x4E4110, {4, 5, 6, 7, U(g_actor), 8, 9}, {});
            Left(&r, 0);
            for (auto& p : g_piece) Add(&r, p + 0x98, 8);
          } else {
            Call(0x4E42D0, {U(&g_scale), 5, 6, 7, U(g_actor), U(&g_extra), 9}, {type});
            Left(&r, 4), Add(&r, &g_scale, 4), Add(&r, &g_extra, 4);
          }
        }
      break;
    case 5: {
      const WaysOut out({0x506CBD});
      for (const uint32_t i : {0u, 1u}) {
        NewActor(row, false);
        std::memset(g_stack, 0, sizeof g_stack);
        g_sp = U(&g_stack[kTop]), g_stack[kTop + 4] = U(g_piece[i]);
        g_in = {4, 5, 6, U(g_copy), i, U(g_actor), 9}, g_target = 0x506C3C, g_exit = 0xEE;
        WayIn();
        CHECK(g_exit == 0 && g_out_sp == g_sp && g_out.ebx == U(g_copy) && g_out.edi == U(g_actor));
        Add(&r, g_copy, sizeof g_copy);
      }
      break;
    }
    case 6:
      for (const uint32_t hand : {0u, 1u}) {
        NewActor(row, false);
        g_actions[0x141 * 64 + 0x20] = 0xFF;
        Ref<uint32_t>(g_copy, 0x64) = 0;
        Call(0x507990, {hand, 5, 6, 7, U(g_actor), 8, 9}, {0x5000, U(g_copy)});
        Left(&r, 8), Add(&r, g_copy, sizeof g_copy);
      }
      break;
    case 7:
    case 8: {  // 0: a chain, 1: two ends, 2: all others
      const WaysOut out(place == 7 ? std::vector<uint32_t>{0x51C721, 0x51C84E, 0x51C8BE} : std::vector<uint32_t>{0x51D4D9, 0x51D60A, 0x51D655});
      NewActor(row, false);
      g_sp = U(&g_stack[kTop]);
      g_in = {4, 5, U(g_actor), 7, 8, 9, U(&g_stack[kTop + 32])}, g_target = place == 7 ? 0x51C703 : 0x51D4BB, g_exit = 0xEE;
      WayIn();
      CHECK(g_exit < 3 && g_out_sp == g_sp && g_out.eax == static_cast<uint32_t>(row / 3) && g_out.ebx == 7 && g_out.esi == 8 && g_out.edi == 9);
      r = {g_exit};
      break;
    }
    case kTrail: {
      std::vector<uint32_t> ways;
      for (int i = 0; i < 6; ++i) ways.push_back(Ref<uint32_t>(At(0x58B4DC), 4 * i));
      const WaysOut out(ways);
      NewActor(row, false);
      g_sp = U(&g_stack[kTop]);
      g_in = {4, 5, 6, 7, 8, 9, U(g_actor)}, g_target = 0x58B3DF, g_exit = 0xEE;
      WayIn();
      CHECK(g_exit < 6 && g_out_sp == g_sp && g_out.ebx == 7 && g_out.esi == 8 && g_out.edi == 9 && g_out.ebp == U(g_actor));
      r = {g_exit};
      break;
    }
  }
  return r;
}

static LONG WINAPI Crash(EXCEPTION_POINTERS* e) {
  std::printf("CRASH at 0x%08X\n", static_cast<unsigned>(e->ContextRecord->Eip));
  ExitProcess(3);
}

static void Test() {
  constexpr int kGroups = 58, kOne = 30, kTwo = 16, kFan = 39;  // Ma Chao: one blade and no code of his own
  g_vtable[200 / 4] = U(&Three);
  g_piece_vtable[0x98 / 4] = U(&Play);
  Jump(0x4751B0, &HasState);
  Jump(0x4E1930, &Three);
  const std::vector<uint8_t> image(kExe, kExe + kImage);
  const auto all = [] {
    std::vector<std::vector<Result>> out(kPlaceCount);
    for (int p = 0; p < kPlaceCount; ++p)
      for (int row = 0; row < 3 * kGroups; ++row) out[p].push_back(Ask(p, row));
    return out;
  };
  const auto stock = all();
  CHECK(!std::memcmp(kExe, image.data(), kImage));

  // Which groups each place knows, seen from outside.
  constexpr const char* kKnown[kPlaceCount] = {"1 2 13 15 38 39", "1 2 13 15 38", "2 15 38", "2 15 38", "2 15 38", "1 2 15 38", "2", "1 16", "1 16", "1 2 13 15 16 38"};
  for (int p = 0; p < kPlaceCount; ++p) {
    std::string known;
    for (int g = 0; g < kGroups; ++g) {
      bool differs = false;
      for (int rank = 0; rank < 3; ++rank) differs |= stock[p][3 * g + rank] != stock[p][3 * kOne + rank];
      if (differs) known += (known.empty() ? "" : " ") + std::to_string(g);
    }
    std::printf("%-16s knows the groups %s\n", kPlaces[p], known.c_str());
    CHECK(known == kKnown[p]);
  }

  const auto reset = [&] {
    std::memcpy(kExe, image.data(), kImage);
    for (int g = 0; g < 86; ++g) dw6::game::SetWeaponKind(g, WeaponKind::kStock);
    g_writes = 0, g_log.clear();
  };
  reset();
  CHECK(dw6::game::InstallWeaponKinds() && g_writes == 0);  // nobody has another weapon: not one byte
  for (const int g : {0, 32, 33, 40}) dw6::game::SetWeaponKind(g, WeaponKind::kPlain);
  CHECK(dw6::game::InstallWeaponKinds() && g_writes == 0);  // and none for those whose weapon was stiff anyway
  reset();

  // What a group comes out as: another group of the exe.
  const auto as = [&](int place, int g, WeaponKind kind) {
    if (kind == WeaponKind::kStock) return g;
    if (kind == WeaponKind::kTwoEnds && place >= 7) return kTwo;
    if (kind == WeaponKind::kFans && g == kFan) return kFan;
    return kOne;
  };
  const auto compare = [&](const std::vector<int>& who, WeaponKind kind) {
    reset();
    for (const int g : who) {
      CHECK(dw6::game::CanChangeWeaponKind(g));
      dw6::game::SetWeaponKind(g, kind);
    }
    CHECK(dw6::game::InstallWeaponKinds() && g_writes > 0 && g_log.empty());
    const int once = g_writes;
    CHECK(dw6::game::InstallWeaponKinds() && g_writes == once);  // a second call finds everything in place
    for (const int g : who) CHECK(dw6::game::CanChangeWeaponKind(g));
    const auto now = all();
    for (int p = 0; p < kPlaceCount; ++p)
      for (int g = 0; g < kGroups; ++g)
        for (int rank = 0; rank < 3; ++rank) {
          const bool changed = std::find(who.begin(), who.end(), g) != who.end();
          const bool right = now[p][3 * g + rank] == stock[p][3 * as(p, g, changed ? kind : WeaponKind::kStock) + rank];
          if (!right) std::printf("%s, group %d, rank %d, kind %d\n", kPlaces[p], g, rank, static_cast<int>(kind));
          CHECK(right);
        }
  };
  for (const WeaponKind kind : {WeaponKind::kPlain, WeaponKind::kTwoEnds, WeaponKind::kFans}) {
    for (const int g : {1, 2, 13, 15, 38, kTwo, kFan}) compare({g}, kind);
    compare({1, 2, 13, 15, 38}, kind);
  }

  // Sun Shang Xiang without her bow: no fan of arrows out of her waves. FUN_0051f9e0 itself is asked, how many bullets and which row.
  constexpr int kBow = 7;
  const auto bullets = [&](int motion_set, int action, int rank) {
    std::memset(g_actor, 0, sizeof g_actor);
    g_actor[0xC] = static_cast<uint8_t>(motion_set), g_actor[0x11D] = static_cast<uint8_t>(rank);
    Ref<int16_t>(g_actor, 0x58) = static_cast<int16_t>(action);
    uint32_t count = 0, row = 0xEEEE;
    float turns[8] = {};
    Regs in = {};
    in.ecx = U(g_actor), in.edi = U(&count);
    Call(0x51F9E0, in, {U(turns), U(&row)});
    CHECK(g_exit == 0xFF && g_out_sp == U(&g_stack[kTop + 3]));
    return std::pair(count, row);
  };
  for (const bool other : {false, true}) {
    reset();
    if (other) dw6::game::SetWeaponKind(kBow, WeaponKind::kPlain);
    CHECK(dw6::game::InstallWeaponKinds() && g_writes == (other ? 2 : 0));
    CHECK(dw6::game::InstallWeaponKinds() && g_writes == (other ? 2 : 0));
    for (const int action : {0x140, 0x14B, 0x14C, 0x14D, 0x160, 0x162, 0x186, 0x190})
      for (int rank = 1; rank < 4; ++rank) {
        const auto one = std::pair(1u, 0xEEEEu), hers = bullets(kBow, action, rank), yue_ying = bullets(40, action, rank);
        CHECK(hers == (other ? one : yue_ying));
        CHECK(yue_ying.first > 2 && bullets(6, action, rank) == one);
      }
  }
  for (const uint32_t va : {0x51F9E3u, 0x51E2A7u}) {
    reset();
    At(va)[1] ^= 0x10;
    dw6::game::SetWeaponKind(kBow, WeaponKind::kPlain);
    CHECK(!dw6::game::InstallWeaponKinds() && g_writes == 0 && g_log.find("does not match") != std::string::npos);
  }

  // Other code at one of the places: no weapon for these officers, and none of the nine places is written.
  static const struct { uint32_t va; int len; } kSites[] = {
#define HOOK_JOINTS(name, va, len, bytes) {va, len},
#include "game/slot42_content.inc"
#undef HOOK_JOINTS
  };
  static_assert(std::size(kSites) == 9);
  for (const auto& s : kSites)
    for (int i = 0; i < s.len; ++i) {
      reset();
      At(s.va)[i] ^= 0x10;
      for (const int g : {1, 2, 13, 15, 38, kFan}) CHECK(!dw6::game::CanChangeWeaponKind(g));
      CHECK(dw6::game::CanChangeWeaponKind(0) && dw6::game::CanChangeWeaponKind(kTwo));
      dw6::game::SetWeaponKind(1, WeaponKind::kPlain);
      CHECK(!dw6::game::InstallWeaponKinds() && g_log.find("does not match") != std::string::npos);
      for (const auto& other : kSites) CHECK(At(other.va)[0] != 0xE8);
    }
  reset();
}

// The exe's address range is often taken by the time main runs: start a suspended copy of this program and reserve
// the range there first.
static int RunChild() {
  wchar_t self[MAX_PATH];
  GetModuleFileNameW(nullptr, self, MAX_PATH);
  for (int attempt = 0; attempt < 20; ++attempt) {
    std::wstring cmd = std::wstring(GetCommandLineW()) + L" child";
    STARTUPINFOW si = {sizeof(si)};
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(self, cmd.data(), nullptr, nullptr, TRUE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) return 2;
    const bool ok = VirtualAllocEx(pi.hProcess, kExe, kImage, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE) != nullptr;
    DWORD code = 2;
    if (ok) {
      ResumeThread(pi.hThread);
      WaitForSingleObject(pi.hProcess, INFINITE);
      GetExitCodeProcess(pi.hProcess, &code);
    } else {
      TerminateProcess(pi.hProcess, 2);
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    if (ok) return static_cast<int>(code);
  }
  return std::printf("0x400000 could not be reserved\n"), 2;
}

int wmain(int argc, wchar_t** argv) {
  if (argc == 2) return RunChild();
  if (argc != 3) return 2;
  setvbuf(stdout, nullptr, _IONBF, 0);
  SetUnhandledExceptionFilter(&Crash);
  std::ifstream f(argv[1], std::ios::binary);
  const std::vector<uint8_t> exe{std::istreambuf_iterator<char>(f), {}};
  if (exe.size() < 0x1000) return std::printf("no exe\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  Test();
  std::printf("%d checks, %s\n", g_checks, g_fail ? "FAILED" : "all passed");
  return g_fail != 0;
}
