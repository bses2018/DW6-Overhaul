// Offline test of game/guest_bullets.cpp with the game's own code: the table is read with its archive reader into its
// heap (FUN_004ef6d0), and the rows are used by its two spawners for attacks (FUN_0051e240, FUN_0051f600), its bullet
// tick (FUN_004fadf0) with movement, hit test and the bullet that follows.  docs/re/guest_bullets.md
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\guest_bullets_test.cpp
//      src\game\guest_bullets.cpp [/O2 /arch:IA32: as in the DLL] /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   guest_bullets_test.exe <game folder> <BulletData.bin> <empty work folder> <installed BulletData.bin> [option]
//     other          the place of the start radius has other bytes (the same code written differently)
//     hand           a bullet that looks like the weapon in his hand; an explosion spares him and his allies
//     run            the picture under an officer who runs (row 254), and the effects of the low slots
//     <bullets.bin>  only checks this file and flies its rows
//
// The game folder is only read (the exe, and LINKDATA_UK for the entry as the game reads it).
#include <cmath>
#include <cstdarg>
#include <filesystem>
#include <tuple>

#include "game_exe.h"

#include "core/hooks.h"
#include "core/log.h"
#include "game/guest_bullets.h"

static int g_fail = 0, g_logs = 0;
#define CHECK(c) \
  do { \
    if (!(c)) { if (++g_fail < 40) std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

namespace dw6::log {
void Write(const char* fmt, ...) {
  va_list a;
  va_start(a, fmt);
  std::printf("  log: ");
  std::vprintf(fmt, a);
  std::printf("\n");
  va_end(a);
  ++g_logs;
}
}
static int g_writes = 0, g_refuse_write = 0;  // the write with this number fails
namespace dw6::hooks {
bool WriteMemory(void* to, const void* data, size_t size) {
  if (++g_writes == g_refuse_write) return false;
  std::memcpy(to, data, size);
  return true;
}
bool Matches(uintptr_t at, const uint8_t* want, size_t size) {
  return std::memcmp(reinterpret_cast<void*>(at), want, size) == 0;
}
}

using Bytes = std::vector<uint8_t>;
constexpr uint32_t kRow = 0x60, kEntry = 0x61D, kArchive = 0x775808, kHeap = 0x774FB8;
constexpr int kGuestSet = 66, kStockSet = 16;

template <typename T>
static uint32_t Ptr(T* p) { return static_cast<uint32_t>(reinterpret_cast<uintptr_t>(p)); }
static Bytes ReadAll(const std::filesystem::path& p) {
  std::ifstream f(p, std::ios::binary);
  return Bytes((std::istreambuf_iterator<char>(f)), {});
}
static void WriteAll(const std::filesystem::path& p, const Bytes& d) {
  std::ofstream(p, std::ios::binary).write(reinterpret_cast<const char*>(d.data()), d.size());
}

// ---- calls with values in any register -------------------------------------------------------------------------
struct Regs { uint32_t eax, ecx, edx, ebx, esi, edi; };
static uint32_t Call(uint32_t fn, Regs r, std::initializer_list<uint32_t> args = {}) {
  static uint32_t s_fn, s_esp, s_n, s_ret;
  static const uint32_t* s_args;
  static Regs s_r;
  s_fn = fn, s_r = r, s_args = args.begin(), s_n = static_cast<uint32_t>(args.size());
  __asm {
    pushad
    mov s_esp, esp
    mov ecx, s_n
    mov edx, s_args
  again:
    test ecx, ecx
    je done
    dec ecx
    push dword ptr [edx + ecx * 4]
    jmp again
  done:
    mov eax, s_r.eax
    mov ecx, s_r.ecx
    mov edx, s_r.edx
    mov ebx, s_r.ebx
    mov esi, s_r.esi
    mov edi, s_r.edi
    call s_fn
    mov esp, s_esp
    mov s_ret, eax
    popad
  }
  return s_ret;
}
static void Jump(uint32_t at, void* to) {
  At<uint8_t>(reinterpret_cast<void*>(at), 0) = 0xE9;
  At<uint32_t>(reinterpret_cast<void*>(at), 1) = Ptr(to) - (at + 5);
}
static void Put(uint32_t at, std::initializer_list<uint8_t> code) { std::copy(code.begin(), code.end(), reinterpret_cast<uint8_t*>(at)); }
template <typename T>
static T& Ref(uint32_t at) { return *reinterpret_cast<T*>(at); }

// ---- the game's heap and archive ---------------------------------------------------------------------------------
static uint8_t* g_heap_memory;
static void MakeHeap(uint32_t size) {
  if (!g_heap_memory) g_heap_memory = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x400000, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
  std::memset(g_heap_memory, 0xCD, 0x400000);
  auto* node = reinterpret_cast<uint32_t*>(g_heap_memory);
  node[0] = node[1] = node[2] = 0, node[3] = size;
  Ref<uint32_t>(kHeap + 8) = Ref<uint32_t>(kHeap + 12) = Ptr(node);
  Ref<uint32_t>(kHeap + 16) = size;
  Ref<uint32_t>(0x75C3F0) = kHeap;
}
static uint32_t FreeBytes() { return Ref<uint32_t>(kHeap + 16); }

static void OpenArchive(const std::string& path) {
  Ref<uint32_t>(kArchive + 0x10) = ~0u;
  strcpy_s(reinterpret_cast<char*>(kArchive + 0x18), 0x104, path.c_str());
}
static uint32_t* Entry() { return &Ref<uint32_t>(kArchive + 0x240 + kEntry * 0x14); }  // size, offset, packed size, chunk table

// ---- the scene -----------------------------------------------------------------------------------------------------
static uint32_t g_manager[16], g_res[0x40], g_bank[2 * 3], g_motion[2][16];
static uint8_t g_actions[0x40 * 0x200], g_attacks[2][0x40 * 192];
static uint8_t g_list[0x4100], g_units[0x50000];
static uint32_t g_vtable[0x80];
struct Actor { uint8_t raw[0x400]; };
static Actor g_actor, g_enemies[12];
static uint8_t g_nodes[13][0x74];
static uint8_t g_context[0x100], g_holder[0x20], g_skeleton[0x600];

static uint8_t* Table() { return reinterpret_cast<uint8_t*>(g_res[0xA0 / 4]); }
static void LoadBattle() { Call(0x4EF6D0, {}, {Ptr(g_res)}); }

static uint32_t __fastcall ReturnZero1(void*, void*, uint32_t) { return 0; }
static uint32_t __fastcall ReturnZero0(void*) { return 0; }
static float __fastcall ReturnHeight(void*) { return 170.0f; }
static float g_radius;
static void __fastcall Body(Actor* e, void*, float* out) {
  std::memcpy(out, e->raw + 0x14, 16);
  out[4] = 180.0f, out[5] = 30.0f;
  g_radius = out[-4];  // the caller FUN_004fb460 has the radius of the bullet 16 bytes in front of this buffer
}
static std::vector<uint32_t> g_hits;  // row number that arrives in the hit
static std::vector<int> g_struck;     // who got it: his place in g_enemies
static uint32_t __fastcall TakeHit(uint8_t* hit) {
  g_hits.push_back(At<uint16_t>(hit, 0x50));
  for (int at = 0; at < 0x50; at += 4)
    for (int i = 0; i < 12; ++i)
      if (At<uint32_t>(hit, at) == Ptr(&g_enemies[i])) g_struck.push_back(i);
  return 0;
}

static void MakeScene() {
  Ref<uint32_t>(0x75C4BC) = Ptr(g_manager);
  g_manager[1] = Ptr(g_res);
  g_res[0x2C / 4] = 2, g_res[0x30 / 4] = 1, g_res[0x34 / 4] = Ptr(g_bank);
  const uint32_t sets[2] = {kStockSet, kGuestSet};
  for (int i = 0; i < 2; ++i) {
    g_bank[3 * i] = Ptr(g_motion[i]), g_bank[3 * i + 1] = sets[i];
    g_motion[i][5] = Ptr(g_actions), g_motion[i][6] = Ptr(g_attacks[i]);
  }
  Ref<float>(0x75C4CC) = 1.0f;          // frames per tick
  Put(0x4FC1B0, {0xC3});                // picture of a bullet
  Put(0x57FD60, {0xC2, 0x04, 0x00});    // its end
  Put(0x5801A0, {0xC3});                // its movement
  Put(0x4FBBC0, {0x32, 0xC0, 0xC2, 0x08, 0x00});  // walls: there is no map
  Jump(0x50BA10, TakeHit);
  g_manager[2] = Ref<uint32_t>(0x75C430) = Ref<uint32_t>(0x75C438) = Ptr(g_units);
  for (auto& f : g_vtable) f = Ptr(&OtherImport);
  g_vtable[0xC0 / 4] = g_vtable[0xC4 / 4] = g_vtable[0xAC / 4] = Ptr(&ReturnZero1);
  g_vtable[0xC8 / 4] = Ptr(&ReturnZero0);
  g_vtable[0xEC / 4] = Ptr(&ReturnHeight);
  g_vtable[0xF4 / 4] = Ptr(&Body);

  // one bone, at the origin and turned nowhere
  static uint32_t bones_a[16], bones_b[16], bones_c[4], bones_d[4];
  static int16_t bones[16] = {0, 0, 0, 1, 0, 0, 0};
  static float matrix[2][16] = {{1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 100, 0, 1}, {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 100, 0, 1}};
  At<uint32_t>(g_skeleton, 0x3C) = Ptr(bones_a), bones_a[0x30 / 4] = Ptr(bones_b), bones_b[0xC / 4] = Ptr(bones_c);
  bones_c[0] = Ptr(bones_d), bones_d[0] = Ptr(bones);
  At<uint32_t>(g_skeleton, 0x40) = Ptr(matrix[1]);
  g_skeleton[0x564] = 2;
  At<uint32_t>(g_context, 0x10) = Ptr(g_holder), At<uint32_t>(g_holder, 0x10) = Ptr(g_list);

  for (int i = 0; i < 12; ++i) {
    uint8_t* e = g_enemies[i].raw;
    At<uint32_t>(e, 0) = Ptr(g_vtable);
    const float d = i == 11 ? 1e6f : 60.0f + 40.0f * i;  // the last one is never hit
    At<float>(e, 0x14) = i % 3 == 1 ? d : i % 3 == 2 ? -d / 3 : 0.0f;
    At<float>(e, 0x1C) = i % 3 == 0 ? d : i % 3 == 2 ? -d : 20.0f;
    At<int16_t>(e, 0x38) = static_cast<int16_t>(20 + i);
    At<uint32_t>(e, 0x15C) = Ptr(g_motion[0]);
    At<uint32_t>(g_nodes[i], 0x70) = Ptr(e);
    At<uint32_t>(g_nodes[i], 0x6C) = Ptr(g_nodes[i + 1]);
  }
}

static void SetActor(int which, int set_byte, int owner = 0x96) {
  uint8_t* a = g_actor.raw;
  std::memset(a, 0, sizeof g_actor.raw);
  At<uint32_t>(a, 0) = Ptr(g_vtable);
  a[0xC] = static_cast<uint8_t>(set_byte);
  At<int16_t>(a, 0x38) = static_cast<int16_t>(owner);
  a[0x3B] = 0x3F;
  At<int16_t>(a, 0x58) = 0x140;
  At<uint32_t>(a, 0x15C) = Ptr(g_motion[which]);
}

// The attack: a common record with bullet numbers for its two channels.
static void SetAttack(int which, int first, int second) {
  uint8_t* r = g_attacks[which];
  std::memset(r, 0, 0x40);
  r[2] = 0x80;                       // makes bullets
  r[4] = 0x20;
  for (int at : {0x0D, 0x0E, 0x1B, 0x1C}) r[at] = 0xFF;
  r[0x0C] = r[0x1A] = 0x18;          // from one bone
  r[0x28] = static_cast<uint8_t>(first), r[0x2B] = static_cast<uint8_t>(second);
  r[0x29] = r[0x2A] = r[0x2C] = r[0x2D] = 0;
  r[0x2E] = 0xFF;
  g_context[0x14] = first >= 0, g_context[0x15] = second >= 0;
}

enum Spawner { kFromBody, kSimple };
static void Attack(Spawner s) {
  if (s == kFromBody) Call(0x51E240, {}, {Ptr(g_context), Ptr(&g_actor), Ptr(g_skeleton)});
  else Call(0x51F600, {0, 0, 0, 0, Ptr(&g_actor), 0}, {Ptr(g_context)});
}
static int g_first_enemy = 0;  // 12: nobody there
static void Tick() { Call(0x4FADF0, {}, {Ptr(g_list), Ptr(g_nodes[g_first_enemy]), Ptr(g_nodes[12])}); }
static uint8_t* Bullet(int i) { return reinterpret_cast<uint8_t*>(At<uint32_t>(g_list, 0x3CF4 + 4 * i)); }
static int Bullets() { int n = 0; while (Bullet(n)) ++n; return n; }
static int NumberOf(int i) { return Bullet(i) ? At<uint16_t>(Bullet(i), 0x74) : -1; }

// Everything the list holds, with the row pointers made independent of the table's place.
static uint64_t g_hash;
static void Mix(const void* p, size_t n) {
  for (size_t i = 0; i < n; ++i) g_hash = (g_hash ^ static_cast<const uint8_t*>(p)[i]) * 0x100000001B3ull;
}
static void MixList() {
  static uint8_t copy[sizeof g_list];
  std::memcpy(copy, g_list, sizeof copy);
  for (int i = 0; i < 100; ++i) {
    uint32_t& row = At<uint32_t>(copy, i * 0x9C + 0x70);
    if (row) row -= Ptr(Table());
  }
  Mix(copy, sizeof copy);
}

// One attack from start to end; returns a hash of all it did.
struct Run { uint64_t hash; std::vector<int> numbers; std::vector<uint32_t> hits; int ticks; std::vector<float> radii; };
static Run Fly(Spawner s, int max_ticks = 400) {
  std::memset(g_list, 0, sizeof g_list);
  std::memset(g_skeleton + 0x44, 0, 0x20);
  Ref<uint32_t>(0x75AB80) = 1;  // the game's random numbers
  g_hits.clear();
  g_hash = 0xCBF29CE484222325ull;
  Run r = {};
  Attack(s);
  MixList();
  for (int i = 0; Bullet(i); ++i) r.numbers.push_back(NumberOf(i));
  for (; r.ticks < max_ticks && Bullet(0); ++r.ticks) {
    g_radius = -1.0f;
    Tick();
    Mix(&g_radius, 4);
    if (g_radius >= 0) r.radii.push_back(g_radius);
    if (max_ticks < 1000) MixList();
    else for (int i = 0; Bullet(i); ++i) Mix(Bullet(i), 0x70), Mix(Bullet(i) + 0x74, 0x28);
    for (int i = 0; Bullet(i); ++i)
      if (std::find(r.numbers.begin(), r.numbers.end(), NumberOf(i)) == r.numbers.end()) r.numbers.push_back(NumberOf(i));
  }
  r.hits = g_hits;
  if (!g_hits.empty()) Mix(g_hits.data(), g_hits.size() * 4);
  r.hash = g_hash;
  return r;
}

// All rows, both spawners, both channels, on foot and on a horse.
static std::vector<uint64_t> AllRows(int which, int set_byte, size_t* hits, size_t* followed) {
  std::vector<uint64_t> out;
  for (int row = 0; row < 255; ++row)
    for (int s = 0; s < 2; ++s)
      for (int form = 0; form < 3; ++form) {
        SetActor(which, form == 2 ? 0x34 + row % 2 : set_byte);
        if (form == 2) At<uint32_t>(g_actor.raw, 0xE8) = 1u << 19;
        SetAttack(which, form == 1 ? -1 : row, form == 1 ? row : -1);
        const Run r = Fly(static_cast<Spawner>(s), 40);
        CHECK(!r.numbers.empty());
        if (form < 2) CHECK(!r.numbers.empty() && r.numbers[0] == row);
        *hits += r.hits.size();
        *followed += r.numbers.size() > 1;
        out.push_back(r.hash);
      }
  return out;
}

// Every row with each spawner until its last bullet is gone, among enemies and with only the one that is too far away:
// there no hit ends the bullet early.  The longest life is 10,000 frames.
static std::vector<uint64_t> WholeLives(int which, int* longest) {
  std::vector<uint64_t> out;
  for (int row = 0; row < 255; ++row)
    for (int s = 0; s < 2; ++s) {
      SetActor(which, kStockSet);
      SetAttack(which, row, -1);
      for (int enemies : {0, 11}) {
        g_first_enemy = enemies;
        const Run r = Fly(static_cast<Spawner>(s), 25000);
        CHECK(!Bullet(0) && (!enemies || r.hits.empty()));
        *longest = std::max(*longest, r.ticks);
        out.push_back(r.hash);
      }
      g_first_enemy = 0;
    }
  return out;
}

// ---- own rows ------------------------------------------------------------------------------------------------------
static Bytes Row(int life, int from, int speed, int power, uint32_t flags, int next = 0xFF) {
  Bytes r(kRow, 0);
  for (int at : {8, 0xA, 0xB, 0xC, 0xD, 0x12, 0x16, 0x1A, 0x1B, 0x1C, 0x1F, 0x20, 0x22, 0x23, 0x24, 0x26, 0x27, 0x28, 0x2B, 0x2E, 0x2F,
                 0x30, 0x31, 0x32, 0x4F, 0x50})
    r[at] = 0xFF;
  for (int at : {9, 0x17, 0x21, 0x25}) r[at] = 1;
  r[0xE] = static_cast<uint8_t>(life), r[0xF] = static_cast<uint8_t>(power);
  std::memcpy(&r[0x40], &flags, 4);
  At<uint16_t>(r.data(), 0x44) = static_cast<uint16_t>(from);
  At<uint16_t>(r.data(), 0x46) = 300;
  r[0x49] = static_cast<uint8_t>(speed), r[0x4E] = static_cast<uint8_t>(next), r[0x51] = 0x42, r[0x52] = 30;
  return r;
}
static Bytes Pack(const std::vector<std::pair<int, Bytes>>& rows, int with = -1, int start = 0, int effect = 0) {
  Bytes d = {'D', 'W', 'B', 'T', 1, 0, static_cast<uint8_t>(rows.size()), static_cast<uint8_t>(rows.size() >> 8)};
  for (const auto& [n, r] : rows) {
    const int s = n == with ? start : 0, e = n == with ? effect : 0;
    d.insert(d.end(), {static_cast<uint8_t>(n), 0, static_cast<uint8_t>(s), static_cast<uint8_t>(s >> 8),
                       static_cast<uint8_t>(e), static_cast<uint8_t>(e >> 8), 0, 0});
    d.insert(d.end(), r.begin(), r.end());
  }
  return d;
}

// Parts of the game's code that take the number out of a hit: run from `from` to one of two places.
static uint32_t g_out, g_out_eax, g_out_ecx, g_out_edx, g_back_esp;
static __declspec(naked) void OutA() { __asm { mov g_out, 1 } __asm { mov g_out_eax, eax } __asm { mov g_out_ecx, ecx } __asm { mov g_out_edx, edx } __asm { mov esp, g_back_esp } __asm { ret } }
static __declspec(naked) void OutB() { __asm { mov g_out, 2 } __asm { mov g_out_eax, eax } __asm { mov g_out_ecx, ecx } __asm { mov g_out_edx, edx } __asm { mov esp, g_back_esp } __asm { ret } }
static __declspec(naked) void Enter() { __asm { mov g_back_esp, esp } __asm { push ebp } __asm { jmp eax } }
static __declspec(naked) void EffectOfRow() { __asm { mov eax, esi } __asm { push 0x4FC1C9 } __asm { ret } }  // ESI = row
static uint32_t Part(uint32_t from, uint32_t a, uint32_t b, Regs r) {
  uint8_t old_a[5], old_b[5];
  std::memcpy(old_a, reinterpret_cast<void*>(a), 5), std::memcpy(old_b, reinterpret_cast<void*>(b), 5);
  Jump(a, OutA);
  if (a != b) Jump(b, OutB);
  g_out = 0;
  r.eax = from;
  Call(Ptr(&Enter), r);
  std::memcpy(reinterpret_cast<void*>(b), old_b, 5), std::memcpy(reinterpret_cast<void*>(a), old_a, 5);
  return g_out;
}
static void NumbersInHits(uint32_t count, bool patched) {
  static uint8_t hit[0x80];
  for (uint32_t n = 0; n < count; ++n) {
    At<uint16_t>(hit, 0x50) = static_cast<uint16_t>(n);
    SetActor(0, 0);  // action 0x140 at frame 0: the five special rows go to the second place
    const bool special = n == 13 || n == 14 || n == 34 || n == 95 || n == 206;
    if (n > 256 && !patched) break;
    if (!special) CHECK(Part(0x50C2AB, 0x50C32D, 0x50C3A6, {0, 0, Ptr(&g_actor), 0, 0, Ptr(hit)}) == (n == 256 ? 1u : 2u));
    if (n == 256) continue;
    const uint32_t flags = At<uint32_t>(Table() + n * kRow, 0x40);
    CHECK(Part(0x50BEA3, 0x50BEC9, 0x50BEC9, {0, 0, n, Ptr(hit), 0, 0}) == 1 && g_out_eax == flags);  // damage on a horse
    CHECK(Part(0x4DB590, 0x4DB5B9, 0x4DB5DA, {0, n, 0, 0, 0, 0}) == 1 && g_out_edx == flags);         // damage
  }
}

static void BadFiles(const std::filesystem::path& work, const Bytes& good) {
  const auto file = work / L"bad.bin";
  const auto bad = [&](const Bytes& d) {
    WriteAll(file, d);
    return dw6::game::CheckGuestBullets(file.wstring(), true) != nullptr;
  };
  CHECK(!bad(good));
  int refused = 0, taken = 0;
  for (size_t n = 0; n < good.size(); n += n < 16 ? 1 : 7) CHECK(bad(Bytes(good.begin(), good.begin() + n)));
  Bytes d = good;
  d.push_back(0);
  CHECK(bad(d));
  d.resize(good.size() + 100000);
  CHECK(bad(d));
  // every byte with a few other values: a wrong head or a wrong number is refused, a row only by its rules
  for (size_t at = 0; at < good.size(); ++at)
    for (int v : {0x00, 0x01, 0x7F, 0x80, 0xFF, good[at] ^ 0x10}) {
      if (good[at] == v) continue;
      d = good;
      d[at] = static_cast<uint8_t>(v);
      const bool no = bad(d);
      ++(no ? refused : taken);
      const size_t in = at < 8 ? 0 : (at - 8) % 0x68;
      if (at < 8 || in == 1 || in == 6 || in == 7) CHECK(no);
      if (at >= 8 && in - 8 == 0x0E && (v == 0 || v == 0xFF)) CHECK(no);
    }
  std::printf("damaged files: %d refused, %d with an allowed other value\n", refused, taken);
  CHECK(bad(Pack({{1, Row(10, 5, 0, 1, 0x10000, 2)}, {2, Row(10, 5, 0, 1, 0x10000, 1)}})));  // without end
  CHECK(bad(Pack({{1, Row(10, 5, 0, 1, 0x10000, 1)}})));
  CHECK(!bad(Pack({{1, Row(10, 5, 0, 1, 0, 1)}})));                                          // does not follow at all
  CHECK(!bad(Pack({{1, Row(10, 5, 0, 1, 0x10000, 2)}, {2, Row(10, 5, 0, 1, 0x10000, 3)}, {3, Row(1, 5, 0, 1, 0)}})));
  CHECK(bad(Pack({{2, Row(10, 5, 0, 1, 0)}, {1, Row(10, 5, 0, 1, 0)}})));
  CHECK(bad(Pack({{255, Row(10, 5, 0, 1, 0)}})));
  std::vector<std::pair<int, Bytes>> many;
  for (int i = 0; i < 65; ++i) many.push_back({i, Row(10, 5, 0, 1, 0)});
  CHECK(bad(Pack(many)));
  const Bytes still = Row(10, 5, 0, 1, 0), grows = Row(10, 5, 0, 1, 8);
  CHECK(!bad(Pack({{1, grows}}, 1, 2000)) && bad(Pack({{1, grows}}, 1, 2001)) && bad(Pack({{1, still}}, 1, 1)));
  CHECK(!bad(Pack({{1, still}}, 1, 0, 0x7C)) && !bad(Pack({{1, still}}, 1, 0, 0x122)));
  CHECK(bad(Pack({{1, still}}, 1, 0, 0x7B)) && bad(Pack({{1, still}}, 1, 0, 0x123)));
  CHECK(bad({'D', 'W', 'B', 'T', 1, 0, 0, 0}));
  CHECK(bad({}));
  std::filesystem::create_directory(work / L"folder.bin");
  CHECK(dw6::game::CheckGuestBullets((work / L"folder.bin").wstring(), false) != nullptr);
  CHECK(dw6::game::CheckGuestBullets((work / L"nothing.bin").wstring(), true) != nullptr);
  CHECK(dw6::game::CheckGuestBullets((work / L"nothing.bin").wstring(), false) == nullptr);
}

// The two calls of FUN_0051ff50 in FUN_0051c060 (its channels), run as they are there, with feet at any height.
static void RunningOfficer(const std::filesystem::path& work) {
  static uint32_t chain[4][16];
  static int16_t bones[6 + 17];
  static float feet[4][16];  // [0] = the bone that a skeleton does not have
  bones[3] = 17, bones[6 + 15] = 1, bones[6 + 16] = 2;
  At<uint32_t>(g_skeleton, 0x3C) = Ptr(chain[0]), chain[0][0x30 / 4] = Ptr(chain[1]), chain[1][0xC / 4] = Ptr(chain[2]);
  chain[2][0] = Ptr(chain[3]), chain[3][0] = Ptr(bones), At<uint32_t>(g_skeleton, 0x40) = Ptr(feet[1]);
  constexpr float kX = 300.0f, kGround = -40.0f, kZ = 700.0f;
  int owner = 5;
  const auto step = [&](int which, int action, float left, float right, uint32_t from) {
    SetActor(which, which ? kGuestSet : kStockSet, owner);
    SetAttack(which, -1, -1);
    At<int16_t>(g_actor.raw, 0x58) = static_cast<int16_t>(action);
    At<float>(g_actor.raw, 0x14) = kX, At<float>(g_actor.raw, 0x18) = kGround, At<float>(g_actor.raw, 0x1C) = kZ;
    feet[2][12] = kX - 10, feet[2][13] = kGround + left, feet[2][14] = kZ + 4;
    feet[3][12] = kX + 30, feet[3][13] = kGround + right, feet[3][14] = kZ + 8;
    CHECK(Part(from, from == 0x51C177 ? 0x51C180 : 0x51C227, from == 0x51C177 ? 0x51C180 : 0x51C227,
               {0, 0, 0, Ptr(g_context), Ptr(&g_actor), Ptr(g_skeleton)}) == 1);
    Mix(&g_actor, sizeof g_actor), Mix(g_skeleton, sizeof g_skeleton), Mix(g_context, sizeof g_context);
    MixList();
  };
  constexpr uint32_t kSites[] = {0x51C177, 0x51C21E};
  const auto all = [&](int which) {
    g_hash = 0xCBF29CE484222325ull;
    for (uint32_t site : kSites)
      for (int action = 0; action < 0x200; ++action) {
        std::memset(g_list, 0, sizeof g_list);
        step(which, action, 50, 60, site);
        CHECK(!Bullet(0));
      }
    return g_hash;
  };
  constexpr int kLife = 9, kLows[] = {99, 102, 105, 107, 112, 113, 23, 27, 29, 31, 34, 40, 51, 52, 101, 106, 122};
  MakeHeap(0x200000);
  g_res[0xA0 / 4] = 0;
  LoadBattle();
  const uint64_t stock = all(0), guest = all(1);

  std::vector<std::pair<int, Bytes>> rows;
  for (int i = 0; i < static_cast<int>(std::size(kLows)); ++i) rows.push_back({i, Row(kLife, 5, 0, 1, 1u << 4 | 1u << 18)});
  rows.push_back({254, Row(kLife, 5, 0, 1, 1u << 4 | 1u << 5 | 1u << 8 | 1u << 9 | 1u << 18)});
  Bytes file = Pack(rows);
  for (size_t i = 0; i < rows.size(); ++i) At<uint16_t>(file.data(), 8 + i * 0x68 + 4) = static_cast<uint16_t>(i + 1 < rows.size() ? kLows[i] : 113);
  WriteAll(work / "run.bin", file);
  const char* why = dw6::game::CheckGuestBullets((work / "run.bin").wstring(), true);
  if (why) std::printf("run.bin %s\n", why);
  CHECK(!why && dw6::game::AddGuestBullets(kGuestSet, (work / "run.bin").wstring()));
  CHECK(Ref<uint8_t>(0x51C17B) == 0xE8 && Ref<uint32_t>(0x51C17C) != 0x3DD0 && Ref<uint32_t>(0x51C223) != 0x3D29);
  LoadBattle();
  CHECK(all(0) == stock);  // an officer of the game: nothing changes

  // the effect that each row gets, by the code of FUN_004fc1b0
  for (size_t i = 0; i < rows.size(); ++i) {
    const uint8_t* row = Table() + (257 + i) * kRow;
    CHECK(Part(Ptr(&EffectOfRow), 0x4FC1D5, 0x4FC226, {0, 0, 0, 0, Ptr(row), 0}) == 1);
    CHECK(static_cast<int>(g_out_ecx) + 0x7C == (i + 1 < rows.size() ? kLows[i] : 113) && g_out_eax == Ptr(row));
  }
  for (int byte = 0; byte < 256; ++byte) {  // and a row of the game with any byte there
    uint8_t row[kRow] = {};
    row[0x51] = static_cast<uint8_t>(byte);
    const uint32_t out = Part(Ptr(&EffectOfRow), 0x4FC1D5, 0x4FC226, {0, 0, 0, 0, Ptr(row), 0});
    CHECK(out == (byte < 0xA7 + static_cast<int>(std::size(kLows)) ? 1u : 2u));
    if (byte < 0xA7) CHECK(g_out_ecx == static_cast<uint32_t>(byte));
  }

  int actions = 0;
  for (uint32_t site : kSites)
    for (int action = 0; action < 0x200; ++action) {
      std::memset(g_list, 0, sizeof g_list);
      step(1, action, 50, 60, site);
      const bool runs = (action >= 1 && action <= 6) || action == 0x15D || action == 0x15E || action == 0x160 || action == 0x161;
      CHECK(Bullets() == static_cast<int>(runs) && (!runs || NumberOf(0) == 257 + static_cast<int>(rows.size()) - 1));
      actions += runs;
    }
  CHECK(actions == 20 && guest);
  // heights: the lower of the two feet counts
  for (const auto& [left, right, there] : {std::tuple{12.0f, 60.0f, 0}, {60.0f, 12.0f, 0}, {27.0f, 90.0f, 0}, {29.0f, 90.0f, 1}, {90.0f, 75.0f, 1},
                                           {80.0f, 77.0f, 0}, {-50.0f, 60.0f, 0}, {NAN, NAN, 0}}) {
    std::memset(g_list, 0, sizeof g_list);
    step(1, 1, left, right, kSites[1]);
    CHECK(Bullets() == there);
    if (!there) continue;
    const float low = left < right ? left : right, *at = reinterpret_cast<const float*>(Bullet(0));
    CHECK(at[0] == kX + 10 && at[1] == kGround + low && at[2] == kZ + 6 && At<int16_t>(Bullet(0), 0x78) == owner);
  }
  for (int nobody : {-1, 0x96, 0x200}) {  // not an officer: he would get one more in every frame
    std::memset(g_list, 0, sizeof g_list);
    owner = nobody;
    step(1, 1, 50, 60, kSites[1]);
    CHECK(!Bullet(0));
  }
  owner = 5;
  // he runs: one picture, always at its place, that hits nobody; he stops: it stays for its life
  std::memset(g_list, 0, sizeof g_list);
  std::memset(g_units, 0, sizeof g_units);
  At<int16_t>(g_units, 0x46E48) = At<int16_t>(g_units, 0x46E4A) = -1;
  g_units[5 * 0x2D8 + 0x1410 + 0x3A] = 1;
  g_hits.clear();
  const auto as_officer = [&](float height) {
    step(0, 1, 0, 0, kSites[1]);  // (sets the scene, an officer of the game gets nothing)
    SetActor(1, kGuestSet, 5);
    At<int16_t>(g_actor.raw, 0x58) = 1;
    At<float>(g_actor.raw, 0x14) = kX, At<float>(g_actor.raw, 0x18) = kGround, At<float>(g_actor.raw, 0x1C) = kZ;
    feet[2][13] = feet[3][13] = kGround + height;
    Part(kSites[1], 0x51C227, 0x51C227, {0, 0, 0, Ptr(g_context), Ptr(&g_actor), Ptr(g_skeleton)});
  };
  for (int i = 0; i < 100; ++i) {
    as_officer(40.0f + i % 7);
    CHECK(Bullets() == 1 && reinterpret_cast<const float*>(Bullet(0))[1] == kGround + 40 + i % 7);
    Tick();
    CHECK(Bullets() == 1);
  }
  int left = 0;
  for (; Bullet(0) && left < 100; ++left) as_officer(12), Tick();
  CHECK(left >= kLife - 1 && left <= kLife + 1 && g_hits.empty());
  std::printf("picture under a runner: 100 frames one bullet, gone %d frames after\n", left);
}

// A row with 0xFE as its model shows what he holds, and what bursts hits his enemies alone.
static void ThrownWeapon(const std::filesystem::path& work, const Bytes& stock) {
  constexpr int kModel = 0x50, kBomb = 100, kBurst = 101, kOwner = 5;
  // flags of a thrown thing: falls (2), flies where he looks (9), leaves the next row behind at its end (16)
  Bytes bomb = Row(60, 20, 18, 5, 1u << 2 | 1u << 9 | 1u << 16, kBurst), burst(stock.begin() + 24 * kRow, stock.begin() + 25 * kRow);
  bomb[kModel] = 0xFE;
  const auto file = work / "hand.bin";
  for (int model = 0; model < 256; ++model) {  // no other model may be named
    bomb[kModel] = static_cast<uint8_t>(model);
    WriteAll(file, Pack({{kBomb, bomb}, {kBurst, burst}}));
    CHECK((dw6::game::CheckGuestBullets(file.wstring(), true) == nullptr) == (model >= 0xFE));
  }
  bomb[kModel] = 0xFE;
  WriteAll(file, Pack({{kBomb, bomb}, {kBurst, burst}}));
  CHECK(dw6::game::AddGuestBullets(kGuestSet, file.wstring()));
  MakeHeap(0x200000);
  g_res[0xA0 / 4] = 0;
  LoadBattle();
  const uint8_t* mine = Table() + 257 * kRow;
  CHECK(mine[kModel] == 0xFF && mine[kRow + kModel] == 0xFF);  // nobody has thrown yet

  static uint8_t weapon[0xA4];
  const auto attack = [&](int which, Spawner spawner) {
    std::memset(g_list, 0, sizeof g_list);
    SetActor(which, which ? kGuestSet : kStockSet);
    At<uint32_t>(g_actor.raw, 0x264) = Ptr(weapon);
    SetAttack(which, kBomb, -1);
    Attack(spawner);
  };
  for (Spawner spawner : {kFromBody, kSimple}) {
    for (int model = 0; model < 256; ++model) {
      weapon[10] = static_cast<uint8_t>(model), At<uint32_t>(weapon, 4) = 1;
      attack(1, spawner);
      const bool special = model == 0xA2 || model == 0xAE || model == 0xB1 || model == 0xBA || model == 0xBD || model >= 0xC0;
      CHECK(NumberOf(0) == 257 && mine[kModel] == (special ? 0xFF : model) && At<uint32_t>(Bullet(0), 0x70) == Ptr(mine));
    }
    weapon[10] = 55;
    attack(1, spawner);
    CHECK(mine[kModel] == 55);
    attack(0, spawner);  // an officer of the game throws the game's row 100
    CHECK(NumberOf(0) == kBomb && mine[kModel] == 55 && !std::memcmp(Table(), stock.data(), stock.size()));
    At<uint32_t>(weapon, 4) = 0;  // its model was not found: the old number does not stay
    attack(1, spawner);
    CHECK(mine[kModel] == 0xFF);
  }
  // with an empty hand
  SetActor(1, kGuestSet);
  std::memset(g_list, 0, sizeof g_list);
  Attack(kFromBody);
  CHECK(NumberOf(0) == 257 && mine[kModel] == 0xFF);

  // Two sides with the game's own functions for them: he (side 0) in the middle of an ally, enemies near him and one out of reach
  static uint8_t forces[0x40000];
  static uint32_t rules[0x40];  // of the battle; without them the game makes some and registers their end
  Ref<uint32_t>(0x75C4DC) = Ptr(rules);
  Ref<uint32_t>(0x75C4A0) = Ref<uint32_t>(0x75C4B0) = Ptr(rules);  // no map: the ground is where a thing is
  Ref<uint32_t>(0x75C4C8) = Ptr(forces);
  At<uint32_t>(forces, 0 * 0xDC + 0x18) = 1u << 1, At<uint32_t>(forces, 1 * 0xDC + 0x18) = 1u << 0;
  g_vtable[0xC0 / 4] = 0x4E38F0, g_vtable[0xC4 / 4] = 0x4E3930;
  const auto who = [&](int i, int number, int side, float x, float z) {
    uint8_t* e = g_enemies[i].raw;
    At<int16_t>(e, 0x38) = static_cast<int16_t>(number);
    At<float>(e, 0x14) = x, At<float>(e, 0x1C) = z;
    At<uint32_t>(forces, number * 0x2C + 0x32210) = side;
  };
  for (int i = 0; i < 12; ++i) who(i, 20 + i, 1, 0, 5000.0f + 100 * i);
  who(0, kOwner, 0, 0, 200);  // he has run after his bomb and stands where it bursts
  who(1, 21, 0, 20, 230), who(2, 22, 1, 0, 250), who(3, 23, 1, 50, 240), who(4, 24, 0, -40, 250);
  std::memset(g_units, 0, sizeof g_units);
  At<int16_t>(g_units, 0x46E48) = At<int16_t>(g_units, 0x46E4A) = -1;
  g_units[kOwner * 0x2D8 + 0x1410 + 0x3A] = 1;
  for (int own : {kBomb, kBurst})
    for (Spawner spawner : {kFromBody, kSimple})
      for (int side : {0, 1}) {
        if (own == kBurst && spawner == kFromBody) continue;  // starts at the bone, which is not where he stands
        At<uint32_t>(forces, kOwner * 0x2C + 0x32210) = side;
        SetActor(1, kGuestSet, kOwner);
        At<float>(g_actor.raw, 0x1C) = own == kBurst ? 230.0f : 0.0f;
        SetAttack(1, own, -1);
        g_struck.clear();
        const Run r = Fly(spawner);
        std::vector<int> struck = g_struck;
        std::sort(struck.begin(), struck.end());
        struck.erase(std::unique(struck.begin(), struck.end()), struck.end());
        std::printf("by side %d, row %d: %d frames, %zu hits, struck:", side, own, r.ticks, r.hits.size());
        for (int i : struck) std::printf(" %d", i);
        std::printf("\n");
        if (own == kBomb) CHECK(r.numbers == std::vector<int>({257, 258}));
        CHECK(struck == (side ? std::vector<int>({1, 4}) : std::vector<int>({2, 3})));
      }
  // the list above has the owner in it, and he is in reach: another owner of the other side does hit him
  At<uint32_t>(forces, kOwner * 0x2C + 0x32210) = 0;
  At<uint32_t>(forces, 6 * 0x2C + 0x32210) = 1;
  g_units[6 * 0x2D8 + 0x1410 + 0x3A] = 1;
  SetActor(1, kGuestSet, 6);
  At<float>(g_actor.raw, 0x1C) = 230.0f;
  SetAttack(1, kBurst, -1);
  g_struck.clear();
  Fly(kSimple);
  CHECK(std::find(g_struck.begin(), g_struck.end(), 0) != g_struck.end());
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 5) return std::printf("arguments\n"), 2;
  if (std::strcmp(argv[argc - 1], "child")) return RunChild();
  const std::string game = argv[1];
  const std::filesystem::path work = argv[3];
  if (!MapExe((game + "\\DW6_WIN.exe").c_str())) return 2;

  // As in loose_files_test: the reader's side calls (they draw) say no, the settings objects are zero.
  static uint8_t zeros[0x1000];
  for (uint32_t a : {0x401080u, 0x402B70u, 0x402BE0u}) Put(a, {0x32, 0xC0, 0xC3});
  for (uint32_t a : {0x4035B0u, 0x407820u}) Put(a, {0xB8, 0, 0, 0, 0, 0xC3}), Ref<uint32_t>(a + 1) = Ptr(zeros);
  Ref<uint32_t>(0x75C3E4) = kArchive;
  Ref<uint8_t>(0x75C40C) = 1;
  MakeScene();
  const std::string option = argc > 6 ? argv[5] : "";
  const bool other = option == "other";
  if (other) Ref<uint8_t>(0x4FB4CC) = 0x64;  // [esp+0x1C] with another SIB byte
  const Bytes code(kExe + 0x1000, kExe + 0x2D0000);

  const Bytes stock = ReadAll(argv[2]);
  if (stock.size() != 256 * kRow) return std::printf("no BulletData\n"), 2;
  std::vector<std::pair<const char*, Bytes>> versions = {{"stock", stock}};
  versions.push_back({"loose file", ReadAll(argv[4])});
  Bytes longer = versions.back().second, shorter(stock.begin(), stock.begin() + 200 * kRow + 7);
  longer.insert(longer.end(), stock.begin() + 40 * kRow, stock.begin() + 83 * kRow);  // 299 rows
  versions.push_back({"299 rows", longer});

  // The entry as it is in the archive, and an archive of our own for the other versions.
  uint32_t packed[4] = {}, offset = 0;
  {
    std::ifstream xf(game + "\\LINKDATA_UK.IDX", std::ios::binary);
    for (uint32_t i = 0; i <= kEntry; ++i) {
      uint32_t r[3] = {};
      xf.read(reinterpret_cast<char*>(r), sizeof r);
      packed[0] = r[0], packed[1] = offset, packed[2] = r[1], packed[3] = r[2];
      offset += ((r[1] ? r[1] : r[0]) + 0x7FF) & ~0x7FFu;
    }
  }
  Bytes own;
  std::vector<uint32_t> at;
  for (const auto& v : versions) at.push_back(static_cast<uint32_t>(own.size())), own.insert(own.end(), v.second.begin(), v.second.end()), own.resize((own.size() + 0x7FF) & ~0x7FFu);
  const auto short_at = static_cast<uint32_t>(own.size());
  own.insert(own.end(), shorter.begin(), shorter.end());
  own.resize(own.size() + 0x800, 0xEE);
  WriteAll(work / "archive.bin", own);
  const std::string own_path = (work / "archive.bin").string();
  const auto use = [&](size_t v) {
    OpenArchive(own_path);
    const uint32_t e[4] = {static_cast<uint32_t>(versions[v].second.size()), at[v], 0, 0};
    std::memcpy(Entry(), e, sizeof e);
  };
  const auto use_packed = [&] { OpenArchive(game + "\\LINKDATA_UK.BIN"), std::memcpy(Entry(), packed, sizeof packed); };
  constexpr uint32_t kHeapSize = 0x200000;

  if (option == "hand") {
    use(0);
    ThrownWeapon(work, stock);
    std::printf("%s\n", g_fail ? "FAILED" : "all checks passed");
    return g_fail != 0;
  }
  if (option == "run") {
    use(0);
    RunningOfficer(work);
    std::printf("%s\n", g_fail ? "FAILED" : "all checks passed");
    return g_fail != 0;
  }
  if (option.size() > 5) {  // a file made by a kit
    const std::wstring path(option.begin(), option.end());
    const char* why = dw6::game::CheckGuestBullets(path, true);
    if (why) return std::printf("%s %s\n", option.c_str(), why), 1;
    CHECK(dw6::game::AddGuestBullets(kGuestSet, path));
    MakeHeap(kHeapSize);
    use(0);
    LoadBattle();
    const Bytes d = ReadAll(option);
    for (size_t p = 8; p < d.size(); p += 0x68) {
      SetActor(1, 0);
      SetAttack(1, d[p], -1);
      const Run r = Fly(kFromBody);
      std::printf("row %3d is %d: %3d frames, %2zu hits, radius", d[p], r.numbers[0], r.ticks, r.hits.size());
      for (size_t i = 0; i < r.radii.size() && i < 24; ++i) std::printf(" %.0f", r.radii[i]);
      std::printf("\n");
      uint32_t flags;
      std::memcpy(&flags, &d[p + 8 + 0x40], 4);
      if (!(flags & 1u << 2)) continue;
      std::memset(g_list, 0, sizeof g_list);  // it falls: its way forward and down, nobody near
      SetActor(1, 0);
      SetAttack(1, d[p], -1);
      g_first_enemy = 11;
      Attack(kFromBody);
      const float height = At<float>(Bullet(0), 4);
      std::printf("        falls: after frame, way, down");
      for (int i = 0; i <= 30 && NumberOf(0) == r.numbers[0]; ++i, Tick())
        if (i % 10 == 0) std::printf("  %d %.0f %.1f", i, std::hypot(At<float>(Bullet(0), 0), At<float>(Bullet(0), 8)), height - At<float>(Bullet(0), 4));
      std::printf("\n");
      g_first_enemy = 0;
    }
    return g_fail != 0;
  }

  // ---- without a guest: what the game does by itself
  struct Pass { std::vector<uint64_t> stock_set, guest_set, lives; };
  std::vector<Pass> plain;
  size_t hits = 0, followed = 0;
  for (size_t v = 0; v < versions.size(); ++v) {
    MakeHeap(kHeapSize);
    g_res[0xA0 / 4] = 0;
    use(v);
    LoadBattle();
    CHECK(Table() && !std::memcmp(Table(), versions[v].second.data(), versions[v].second.size()));
    int longest = 0;
    plain.push_back({AllRows(0, kStockSet, &hits, &followed), AllRows(1, kGuestSet, &hits, &followed), WholeLives(0, &longest)});
    std::printf("%s: longest life %d frames\n", versions[v].first, longest);
    CHECK(longest >= 10000);
    CHECK(plain[v].stock_set == AllRows(0, kStockSet, &hits, &followed));  // the scene repeats itself exactly
    if (!v) NumbersInHits(257, false);
  }
  std::printf("game alone: %zu attacks, %zu hits, %zu with a following bullet\n", plain.size() * 3 * 255 * 6, hits, followed);
  CHECK(hits > 1000 && followed > 20);

  // ---- files, still without a patch
  const Bytes grow = Row(20, 15, 0, 12, 0x108 | 0x20);  // a circle that grows by 15 a frame
  const Bytes shot = Row(12, 60, 30, 33, 0x10000, 144);
  const Bytes wave = Row(15, 30, 0, 12, 0x108 | 0x20);  // from 60 to 510
  Bytes wave_in_table = wave;
  wave_in_table[0x51] = 200 - 0x7C;
  const Bytes good = Pack({{5, grow}, {143, shot}, {144, Row(8, 60, 20, 7, 0x10000, 60)}, {240, wave}}, 240, 60, 200);
  BadFiles(work, good);
  const auto file = work / "bullets.bin", file2 = work / "bullets2.bin";
  WriteAll(file, good);
  CHECK(!dw6::game::CheckGuestBullets(file.wstring(), true));
  CHECK(dw6::game::AddGuestBullets(65, (work / L"nothing.bin").wstring()));
  CHECK(!dw6::game::AddGuestBullets(65, (work / L"bad.bin").wstring()));
  CHECK(!std::memcmp(kExe + 0x1000, code.data(), code.size()));

  // a write that fails half-way leaves the game as it was
  for (int k = 1; k <= 5; ++k) {
    g_writes = 0, g_refuse_write = k;
    CHECK(!dw6::game::AddGuestBullets(kGuestSet, file.wstring()));
    CHECK(!std::memcmp(kExe + 0x1000, code.data(), code.size()));
  }
  g_refuse_write = 0;
  // another version of the game
  At<uint8_t>(kExe, 0x11F688) ^= 1;
  CHECK(dw6::game::CheckGuestBullets(file.wstring(), true) != nullptr && !dw6::game::AddGuestBullets(kGuestSet, file.wstring()));
  At<uint8_t>(kExe, 0x11F688) ^= 1;
  CHECK(!std::memcmp(kExe + 0x1000, code.data(), code.size()));

  // ---- with him
  CHECK(dw6::game::AddGuestBullets(kGuestSet, file.wstring()));
  CHECK(!dw6::game::CheckGuestBullets(file.wstring(), true));  // may be asked again
  size_t changed = 0;
  for (size_t i = 0; i < code.size(); ++i) changed += kExe[0x1000 + i] != code[i];
  std::printf("with a guest: %zu bytes of the exe differ\n", changed);
  CHECK(changed > 0 && changed <= (other ? 48u : 58u));
  CHECK(Ref<uint8_t>(0x4FB4C4) == (other ? 0x66 : 0xE9));

  const auto test_own = [&](size_t v) {
    const uint32_t rows = static_cast<uint32_t>(versions[v].second.size()) / kRow, first = std::max(257u, rows);
    CHECK(!std::memcmp(Table(), versions[v].second.data(), versions[v].second.size()));
    CHECK(!std::memcmp(Table() + (first + 3) * kRow, wave_in_table.data(), kRow));
    CHECK(!std::memcmp(Table() + first * kRow, grow.data(), kRow) && !std::memcmp(Table() + (first + 1) * kRow, shot.data(), kRow));
    const int n5 = first, n143 = first + 1, n144 = first + 2, n240 = first + 3;
    size_t h = 0, f = 0;
    CHECK(AllRows(0, kStockSet, &h, &f) == plain[v].stock_set);
    int longest = 0;
    CHECK(WholeLives(0, &longest) == plain[v].lives);
    // The set in actor+0xC is not what counts, only the motion data he uses.
    CHECK(AllRows(0, kGuestSet, &h, &f) == plain[v].stock_set);
    for (int row = 0; row < 255; ++row)
      for (int s = 0; s < 2; ++s)
        for (int channel = 0; channel < 2; ++channel) {
          const int own_number = row == 5 ? n5 : row == 143 ? n143 : row == 144 ? n144 : row == 240 ? n240 : -1;
          SetActor(1, 0);
          SetAttack(1, channel ? -1 : row, channel ? row : -1);
          const Run r = Fly(static_cast<Spawner>(s), 40);
          if (own_number < 0) {
            SetActor(1, kGuestSet);
            CHECK(Fly(static_cast<Spawner>(s), 40).hash == plain[v].guest_set[row * 6 + s * 3 + channel]);
            continue;
          }
          CHECK(!r.numbers.empty() && r.numbers[0] == own_number);
          CHECK(!r.hits.empty());
          for (uint32_t x : r.hits) CHECK(x >= first || x == 60);
          if (row == 5) CHECK(r.numbers.size() == 1 && r.ticks == 20 + 1 && r.hits.size() > 5);
          if (row == 5 || row == 240) {
            const float from = row == 5 || other ? 0.0f : 60.0f, by = row == 5 ? 15.0f : 30.0f;
            CHECK(r.radii.size() == (row == 5 ? 20u : 15u));
            for (size_t i = 0; i < r.radii.size(); ++i) CHECK(r.radii[i] == from + by * (i + 1));
          }
          g_first_enemy = 12;
          const Run free = Fly(static_cast<Spawner>(s));
          g_first_enemy = 0;
          CHECK(free.hits.empty());
          if (row == 143) CHECK(free.numbers == std::vector<int>({n143, n144, 60}));  // own, own, the game's
        }
    // both channels at once; on a horse the horse's rows
    SetActor(1, 0);
    SetAttack(1, 5, 6);
    std::memset(g_list, 0, sizeof g_list);
    Attack(kFromBody);
    CHECK(Bullets() == 2 && NumberOf(0) == n5 && NumberOf(1) == 6);
    CHECK(At<uint32_t>(Bullet(0), 0x70) == Ptr(Table() + n5 * kRow));
    At<uint32_t>(g_actor.raw, 0xE8) = 1u << 19;
    for (const auto& [set, row] : {std::pair{0x34, 8}, std::pair{0x35, 10}, std::pair{kGuestSet, n5}}) {
      g_actor.raw[0xC] = static_cast<uint8_t>(set);
      SetAttack(1, 5, -1);
      std::memset(g_list, 0, sizeof g_list);
      Attack(kFromBody);
      CHECK(NumberOf(0) == row);
    }
    std::memset(g_list, 0, sizeof g_list);
    Attack(kSimple);
    CHECK(NumberOf(0) == 8);
    // motion data of another one (his partner in a clash): the set of that data
    static Actor partner;
    std::memset(&partner, 0, sizeof partner);
    At<uint32_t>(partner.raw, 0x15C) = Ptr(g_motion[1]);
    SetActor(0, 0);
    At<uint32_t>(g_actor.raw, 0xE8) = 0x20;
    At<uint32_t>(g_actor.raw, 0x224) = Ptr(&partner);
    std::memset(g_list, 0, sizeof g_list);
    Attack(kFromBody);
    CHECK(NumberOf(0) == n5);
    NumbersInHits(first + 4, true);
  };
  for (size_t v = 0; v < versions.size(); ++v) {
    MakeHeap(kHeapSize);
    use(v);
    g_res[0xA0 / 4] = 0;
    uint32_t after = 0;
    for (int battle = 0; battle < 6; ++battle) {
      LoadBattle();  // frees the one before
      if (battle) CHECK(FreeBytes() == after);
      after = FreeBytes();
    }
    const uint32_t rows = std::max(257u, static_cast<uint32_t>(versions[v].second.size()) / kRow) + 4;
    std::printf("%s: %u bytes of the heap, %u for the table alone\n", versions[v].first, kHeapSize - after,
                static_cast<uint32_t>(versions[v].second.size()));
    CHECK(kHeapSize - after <= rows * kRow + 0x30);
    test_own(v);
  }

  // the packed entry of the archive itself
  MakeHeap(kHeapSize);
  use_packed();
  g_res[0xA0 / 4] = 0;
  LoadBattle();
  CHECK(Table() && !std::memcmp(Table(), stock.data(), stock.size()));
  std::printf("entry in LINKDATA: %u bytes, packed %u\n", packed[0], packed[2]);
  test_own(0);

  // a file with fewer rows than the game uses: the missing ones are empty
  MakeHeap(kHeapSize);
  OpenArchive(own_path);
  const uint32_t e[4] = {static_cast<uint32_t>(shorter.size()), short_at, 0, 0};
  std::memcpy(Entry(), e, sizeof e);
  g_res[0xA0 / 4] = 0;
  LoadBattle();
  CHECK(!std::memcmp(Table(), shorter.data(), shorter.size()));
  CHECK(std::all_of(Table() + shorter.size(), Table() + 257 * kRow, [](uint8_t b) { return !b; }));
  CHECK(!std::memcmp(Table() + 257 * kRow, grow.data(), kRow));

  // The owner leaves: his bullet ends with the next step and nothing of it stays.
  use(0);
  LoadBattle();
  for (bool alive : {true, false}) {
    std::memset(g_units, 0, sizeof g_units);
    At<int16_t>(g_units, 0x46E48) = At<int16_t>(g_units, 0x46E4A) = -1;
    uint8_t* unit = g_units + 5 * 0x2D8 + 0x1410;
    unit[0x3A] = 1;
    SetActor(1, kGuestSet, 5);
    SetAttack(1, 5, -1);
    std::memset(g_list, 0, sizeof g_list);
    Attack(kFromBody);
    Tick();
    CHECK(Bullets() == 1 && NumberOf(0) == 257);
    unit[0x3A] = alive;
    Tick();
    CHECK(Bullets() == (alive ? 1 : 0));
  }

  // No room in the heap for ours: the game's own table, the game's rows, no crash; the next battle has them again.
  MakeHeap(kHeapSize);
  g_res[0xA0 / 4] = 0;
  LoadBattle();
  SetActor(1, kGuestSet);
  SetAttack(1, 143, -1);
  CHECK(Fly(kFromBody).numbers[0] == 258);
  MakeHeap(256 * kRow + 0x40);
  g_res[0xA0 / 4] = 0;
  LoadBattle();
  CHECK(Table() && !std::memcmp(Table(), stock.data(), stock.size()));
  CHECK(Fly(kFromBody).numbers[0] == 143);
  MakeHeap(0x100);
  g_res[0xA0 / 4] = 0;
  LoadBattle();
  CHECK(!Table());
  MakeHeap(kHeapSize);
  LoadBattle();
  CHECK(Fly(kFromBody).numbers[0] == 258);

  // the reader fails (the player ends the game while it loads)
  const uint32_t free_before = (Call(0x4E7BA0, {}, {Ptr(Table())}), g_res[0xA0 / 4] = 0, FreeBytes());
  Put(0x402B70, {0xB0, 0x01, 0xC3});
  LoadBattle();
  CHECK(!Table() && FreeBytes() == free_before);
  Put(0x402B70, {0x32, 0xC0, 0xC3});

  // the full number of guests
  std::vector<std::pair<int, Bytes>> many;
  for (int i = 0; i < 64; ++i) many.push_back({i * 3 + 2, grow});  // 5 and 143 are also numbers of the first guest
  WriteAll(file2, Pack(many));
  for (int g = 1; g < 16; ++g) CHECK(dw6::game::AddGuestBullets(kGuestSet + g, file2.wstring()));
  CHECK(!dw6::game::AddGuestBullets(kGuestSet + 16, file2.wstring()));
  MakeHeap(kHeapSize);
  LoadBattle();
  std::printf("16 guests: %u bytes of the heap\n", kHeapSize - FreeBytes());
  g_bank[1] = kGuestSet + 15;  // the first entry is the 16th guest now
  SetActor(0, 0);
  SetAttack(0, 191, -1);
  const Run last = Fly(kFromBody);
  CHECK(last.numbers == std::vector<int>({257 + 4 + 15 * 64 - 1}) && !last.hits.empty() && last.hits[0] == 1220);
  SetActor(1, 0);
  SetAttack(1, 143, -1);
  CHECK(Fly(kFromBody).numbers[0] == 258);
  g_bank[1] = kGuestSet + 1;
  SetActor(0, 0);
  SetAttack(0, 143, -1);
  CHECK(Fly(kFromBody).numbers[0] == 257 + 4 + 47);
  // the battle ends: the table goes back to the heap
  Call(0x4E7BA0, {}, {Ptr(Table())});
  CHECK(FreeBytes() == kHeapSize);

  std::printf("%s\n", g_fail ? "FAILED" : "all checks passed");
  return g_fail != 0;
}
