// Offline test of game/extra_outfits.cpp, game/outfit_diamonds.cpp and game/outfit_files.cpp (up to nine outfits per
// officer) against the real game code, with the real hooks of game/slot42_content.cpp (Meng Huo) in place or not.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\extra_outfits_test.cpp
//      src\game\transform_clip.cpp src\game\outfit_diamonds.cpp src\game\outfit_files.cpp src\game\slot42_content.cpp src\game\guest_bullets.cpp
//      src\game\movesets.cpp src\game\weapon_kinds.cpp src\game\weapon_models.cpp
//      gdiplus.lib d3d9.lib user32.lib /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   extra_outfits_test.exe <DW6_WIN.exe> <extracted/pc> <empty work folder> <0|1|2> [<outfits> ...]
//
// 0: no added officers, 1: Meng Huo, 2: also Orochi, Jiang Wei and Da Qiao, with files made here.
//
// <outfits>: folders with real files, <officer>\<slot>\ as in mods\outfits. Each pair is checked and loaded once in the
// menus and once in a battle. +<folder>: mods\horses\<horse> with real files. -<folder>: bodies whose fixed cloth
// vertices lack their weights, all to be refused.
//
// Maps the exe's sections at 0x400000 and runs the game's own code: the 14 level tests, the outfit button of the three
// screens, the start of a preview (FUN_005003E0 and its loader thread's function FUN_004FFCD0), the diamonds of the
// four screens, the last body load of a battle (0x40A5AB with FUN_004EEAB0), the start of a unit (FUN_004FDBB0), the
// body and texture lookup of a new draw object (0x507742-0x507785), the mirages of Phantom (FUN_004D6BE0, 0x4D6B90,
// 0x4D69B0, 0x4D6B50) and the release of the banks. The stock results are
// taken from the untouched code first. Stand-ins are the file reader, the memory heap, the hand-over between the two
// threads, the drawing of a sprite and the banks' file handlers; the diamonds' texture is made by the game's own code
// on a real Direct3D 9 device.
#include <d3d9.h>
#include <windows.h>

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iterator>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "game/extra_outfits.cpp"  // its state is read and reset here
#include "game/slot42_content.h"
#include "game/slot42_voice.h"

static std::wstring g_dir;
static std::string g_log;
static int g_fail = 0;
#define CHECK(c) \
  do { \
    if (!(c)) { ++g_fail; std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

namespace dw6::config {
const std::wstring& GameDir() { return g_dir; }
DW6OV_Settings& Get() {
  static DW6OV_Settings s = {};
  return s;
}
}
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
bool WriteMemory(void* p, const void* d, size_t n) { std::memcpy(p, d, n); return true; }
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return std::memcmp(reinterpret_cast<void*>(a), e, n) == 0; }
bool Detour(void* target, void* detour, void** original, const char*) {  // as in slot42_test.cpp
  const auto t = reinterpret_cast<uint32_t>(target);
  const int n = t == 0x4EF840 ? 10 : t == 0x423C10 ? 7 : 6;
  auto* tramp = static_cast<uint8_t*>(VirtualAlloc(nullptr, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  std::memcpy(tramp, target, n);
  const auto jump = [](uint8_t* at, uint32_t to) {
    at[0] = 0xE9;
    *reinterpret_cast<uint32_t*>(at + 1) = to - reinterpret_cast<uint32_t>(at) - 5;
  };
  jump(tramp + n, t + n);
  jump(static_cast<uint8_t*>(target), reinterpret_cast<uint32_t>(detour));
  *original = tramp;
  return true;
}
}
namespace dw6::game {
int RegisterVirtualFile(const std::wstring&) { static int n = 0; return n++; }
bool VirtualFileRange(int id, uint32_t* off, uint32_t* size) { *off = 0x10000u * id; *size = 5000u + id; return true; }
void OnArchiveOpened(void (*)()) {}
bool InstallSlot42Voice(uint32_t) { return true; }
int32_t Slot42VoiceGroup(int, int32_t (*)[18], int, int32_t stand_in) { return stand_in; }
static const uint8_t* g_own_records = nullptr;
const uint8_t* Slot42Records() { return g_own_records; }
std::wstring SaveFolderFile(const wchar_t* name) { return g_dir + name; }
uint32_t SaveCrc32(const void* data, size_t n) {
  uint32_t c = ~0u;
  for (size_t i = 0; i < n; ++i) {
    c ^= static_cast<const uint8_t*>(data)[i];
    for (int k = 0; k < 8; ++k) c = c >> 1 ^ (c & 1 ? 0xEDB88320 : 0);
  }
  return ~c;
}
}

template <typename T>
static T& At(uintptr_t a) { return *reinterpret_cast<T*>(a); }
static uintptr_t Addr(const void* p) { return reinterpret_cast<uintptr_t>(p); }
static uint32_t& SizeOf(uint32_t entry) { return At<uint32_t>(0x775808 + 0x240 + entry * 0x14); }

// ---- stand-ins: files, and the banks' handlers ---------------------------------------------------------------
struct Part { uint32_t pad[2]; uint16_t flags, pad2; uint32_t pad3; float bias; };
struct Resource { uint32_t entry, live, count, pad; Part** parts; Part* list[2]; Part part[2]; };
static_assert(offsetof(Resource, count) == 8 && offsetof(Resource, parts) == 0x10);

static std::vector<uint32_t> g_read;  // entries read, in order
static std::set<uint32_t> g_missing;
static std::map<uint8_t*, uint32_t> g_files;  // read and not yet handed to a bank -> entry
static int g_live = 0, g_stopped = 0, g_stops = 0;
static bool g_preview = false, g_aborted = false;
static uint32_t g_refuse = 0;  // an entry whose file the bank cannot use
// What the player does on the main thread, while the loader has read or is converting for the n-th time.
static int g_meanwhile_at = -1;
static std::function<void()> g_meanwhile;
static void Meanwhile() {
  if (g_meanwhile_at >= 0 && g_meanwhile_at-- == 0) g_meanwhile();
}
static bool g_real = false;  // the pair is one from the command line and has no mark
static std::vector<uint8_t> g_own_body, g_own_texture;  // a pair for mods\outfits, before its mark
static std::vector<uint8_t> g_horse_body, g_horse_texture;  // mods\horses\<horse>
// The "entry" of a file of ours. The mark is in the file: the lowest byte of the first matrix, the last pixel.
constexpr uint32_t Own(uint32_t officer, uint32_t slot, uint32_t part) { return 0x10000 | officer << 8 | slot << 4 | part; }

constexpr uint32_t kOwnHorse = 0x20000;

static void* __cdecl ReadFileStub(uint32_t entry, void*, uint32_t, uint32_t) {  // FUN_004026A0
  g_read.push_back(entry);
  Meanwhile();
  if (g_aborted) return nullptr;
  if (g_missing.count(entry)) return nullptr;
  auto* file = new uint8_t[SizeOf(entry)]();
  g_files[file] = entry;
  return file;
}
static const uint8_t* Chunk(const std::vector<uint8_t>& g1m, const char* magic) {
  const uint8_t* p = g1m.data() + At<uint32_t>(Addr(g1m.data()) + 12);
  while (std::memcmp(p, magic, 4) != 0) p += At<uint32_t>(Addr(p) + 8);
  return p;
}
static uint8_t* Mark(std::vector<uint8_t>& file) {
  if (std::memcmp(file.data(), "GT1G", 4) == 0) return &file.back();
  return const_cast<uint8_t*>(Chunk(file, "MM1G")) + 16;
}
static uint8_t g_banks[0x200];
static void* __fastcall ConvertStub(void* bank, void*, uint8_t* file, uint32_t size, uint32_t release, uint32_t key) {
  Meanwhile();
  const auto read = g_files.find(file);
  uint32_t entry;
  if (read != g_files.end()) {
    entry = read->second;
    CHECK(release == 1 && size == SizeOf(entry));
  } else {
    const bool horse = key >> 16 == 0x4458;
    entry = horse ? kOwnHorse | (key & 0x1F) : Own(key >> 8 & 0xFF, key >> 4 & 15, key & 15);
    std::vector<uint8_t> want = horse ? key & 1 ? g_horse_texture : g_horse_body : key & 1 ? g_own_texture : g_own_body;
    CHECK((horse ? (key & 0xFFEE) == 0 : key >> 16 == 0x4457) && release == 0 && size == want.size());
    if (!g_real && !horse) *Mark(want) = static_cast<uint8_t>(key >> 4);
    CHECK(std::memcmp(file, want.data(), size) == 0);  // this officer's file for this slot
  }
  if (g_preview && Addr(bank) < Addr(g_banks) + 0x28) CHECK(g_stopped == 1);  // the main thread waits
  if (release) {
    g_files.erase(file);
    delete[] file;
  }
  if (entry == g_refuse) return nullptr;
  auto* r = new Resource{entry, 1, 2, 0, nullptr, {}, {}};
  for (int i = 0; i < 2; ++i) r->list[i] = &r->part[i], r->part[i].flags = 0xABEE;
  r->parts = r->list;
  ++g_live;
  return r;
}
static void __fastcall ReleaseStub(void*, void*, Resource* r) {
  CHECK(r->live == 1);
  r->live = 0;
  --g_live;
  delete r;
}
static void* g_vtable[3] = {nullptr, reinterpret_cast<void*>(ConvertStub), reinterpret_cast<void*>(ReleaseStub)};

// ---- the battle ----------------------------------------------------------------------------------------------
struct Entry { Resource* resource; uint32_t key, size; };
struct Bank { void* vtable; int capacity, count; Entry* entries; uint32_t flags; };
static uint8_t g_motion_object[0x200], g_manager[0x200], g_players[0x1F4], g_table[57][0xA8];
static std::vector<uint8_t> g_units(0x47000);
static Bank& Models() { return At<Bank>(Addr(g_banks)); }
static Bank& Textures() { return At<Bank>(Addr(g_banks) + 0x14); }

static void NewBank(uintptr_t offset, int capacity) {
  Bank& b = At<Bank>(Addr(g_banks) + offset);
  if (b.entries) return;  // as FUN_004EE840: the texture bank outlives the battle
  b.vtable = g_vtable;
  b.capacity = capacity;
  b.count = 0;
  b.entries = new Entry[capacity];
  for (int i = 0; i < capacity; ++i) b.entries[i] = {nullptr, ~0u, 0};
}
struct Stage { uint32_t officer, outfit; };
static void StageBody(uint32_t model, uint32_t outfit) {  // FUN_004EF0B0 as FUN_004F02F0 calls it, then convert
  reinterpret_cast<void(__stdcall*)(void*, uint32_t, uint32_t)>(0x4EF0B0)(g_banks, model, outfit);
  for (uint32_t bank = Addr(g_banks), end = bank + 0x28; bank < end; bank += 0x14) __asm {
    mov edi, bank
    mov eax, 0x4F0B10
    call eax
  }
}
static void CallLoadSite(int players) {  // push edx; push eax; call FUN_004EEAB0 (or our hook); then a RET we put there
  __asm {
    pushad
    lea eax, g_banks
    mov edx, players
    mov ecx, 0x40A5AB
    call ecx
    popad
  }
}
static std::vector<uint8_t> Snapshot() {  // everything a save is made from, and the unit bytes
  std::vector<uint8_t> s(reinterpret_cast<uint8_t*>(0x775018), reinterpret_cast<uint8_t*>(0x775808));  // flow object
  const auto add = [&s](const void* p, size_t n) {
    s.insert(s.end(), static_cast<const uint8_t*>(p), static_cast<const uint8_t*>(p) + n);
  };
  add(reinterpret_cast<void*>(0x7B2A88), 0x33D18);  // the save in memory
  add(g_table, sizeof g_table);
  add(g_players, sizeof g_players);
  add(g_units.data(), g_units.size());
  return s;
}

// ---- running a piece of a stock function --------------------------------------------------------------------------
struct Cpu { uint32_t edi, esi, ebp, ebx, edx, ecx, eax, flags; };
static Cpu g_in, g_out;
static uint32_t g_start, g_saved_esp, g_frame[32];
static bool g_same_stack;
static uint32_t g_expected_esp;
__declspec(naked) static void SpanExit() {
  __asm {
    mov g_out.edi, edi
    mov g_out.esi, esi
    mov g_out.ebp, ebp
    mov g_out.ebx, ebx
    mov g_out.edx, edx
    mov g_out.ecx, ecx
    mov g_out.eax, eax
    pushfd
    pop g_out.flags
    cmp esp, g_expected_esp
    sete g_same_stack
    mov esp, g_saved_esp
    popad
    ret
  }
}
__declspec(naked) static void SpanEnter() {
  __asm {
    pushad
    mov g_saved_esp, esp
    sub esp, 0x200
    and esp, -16
    mov ecx, 0  // the frame's locals
  copy:
    mov eax, g_frame[ecx * 4]
    mov [esp + ecx * 4], eax
    inc ecx
    cmp ecx, 32
    jb copy
    mov g_expected_esp, esp
    push g_in.flags
    popfd
    mov edi, g_in.edi
    mov esi, g_in.esi
    mov ebp, g_in.ebp
    mov ebx, g_in.ebx
    mov edx, g_in.edx
    mov ecx, g_in.ecx
    mov eax, g_in.eax
    jmp g_start
  }
}
static void Jump(uint32_t at, const void* to) {
  At<uint8_t>(at) = 0xE9;
  At<uint32_t>(at + 1) = Addr(to) - (at + 5);
}
// Runs the code from `from` until it reaches `to`, with these registers and first locals. Its stack pointer must be
// the same at both.
static Cpu Run(uint32_t from, uint32_t to, const Cpu& in, std::initializer_list<uint32_t> frame = {}) {
  uint8_t keep[5];
  std::memcpy(keep, reinterpret_cast<void*>(to), 5);
  Jump(to, SpanExit);
  g_in = in;
  g_in.flags = 0x202;
  std::memset(g_frame, 0, sizeof g_frame);
  std::copy(frame.begin(), frame.end(), g_frame);
  g_start = from;
  SpanEnter();
  std::memcpy(reinterpret_cast<void*>(to), keep, 5);
  CHECK(g_same_stack);
  return g_out;
}
// The same for a whole function without arguments on the stack.
static uint32_t Call(uint32_t function, const Cpu& in) {
  static uint8_t s_code[12] = {0xE8};  // call function / jmp SpanExit
  DWORD old;
  VirtualProtect(s_code, sizeof s_code, PAGE_EXECUTE_READWRITE, &old);
  At<uint32_t>(Addr(s_code) + 1) = function - (Addr(s_code) + 5);
  return Run(Addr(s_code), Addr(s_code) + 5, in).eax;
}

// ---- records ------------------------------------------------------------------------------------------------------
constexpr uint32_t kSave = 0x7B2A88, kFlow = 0x775018;
static bool g_moved = false;  // Meng Huo is on: the records are in our own table
static uint32_t Rec(uint32_t officer) { return (g_moved ? Addr(g_table) : kSave + 0xB58) + officer * 0xA8; }
static uint32_t& Outfit(uint32_t rec) { return At<uint32_t>(rec + 0x8C); }
static uint32_t& Level(uint32_t rec) { return At<uint32_t>(rec + 0x94); }  // from 0
static void SetRec(uint32_t rec, uint32_t level, uint32_t outfit) { Level(rec) = level, Outfit(rec) = outfit; }
static DW6OV_Settings& Settings() { return dw6::config::Get(); }
static bool Logged(const char* text) { return g_log.find(text) != std::string::npos; }
static int Lines() {  // without the one of the officer with one colour, which every start has
  return static_cast<int>(std::count(g_log.begin(), g_log.end(), '\n')) - Logged("has one colour");
}

// ---- files in mods\outfits and save_outfits.dat ---------------------------------------------------------------------
namespace fs = std::filesystem;
static fs::path PairFolder(uint32_t officer, uint32_t slot) {
  static constexpr const wchar_t* kGuest[] = {L"menghuo", L"orochi", L"jiangwei", L"daqiao"};
  static constexpr const wchar_t* kLook[] = {L"dw3", L"dw4", L"dw5", L"dw7", L"dw8", L"evolved"};
  if (officer > 40) return fs::path(g_dir) / L"mods\\guests" / kGuest[officer - 41] / L"outfits" / kLook[slot - 3];
  wchar_t name[40];
  swprintf_s(name, L"mods\\outfits\\%02u\\%u", officer, slot);
  return fs::path(g_dir) / name;
}
static void WritePair(uint32_t officer, uint32_t slot, std::vector<uint8_t> body, std::vector<uint8_t> texture, bool mark = true) {
  const fs::path dir = PairFolder(officer, slot);
  fs::remove_all(dir);
  fs::create_directories(dir);
  const auto put = [&](const wchar_t* file, std::vector<uint8_t>& d) {
    if (d.empty()) return;
    if (mark) *Mark(d) = static_cast<uint8_t>(officer << 4 | slot);
    std::ofstream(dir / file, std::ios::binary).write(reinterpret_cast<const char*>(d.data()), d.size());
  };
  put(L"body.g1m", body);
  put(L"texture.g1t", texture);
}
static void WriteSlots(uint32_t officer, std::initializer_list<uint32_t> slots) {
  for (const uint32_t s : slots) WritePair(officer, s, g_own_body, g_own_texture);
}
static fs::path ChoicePath() { return fs::path(g_dir) / L"save_outfits.dat"; }
static std::vector<uint8_t> Load(const fs::path& p) {
  std::ifstream f(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}
static void Store(const fs::path& p, const std::vector<uint8_t>& d) {
  std::ofstream(p, std::ios::binary).write(reinterpret_cast<const char*>(d.data()), d.size());
}
static int Saved(uint32_t officer) {  // the choice in the file; -1: no file
  const auto d = Load(ChoicePath());
  if (d.empty()) return -1;
  CHECK(d.size() == 84 && std::memcmp(d.data(), "DW6OUTFT", 8) == 0 && !fs::exists(ChoicePath().wstring() + L".tmp"));
  return d.size() == 84 ? d[16 + officer] : -1;
}
static void NextStart() {  // what a new start of the game sees of files and choices
  for (auto& c : dw6::game::g_choice) c = 0;
  dw6::game::g_preview = 0;
  std::memset(dw6::game::g_told, 0, sizeof dw6::game::g_told);
  dw6::game::g_battle[0] = dw6::game::g_battle[1] = 0;
  dw6::game::FindFiles();
  dw6::game::ReadChoices();
  dw6::game::TurnChoices();
}
static void Clean() {
  fs::remove_all(fs::path(g_dir) / L"mods\\outfits");
  for (uint32_t o = 41; o < 45; ++o) fs::remove_all(PairFolder(o, 3).parent_path());
  fs::remove(ChoicePath());
  NextStart();
  Settings().extra_outfits = 1;
  Settings().outfit_unlock = 1;
  g_log.clear();
}

// ---- loading a battle and leaving it ------------------------------------------------------------------------------
struct Player { uint32_t officer, outfit, level = 0; };
static uint32_t Model(uint32_t officer) { return officer > 40 && officer < 0x3C ? officer + 32 : officer; }  // or a horse
static void LoadBattle(std::vector<Player> players, std::vector<Stage> others) {
  NewBank(0, 41);
  NewBank(0x14, 108);
  NewBank(0x28, 18);
  NewBank(0x48, 40);
  At<uint32_t>(Addr(g_banks) + 0x3C) = Addr(g_motion_object);
  At<uint32_t>(Addr(g_manager) + 4) = Addr(g_banks);
  At<uint32_t>(Addr(g_manager) + 8) = Addr(g_units.data());
  At<uint32_t>(0x75C4BC) = Addr(g_manager);
  At<uint32_t>(0x75C434) = Addr(g_players);
  std::memset(g_players, 0, sizeof g_players);
  for (size_t i = 0; i < players.size(); ++i) {
    const uint32_t record = kFlow + 0xA8 * i;
    SetRec(record, players[i].level, players[i].outfit);
    At<uint32_t>(Addr(g_players) + i * 0xF8 + 0x88) = record;
    At<uint32_t>(Addr(g_players) + i * 0xF8 + 0x8C) = players[i].officer;
  }
  for (const Stage& o : others) StageBody(Model(o.officer), o.outfit);
  g_read.clear();
  const auto before = Snapshot();
  CallLoadSite(static_cast<int>(players.size()));
  CHECK(Snapshot() == before);
  CHECK(g_files.empty());  // every file read was handed over
}
static void NothingOfOurs() {
  for (const Bank* b : {&Models(), &Textures()})
    for (int i = 0; b->entries && i < b->capacity; ++i) CHECK(b->entries[i].key == ~0u || b->entries[i].key < 0x100);
}
static void EndBattle() {
  const uint32_t moves = Addr(g_banks) + 0x28;
  __asm {  // FUN_004F0B70, in place of the FUN_0050ADE0 we took out
    mov edi, moves
    mov eax, 0x4F0B70
    call eax
  }
  reinterpret_cast<void(__stdcall*)(void*)>(0x4EEA10)(g_banks);
  At<uint32_t>(0x75C4BC) = 0;
  int kept = 0;  // the game keeps the pictures of horses for the next battle (FUN_004EEFB0)
  for (int i = 0; Textures().entries && i < Textures().capacity; ++i) kept += Textures().entries[i].key - 0xA2 < 0x5E;
  CHECK(Models().count == 0 && Models().entries == nullptr && g_live == kept && kept <= 2);
  NothingOfOurs();
}

// The unit's body and texture as FUN_005076A0 picks them.
struct Look { uint32_t body, texture; bool operator==(const Look&) const = default; };
static uint32_t g_unit, g_eax, g_esp, g_ebx, g_edi, g_ebp;
static Resource *g_body, *g_texture;
__declspec(naked) static void DrawExit() {  // from 0x507785: the body is at [esp+0x1C], the texture at [esp+0x18]
  __asm {
    mov eax, [esp + 0x1C]
    mov g_body, eax
    mov eax, [esp + 0x18]
    mov g_texture, eax
    mov g_ebx, ebx
    mov g_edi, edi
    mov g_ebp, ebp
    add esp, 0x40
    cmp esp, g_esp
    je good
    mov g_ebp, 0
    mov esp, g_esp
  good:
    popad
    ret
  }
}
__declspec(naked) static void DrawLookup() {
  __asm {
    pushad
    mov g_esp, esp
    sub esp, 0x40
    mov eax, g_eax
    test eax, eax
    mov ebp, g_unit
    mov ecx, 0x507742
    jmp ecx
  }
}
// slot: 0/1 the two players, 2 the select screen's unit, 3.. everybody else.
static uint32_t Unit(int slot) { return Addr(g_units.data()) + 0xE30 + slot * 0x2F0; }
static Look Draw(int slot, uint32_t model, uint32_t outfit) {
  g_unit = Unit(slot);
  __asm {
    pushad
    mov edi, g_unit
    mov ecx, model
    mov edx, outfit
    mov eax, 0x4FDBB0
    call eax
    popad
  }
  At<uint32_t>(g_unit + 0xE8) = slot < 2 ? slot + 1 : 0;  // FUN_004FE970
  const std::vector<uint8_t> before = Snapshot();
  g_eax = At<uint32_t>(0x75C4BC);  // 0 on the select screen: the code takes the other manager then
  DrawLookup();
  CHECK(Snapshot() == before);
  const uint32_t top = dw6::game::Slot42ContentActive() && model >= 73 ? 0x60 : 0x48;
  CHECK(g_ebp == g_unit && g_ebx == model - 0x2F && (top != 0x48 || g_edi == top - model));
  return {g_body ? g_body->entry : 0, g_texture ? g_texture->entry : 0};
}
// The same question for a unit that the game has made itself.
static Look DrawAsItIs(uint32_t unit) {
  g_unit = unit;
  g_eax = At<uint32_t>(0x75C4BC);
  const std::vector<uint8_t> before = Snapshot();
  DrawLookup();
  CHECK(Snapshot() == before && g_ebp == g_unit);
  return {g_body ? g_body->entry : 0, g_texture ? g_texture->entry : 0};
}
static Look Stock(uint32_t model, uint32_t outfit) {
  if (model == 73) return {0x3D8, 0x46A + outfit};
  if (model > 73) {  // files of ours under numbers that nobody else knows: what is under the stock key
    const auto entry = [](const Bank& b, uint32_t key) {
      for (int i = 0; b.entries && i < b.capacity; ++i) if (b.entries[i].key == key) return b.entries[i].resource->entry;
      return 0u;
    };
    const Look l = {entry(Models(), model), entry(Textures(), 200 + 2 * (model - 73) + outfit)};
    CHECK(l.body >> 31 && l.texture >> 31);
    return l;
  }
  return {0x3A6 + model, 0x3EE + 2 * model + outfit};
}
// The look of `officer` in outfit slot 1..9.
static Look Wearing(uint32_t officer, uint32_t slot) {
  return slot < 3 ? Stock(Model(officer), slot - 1) : Look{Own(officer, slot, 0), Own(officer, slot, 1)};
}

// ---- the select screen's model --------------------------------------------------------------------------------------
static uint8_t g_preview_manager[0x200], g_draw_object[0x600];
static Resource* g_swapped = nullptr;
static bool g_loader_started = false;
static void __fastcall SetTextureStub(void*, void*, Resource* r) { g_swapped = r; }  // FUN_00666950
static void __cdecl StopStub() { ++g_stopped, ++g_stops; }
static void __cdecl FreeStub() { --g_stopped; }
static bool __cdecl AbortedStub() { return g_aborted; }
static void __cdecl AbortStub() { g_aborted = true; }          // 0x402AB0
static void __cdecl StartThreadStub() { g_loader_started = true; }  // 0x402A30
static uint32_t& PreviewState() { return At<uint32_t>(Addr(g_preview_manager) + 0x1C0); }

// The loader thread runs to its end; then, if the player has moved on, the main thread empties the banks and starts it
// again (0x500780).
static void RunLoader() {
  while (g_loader_started) {
    CHECK(PreviewState() == 1);
    g_loader_started = g_aborted = false;
    g_read.clear();
    CHECK(Models().count == 0 && g_live == Textures().count);
    NothingOfOurs();
    reinterpret_cast<void(__cdecl*)()>(0x4FFCD0)();
    CHECK(g_files.empty() && g_stopped == 0);
    if (PreviewState() == 2) {
      Call(0x500990, {.eax = Addr(g_preview_manager)});
      g_loader_started = true;
      PreviewState() = 1;
    } else {
      PreviewState() = 3;
    }
  }
  CHECK(g_live == Models().count + Textures().count + At<Bank>(Addr(g_banks) + 0x28).count);
  CHECK(Models().count <= 2 && Textures().count <= 4);
}
// The change between outfit 1 and 2: FUN_00500A50 gives the drawn unit another texture.
static Look Swap(uint32_t outfit) {
  const uint32_t unit = Unit(2);
  const uint32_t body = g_body ? g_body->entry : 0;
  At<uint32_t>(unit + 0x34) = Addr(g_draw_object);
  At<uint8_t>(unit + 0x3A) = 1;
  At<uint16_t>(unit + 0x38) = 0;
  At<uint32_t>(Addr(g_units.data()) + 0x46E48) = 600 | 600 << 16;
  At<uint32_t>(Addr(g_preview_manager) + 0x1C8) = outfit;
  g_swapped = g_texture;
  reinterpret_cast<void(__stdcall*)(void*)>(0x500A50)(g_preview_manager);
  CHECK(At<uint8_t>(unit + 0xD) == outfit);  // stock numbers in the unit
  return {body, g_swapped ? g_swapped->entry : 0};
}

// ---- the screens ------------------------------------------------------------------------------------------------------
static uint8_t g_select[0x9000], g_viewer[0x14000];
static uint8_t g_screen[0x2140 + 0x4000], *const g_panel = g_screen + 0x2140;  // the summary has the sprites at +0x2140
constexpr size_t kPanelSize = 0x2000;
struct Shot { uint32_t vtable, word, texture; float uv[4]; uint32_t colour; float pos[4]; float rotation; };  // a drawn sprite
static_assert(sizeof(Shot) == 0x34);
static std::vector<Shot> g_shots;
static Shot* __fastcall DrawSpriteStub(Shot* s, void*, void* device, void* renderer) {  // 0x566630
  CHECK(device == g_panel && renderer == g_select && Addr(s) % 4 == 0);
  if (!(s->word & 0x80)) g_shots.push_back(*s);
  return s + 1;
}

// In the menus the preview's manager owns the banks, in a battle the battle's does.
static void EnterMenus() {
  g_preview = true;
  NewBank(0, 41);
  PreviewState() = 3;
  At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
}
static void LeaveMenus() {
  Call(0x500990, {.eax = Addr(g_preview_manager)});
  CHECK(Models().count == 0 && g_live == Textures().count);
  NothingOfOurs();
  delete[] Models().entries;
  Models().entries = nullptr;
  g_preview = false;
}

enum Screen { kSelect, kViewer, kCamp, kSummary };
constexpr const char* kScreens[] = {"select", "viewer", "preparation", "summary"};

// The outfit button. The viewer and the select screen then ask for the model to show.
static void Button(Screen screen, uint32_t officer) {
  if (screen == kSelect) {
    Call(0x5A8490, {.eax = officer});
  } else if (screen == kCamp) {
    Call(0x5FA8D0, {.eax = 0});  // player 1
  } else {
    At<uint32_t>(Addr(g_viewer) + 0x13020) = officer;
    At<uint32_t>(Addr(g_viewer) + 0x1302C) = Outfit(Rec(officer));
    Run(0x5E2BAB, 0x5E2C22, {.edi = Addr(g_viewer)});
    CHECK(At<uint32_t>(Addr(g_viewer) + 0x1302C) == Outfit(Rec(officer)));
  }
}
// One round of the screen's model code; true if it started a load.
static bool ShowModel(Screen screen, uint32_t officer) {
  g_loader_started = false;
  const uint32_t state = PreviewState();
  if (screen == kSelect) {
    Call(0x5A84E0, {.edi = Addr(g_select), .eax = officer});
    CHECK(At<uint32_t>(Addr(g_select) + 0x8C38) == officer && At<uint32_t>(Addr(g_select) + 0x8C40) == Outfit(Rec(officer)));
  } else if (At<uint32_t>(Addr(g_viewer) + 0x13028) == 0) {
    At<uint32_t>(Addr(g_viewer) + 0x13020) = officer;
    Run(0x5E282F, 0x5E284A, {.edi = Addr(g_viewer)});
    CHECK(At<uint32_t>(Addr(g_viewer) + 0x13028) == 1);
  }
  return g_loader_started || (state == 1 && PreviewState() == 2);
}
// Load if it must, and what is then seen: the new unit, the unit after the outfit call, and a new draw object.
static Look Shown(Screen screen, uint32_t officer) {
  ShowModel(screen, officer);
  RunLoader();
  const uint32_t outfit = Outfit(Rec(officer)), model = Model(officer);
  const Look first = Draw(2, model, 0), swapped = Swap(outfit), again = Draw(2, model, outfit);
  CHECK(first.body == swapped.body && swapped == again);
  return swapped;
}

// The screen's diamond code, from its level test to the end of FUN_0056D7A0's call.
static uint32_t Sprites(Screen s) { return Addr(g_panel) + (s == kCamp ? 0x1124 : s == kSummary ? 0xB98 : 0x7F8); }
// What the summary (FUN_00605F20) works with: a copy of the record, and the officer behind the records. Returns the copy.
static uint32_t SummaryOf(uint32_t officer, uint32_t rec) {
  static uint8_t party[0x400];
  constexpr uint32_t kPlace = 1;
  At<uint32_t>(Addr(g_screen)) = Addr(party);
  At<uint32_t>(Addr(party) + 0x36C) = kPlace;
  At<uint32_t>(Addr(party) + 0x354 + 4 * kPlace) = officer;
  std::memcpy(party + 0x18 + kPlace * 0xA8, reinterpret_cast<const void*>(rec), 0xA8);
  return Addr(party) + 0x18 + kPlace * 0xA8;
}
// Drawing before the diamonds: left out, and every register that a function may change is changed.
class NoDrawing {
  static constexpr struct { uint32_t at; uint8_t arguments; } kCalls[] = {
      {0x56CA00, 0x10}, {0x56CE00, 0x14}, {0x56B640, 0x10}, {0x56DBF0, 0x10}, {0x570D90, 0xC}, {0x570EE0, 8}, {0x557E20, 0xC}};
  uint8_t keep_[std::size(kCalls)][18];

 public:
  NoDrawing() {
    uint8_t code[18] = {0xB8, 1, 2, 3, 0xEE, 0xB9, 4, 5, 6, 0xEE, 0xBA, 7, 8, 9, 0xEE, 0xC2, 0, 0};  // eax, ecx, edx, ret n
    for (size_t i = 0; i < std::size(kCalls); ++i) {
      std::memcpy(keep_[i], reinterpret_cast<void*>(kCalls[i].at), 18);
      code[16] = kCalls[i].arguments;
      std::memcpy(reinterpret_cast<void*>(kCalls[i].at), code, 18);
    }
  }
  ~NoDrawing() {
    for (size_t i = 0; i < std::size(kCalls); ++i) std::memcpy(reinterpret_cast<void*>(kCalls[i].at), keep_[i], 18);
    __asm fninit
  }
};
static int g_early[4];

// The same from where the game finds the officer and his record, so that the diamonds get what it really has by then:
// the summary's officer was overwritten on the way (0x606246), and a start at the level test did not show it.
// False if the record is not where that code looks.
static bool DiamondsFromTheStart(Screen screen, uint32_t officer, uint32_t rec) {
  static uint8_t object[0x8300], text[0x100];
  const uint32_t panel = Addr(g_panel);
  const bool saved = officer < 41 && rec == kSave + 0xB58 + officer * 0xA8;
  if (screen == kCamp ? rec != kFlow || At<uint32_t>(kFlow + 0x69C) != officer : screen != kSummary && !saved) return false;
  const uint32_t keep = At<uint32_t>(0x75C53C);
  At<uint32_t>(0x75C53C) = Addr(text);
  {
    NoDrawing none;
    if (screen == kSelect) {
      uint32_t argument[3] = {0, 0, Addr(object)};
      At<uint32_t>(Addr(object) + 0x8210) = officer;
      const float x = 1197;
      Run(0x5A8E47, 0x5A8ED6, {.ebp = Addr(argument), .ebx = panel}, {0, 0, 0, 0, 0, 0, 0, std::bit_cast<uint32_t>(x)});
    } else if (screen == kViewer) {
      At<uint32_t>(panel + 0x1B50) = officer;
      Run(0x5E4176, 0x5E434A, {.ebx = panel});
    } else if (screen == kCamp) {
      At<uint32_t>(panel - 4 + 0x3398) = 2, At<uint32_t>(panel - 4 + 0x33A0) = 0;
      Run(0x5EDF3F, 0x5EE2C1, {.edi = panel - 4});
    } else {
      SummaryOf(officer, rec);
      At<uint32_t>(Addr(g_screen) + 0x3E04) = 2;
      Run(0x605F2B, 0x6062B0, {.edx = Addr(g_screen)});
    }
  }
  At<uint32_t>(0x75C53C) = keep;
  ++g_early[screen];
  return true;
}

static std::vector<Shot> Diamonds(Screen screen, uint32_t officer, uint32_t rec) {
  const float select_pos[2] = {1184, 100};
  const uint32_t x = At<uint32_t>(Addr(&select_pos[0])), y = At<uint32_t>(Addr(&select_pos[1])), panel = Addr(g_panel);
  if (DiamondsFromTheStart(screen, officer, rec)) {
  } else if (screen == kSelect)
    Run(0x5A8EAA, 0x5A8ED6, {.edi = At<uint32_t>(0x75C588), .ebx = panel, .ecx = officer * 0xA8, .eax = kSave}, {0, 0, 0, 0, x, y});
  else if (screen == kViewer)
    Run(0x5E4300, 0x5E434A, {.ebx = panel}, {0, 0, 0, rec});
  else if (screen == kCamp)
    Run(0x5EE277, 0x5EE2C1, {.ebx = panel}, {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, rec});
  g_shots.clear();
  for (uint32_t at = Sprites(screen), end = at + 0x68; at != end;) {  // as 0x553F10 walks a list
    CHECK(at < end);
    at = reinterpret_cast<uint32_t(__thiscall*)(uint32_t, void*, void*)>(At<uint32_t*>(at)[1])(at, g_panel, g_select);
  }
  return g_shots;
}
static void NewPanel() {
  std::memset(g_panel, 0xCD, kPanelSize);
  for (int s = 0; s < 4; ++s)
    for (int i = 0; i < 2; ++i) {
      const uint32_t at = Sprites(static_cast<Screen>(s)) + i * 0x34;
      std::memset(reinterpret_cast<void*>(at), 0, 0x34);
      At<uint32_t>(at) = 0x720FA0;
      At<uint32_t>(at + 4) = 0x00120080;  // hidden, and some sampler bits
    }
}

// ---- the untouched game's answers ---------------------------------------------------------------------------------------
static std::vector<uint8_t> StockAnswers() {  // levels 1-50, outfits 1 and 2: every level test, button and diamond
  std::vector<uint8_t> all;
  const auto add = [&all](const auto& v) {
    all.insert(all.end(), reinterpret_cast<const uint8_t*>(&v), reinterpret_cast<const uint8_t*>(&v + 1));
  };
  for (uint32_t officer : {10u, 0u, 40u}) {
    const uint32_t rec = Rec(officer);
    At<uint32_t>(kFlow + 0x69C) = officer;
    for (uint32_t level = 0; level < 50; ++level)
      for (uint32_t outfit = 0; outfit < 2; ++outfit) {
        for (const auto& t : dw6::game::kLevelTests) {
          SetRec(rec, level, outfit);
          SetRec(kFlow, level, outfit);
          Cpu in = {0x11111111, 0x22222222, 0x33333333, 0x44444444, 0x55555555, officer * 0xA8, kSave, 0};
          if (t.base == dw6::game::kEsi) in.esi = t.index == dw6::game::kNoReg ? rec : 0;
          if (t.base == dw6::game::kEsi && t.index != dw6::game::kNoReg) in.eax = kFlow;
          if (t.at == dw6::game::kSummaryTest) in.esi = SummaryOf(officer, rec), in.ebp = Addr(g_panel);
          const Cpu out = Run(t.at, t.at + t.size, in);
          CHECK(std::memcmp(&in, &out, offsetof(Cpu, flags)) == 0);  // every register is kept
          add(static_cast<uint8_t>(out.flags & 1));
        }
        for (int s = 0; s < 3; ++s) {
          SetRec(rec, level, outfit);
          SetRec(kFlow, level, outfit);
          At<uint32_t>(Addr(g_viewer) + 0x13028) = 1;
          Button(static_cast<Screen>(s), officer);
          add(Outfit(rec)), add(Outfit(kFlow)), add(At<uint32_t>(Addr(g_viewer) + 0x13028));
        }
        for (int s = 0; s < 4; ++s) {
          SetRec(rec, level, outfit);
          NewPanel();
          for (const Shot& shot : Diamonds(static_cast<Screen>(s), officer, s == kCamp ? kFlow : rec)) add(shot);
          all.insert(all.end(), g_panel, g_panel + kPanelSize);
        }
      }
  }
  return all;
}

// ---- tests ------------------------------------------------------------------------------------------------------------------
static std::vector<uint32_t> SlotsOf(uint32_t officer) {
  std::vector<uint32_t> s = {1};
  if (officer < 41 || !dw6::game::g_one_colour[officer - 41]) s.push_back(2);
  for (uint32_t n = 3; n <= 9; ++n)
    if (dw6::game::g_there[officer] >> n & 1) s.push_back(n);
  return s;
}
// The slots the diamonds show; `chosen` is the bright one, 0 if none.
static std::vector<uint32_t> Row(const std::vector<Shot>& shots, uint32_t& chosen) {
  std::vector<uint32_t> row;
  std::vector<const Shot*> order;
  for (const Shot& s : shots) order.push_back(&s);
  std::sort(order.begin(), order.end(), [](const Shot* a, const Shot* b) { return a->pos[0] < b->pos[0]; });
  chosen = 0;
  for (const Shot* s : order) {
    const bool own = s->texture != 0x1234567;
    row.push_back(own ? static_cast<uint32_t>(std::lround(s->uv[0] * 4 + s->uv[1] * 16)) + 1 : static_cast<uint32_t>(row.size()) + 1);
    CHECK(s->vtable == 0x720FA0 && (s->word >> 16) == 0x12 && s->rotation == 0);
    if (own) CHECK(s->uv[2] - s->uv[0] == 0.25f && s->uv[3] - s->uv[1] == 0.25f);
    if (s->colour == 0xFFFFFFFF && !(s->word >> 8 & 0xFF)) {
      CHECK(chosen == 0);
      chosen = row.back();
    } else CHECK(s->colour == 0xFFA0A0A0 && (s->word >> 8 & 0xFF) == 4);
    // Inside the free place: at most 137 wide, no higher than the stock diamonds, nothing on top of a neighbour.
    const float right = s->pos[2], left = s->pos[0];
    CHECK(right - left == s->pos[3] - s->pos[1]);
    if (own && order.size() > 4 && row.size() > 1) {  // zigzag: the centres are further apart than the diamonds are big
      const Shot* o = order[row.size() - 2];
      CHECK(std::fabs(left - o->pos[0]) + std::fabs(s->pos[1] - o->pos[1]) >= right - left);
    }
  }
  if (!shots.empty()) {
    float x0 = 9999, x1 = 0, y0 = 9999, y1 = 0;
    for (const Shot& s : shots)
      x0 = std::min(x0, s.pos[0]), x1 = std::max(x1, s.pos[2]), y0 = std::min(y0, s.pos[1]), y1 = std::max(y1, s.pos[3]);
    CHECK((x1 == 1184 || x1 == 1068) && x1 - x0 <= 137 && y1 - y0 <= 48);
  }
  return row;
}

// The button goes through all outfits there are, on each screen; look, diamonds, record and file follow.
static void CycleOfficer(uint32_t officer) {
  const auto slots = SlotsOf(officer);
  const uint32_t rec = Rec(officer);
  for (int s = 0; s < 3; ++s) {
    const auto screen = static_cast<Screen>(s);
    At<uint32_t>(kFlow + 0x69C) = officer;
    std::memcpy(reinterpret_cast<void*>(kFlow), reinterpret_cast<void*>(rec), 0xA8);
    const uint32_t used = screen == kCamp ? kFlow : rec;
    At<uint32_t>(Addr(g_viewer) + 0x13028) = 0;  // the viewer was just opened
    NewPanel();
    for (size_t i = 0; i < 2 * slots.size() + 1; ++i) {
      const uint32_t slot = slots[i % slots.size()], stock = Outfit(used);
      CHECK(slot > 2 || stock == slot - 1);
      CHECK(stock < 2);
      if (screen != kCamp) CHECK(Shown(screen, officer) == Wearing(officer, slot));
      if (screen != kCamp) CHECK(!ShowModel(screen, officer));  // nothing is loaded again
      for (int d = 0; d < 4; ++d) {
        uint32_t chosen = 0;
        const auto r = d == kSummary || d == s || s == kSelect
                           ? Row(Diamonds(static_cast<Screen>(d), officer, d == kSelect ? rec : used), chosen) : slots;
        CHECK(r == slots && (!chosen || chosen == slot));
      }
      const auto before = Snapshot();
      const auto file = Load(ChoicePath());
      Button(screen, officer);
      const uint32_t next = slots[(i + 1) % slots.size()], now = Outfit(used);
      CHECK(now == (next > 2 ? stock : next - 1));  // the last stock choice stays
      Outfit(used) = stock;
      CHECK(Snapshot() == before);  // and nothing else has changed
      Outfit(used) = now;
      if (slots.size() == 2) CHECK(Load(ChoicePath()) == file);
      else CHECK(Saved(officer) == static_cast<int>(next > 2 ? next : 0) || (Saved(officer) == -1 && next < 3));
    }
    while (Outfit(used) != 0 || dw6::game::g_choice[officer]) Button(screen, officer);
    SetRec(rec, 0, 0);
  }
}
static void Cycling() {
  Clean();
  WriteSlots(10, {3, 5, 8});
  WriteSlots(11, {3, 4, 5, 6, 7, 8, 9});
  WriteSlots(13, {3, 4, 5, 6, 7, 8});
  WriteSlots(14, {4, 5, 6, 7, 9});
  WriteSlots(15, {9});
  WriteSlots(0, {4});
  WriteSlots(40, {7});
  WritePair(12, 3, g_own_body, {});  // half a pair
  WritePair(12, 4, {}, g_own_texture);
  WritePair(20, 10, g_own_body, g_own_texture);  // no such slots
  WritePair(20, 2, g_own_body, g_own_texture);
  g_log.clear();
  NextStart();
  CHECK(Logged("24 extra outfits for 7 officers") && Logged("officer 12, outfit 3 has no texture.g1t") &&
        Logged("officer 12, outfit 4 has no body.g1m") && Lines() == 3);
  for (uint32_t o = 0; o < 41; ++o) SetRec(Rec(o), 0, 0);
  At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
  const uint32_t officers[] = {10, 11, 13, 14, 15, 0, 40, 12, 20};
  for (const uint32_t officer : officers) {
    const auto slots = SlotsOf(officer);
    CHECK(slots.size() == (officer == 10 ? 5u : officer == 11 ? 9u : officer == 13 ? 8u : officer == 14 ? 7u : officer == 12 || officer == 20 ? 2u : 3u));
    CycleOfficer(officer);
  }
}

// One panel shows officers with and without extra outfits in turn, as in the select screen.
static void OnePanel() {
  for (int s = 0; s < 4; ++s) {
    const auto screen = static_cast<Screen>(s);
    SetRec(Rec(11), 30, 1), SetRec(Rec(12), 30, 1);
    dw6::game::g_choice[11] = 0;
    NewPanel();
    const auto stock = Diamonds(screen, 12, Rec(12));
    CHECK(stock.size() == 2);
    for (int i = 0; i < 3; ++i) {
      uint32_t chosen = 0;
      CHECK(Row(Diamonds(screen, 11, Rec(11)), chosen).size() == 9 && chosen == 2);
      const auto again = Diamonds(screen, 12, Rec(12));
      CHECK(again.size() == 2 && std::memcmp(again.data(), stock.data(), 2 * sizeof(Shot)) == 0);
    }
    SetRec(Rec(11), 0, 0), SetRec(Rec(12), 0, 0);
  }
}

// The three rules for when an outfit can be chosen.
static void Unlocking() {
  Clean();
  WriteSlots(11, {3, 4, 5, 6, 7, 8, 9});
  WriteSlots(10, {5});
  NextStart();
  const int step[] = {1, 5, 10, 15, 20, 25, 30, 40, 50};
  for (uint32_t officer : {10u, 11u, 12u})
    for (uint32_t rule = 0; rule < 3; ++rule) {
      Settings().outfit_unlock = rule;
      for (int level = 1; level <= 50; ++level) {
        std::vector<uint32_t> open;
        for (uint32_t slot : SlotsOf(officer))
          if (slot == 1 || rule == 1 || level >= (rule == 0 ? step[slot - 1] : 25)) open.push_back(slot);
        const uint32_t rec = Rec(officer);
        SetRec(rec, level - 1, 0);
        dw6::game::g_choice[officer] = 0;
        NewPanel();
        for (size_t i = 0; i < open.size() + 1; ++i) {
          uint32_t chosen = 0;
          const auto shots = Diamonds(kSelect, officer, rec);
          CHECK(Row(shots, chosen) == open && chosen == open[i % open.size()]);
          CHECK(((Call(0x5A8460, {.esi = officer}) & 0xFF) != 0) == (open.size() > 1));  // is there a button?
          Button(kSelect, officer);
        }
      }
      // A choice above the level (the rule was changed, or a new game): stock until it is reached.
      SetRec(Rec(officer), 0, 0);
      dw6::game::g_choice[officer] = 5;
      const bool worn = officer != 12 && rule == 1;
      At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
      CHECK(Shown(kSelect, officer) == Wearing(officer, worn ? 5 : 1));
      dw6::game::g_choice[officer] = 0;
    }
  // Outfit 2 was taken early and the rule was changed back: as the stock game treats such a record.
  Settings().outfit_unlock = 2;
  SetRec(Rec(12), 0, 1);
  Button(kSelect, 12);
  CHECK(Outfit(Rec(12)) == 0);
}

// save_outfits.dat: written on a change alone, and harmless when it is damaged or the files are gone.
static void ChoiceFileTest() {
  Clean();
  WriteSlots(10, {3, 5});
  WriteSlots(11, {8});
  NextStart();
  SetRec(Rec(10), 0, 0), SetRec(Rec(11), 0, 0), SetRec(Rec(12), 0, 0);
  Button(kSelect, 10);  // 2
  Button(kSelect, 12), Button(kSelect, 12);
  CHECK(!fs::exists(ChoicePath()));  // stock choices are none of our business
  Button(kSelect, 10);  // 3
  CHECK(Saved(10) == 3 && Outfit(Rec(10)) == 1);
  fs::remove(ChoicePath());
  for (int i = 0; i < 5; ++i) {  // looking around writes nothing
    At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
    CHECK(Shown(kSelect, 10) == Wearing(10, 3) && Shown(kSelect, 12) == Wearing(12, 1));
    Button(kSelect, 12);
    Button(kSelect, 12);
  }
  CHECK(!fs::exists(ChoicePath()));
  Button(kSelect, 10);  // 5
  Button(kSelect, 11), Button(kSelect, 11);  // 8
  CHECK(Saved(10) == 5 && Saved(11) == 8 && Saved(12) == 0);
  const auto good = Load(ChoicePath());
  CHECK(good.size() == 84);

  NextStart();  // remembered
  At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
  CHECK(Shown(kSelect, 10) == Wearing(10, 5) && Shown(kSelect, 11) == Wearing(11, 8));

  // A file written by the version with eight outfits, byte by byte, is taken as it is.
  std::vector<uint8_t> eight = {'D', 'W', '6', 'O', 'U', 'T', 'F', 'T', 1, 0, 0, 0, 84, 0, 0, 0};
  eight.resize(84);
  eight[16 + 10] = 5, eight[16 + 11] = 8;
  eight[16 + 63] = good[16 + 63];  // no officer's: TurnChoices
  const uint32_t crc = dw6::game::SaveCrc32(eight.data(), 80);
  std::memcpy(&eight[80], &crc, 4);
  CHECK(eight == good);

  // The files are away: the last stock outfit, and the choice stays for when they are back.
  fs::rename(fs::path(g_dir) / L"mods\\outfits", fs::path(g_dir) / L"mods\\away");
  NextStart();
  At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
  CHECK(Shown(kSelect, 10) == Wearing(10, 2) && Shown(kSelect, 11) == Wearing(11, 2) && Load(ChoicePath()) == good);
  LeaveMenus();
  LoadBattle({{10, 1}, {11, 0}}, {});
  CHECK(Draw(0, 10, 1) == Wearing(10, 2) && Draw(1, 11, 0) == Wearing(11, 1));
  EndBattle();
  EnterMenus();
  fs::rename(fs::path(g_dir) / L"mods\\away", fs::path(g_dir) / L"mods\\outfits");
  NextStart();
  At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
  CHECK(Shown(kSelect, 10) == Wearing(10, 5) && Load(ChoicePath()) == good);

  const auto damaged = [&](std::vector<uint8_t> d) {
    Store(ChoicePath(), d);
    g_log.clear();
    NextStart();
    CHECK(Logged("save_outfits.dat is damaged") && Lines() == 2);
    for (int o = 0; o < 63; ++o) CHECK(dw6::game::g_choice[o] == 0);
    CHECK(Load(ChoicePath()) == d);  // left as it is until the next choice
  };
  for (size_t i = 0; i < good.size(); ++i) {
    auto d = good;
    d[i] ^= 0x10;
    damaged(d);
  }
  damaged({good.begin(), good.end() - 1});
  auto longer = good;
  longer.push_back(0);
  damaged(longer);
  damaged({0});
  // Right checksum, numbers that mean nothing: ignored.
  auto odd = good;
  for (int i = 0; i < 64; ++i) odd[16 + i] = static_cast<uint8_t>(i % 2 ? 9 + i : i % 3);
  odd[16 + 63] |= good[16 + 63];
  At<uint32_t>(Addr(odd.data()) + 80) = dw6::game::SaveCrc32(odd.data(), 80);
  Store(ChoicePath(), odd);
  NextStart();
  for (int o = 0; o < 41; ++o) CHECK(dw6::game::Worn(o, Rec(o)) == 0);
  // They stay in the file, whoever they belong to: another version of this may know them.
  while (Saved(10) < 3 || Saved(10) > 9) Button(kSelect, 10);
  odd[16 + 10] = static_cast<uint8_t>(Saved(10));
  At<uint32_t>(Addr(odd.data()) + 80) = dw6::game::SaveCrc32(odd.data(), 80);
  CHECK(Load(ChoicePath()) == odd);
  fs::remove(ChoicePath());
  NextStart();

  // It cannot be written: one line, and the choice holds until the game ends.
  fs::create_directory(ChoicePath().wstring() + L".tmp");
  g_log.clear();
  for (int i = 0; i < 9; ++i) Button(kSelect, 10);
  CHECK(Logged("cannot be written") && Lines() == 1 && !fs::exists(ChoicePath()));
  fs::remove(ChoicePath().wstring() + L".tmp");
}

// Interim save: the game writes the two flow records and the officers, and takes them back on resume.
static void Resume() {
  Clean();
  WriteSlots(10, {4});
  WriteSlots(16, {6});
  NextStart();
  SetRec(Rec(10), 30, 0), SetRec(Rec(16), 30, 0);
  At<uint32_t>(kFlow + 0x69C) = 10;
  SetRec(kFlow, 30, 0);
  Button(kCamp, 10), Button(kCamp, 10);  // 2, 4 on the preparation screen
  CHECK(Outfit(kFlow) == 1 && Saved(10) == 4);
  const std::vector<uint8_t> interim(reinterpret_cast<uint8_t*>(kFlow), reinterpret_cast<uint8_t*>(kFlow + 0x7F0));
  std::memset(reinterpret_cast<void*>(kFlow), 0, 0x7F0);
  NextStart();
  std::copy(interim.begin(), interim.end(), reinterpret_cast<uint8_t*>(kFlow));
  LoadBattle({{10, Outfit(kFlow), 30}}, {{10, 0}});
  CHECK(Draw(0, 10, 1) == Wearing(10, 4) && Draw(5, 10, 0) == Wearing(10, 1));
  EndBattle();
}

static void Battles(bool menghuo) {
  Clean();
  WriteSlots(10, {3, 4, 5, 6, 7, 8, 9});
  WriteSlots(9, {6});
  WriteSlots(16, {3});
  NextStart();
  auto& choice = dw6::game::g_choice;
  const std::vector<Stage> others = {{9, 0}, {9, 1}, {10, 0}, {10, 1}, {16, 0}};
  const auto stock_others = [&] {
    for (uint32_t o = 0; o < 2; ++o)
      for (int unit : {2, 5, 6, 90}) CHECK(Draw(unit, 10, o) == Stock(10, o) && Draw(unit, 9, o) == Stock(9, o));
    CHECK(Draw(7, 16, 0) == Stock(16, 0));  // the computer's officers, whatever the player has chosen for them
  };
  choice[9] = 6, choice[16] = 3;
  for (uint32_t slot = 3; slot <= 9; ++slot)
    for (uint32_t outfit = 0; outfit < 2; ++outfit) {
      choice[10] = static_cast<uint8_t>(slot);
      g_log.clear();
      LoadBattle({{10, outfit}}, others);
      CHECK(Draw(0, 10, outfit) == Wearing(10, slot) && Draw(0, 10, outfit) == Wearing(10, slot));
      for (const Part& p : g_texture->part) CHECK(p.flags == 0xAB11 && p.bias == At<float>(0x7266F0));
      stock_others();
      CHECK(Lines() == 1 && Logged("player 1, officer 10, outfit") && Logged(": loaded"));
      choice[10] = 0;  // nothing changes in the middle of a battle
      Settings().extra_outfits = 0;
      CHECK(Draw(0, 10, outfit) == Wearing(10, slot));
      Settings().extra_outfits = 1;
      EndBattle();
    }
  // Two players: both extra, one, the same officer twice, Meng Huo as a mate.
  choice[10] = 7;
  LoadBattle({{10, 0}, {9, 1}}, others);
  CHECK(Draw(0, 10, 0) == Wearing(10, 7) && Draw(1, 9, 1) == Wearing(9, 6));
  stock_others();
  EndBattle();
  LoadBattle({{17, 1}, {10, 0}}, others);
  CHECK(Draw(0, 17, 1) == Stock(17, 1) && Draw(1, 10, 0) == Wearing(10, 7));
  EndBattle();
  LoadBattle({{10, 0}, {10, 1}}, {});
  CHECK(Draw(0, 10, 0) == Wearing(10, 7) && Draw(1, 10, 1) == Wearing(10, 7));
  EndBattle();
  if (menghuo) {
    LoadBattle({{41, 1}, {10, 0}}, others);
    CHECK(Draw(0, 73, 1) == Stock(73, 1) && Draw(1, 10, 0) == Wearing(10, 7));
    EndBattle();
  }
  // Switched off before the battle, and an outfit above the level.
  Settings().extra_outfits = 0;
  LoadBattle({{10, 1}, {9, 0}}, {});
  CHECK(Draw(0, 10, 1) == Stock(10, 1) && Draw(1, 9, 0) == Stock(9, 0) && g_live == Models().count + Textures().count + 2);
  EndBattle();
  Settings().extra_outfits = 1;
  Settings().outfit_unlock = 0;
  LoadBattle({{10, 1, 28}, {9, 0, 24}}, {});  // levels 29 and 25: outfit 7 needs 30, 6 needs 25
  CHECK(Draw(0, 10, 1) == Stock(10, 1) && Draw(1, 9, 0) == Wearing(9, 6));
  EndBattle();
  Settings().outfit_unlock = 1;

  // Full banks: the stock look, body and texture together, and nothing leaks.
  for (int free_bodies = 0; free_bodies < 3; ++free_bodies) {
    std::vector<Stage> many;
    for (uint32_t m = 0; m < 41u - free_bodies; ++m) many.push_back({m, 0});
    LoadBattle({{10, 0}, {9, 0}}, many);
    CHECK(Models().count == 41);
    CHECK(Draw(0, 10, 0) == Wearing(10, free_bodies > 0 ? 7 : 1) && Draw(1, 9, 0) == Wearing(9, free_bodies > 1 ? 6 : 1));
    EndBattle();
  }
  // Refused by the game, and damaged files.
  for (uint32_t part = 0; part < 2; ++part) {
    g_refuse = Own(10, 7, part);
    g_log.clear();
    LoadBattle({{10, 0}, {9, 0}}, {});
    CHECK(Draw(0, 10, 0) == Stock(10, 0) && Draw(1, 9, 0) == Wearing(9, 6) && Logged("the game refused"));
    EndBattle();
  }
  g_refuse = 0;
  const auto refused = [&](const std::vector<uint8_t>& body, const std::vector<uint8_t>& texture, const char* why) {
    WritePair(10, 7, body, texture, false);
    NextStart();
    choice[10] = 7;
    SetRec(Rec(10), 0, 1);
    g_log.clear();
    LoadBattle({{10, 1}}, {});
    CHECK(Draw(0, 10, 1) == Stock(10, 1) && Logged(why));
    EndBattle();
    // From now on the slot does not exist: not worn, not in the row.
    uint32_t chosen = 0;
    NewPanel();
    CHECK((Row(Diamonds(kSelect, 10, Rec(10)), chosen) == std::vector<uint32_t>{1, 2, 3, 4, 5, 6, 8, 9}) && chosen == 2);
    // And the same on the select screen, with one line however often he is looked at.
    NextStart();
    choice[10] = 7;
    g_log.clear();
    EnterMenus();
    for (int i = 0; i < 3; ++i) CHECK((Shown(kSelect, 10), Shown(kSelect, 10)) == Stock(10, 1) && Shown(kSelect, 8) == Stock(8, 0));
    CHECK(Logged(why) && Lines() == 1);
    LeaveMenus();
  };
  refused({g_own_body.begin(), g_own_body.end() - 5000}, g_own_texture, "body.g1m is cut off");
  refused(g_own_body, {g_own_texture.begin(), g_own_texture.begin() + 4000}, "texture.g1t is cut off");
  refused(g_own_texture, g_own_body, "is not a DW6 PC texture");
  // The game's own loader refuses one of the two in the menus: never a body with a foreign texture.
  for (uint32_t part = 0; part < 2; ++part) {
    WritePair(10, 7, g_own_body, g_own_texture);
    NextStart();
    choice[10] = 7;
    SetRec(Rec(10), 0, 1);
    g_refuse = Own(10, 7, part);
    g_log.clear();
    EnterMenus();
    for (int i = 0; i < 3; ++i) CHECK(Shown(kSelect, 10) == Stock(10, 1) && Shown(kSelect, 8) == Stock(8, 0));
    CHECK(Logged("the game refused") && Lines() == 1 && SlotsOf(10).size() == 8);
    LeaveMenus();
  }
  g_refuse = 0;
  // The files disappear while the game runs.
  WritePair(10, 7, g_own_body, g_own_texture);
  NextStart();
  choice[10] = 7;
  fs::remove_all(fs::path(g_dir) / L"mods\\outfits\\10\\7");
  g_log.clear();
  LoadBattle({{10, 0}}, {});
  CHECK(Draw(0, 10, 0) == Stock(10, 0) && Logged("is missing"));
  EndBattle();
  WritePair(10, 7, g_own_body, g_own_texture);
  NextStart();
  choice[10] = 7;
  for (int i = 0; i < 20; ++i) {  // twenty battles in a row
    LoadBattle({{10, 1}, {10, 0}}, others);
    CHECK(Draw(0, 10, 1) == Wearing(10, 7));
    EndBattle();
  }
  int used = 0;
  for (int i = 0; i < Textures().capacity; ++i) used += Textures().entries[i].key != ~0u;
  CHECK(used == Textures().count);
}

// ---- mirages: the copies behind an officer with Phantom ("true speed") --------------------------------------------------
// The game's own code makes, moves, draws and ends them (0x4D6BE0, 0x4D6B90, 0x4D69B0, 0x4D6B50). Stand-ins are the
// drawing of one unit (0x506990) and its draw object.
static std::vector<uint8_t> g_mirages(0x2E600);  // [manager + 0x34]: 100 units at 0, 5 trails of 0x3D8 bytes
constexpr uint32_t kTrails = 0x2D1E0, kTrail = 0x3D8;
static std::vector<uint32_t> g_drawn;
static void __cdecl NoteDrawn(uint32_t unit) { g_drawn.push_back(unit); }
__declspec(naked) static void DrawUnitStub() {  // EDI = unit; five arguments
  __asm {
    push edi
    call NoteDrawn
    add esp, 4
    ret 20
  }
}
struct Trail {
  uint32_t owner;
  Look want;
  uint32_t images;
  std::set<uint32_t> objects = {};
};
// Runs all trails for `ticks` ticks. Every image must ask for its owner's look when its draw object is made.
static void RunTrails(std::vector<Trail> trails, int ticks) {
  static uint8_t objects[64][0x574];
  static uint8_t bound[0x40];
  std::fill(g_mirages.begin(), g_mirages.end(), uint8_t{0});
  const uint32_t manager = Addr(g_mirages.data());
  At<uint32_t>(Addr(g_manager) + 0x34) = manager;
  At<uint32_t>(Addr(g_manager) + 0x2C) = Addr(bound);  // effects bound to a unit: none
  At<float>(0x75C4CC) = 1.0f;
  size_t made = 0, seen = 0;
  for (const Trail& t : trails) {
    At<uint8_t>(t.owner + 0x3A) = 1;
    At<float>(t.owner + 0x104) = 100.0f;
    CHECK(!At<uint32_t>(t.owner + 0x158) && !At<uint32_t>(t.owner + 0x264) && !At<uint32_t>(t.owner + 0x26C));
    reinterpret_cast<void(__fastcall*)(int, uint32_t, uint32_t, uint32_t, float)>(0x4D6BE0)(0, manager, t.owner, t.images, 1000.0f);
  }
  uint8_t keep[5];
  std::memcpy(keep, reinterpret_cast<void*>(0x506990), 5);
  Jump(0x506990, DrawUnitStub);
  for (int tick = 0; tick < ticks; ++tick) {
    reinterpret_cast<void(__stdcall*)(uint32_t)>(0x4D6B90)(manager);
    for (size_t i = 0; i < trails.size(); ++i) {
      Trail& t = trails[i];
      g_drawn.clear();
      reinterpret_cast<void(__stdcall*)(uint32_t, uint32_t)>(0x4D69B0)(manager + kTrails + kTrail * i, 0);
      CHECK(g_drawn.size() == std::min<size_t>(t.images, (tick + 1) / 12));
      for (const uint32_t unit : g_drawn) {
        ++seen;
        CHECK(unit >= manager && unit < manager + 100 * 0x2D8 && At<uint32_t>(unit + 0x158) == 0x10);
        CHECK(reinterpret_cast<uint32_t(__stdcall*)(uint32_t, uint32_t)>(0x4D6FE0)(manager, unit) == t.owner);
        // No aura of the evolved outfit: that asks for the player's own unit, and only units in the list have effects.
        int officer, outfit;
        CHECK(dw6::game::PlayerOutfit(reinterpret_cast<void*>(unit), officer, outfit) == -1);
        for (int k = 1; k <= 600; ++k) CHECK(At<uint32_t>(Addr(g_units.data()) + 4 * k) != unit);
        uint32_t& object = At<uint32_t>(unit + 0x34);
        if (!object) {
          const Look look = DrawAsItIs(unit);
          if (look != t.want) {
            ++g_fail;
            std::printf("FAIL: a mirage asks for %X/%X, its owner wears %X/%X\n", look.body, look.texture, t.want.body, t.want.texture);
          }
          CHECK(made < std::size(objects));  // far more than one per image
          if (made == std::size(objects)) made = 0;
          object = Addr(objects[made++]);
        }
        t.objects.insert(object);
      }
    }
  }
  std::memcpy(reinterpret_cast<void*>(0x506990), keep, 5);
  CHECK(seen > 0);
  for (const Trail& t : trails) CHECK(t.objects.size() == t.images);  // each image keeps its draw object
  // Nobody else gets the look: a unit of that kind without a trail, and the images of a trail that has ended.
  static uint8_t stray[0x2D8];
  std::memcpy(stray, reinterpret_cast<void*>(g_drawn.back()), sizeof stray);
  const uint32_t last = g_drawn.back(), model = At<uint8_t>(last + 0xA);
  const Look plain = Stock(model, At<uint8_t>(last + 0xD));
  CHECK(DrawAsItIs(Addr(stray)) == plain);
  At<uint8_t>(manager + kTrails + kTrail * (trails.size() - 1) + 0x3C8) = 0;
  CHECK(DrawAsItIs(last) == plain);
  At<uint8_t>(manager + kTrails + kTrail * (trails.size() - 1) + 0x3C8) = 1;
  for (int i = 0; i < 100; ++i) At<uint32_t>(manager + i * 0x2D8 + 0x34) = 0;  // the draw objects are not the game's
  reinterpret_cast<void(__stdcall*)(uint32_t)>(0x4D6B50)(manager);
  for (int i = 0; i < 100; ++i) CHECK(!At<uint8_t>(manager + i * 0x2D8 + 0x3A));
  for (const Trail& t : trails) At<uint8_t>(t.owner + 0x3A) = 0;
  At<uint32_t>(Addr(g_manager) + 0x34) = 0;
}
// The evolved look that is loaded beside the stock pair for the transformation in battle ([Content] transform). The
// change itself is in transform_test.cpp.
static void Transformations(bool menghuo) {
  Clean();
  WriteSlots(10, {6, 8});
  WriteSlots(9, {8});
  WriteSlots(16, {3});
  NextStart();
  auto& choice = dw6::game::g_choice;
  auto& state = dw6::game::g_transform;
  const std::vector<Stage> others = {{9, 0}, {10, 0}, {10, 1}, {16, 0}};
  const auto battle = [&](std::vector<Player> players) {
    g_log.clear();
    LoadBattle(players, others);
    for (int i = 0; i < 2; ++i) CHECK(!state[i].on && state[i].left == 0);
  };
  const auto both = [](uint32_t officer) {
    const auto there = [](const Bank& b, uint32_t key) {
      int n = 0;
      for (int i = 0; i < b.capacity; ++i) n += b.entries[i].key == key;
      return n;
    };
    const uint32_t key = 0x44570080 + officer * 0x100;
    const int bodies = there(Models(), key), textures = there(Textures(), key + 1);
    CHECK(bodies == textures && bodies < 2);
    return bodies == 1;
  };
  // Off, or without its place in the game's code: not even the files are read.
  for (int hook = 0; hook < 2; ++hook) {
    Settings().transform = 1 - hook, dw6::game::g_transform_hook = hook != 0;
    battle({{10, 0}});
    CHECK(!state[0].ready && Lines() == 0 && !both(10) && Draw(0, 10, 0) == Stock(10, 0));
    EndBattle();
  }
  Settings().transform = 2, dw6::game::g_transform_hook = true;
  // In outfits 1 and 2. What he wears stays the stock pair until he changes, and so does everybody else.
  for (uint32_t outfit = 0; outfit < 2; ++outfit) {
    battle({{10, outfit}});
    CHECK(state[0].ready && !state[1].ready && both(10) && Lines() == 1 && Logged("transform: player 1, officer 10: evolved look loaded"));
    CHECK(Draw(0, 10, outfit) == Stock(10, outfit) && Draw(5, 10, outfit) == Stock(10, outfit));
    state[0].on = true;  // a draw object that is made while he is changed
    CHECK(Draw(0, 10, outfit) == Wearing(10, 8) && Draw(5, 10, outfit) == Stock(10, outfit));
    EndBattle();
  }
  // Never in another look, and not twice in the evolved one.
  for (const int slot : {6, 8}) {
    choice[10] = static_cast<uint8_t>(slot);
    battle({{10, 0}});
    CHECK(!state[0].ready && both(10) == (slot == 8) && !Logged("transform:") && Draw(0, 10, 0) == Wearing(10, slot));
    EndBattle();
  }
  choice[10] = 0;
  // The level, which counts from 0 in the record.
  Settings().transform_level = 50;
  battle({{10, 0, 48}, {9, 0, 49}});
  CHECK(!state[0].ready && Logged("officer 10: below transform_level") && state[1].ready && !both(10) && both(9));
  EndBattle();
  Settings().transform_level = 0;
  // Nobody made files for him; both players the same officer; a full bank; a second battle after each of them.
  battle({{16, 0}, {10, 1}});
  CHECK(!state[0].ready && Logged("officer 16: no files of his evolved look") && state[1].ready);
  EndBattle();
  battle({{10, 0}, {10, 1}});
  CHECK(state[0].ready && state[1].ready && both(10));
  EndBattle();
  for (int part = 0; part < 3; ++part) {  // the game refuses the body or the texture; no place left among the bodies
    std::vector<Stage> many;
    for (uint32_t m = 0; m < 41; ++m) many.push_back({m, 0});
    g_refuse = part < 2 ? Own(10, 8, part) : 0;
    g_log.clear();
    LoadBattle({{10, 0}}, part < 2 ? others : many);
    CHECK(!state[0].ready && Logged(part == 1 ? "refused texture.g1t" : "refused body.g1m") && Draw(0, 10, 0) == Stock(10, 0));
    EndBattle();
  }
  g_refuse = 0;
  for (int i = 0; i < 20; ++i) {
    battle({{10, 0}, {9, 1}});
    CHECK(state[0].ready && state[1].ready);
    EndBattle();
  }
  // Files that went away since the start: one line, and the stock look.
  fs::remove(PairFolder(10, 8) / L"texture.g1t");
  battle({{10, 0}});
  CHECK(!state[0].ready && Lines() == 1 && Draw(0, 10, 0) == Stock(10, 0));
  EndBattle();
  Settings().transform = 0, dw6::game::g_transform_hook = false;
  (void)menghuo;
}

static void Mirages(bool menghuo) {
  Clean();
  WriteSlots(10, {3, 4, 5, 6, 7, 8, 9});
  WriteSlots(9, {6});
  NextStart();
  auto& choice = dw6::game::g_choice;
  const std::vector<Stage> others = {{9, 0}, {9, 1}, {10, 0}, {10, 1}};
  choice[9] = 6;
  const auto trail = [](int unit, uint32_t model, uint32_t outfit, Look want, uint32_t images = 4) {
    CHECK(Draw(unit, model, outfit) == want);
    return Trail{Unit(unit), want, images};
  };
  for (uint32_t slot = 3; slot <= 9; ++slot) {  // long enough that the oldest copies are used again
    choice[10] = static_cast<uint8_t>(slot);
    LoadBattle({{10, slot & 1}}, others);
    RunTrails({trail(0, 10, slot & 1, Wearing(10, slot), slot & 1 ? 2 : 4)}, 120);
    EndBattle();
  }
  choice[10] = 0;
  for (uint32_t outfit = 0; outfit < 2; ++outfit) {  // the game's own two
    LoadBattle({{10, outfit}}, others);
    RunTrails({trail(0, 10, outfit, Stock(10, outfit))}, 60);
    EndBattle();
  }
  // Two players, and the computer's officers of the same names.
  choice[10] = 7;
  LoadBattle({{10, 0}, {9, 1}}, others);
  RunTrails({trail(0, 10, 0, Wearing(10, 7), 2), trail(1, 9, 1, Wearing(9, 6), 2), trail(5, 10, 1, Stock(10, 1), 2),
             trail(6, 9, 0, Stock(9, 0), 2)}, 100);
  EndBattle();
  // The same officer twice, in different outfits: one of them has not reached the level.
  Settings().outfit_unlock = 0;
  LoadBattle({{10, 1, 28}, {10, 0, 29}}, others);
  RunTrails({trail(0, 10, 1, Stock(10, 1)), trail(1, 10, 0, Wearing(10, 7))}, 70);
  EndBattle();
  Settings().outfit_unlock = 1;
  if (menghuo) {
    LoadBattle({{41, 1}, {10, 0}}, others);
    RunTrails({trail(0, 73, 1, Stock(73, 1), 2), trail(1, 10, 0, Wearing(10, 7), 2)}, 60);
    EndBattle();
  }
}

// Orochi, Jiang Wei and Da Qiao, each with his own folder; and the same folders and choices while they are off.
static void AddedOfficers(bool on) {
  Clean();
  WriteSlots(43, {3, 4, 5, 6, 7});
  WritePair(44, 4, g_own_body, g_own_texture);
  WritePair(44, 6, g_own_body, g_own_texture);
  WritePair(44, 5, g_own_body, {});
  WriteSlots(10, {3, 4});
  std::vector<uint8_t> f = {'D', 'W', '6', 'O', 'U', 'T', 'F', 'T', 1, 0, 0, 0, 84, 0, 0, 0};
  f.resize(84);
  f[16 + 10] = 3, f[16 + 42] = 5, f[16 + 43] = 4, f[16 + 44] = 6, f[16 + 50] = 9, f[16 + 63] = 7;
  const auto close = [&f] { At<uint32_t>(Addr(f.data()) + 80) = dw6::game::SaveCrc32(f.data(), 80); };
  close();
  Store(ChoicePath(), f);
  g_log.clear();
  NextStart();
  CHECK(Logged("2 extra outfits for 1 officers in mods") && Logged("7 extra outfits for the added") == on &&
        Logged("officer 44, outfit 5 has no texture.g1t") == on && Logged("officer 44 has one colour") == on &&
        !Logged("officer 43 has one") && !Logged("officer 42 has one") && !Logged("officer 41 has one"));
  for (uint32_t o : {41u, 42u, 45u, 56u}) CHECK(dw6::game::Worn(o, Rec(42)) == 0 && SlotsOf(o).size() == 2);
  EnterMenus();
  SetRec(Rec(10), 0, 0);
  Button(kSelect, 10);  // 4
  f[16 + 10] = 4;
  close();
  CHECK(Load(ChoicePath()) == f);  // the choices of all others are still in it, on or off
  if (!on) {
    CHECK(dw6::game::Worn(43, Rec(42)) == 0 && SlotsOf(43).size() == 2);
    LeaveMenus();
    return;
  }
  CHECK((SlotsOf(43) == std::vector<uint32_t>{1, 2, 3, 4, 5, 6, 7}) && (SlotsOf(44) == std::vector<uint32_t>{1, 4, 6}));
  for (uint32_t o = 41; o < 45; ++o) SetRec(Rec(o), 0, 0);
  // Remembered from the file, then through all of them on every screen.
  const auto shown = [](uint32_t officer, uint32_t slot) {  // the screen's banks hold him only after the load
    At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
    const Look l = Shown(kSelect, officer);
    return l == Wearing(officer, slot);
  };
  CHECK(shown(43, 4) && shown(44, 6) && shown(42, 1));
  for (uint32_t officer : {43u, 44u, 42u, 41u}) {
    while (Outfit(Rec(officer)) != 0 || (officer > 41 && dw6::game::g_choice[officer])) Button(kSelect, officer);
    fs::remove(ChoicePath());
    CycleOfficer(officer);
  }
  // One colour, and a record that says the second: it is the first, and the button goes on from there.
  for (int d = 0; d < 4; ++d) {
    uint32_t chosen = 0;
    SetRec(Rec(44), 0, 1);
    NewPanel();
    CHECK(Row(Diamonds(static_cast<Screen>(d), 44, Rec(44)), chosen) == SlotsOf(44) && chosen == 1);
  }
  Button(kSelect, 44);
  CHECK(Outfit(Rec(44)) == 1 && dw6::game::g_choice[44] == 4);
  while (dw6::game::g_choice[44]) Button(kSelect, 44);
  CHECK(Outfit(Rec(44)) == 0);
  // A choice of the ninth, which was the second colour of the sixth until 2026-12-25: a stock outfit.
  dw6::game::g_choice[43] = 9;
  CHECK(dw6::game::Worn(43, Rec(43)) == 0 && shown(43, 1));
  dw6::game::g_choice[43] = 0;
  LeaveMenus();
  // In a battle: two of them, one with a stock officer; computer officers never.
  auto& choice = dw6::game::g_choice;
  const std::vector<Stage> others = {{9, 0}, {10, 0}, {43, 0}, {43, 1}, {44, 0}, {44, 1}, {42, 0}, {41, 0}};
  for (uint32_t slot : SlotsOf(43)) {
    if (slot < 3) continue;
    choice[43] = static_cast<uint8_t>(slot), choice[44] = 4, choice[10] = 3;
    for (uint32_t outfit = 0; outfit < 2; ++outfit) {
      LoadBattle({{43, outfit}, {44, 1 - outfit}}, others);
      CHECK(Draw(0, 75, outfit) == Wearing(43, slot) && Draw(1, 76, 1 - outfit) == Wearing(44, 4));
      for (int unit : {2, 5, 90})
        CHECK(Draw(unit, 75, outfit) == Stock(75, outfit) && Draw(unit, 76, outfit) == Stock(76, outfit) && Draw(unit, 10, 0) == Stock(10, 0));
      int officer = -1, worn = -1;
      CHECK(dw6::game::PlayerOutfit(reinterpret_cast<void*>(Unit(0)), officer, worn) == 0 && officer == 43 && worn == static_cast<int>(slot));
      EndBattle();
    }
    LoadBattle({{10, 0}, {43, 0}}, others);
    CHECK(Draw(0, 10, 0) == Wearing(10, 3) && Draw(1, 75, 0) == Wearing(43, slot));
    EndBattle();
  }
  // The mirages behind them wear what they wear, and those of the computer's own the stock outfit.
  const auto trail = [](int unit, uint32_t model, uint32_t outfit, Look want) {
    CHECK(Draw(unit, model, outfit) == want);
    return Trail{Unit(unit), want, 2};
  };
  for (uint32_t slot : SlotsOf(43)) {
    choice[43] = static_cast<uint8_t>(slot < 3 ? 0 : slot), choice[44] = 4;
    LoadBattle({{43, 0}, {44, 1}}, others);
    RunTrails({trail(0, 75, 0, slot < 3 ? Stock(75, 0) : Wearing(43, slot)), trail(1, 76, 1, Wearing(44, 4)), trail(5, 75, 0, Stock(75, 0)),
               trail(6, 76, 1, Stock(76, 1))}, 70);
    EndBattle();
  }
  choice[43] = 8, choice[44] = 0;  // no such look
  LoadBattle({{43, 1}, {44, 1}}, others);
  CHECK(Draw(0, 75, 1) == Stock(75, 1) && Draw(1, 76, 1) == Stock(76, 1));
  EndBattle();
  LoadBattle({{42, 0}, {41, 0}}, others);
  CHECK(Draw(0, 74, 0) == Stock(74, 0) && Draw(1, 73, 0) == Stock(73, 0));
  EndBattle();
  // One of them is damaged: the stock look, and the slot is gone.
  auto cut = g_own_body;
  cut.resize(cut.size() - 5000);
  WritePair(44, 4, cut, g_own_texture, false);
  NextStart();
  choice[44] = 4;
  g_log.clear();
  LoadBattle({{44, 0}}, others);
  CHECK(Draw(0, 76, 0) == Stock(76, 0) && Logged("body.g1m is cut off") && SlotsOf(44).size() == 2);
  EndBattle();
  // Jiang Wei and Da Qiao: the look of Dynasty Warriors 7 is their outfit 1 now, and the sixth is in another folder. Who had
  // chosen it keeps it, once: a choice made afterwards is one of the new order. 44 still has the old files here.
  const auto turned = [](uint32_t officer) {
    fs::rename(PairFolder(officer, 6), PairFolder(officer, 6).parent_path() / L"dw6");
  };
  turned(43);
  WritePair(43, 8, g_own_body, g_own_texture);
  WritePair(44, 8, g_own_body, g_own_texture);
  std::vector<uint8_t> was = {'D', 'W', '6', 'O', 'U', 'T', 'F', 'T', 1, 0, 0, 0, 84, 0, 0, 0};
  was.resize(84);
  was[16 + 43] = 6, was[16 + 44] = 6, was[16 + 10] = 6;
  At<uint32_t>(Addr(was.data()) + 80) = dw6::game::SaveCrc32(was.data(), 80);
  Store(ChoicePath(), was);
  NextStart();
  CHECK(choice[43] == 0 && choice[44] == 6 && choice[10] == 6 && choice[63] == 1);
  CHECK(Load(ChoicePath()) == was);
  for (uint32_t outfit = 0; outfit < 2; ++outfit) {  // the look he had chosen, in the colour of the record
    LoadBattle({{43, outfit}, {44, 0}}, others);
    CHECK(Draw(0, 75, outfit) == Stock(75, outfit) && Draw(1, 76, 0) == Wearing(44, 6));
    EndBattle();
  }
  CHECK(SlotsOf(43) == (std::vector<uint32_t>{1, 2, 3, 4, 5, 6, 7, 8}));
  // The transformation: from outfits 1 and 2 alone, so for these two from the look it belongs to.
  Settings().transform = 2, dw6::game::g_transform_hook = true, Settings().transform_level = 0;
  auto& state = dw6::game::g_transform;
  for (uint32_t slot : SlotsOf(43)) {
    choice[43] = static_cast<uint8_t>(slot < 3 ? 0 : slot);
    const uint32_t outfit = slot == 2;
    LoadBattle({{43, outfit}, {44, 0}}, others);
    CHECK(Draw(0, 75, outfit) == (slot < 3 ? Stock(75, outfit) : Wearing(43, slot)));
    CHECK(state[0].ready == (slot < 3) && !state[1].ready);
    EndBattle();
  }
  Settings().transform = 0, dw6::game::g_transform_hook = false;
  EnterMenus();
  choice[43] = 5;
  SetRec(Rec(43), 0, 0);
  Button(kSelect, 43);  // 6, the look of Dynasty Warriors 6
  CHECK(Saved(43) == 6 && Saved(63) == 1);
  turned(44);  // his files come later
  NextStart();
  CHECK(choice[43] == 6 && choice[44] == 0 && choice[63] == 3);
  LeaveMenus();
  LoadBattle({{43, 0}, {44, 0}}, others);
  CHECK(Draw(0, 75, 0) == Wearing(43, 6) && Draw(1, 76, 0) == Stock(76, 0));
  EndBattle();
}

// The Demonic Red Hare and Matsukaze: a look of their own, told by the colour in the row of the type table. The one with
// the number `which` is ridden, and the other one is there too.
static void Horses(const fs::path& models, const wchar_t* converted, int which) {
  constexpr uint32_t kModel = 0x40, kRows = 0x774EF0;
  const uint32_t kColour = 0x44 + which, kOther = 0x45 - which;
  for (const wchar_t* name : {L"H60_Horse1", L"H61_Horse2", L"H62_Horse3", L"H63_Horse4", L"H64_Horse5"}) {
    const auto body = Load(models / (std::wstring(name) + L".g1m"));
    auto page = Load(models / (std::wstring(name) + L".g1t"));
    if (page.empty()) page = Load(models / (std::wstring(name) + L"_A.g1t"));
    const char* bad = dw6::game::CheckOutfit(body.data(), body.size(), page.data(), page.size(), dw6::game::kHorseJoints);
    if (bad) std::printf("%ls: %s\n", name, bad);
    CHECK(!bad && dw6::game::CheckOutfit(body.data(), body.size(), page.data(), page.size()));  // not for an officer
  }
  CHECK(dw6::game::CheckOutfit(g_own_body.data(), g_own_body.size(), g_own_texture.data(), g_own_texture.size(), dw6::game::kHorseJoints));
  const fs::path folder = fs::path(g_dir) / L"mods\\horses" / (which ? L"matsukaze" : L"demonic"), from = converted ? fs::path(converted) : fs::path();
  g_horse_body = Load(converted ? from / L"body.g1m" : models / L"H64_Horse5.g1m");
  g_horse_texture = Load(converted ? from / L"texture.g1t" : models / L"H64_Horse5.g1t");
  fs::remove_all(folder.parent_path());
  Clean();
  WriteSlots(10, {3});
  NextStart();
  const auto ride = [](int player, int model, int colour) {  // -1: on foot
    At<uint32_t>(0x76AC28 + (0x1D1 + player) * 0x48 + 0x40) = model < 0 ? 13 : 11 + player;
    if (model >= 0) At<uint8_t>(kRows + (11 + player) * 14) = static_cast<uint8_t>(model), At<uint8_t>(kRows + (11 + player) * 14 + 1) = static_cast<uint8_t>(colour);
  };
  At<uint32_t>(0x774FA8) |= 1;  // the type table is built
  const uint32_t mine = kOwnHorse | which << 4, others_key = kOwnHorse | (which ^ 1) << 4;
  const Look own = {mine, mine | 1}, other = {others_key, others_key | 1};
  Look second = {};  // what the other one looks like: his files are there only at the end
  const std::vector<Stage> others = {{10, 1}, {kModel, 0}, {0x3D, 3}};
  Look stock = {};
  const auto battle = [&](int players, Look look, const char* said) {
    dw6::game::g_choice[10] = 3;
    g_log.clear();
    LoadBattle(players == 1 ? std::vector<Player>{{10, 0}} : std::vector<Player>{{10, 0}, {9, 0}}, others);
    CHECK(said ? Logged(said) : !Logged("king horses"));
    CHECK(Draw(0, 10, 0) == Wearing(10, 3));  // his rider still has his outfit
    if (!stock.body) stock = Draw(40, kModel, 0);
    CHECK(stock.body == 0x3A6 + kModel && stock.texture && !(stock == own));
    for (int unit : {40, 41, 90}) {
      CHECK(Draw(unit, kModel, 0) == stock);  // any other Red Hare King, also one of the computer's
      CHECK(Draw(unit, kModel, kColour) == look);
      CHECK(Draw(unit, kModel, kOther) == (second.body ? second : stock));
      CHECK(Draw(unit, 0x3D, 3).body == 0x3A6 + 0x3D && Draw(unit, 10, 1) == Stock(10, 1));
    }
    EndBattle();
  };
  const auto files = [&](std::vector<uint8_t> body) {
    fs::create_directories(folder);
    Store(folder / L"body.g1m", body), Store(folder / L"texture.g1t", g_horse_texture);
  };
  files(g_horse_body);
  ride(0, kModel, 0), ride(1, -1, 0);
  LoadBattle({{10, 0}}, others);
  stock = Draw(40, kModel, 0);
  EndBattle();
  CHECK(g_log.find("king horses") == std::string::npos);
  battle(1, stock, nullptr);       // an ordinary Red Hare King: nothing is loaded, and the colour alone does nothing
  ride(0, 0x3D, 3);
  battle(1, stock, nullptr);
  ride(0, kModel, kColour);
  battle(1, own, "look: loaded");
  battle(2, own, "look: loaded");
  ride(0, -1, 0);
  battle(1, stock, nullptr);       // on foot
  ride(1, kModel, kColour);
  battle(1, stock, nullptr);       // the second player's horse, without a second player
  battle(2, own, "look: loaded");
  ride(0, kModel, kColour);
  battle(2, own, "look: loaded");  // both of them: one copy
  auto cut = g_horse_body;
  cut.resize(cut.size() - 5000);
  files(cut);
  battle(1, stock, "look: body.g1m is cut off");
  files(g_own_body);
  battle(1, stock, "look: body.g1m: the skeleton must have 40 base joints");
  fs::remove_all(folder);
  battle(1, stock, which ? "no mods\\horses\\matsukaze, Matsukaze looks" : "no mods\\horses\\demonic, Demonic Red Hare looks");
  // Two players, each on one of the two.
  const fs::path folder2 = folder.parent_path() / (which ? L"demonic" : L"matsukaze");
  files(g_horse_body);
  fs::create_directories(folder2);
  Store(folder2 / L"body.g1m", g_horse_body), Store(folder2 / L"texture.g1t", g_horse_texture);
  ride(1, kModel, kOther);
  battle(1, own, "look: loaded");  // the second player is not there
  second = other;
  battle(2, own, "Demonic Red Hare, own look: loaded");
  CHECK(Logged("Matsukaze, own look: loaded"));
  fs::remove_all(folder2);
  second = {};
  battle(2, own, "looks like the Red Hare King");
  fs::remove_all(folder.parent_path());
  ride(0, -1, 0), ride(1, -1, 0);
  Clean();
}

static uint32_t Chosen(uint32_t officer) {
  const uint32_t extra = dw6::game::g_choice[officer].load();
  return extra ? extra : Outfit(Rec(officer)) + 1;
}

// Fast hands: the button and other officers while the loader is at work, at every point of a load.
static void Haste(bool menghuo) {
  Clean();
  WriteSlots(10, {3, 4, 5, 6, 7, 8, 9});
  WriteSlots(11, {5});
  NextStart();
  for (uint32_t o = 0; o < 42; ++o) SetRec(Rec(o), 0, 0);
  for (Screen screen : {kSelect, kViewer}) {
    At<uint32_t>(Addr(g_select) + 0x8C38) = ~0u;
    uint32_t officer = 10, slot = 1;
    const auto press = [&](uint32_t who) {  // the button, or another officer
      if (who == officer) {
        Button(screen, officer);
        slot = Chosen(officer);
      } else {
        officer = who;
        slot = Chosen(officer);
        At<uint32_t>(Addr(g_viewer) + 0x13028) = 0;
      }
    };
    const uint32_t visits[] = {10, 10, 10, 11, 11, 10, 10, 9, 10, 10, menghuo ? 41u : 40u, 10, 11, 11, 11, 0, 10};
    for (int round = 0; round < 400; ++round) {
      press(visits[round % std::size(visits)]);
      g_meanwhile_at = round % 11;  // at some point of the next load, or not at all
      g_meanwhile = [&] {
        const auto loader_flag = g_loader_started;
        const int stopped = g_stopped;
        g_stopped = 0;
        press(visits[(round * 7 + 3) % std::size(visits)]);
        ShowModel(screen, officer);
        press(visits[(round * 5 + 1) % std::size(visits)]);
        ShowModel(screen, officer);
        g_stopped = stopped;
        g_loader_started = loader_flag;
      };
      ShowModel(screen, officer);
      RunLoader();
      g_meanwhile_at = -1;
      CHECK(Shown(screen, officer) == Wearing(officer, slot));
      CHECK(Outfit(Rec(officer)) < 2);
    }
    Call(0x500990, {.eax = Addr(g_preview_manager)});
    PreviewState() = 3;
    CHECK(Models().count == 0 && g_live == Textures().count);
    NothingOfOurs();
  }
}

// The diamonds' picture, made by the game's own loader on a real device.
static void Picture() {
  Diamonds(kSelect, 11, Rec(11));
  const auto* sprite = reinterpret_cast<const uint32_t*>(Sprites(kSelect));
  CHECK(sprite[2] != 0x1234567 && !Logged("could not be made"));
  auto* t = *reinterpret_cast<IDirect3DTexture9* const*>(sprite[2]);
  D3DSURFACE_DESC d = {};
  CHECK(t && SUCCEEDED(t->GetLevelDesc(0, &d)) && d.Width == 512 && d.Height == 512 && d.Format == D3DFMT_A8R8G8B8 &&
        d.Pool == D3DPOOL_MANAGED && t->GetLevelCount() == 4);
  if (!t) return;
  std::ofstream out(fs::path(g_dir) / L"diamonds.bgra", std::ios::binary);
  for (UINT level = 0; level < t->GetLevelCount(); ++level) {
    D3DLOCKED_RECT r;
    CHECK(SUCCEEDED(t->GetLevelDesc(level, &d)) && SUCCEEDED(t->LockRect(level, &r, nullptr, D3DLOCK_READONLY)));
    const auto pixel = [&](UINT x, UINT y) { return static_cast<const uint8_t*>(r.pBits) + y * r.Pitch + x * 4; };
    for (UINT y = 0; y < d.Height; ++y) out.write(reinterpret_cast<const char*>(pixel(0, y)), d.Width * 4);
    for (UINT cell = 0; cell < 9; ++cell) {
      const UINT w = d.Width / 4, x = cell % 4 * w, y = cell / 4 * w;
      const uint8_t* mid = pixel(x + w / 5, y + w / 2);  // yellow: blue less than red and green
      CHECK(pixel(x, y)[3] == 0 && pixel(x + w - 1, y + w - 1)[3] == 0 && mid[3] > 250);
      if (level == 0) CHECK(mid[0] < 200 && mid[1] > 180 && mid[2] > 200);
    }
    t->UnlockRect(level);
  }
}

// The rows for a picture: screen, number of outfits, and for each sprite its place, its part of the texture and
// whether it is the stock sheet and bright.
static void Rows() {
  Clean();
  std::ofstream out(fs::path(g_dir) / L"rows.txt");
  for (uint32_t count : {2u, 3u, 5u, 7u, 8u, 9u}) {
    const uint32_t officer = 20 + count;
    for (uint32_t slot = 3; slot <= count; ++slot) WriteSlots(officer, {slot});
    NextStart();
    const uint32_t shown = count == 2 ? 2 : (count + 1) / 2 + 1;
    SetRec(Rec(officer), 0, shown == 2);
    dw6::game::g_choice[officer] = static_cast<uint8_t>(shown > 2 ? shown : 0);
    for (Screen s : {kSelect, kSummary}) {
      NewPanel();
      uint32_t chosen = 0;
      const auto shots = Diamonds(s, officer, Rec(officer));
      CHECK(Row(shots, chosen).size() == count && chosen == shown);
      for (const Shot& d : shots) {
        out << kScreens[s] << ' ' << count;
        for (float v : d.pos) out << ' ' << v;
        for (float v : d.uv) out << ' ' << v;
        out << ' ' << (d.texture == 0x1234567) << ' ' << (d.colour == 0xFFFFFFFF) << '\n';
      }
    }
    SetRec(Rec(officer), 0, 0);
  }
}

// The rules for own files must hold for every stock officer, and no damage may get the checks to fall over.
// The parts of a body file that the rules for moving cloth and strings are about: places in the file.
struct BodyMap {
  uint32_t counts = 0, skeleton[2] = {}, shapes = 0, moving = 0, section[10] = {};
  uint32_t cloth = 0, points = 0, links = 0, pinned = 0, chains = 0, cloth_groups = 0;  // of the first cloth
  uint32_t strings = 0, string = 0, string_points = 0, string_groups = 0;               // kind 2, its first record
};
static BodyMap MapBody(std::vector<uint8_t>& d) {
  const auto u = [&d](uint32_t at) -> uint32_t& { return At<uint32_t>(Addr(d.data()) + at); };
  BodyMap m;
  int skeletons = 0;
  for (uint32_t i = 0, at = 24; i < u(20); ++i, at += u(at + 8)) {
    const auto is = [&](const char* id) { return !std::memcmp(d.data() + at, id, 8); };
    if (is("FM1G0200")) m.counts = at + 12;
    if (is("SM1G1300")) m.skeleton[skeletons++] = at + 12;
    if (is("LLOC2100")) m.shapes = at + 12;
    if (is("ONUN3200")) m.moving = at + 12;
    if (is("GM1G0400"))
      for (uint32_t k = 1, s = at + 48; k <= 9; ++k, s += u(s + 4)) m.section[k] = s + 8;  // at its count
  }
  if (!m.moving) return m;
  m.cloth = m.moving + 16;
  m.points = m.cloth + 0x54, m.links = m.points + 16 * u(m.cloth + 4), m.pinned = m.links + 24 * u(m.cloth + 4);
  m.chains = m.pinned + 48 * u(m.cloth + 8), m.cloth_groups = m.chains + 4 * (u(m.cloth + 12) + u(m.cloth + 16));
  m.strings = m.moving + 4 + u(m.moving + 8);
  m.string = m.strings + 12, m.string_points = m.string + 0x40;
  m.string_groups = m.string_points + 32 * u(m.string + 8);
  return m;
}

// Cloth and strings: every rule refuses a file that breaks it and nothing else. Liu Bei: 3 cloths, 2 strings.
static void MovingChecks(const std::filesystem::path& models) {
  std::vector<uint8_t> d = Load(models / L"P14_Ryuubi.g1m"), page = Load(models / L"P14_Ryuubi_A.g1t");
  const BodyMap m = MapBody(d);
  CHECK(m.moving && m.shapes && m.skeleton[1] && m.section[9]);
  const auto check = [&page](const std::vector<uint8_t>& b) {
    return dw6::game::CheckOutfit(b.data(), uint32_t(b.size()), page.data(), uint32_t(page.size()));
  };
  CHECK(!check(d));
  int rules = 0;
  const auto refused_as = [&](int line, const char* want, const char* bad) {
    ++rules;
    if (bad && std::strstr(bad, want)) return;
    std::printf("line %d: want \"%s\", got \"%s\"\n", line, want, bad ? bad : "accepted");
    CHECK(false);
  };
  const auto change = [&](int line, uint32_t at, uint32_t value, const char* want) {
    uint32_t& v = At<uint32_t>(Addr(d.data()) + at);
    const uint32_t keep = v;
    CHECK(keep != value);
    v = value;
    refused_as(line, want, check(d));
    v = keep;
  };
  const auto u = [&d](uint32_t at) { return At<uint32_t>(Addr(d.data()) + at); };
  const auto f = [](float v) { return std::bit_cast<uint32_t>(v); };
  const uint32_t nan = 0x7FC00000;

  // 1. FM1G: every one of its 32 numbers.
  for (uint32_t i = 0; i < 32; ++i) {
    change(__LINE__, m.counts + 4 * i, u(m.counts + 4 * i) + 1, "FM1G");
    if (u(m.counts + 4 * i)) change(__LINE__, m.counts + 4 * i, u(m.counts + 4 * i) - 1, "FM1G");
  }
  change(__LINE__, m.counts - 12, 0x31474D4F, "begin with one chunk of counts");

  // 2. The chunks close to the byte, one of each; joints of shapes; the game's sizes and turned axes.
  const uint32_t shape = m.shapes + 24;
  const char* const bad_shapes = "bad collision chunk";
  change(__LINE__, m.shapes, 0, bad_shapes);
  change(__LINE__, m.shapes + 8, u(m.shapes + 8) + 4, bad_shapes);
  change(__LINE__, m.shapes + 12, u(m.shapes + 12) + 1, bad_shapes);
  change(__LINE__, m.shapes + 12, u(m.shapes + 12) - 1, bad_shapes);
  change(__LINE__, m.shapes + 12, ~0u, "coll");
  change(__LINE__, m.shapes + 20, ~0u, "coll");
  change(__LINE__, shape, 2, "unknown type");
  change(__LINE__, shape + 4, 0x100, "on a joint that is not there");
  change(__LINE__, shape + 4, ~0u, "on a joint that is not there");
  change(__LINE__, shape + 0x10, 0, "without a size");
  change(__LINE__, shape + 0x54, nan, bad_shapes);
  {
    std::vector<uint8_t> b = d;
    std::memset(b.data() + shape + 0x30, 0, 12);
    refused_as(__LINE__, "flat", check(b));
    b = d;
    std::memcpy(b.data() + m.moving - 12, "LLOC2100", 8);
    refused_as(__LINE__, "two chunks", check(b));
  }
  const char* const bad_moving = "bad cloth and string chunk";
  change(__LINE__, m.moving, 1, bad_moving);
  change(__LINE__, m.moving, 3, bad_moving);
  change(__LINE__, m.moving + 4, 0x30003, bad_moving);
  change(__LINE__, m.strings, 0x30001, bad_moving);
  {
    std::vector<uint8_t> b = d;  // the game takes the lower half of the kind only
    At<uint32_t>(Addr(b.data()) + m.moving + 4) = 1, At<uint32_t>(Addr(b.data()) + m.strings) = 2;
    CHECK(!check(b));
  }
  change(__LINE__, m.moving + 8, u(m.moving + 8) + 4, "");
  change(__LINE__, m.moving + 8, u(m.moving + 8) - 4, "");
  change(__LINE__, m.moving + 12, u(m.moving + 12) - 1, bad_moving);
  change(__LINE__, m.moving + 12, u(m.moving + 12) + 1, "cloth");
  change(__LINE__, m.strings + 8, u(m.strings + 8) - 1, bad_moving);

  // 3. Cloth.
  const uint32_t points = u(m.cloth + 4), fixed = u(m.cloth + 8), c = m.cloth;
  change(__LINE__, c, 0x100, "a cloth on a joint that is not there");
  change(__LINE__, c + 4, 0, "1 to 40 points");
  change(__LINE__, c + 4, 41, "1 to 40 points");
  change(__LINE__, c + 4, ~0u, "1 to 40 points");
  change(__LINE__, c + 8, 0, "number of fixed points");
  change(__LINE__, c + 8, points + 1, "number of fixed points");
  change(__LINE__, c + 12, points + 1, "list of chains");
  change(__LINE__, c + 16, ~0u, "list of chains");
  change(__LINE__, c + 32, u(m.section[6]), "hang on nothing");
  change(__LINE__, c + 20, u(c + 20) + 1, "");
  change(__LINE__, m.points + 4, nan, "bad points");
  const auto link = [&](uint32_t point, uint32_t k) { return m.links + 24 * point + 4 * k; };
  change(__LINE__, link(fixed, 1), points, "link to a point that is not there");
  change(__LINE__, link(fixed, 3), uint32_t(-2), "link to a point that is not there");
  for (const uint32_t k : {1u, 3u}) {  // the last point of the last chain leads back to its first
    uint32_t last = points - 1;
    CHECK(u(link(last, k)) == ~0u);
    std::vector<uint8_t> b = d;
    uint32_t first = last;
    while (u(link(first, k - 1)) != ~0u) first = u(link(first, k - 1));
    CHECK(first != last);
    At<uint32_t>(Addr(b.data()) + link(last, k)) = first;
    At<float>(Addr(b.data()) + link(last, k == 1 ? 4 : 5)) = 5;
    refused_as(__LINE__, "ring of links", check(b));
  }
  change(__LINE__, link(fixed, 4), 0, "without a length");
  change(__LINE__, link(fixed, 5), f(-3), "without a length");
  change(__LINE__, link(fixed, 4), nan, "bad links");
  {
    std::vector<uint8_t> b = d;  // two neighbours in one place
    std::memcpy(b.data() + m.points, b.data() + m.points + 16 * u(link(0, 1)), 12);
    refused_as(__LINE__, "without a length", check(b));
    b = d;  // and two that are not linked but have the same neighbour between them
    const uint32_t before = u(link(points - 2, 0)), after = u(link(points - 2, 1));
    CHECK(before < points && after < points);
    std::memcpy(b.data() + m.points + 16 * before, b.data() + m.points + 16 * after, 12);
    refused_as(__LINE__, "without a length", check(b));
    b = d;  // a free point between fixed ones: a spring that the game did not count
    At<uint32_t>(Addr(b.data()) + link(points - 1, 0)) = 0;
    At<uint32_t>(Addr(b.data()) + link(points - 1, 1)) = 1;
    At<float>(Addr(b.data()) + link(points - 1, 4)) = 5;
    refused_as(__LINE__, "between fixed ones", check(b));
  }
  change(__LINE__, m.pinned + 32, 0, "bad fixed point");
  change(__LINE__, m.pinned + 32, 5, "bad fixed point");
  change(__LINE__, m.pinned + 36, u(m.pinned + 36) | 0xFF, "hang on nothing");
  change(__LINE__, m.pinned + 16, nan, "bad fixed point");
  change(__LINE__, m.chains, points, "list of chains");
  change(__LINE__, m.cloth_groups - 4, points, "list of chains");

  // 4. Collision groups of cloth and strings.
  const uint32_t groups = u(m.shapes + 12);
  change(__LINE__, m.cloth_groups, groups, "a cloth names collision shapes");
  change(__LINE__, m.string_groups, groups, "a string names collision shapes");
  change(__LINE__, m.string_groups, ~0u, "a string names collision shapes");

  // 5. Strings, their joints and layers.
  const uint32_t t = m.string, p = m.string_points;
  change(__LINE__, t, 0x100, "a string on a joint that is not there");
  change(__LINE__, t + 4, 0x100, "a string on a joint that is not there");
  change(__LINE__, t + 8, 0, "without points");
  change(__LINE__, t + 8, ~0u, "without points");
  change(__LINE__, t + 8, u(t + 8) - 1, "layer of joints");
  change(__LINE__, p, 0x100, "a string on a joint that is not there");
  change(__LINE__, p, ~0u, "a string on a joint that is not there");
  change(__LINE__, p, u(p) - 1, "do not follow each other");
  change(__LINE__, p + 32, u(p), "do not follow each other");
  change(__LINE__, t, u(t) + 1, "do not follow each other");
  change(__LINE__, p + 16, 0, "without a size");
  change(__LINE__, p + 20, 0, "without a size");
  change(__LINE__, p + 24, nan, "without a size");
  for (const uint32_t at : m.skeleton) {
    const uint32_t joints = At<uint16_t>(Addr(d.data()) + at + 8), numbers = At<uint16_t>(Addr(d.data()) + at + 10);
    const uint32_t layer = at + 16 + 2 * numbers, parent = u(at) - 12 + at + 0x30 * 129 + 12;
    CHECK(joints == 134 && At<uint16_t>(Addr(d.data()) + layer) == 127 && u(parent) == 128);
    change(__LINE__, parent, 20, "do not follow each other");
    change(__LINE__, layer, u(layer) + 0x10000, "128 base joints");
    change(__LINE__, layer, u(layer) - 1, "128 base joints");
    std::vector<uint8_t> b = d;
    At<uint16_t>(Addr(b.data()) + layer + 2) -= 1, At<uint16_t>(Addr(b.data()) + layer + 4) += 1;
    refused_as(__LINE__, "layer of joints", check(b));
    b = d;
    At<uint16_t>(Addr(b.data()) + at + 16 + 2 * u(p)) = 0xFFFF;
    refused_as(__LINE__, "bad joint table", check(b));
  }
  {
    std::vector<uint8_t> b(d.begin(), d.begin() + m.moving - 12);  // the strings gone, their joints not
    At<uint32_t>(Addr(b.data()) + 8) = uint32_t(b.size()), At<uint32_t>(Addr(b.data()) + 20) -= 1;
    refused_as(__LINE__, "layer of joints without its string", check(b));
  }

  // 6. Mesh groups, and the vertices of a cloth part.
  uint32_t entry[3] = {}, part = 0;
  for (uint32_t at = m.section[9] + 4 + 20, left = u(at - 8) + u(at - 4); left; --left, at += 28 + 4 * u(at + 24)) {
    entry[u(at + 16)] = at;
    if (u(at + 16) == 1) part = m.section[8] + 4 + 56 * u(at + 28);
  }
  CHECK(entry[0] && entry[1] && entry[2]);
  change(__LINE__, entry[1] + 20, 3, "a cloth or string that is not there");
  change(__LINE__, entry[2] + 20, 2, "a cloth or string that is not there");
  change(__LINE__, entry[2] + 16, 3, "unknown kind of parts");
  change(__LINE__, entry[2] + 16, 1, "wrong shader");
  change(__LINE__, entry[1] + 16, 0, "wrong shader");
  change(__LINE__, entry[0], 0x58585858, "wrong shader");
  {
    std::vector<uint8_t> b = d;  // an ordinary part drawn as cloth
    At<uint32_t>(Addr(b.data()) + entry[1] + 28) = u(entry[0] + 28);
    refused_as(__LINE__, "without cloth vertices", check(b));
  }
  change(__LINE__, part, u(part) & ~1u, "a mesh part names something");
  change(__LINE__, part + 16, 4, "a mesh part names something");
  change(__LINE__, part + 20, 1, "a mesh part names something");
  change(__LINE__, part + 32, 2, "in one go");
  {
    uint32_t v = m.section[4] + 4;
    for (uint32_t i = 0; i < u(part + 4); ++i) v += 12 + u(v + 4) * u(v + 8);
    CHECK(u(v + 4) == 108);
    uint32_t net = 0, tied = 0;
    for (uint32_t i = u(part + 40), n = i + u(part + 44); i < n; ++i) {
      const uint32_t at = v + 12 + 108 * i;
      (u(at + 72) ? net : tied) = at;
    }
    CHECK(net && tied);
    for (uint32_t row = 0; row < 4; ++row) change(__LINE__, net + 68 + 4 * row, 0xFF010101, "a cloth vertex names");

    // A vertex fixed to the body: four joints of the palette, times 3, and four weights that make 1.
    const char* const joint = "a fixed cloth vertex names a joint";
    const char* const weight = "a fixed cloth vertex whose weights do not make 1";
    const uint32_t joints = u(tied + 68);
    for (uint32_t k = 0; k < 4; ++k) {
      change(__LINE__, tied + 68, joints | 0xFFu << 8 * k, joint);  // 85: past the palette
      change(__LINE__, tied + 68, (joints & ~(0xFFu << 8 * k)) | 1u << 8 * k, joint);
      for (const uint32_t bad : {nan, f(-0.25f), f(2.0f), 0x7F800000u}) change(__LINE__, tied + 16 + 4 * k, bad, weight);
    }
    change(__LINE__, tied + 12, 0, weight);
    const auto weights = [&](int line, std::array<float, 4> w, const char* want) {
      std::vector<uint8_t> b = d;
      std::memcpy(b.data() + tied + 16, w.data(), 16);
      refused_as(line, want, check(b));
    };
    weights(__LINE__, {0, 0, 0, 0}, weight);  // what the first moving bodies had: at the map's origin
    weights(__LINE__, {0.5f, 0.25f, 0, 0}, weight);
    weights(__LINE__, {0.75f, 0.75f, 0, 0}, weight);
    weights(__LINE__, {1.5f, -0.5f, 0, 0}, weight);
    {
      std::vector<uint8_t> b = d;  // the colour adds the fourth weight, the shadow with three joints does not
      const std::array<float, 4> w = {0.25f, 0.25f, 0.25f, 0.25f};
      std::memcpy(b.data() + tied + 16, w.data(), 16);
      At<uint32_t>(Addr(b.data()) + part + 16) = 3;
      CHECK(!check(b));
      At<uint32_t>(Addr(b.data()) + part + 16) = 2;
      refused_as(__LINE__, weight, check(b));
    }
  }
  {  // An ordinary vertex: the shader makes the last weight itself.
    const uint32_t plain = m.section[8] + 4 + 56 * u(entry[0] + 28);
    uint32_t v = m.section[4] + 4, l = m.section[5] + 4;
    for (uint32_t i = 0; i < u(plain + 4); ++i) v += 12 + u(v + 4) * u(v + 8), l += 12 + 8 * u(l + 8);
    CHECK(u(l) == 1 && u(l + 4) == u(plain + 4) && u(plain + 16));
    uint32_t weights = 0, joints = 0;
    for (uint32_t a = 0; a < u(l + 8); ++a) {
      const uint32_t at = l + 12 + 8 * a, use = u(at + 4) >> 16;
      if (use == 1) weights = u(at) >> 16;
      if (use == 2) joints = u(at) >> 16;
    }
    CHECK(weights && joints);
    const uint32_t at = v + 12 + u(v + 4) * u(plain + 40);
    change(__LINE__, at + joints, u(at + joints) | 0xFF, "a vertex names a joint");
    change(__LINE__, at + joints, u(at + joints) + 0x100, "a vertex names a joint");
    for (const uint32_t bad : {nan, f(-0.25f), f(1.5f)}) change(__LINE__, at + weights, bad, "bad weights");
    change(__LINE__, plain + 16, 3, "without weights");
  }

  {
    uint32_t at = m.section[6] + 4, wide = ~0u;
    for (uint32_t i = 0; i < u(m.section[6]); ++i, at += 4 + 12 * u(at))
      if (u(at) > 8) wide = i;
    CHECK(wide != ~0u);
    change(__LINE__, part + 8, wide, "more than 8 joints");
  }

  // The rules for every body.
  const uint32_t* const sec = m.section;
  change(__LINE__, 0, 0, "is not a DW6 PC model");
  change(__LINE__, 8, uint32_t(d.size()) + 4, "is cut off");
  change(__LINE__, 12, 28, "bad header");
  change(__LINE__, 24 + 8, 8, "bad chunk");
  change(__LINE__, 24 + 8, 1u << 30, "is cut off");
  change(__LINE__, 24, 0, "begin with one chunk of counts");
  change(__LINE__, m.skeleton[0] - 12, 0, "does not know");
  change(__LINE__, m.skeleton[0] + 8, u(m.skeleton[0] + 8) - 7, "bad skeleton header");
  change(__LINE__, m.skeleton[0], u(m.skeleton[0]) + 4, "bad skeleton size");
  change(__LINE__, m.skeleton[0] + u(m.skeleton[0]) - 12 + 0x30 * 5 + 12, 5, "bad joint parent");
  change(__LINE__, m.skeleton[1] - 12 + u(m.skeleton[1] - 4) + 12, 5000, "bad joint matrices");
  change(__LINE__, sec[1] - 44, 0, "is not for PC");
  change(__LINE__, sec[1] - 12, 8, "must have 9 sections");
  change(__LINE__, sec[2] - 8, 0x10003, "out of order");
  change(__LINE__, sec[2] - 4, 4, "bad mesh section");
  change(__LINE__, sec[9] - 4, u(sec[9] - 4) + 4, "is cut off");
  change(__LINE__, sec[9] - 4, u(sec[9] - 4) - 4, "bad mesh size");
  change(__LINE__, sec[1], u(sec[1]) + 1, "bad light list");
  change(__LINE__, sec[2], u(sec[2]) + 1, "bad material list");
  change(__LINE__, sec[2] + 4 + 16, 5, "asks for a picture");
  change(__LINE__, sec[3], u(sec[3]) + 1, "bad shader settings");
  change(__LINE__, sec[4] + 8, 300, "bad vertex size");
  change(__LINE__, sec[4], u(sec[4]) + 1, "bad vertices");
  change(__LINE__, sec[5] + 8, 99, "bad vertex layout");
  change(__LINE__, sec[5] + 16, 200u << 16, "bad vertex layout");
  change(__LINE__, sec[5], u(sec[5]) + 1, "bad vertex layout");
  change(__LINE__, sec[6] + 4, 33, "more than 32 joints");
  change(__LINE__, sec[6] + 8, ~0u, "a palette names a joint");
  change(__LINE__, sec[6] + 16, 134, "a palette names a joint");
  change(__LINE__, sec[6], u(sec[6]) + 1, "bad palettes");
  change(__LINE__, sec[7] + 4, 1u << 28, "bad indices");
  change(__LINE__, sec[7] + 4, u(sec[7] + 4) | 1u << 31, "bad indices");  // twice this has the right size in 32 bits
  change(__LINE__, sec[7] + 8, 32, "16 bits");
  change(__LINE__, sec[7] + 12, ~0u, "an index goes past the vertices");
  change(__LINE__, sec[7], u(sec[7]) - 1, "bad indices");
  change(__LINE__, sec[8] + 4 + 44, 1u << 20, "past its vertices or indices");
  change(__LINE__, sec[8], u(sec[8]) - 1, "bad mesh parts");
  change(__LINE__, sec[9], 3, "two detail levels");
  change(__LINE__, sec[9] + 4, 1, "two detail levels");
  change(__LINE__, entry[0] + 28, u(sec[8]), "a detail level names a mesh part");
  {
    std::vector<uint8_t> b = d;
    std::memset(b.data() + sec[9] + 4 + 12, 0, 8);
    refused_as(__LINE__, "an empty detail level", check(b));
    b = d;
    b.insert(b.end(), 4, 0);
    At<uint32_t>(Addr(b.data()) + 8) += 4;
    refused_as(__LINE__, "bad size", check(b));
    b = d;  // four bytes more at the end of the last section
    b.insert(b.begin() + sec[9] - 8 + u(sec[9] - 4), 4, 0);
    At<uint32_t>(Addr(b.data()) + 8) += 4;
    At<uint32_t>(Addr(b.data()) + sec[1] - 48) += 4, At<uint32_t>(Addr(b.data()) + sec[9] - 4) += 4;
    refused_as(__LINE__, "bad detail levels", check(b));
    b = d;  // the second skeleton gets one more joint at the end of its last string
    const uint32_t two = m.skeleton[1], end = two - 12 + u(two - 4);
    const uint32_t layer = two + 16 + 2 * At<uint16_t>(Addr(d.data()) + two + 10) + 4;
    b.insert(b.begin() + end, d.begin() + end - 0x30, d.begin() + end);
    At<uint32_t>(Addr(b.data()) + 8) += 0x30, At<uint32_t>(Addr(b.data()) + two - 4) += 0x30;
    At<uint16_t>(Addr(b.data()) + two + 8) += 1, At<uint16_t>(Addr(b.data()) + layer) += 1;
    refused_as(__LINE__, "two skeletons differ", check(b));
  }

  // What the game's block has no room for, or no use: more pictures, shader settings, chunks twice or in another order.
  change(__LINE__, m.section[2] + 8, 9, "more than 8 pictures");
  change(__LINE__, m.section[3] + 4, 1, "shader settings");
  {
    std::vector<uint8_t> b = d;
    const uint32_t two = m.skeleton[1] - 12, size = u(m.skeleton[1] - 4), matrices = two + size;
    CHECK(!std::memcmp(d.data() + matrices, "MM1G0200", 8));
    b.insert(b.begin() + matrices, d.begin() + matrices, d.begin() + matrices + u(matrices + 8));
    At<uint32_t>(Addr(b.data()) + 8) = uint32_t(b.size()), At<uint32_t>(Addr(b.data()) + 20) += 1;
    refused_as(__LINE__, "two lists of joint matrices", check(b));
    b = d;
    std::rotate(b.begin() + two, b.begin() + matrices, b.end());
    refused_as(__LINE__, "a skeleton after the mesh", check(b));
    b = d;
    b.erase(b.begin() + two, b.begin() + matrices);
    At<uint32_t>(Addr(b.data()) + 8) = uint32_t(b.size()), At<uint32_t>(Addr(b.data()) + 20) -= 1;
    refused_as(__LINE__, "missing", check(b));
  }

  // 7. Settings: numbers, steps that go on, and an end to the time after a reset.
  for (const uint32_t w : {6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 19, 20}) change(__LINE__, c + 4 * w, nan, "a setting");
  for (const uint32_t w : {4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15}) change(__LINE__, t + 4 * w, 0x7F800000, "a setting");
  for (const uint32_t at : {c + 0x44, t + 0x30})
    for (const float rate : {0.f, -60.f, 1e-6f, 1e6f}) change(__LINE__, at, f(rate), "a wrong step");
  change(__LINE__, c + 0x48, u(c + 0x48) & 0xFFFF0000, "a wrong step");
  change(__LINE__, t + 0x34, u(t + 0x34) & 0xFFFFFF00, "a wrong step");
  for (const uint32_t at : {c + 0x4C, t + 0x38}) {
    change(__LINE__, at + 4, 0, "a wrong step");
    change(__LINE__, at + 4, f(-1), "a wrong step");
    change(__LINE__, at, f(1e9f), "a wrong step");
  }
  CHECK(!check(d));
  std::printf("cloth and strings: %d damaged files refused\n", rules);
}

// Zhang He with the joint that his stock body lacks (81): what the converted ones have.
static void ZhangHeChecks(const std::filesystem::path& models) {
  std::vector<uint8_t> d = Load(models / L"N20_Choukou.g1m"), page = Load(models / L"N20_Choukou_A.g1t");
  const auto half = [&d](uint32_t at) -> uint16_t& { return At<uint16_t>(Addr(d.data()) + at); };
  const auto u = [&d](uint32_t at) -> uint32_t& { return At<uint32_t>(Addr(d.data()) + at); };
  BodyMap m = MapBody(d);
  CHECK(half(m.skeleton[0] + 8) == 143 && half(m.skeleton[0] + 10) == 144 && half(m.skeleton[0] + 16 + 2 * 81) == 0xFFFF);
  for (int k = 1; k >= 0; --k) {
    const uint32_t s = m.skeleton[k], joints = s + u(s) - 12;
    for (uint32_t i = 82; i < 144; ++i) half(s + 16 + 2 * i) += 1;
    half(s + 16 + 2 * 81) = 81;
    half(s + 8) = 144, half(s + 16 + 2 * 144) = 127;
    for (uint32_t i = 81; i < 143; ++i)
      if (u(joints + 0x30 * i + 12) + 1 > 81) u(joints + 0x30 * i + 12) += 1;
    u(s - 4) += 0x30;
    const std::vector<uint8_t> copy(d.begin() + joints + 0x30 * 80, d.begin() + joints + 0x30 * 81);
    d.insert(d.begin() + joints + 0x30 * 81, copy.begin(), copy.end());
  }
  u(8) = uint32_t(d.size());
  m = MapBody(d);
  u(m.counts + 4) += 2;
  uint32_t at = m.section[6] + 4;
  for (uint32_t i = 0; i < u(m.section[6]); ++i)
    for (uint32_t k = 0, n = (at += 4, u(at - 4)); k < n; ++k, at += 12)
      for (const uint32_t w : {4, 8})
        if (u(at + w) >= 81) u(at + w) += 1;
  const char* bad = dw6::game::CheckOutfit(d.data(), uint32_t(d.size()), page.data(), uint32_t(page.size()));
  if (bad) std::printf("Zhang He with 128 joints: %s\n", bad);
  CHECK(!bad);
  u(m.counts + 4) -= 2;
  CHECK(dw6::game::CheckOutfit(d.data(), uint32_t(d.size()), page.data(), uint32_t(page.size())));
}

// Random damage at the end of a readable page: a read past the file ends the test.
static void RandomDamage(const std::vector<uint8_t>& body, const std::vector<uint8_t>& texture, uint32_t head) {
  const uint32_t room = (uint32_t(body.size()) + 0xFFF) & ~0xFFFu;
  auto* page = static_cast<uint8_t*>(VirtualAlloc(nullptr, room + 0x1000, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
  DWORD old = 0;
  CHECK(page && VirtualProtect(page + room, 0x1000, PAGE_NOACCESS, &old));
  uint8_t* const d = page + room - body.size();
  std::memcpy(d, body.data(), body.size());
  const auto bad = [&] {
    return dw6::game::CheckOutfit(d, uint32_t(body.size()), texture.data(), uint32_t(texture.size())) != nullptr;
  };
  CHECK(!bad());
  int refused = 0;
  for (uint32_t i = 0, r = 1; i < 3000; ++i) {
    r = r * 1664525 + 1013904223;
    const uint32_t words = uint32_t(body.size()) / 4;
    const uint32_t at = i % 2 ? (r >> 6) % 0x1800 : head ? head + (r >> 6) % (words - head) : (r >> 6) % words;
    uint32_t& v = At<uint32_t>(Addr(d) + 4 * at);
    const uint32_t keep = v;
    v = i % 3 ? r : ~0u - r % 9;
    refused += bad();
    v = keep;
  }
  CHECK(refused > 100);
  VirtualFree(page, 0, MEM_RELEASE);
}

static void Checks(const std::filesystem::path& models) {
  const auto load = [](const std::filesystem::path& p) {
    std::ifstream f(p, std::ios::binary);
    return std::vector<uint8_t>{std::istreambuf_iterator<char>(f), {}};
  };
  int good = 0;
  for (const auto& e : std::filesystem::directory_iterator(models)) {
    const std::wstring name = e.path().stem().wstring();
    if (e.path().extension() != L".g1m" || (name[0] != 'P' && name[0] != 'N')) continue;
    const auto body = load(e.path());
    for (const wchar_t* page : {L"_A.g1t", L"_B.g1t"}) {
      const auto texture = load(models / (name + page));
      const char* bad = dw6::game::CheckOutfit(body.data(), body.size(), texture.data(), texture.size());
      if (name == L"N20_Choukou") {
        CHECK(bad && !std::strcmp(bad, "body.g1m: bad joint table"));  // 127 joints and a hole: not Zhao Yun's
        continue;
      }
      if (bad) std::printf("%ls: %s\n", name.c_str(), bad);
      CHECK(!bad);
      ++good;
    }
  }
  CHECK(good == 80);
  const std::vector<uint8_t> d = g_own_body;
  RandomDamage(d, g_own_texture, 0);
  std::vector<uint8_t> liu_bei = Load(models / L"P14_Ryuubi.g1m");
  RandomDamage(liu_bei, Load(models / L"P14_Ryuubi_A.g1t"), (MapBody(liu_bei).shapes - 12) / 4);
  MovingChecks(models);
  ZhangHeChecks(models);
  for (uint32_t n = 0; n < d.size(); n += 1009) {
    std::vector<uint8_t> cut(d.begin(), d.begin() + n);  // a file that names its own short size
    if (n >= 12) At<uint32_t>(Addr(cut.data()) + 8) = n;
    CHECK(dw6::game::CheckOutfit(cut.data(), n, g_own_texture.data(), g_own_texture.size()));
  }
}

// Real files with a fault: the weights of the fixed cloth vertices were left out.
static void FaultyFiles(const fs::path& folder) {
  int count = 0;
  for (const auto& e : fs::recursive_directory_iterator(folder)) {
    if (e.path().filename() != L"body.g1m") continue;
    const auto body = Load(e.path()), page = Load(e.path().parent_path() / L"texture.g1t");
    const char* bad = dw6::game::CheckOutfit(body.data(), body.size(), page.data(), page.size());
    CHECK(bad && std::strstr(bad, "a fixed cloth vertex whose weights do not make 1"));
    ++count;
  }
  CHECK(count);
  std::printf("%d faulty bodies refused\n", count);
}

// Real files, as the player would put them into mods\outfits.
static void RealFiles(const fs::path& folder) {
  const auto body = g_own_body, texture = g_own_texture;
  g_real = true;
  int pairs = 0;
  for (const auto& e : fs::recursive_directory_iterator(folder)) {
    if (e.path().filename() != L"body.g1m") continue;
    const fs::path from = e.path().parent_path();
    const uint32_t officer = std::stoi(from.parent_path().filename().wstring()), slot = std::stoi(from.filename().wstring());
    Clean();
    wchar_t name[40];
    swprintf_s(name, L"mods\\outfits\\%02u", officer);
    fs::create_directories(fs::path(g_dir) / name);
    fs::copy(from, fs::path(g_dir) / name / from.filename());  // with whatever else is in the folder
    g_own_body = Load(from / L"body.g1m"), g_own_texture = Load(from / L"texture.g1t");
    NextStart();
    dw6::game::g_choice[officer] = static_cast<uint8_t>(slot);
    SetRec(Rec(officer), 0, 0);
    EnterMenus();
    const bool shown = Shown(kSelect, officer) == Wearing(officer, slot);
    LeaveMenus();
    LoadBattle({{officer, 0}}, {{officer, 1}});
    const bool worn = Draw(0, officer, 0) == Wearing(officer, slot) && Draw(5, officer, 1) == Stock(officer, 1);
    EndBattle();
    CHECK(shown && worn && Lines() == 3);
    if (!shown || !worn) std::printf("%ls\n%s", from.c_str(), g_log.c_str());
    ++pairs;
  }
  std::printf("%d pairs of %ls: checked and loaded\n", pairs, folder.c_str());
  CHECK(pairs > 0);
  g_real = false;
  g_own_body = body, g_own_texture = texture;
}

constexpr size_t kImage = 0x3F4000;  // SizeOfImage rounded up
static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);

// The exe's address range is often taken by the time main runs: start a suspended copy of this program and
// reserve the range there first.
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

static void* __fastcall HeapStub(void*, void*, uint32_t n) { return std::calloc(1, n); }
static void Put(uint32_t at, std::initializer_list<uint8_t> code) {
  std::copy(code.begin(), code.end(), reinterpret_cast<uint8_t*>(at));
}
static LONG WINAPI Crash(EXCEPTION_POINTERS* e) {
  std::printf("FAIL: crash at %08X, address %08X\n%s", e->ContextRecord->Eip,
              static_cast<uint32_t>(e->ExceptionRecord->ExceptionInformation[1]), g_log.c_str());
  TerminateProcess(GetCurrentProcess(), 3);
  return EXCEPTION_EXECUTE_HANDLER;
}

int wmain(int argc, wchar_t** argv) {
  if (argc < 5) return 2;
  if (std::wcscmp(argv[argc - 1], L"child") != 0) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  AddVectoredExceptionHandler(1, Crash);
  const std::vector<uint8_t> exe = Load(argv[1]);
  if (exe.size() < 0x1000) return std::printf("no exe\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  std::memcpy(kExe, exe.data(), nt->OptionalHeader.SizeOfHeaders);
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);

  const std::wstring models = std::wstring(argv[2]) + L"\\action\\unit\\model\\";
  g_own_body = Load(models + L"P16_Ryofu.g1m");
  g_own_texture = Load(models + L"P16_Ryofu_A.g1t");
  if (g_own_body.size() < 0x1000 || g_own_texture.size() < 0x1000) return std::printf("no model files\n"), 2;
  g_dir = fs::absolute(argv[3]).wstring() + L"\\";
  fs::remove_all(fs::path(g_dir) / L"mods");
  fs::remove(ChoicePath());

  const bool all = argv[4][0] == L'2', menghuo = all || argv[4][0] == L'1';
  const int nobody = all ? 45 : 42;
  if (menghuo) {  // files of the right size are enough: nobody reads them here
    const auto file = [](const wchar_t* name, size_t size) {
      const fs::path p = fs::path(g_dir) / L"mods" / name;
      fs::create_directories(p.parent_path());
      std::ofstream(p, std::ios::binary) << std::string(size, '\0');
    };
    for (const wchar_t* n : {L"body.g1m", L"costume_a.g1t", L"costume_b.g1t", L"moves.bin", L"preview.bin2", L"skill.bin"})
      file((std::wstring(L"guests\\menghuo\\") + n).c_str(), !std::wcscmp(n, L"costume_b.g1t") ? 4097 : 4096);
    file(L"action\\weapon\\model\\W147_SoldierRapier0.g1m", 1);
    file(L"ui\\skill_tree.bin", (all ? 45 : 42) * 49 * 8);
    for (const wchar_t* who : {L"orochi", L"jiangwei", L"daqiao"})
      for (const wchar_t* n : {L"body.g1m", L"costume_a.g1t", L"costume_b.g1t", L"moves.bin", L"preview.bin2", L"skill.bin", L"weapon.g1m", L"weapon.g1t"}) {
        if (!all) break;
        std::vector<uint8_t> d(n[0] == L's' ? 49 : 4096);  // these are looked at: the sizes in their first bytes
        auto* head = reinterpret_cast<uint32_t*>(d.data());
        if (std::wcsstr(n, L".g1")) std::memcpy(d.data(), std::wcsstr(n, L".g1m") ? "_M1G" : "GT1G", 4), head[2] = 4096;
        else if (n[0] != L's') head[0] = 1, head[1] = 4096 - 32;
        if (!std::wcscmp(n, L"costume_b.g1t") && who[0] != L'd') d.back() = 1;  // Da Qiao has one colour
        file((std::wstring(L"guests\\") + who + L"\\" + n).c_str(), 0);
        Store(fs::path(g_dir) / L"mods\\guests" / who / n, d);
      }
    if (all) {  // they are locked without rows of their own: one of the game's
      const auto table = Load(std::wstring(argv[2]) + L"\\action\\unit\\motion\\BulletData.bin");
      size_t row = 0;
      while (row + 0x60 < table.size() && table[row + 0x50] != 0xFF) row += 0x60;
      std::vector<uint8_t> d = {'D', 'W', 'B', 'T', 1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0};
      d.insert(d.end(), table.begin() + row, table.begin() + row + 0x60);
      for (const wchar_t* who : {L"orochi", L"jiangwei", L"daqiao"})
        Store(fs::path(g_dir) / L"mods\\guests" / who / L"bullets.bin", d);
    }
    // What slot42.cpp does before: 42 officers, and their records in a table of our own.
    enum { kNone, kRecord };
    struct { uint32_t va; int kind; uint32_t off, len; const char* bytes; } sites[] = {
#include "game/slot42_sites.inc"
    };
    for (const auto& s : sites)
      if (s.kind == kNone) At<uint8_t>(s.va + s.off) = static_cast<uint8_t>(nobody);
      else At<uint32_t>(s.va + s.off) += Addr(g_table) - kSave - 0xB58;
    for (uint32_t cell = 0x716A2C; cell < 0x716A2C + 52; ++cell)  // the empty cells of the officer list
      if (At<uint8_t>(cell) == 41) At<uint8_t>(cell) = static_cast<uint8_t>(nobody);
    CHECK(dw6::game::InstallSlot42Content(all ? 15 : 1));
    for (int o = 41; o < 57; ++o) CHECK(dw6::game::Slot42GuestActive(o) == (o < nobody));
    dw6::game::g_own_records = reinterpret_cast<uint8_t*>(g_table);
    g_moved = true;
  }
  CHECK(dw6::game::Slot42ContentActive() == menghuo);

  // The game's objects.
  for (uint32_t i = 0; i < 1572; ++i) SizeOf(i) = 1000 + i;
  At<uint32_t>(0x75C3E4) = 0x775808;       // the archive object
  At<uint8_t>(0x772F80) |= 1;              // the unit table is built; the two players' rows name no horse
  for (uint32_t row : {0x1D1u, 0x1D2u}) At<uint32_t>(0x76AC28 + row * 0x48 + 0x40) = 13;
  for (uint32_t i = 0; i < 41; ++i) At<uint32_t>(0x76AC28 + i * 0x48 + 0xC) = At<uint32_t>(0x76AC28 + i * 0x48 + 0x10) = i;
  for (uint32_t i = 41; i < 45; ++i) At<uint32_t>(0x76AC28 + i * 0x48 + 0xC) = i + 32, At<uint32_t>(0x76AC28 + i * 0x48 + 0x10) = i + 24;
  At<uint32_t>(0x75C600) = kSave;          // the save object
  At<uint8_t>(0x7756D8) |= 1;              // the flow object is built
  static uint8_t loader[0x40];
  At<uint32_t>(0x75C3E8) = Addr(loader);   // the loader thread's object: only its functions below use it
  static uint32_t texture[0x20], page[8], sheet[1];  // the sheet the stock diamonds are on
  texture[0x68 / 4] = 0x1234567;
  page[0x10 / 4] = Addr(texture);
  sheet[0] = Addr(page);
  At<uint32_t>(0x75C588) = Addr(sheet);
  Jump(0x402900, StopStub);
  Jump(0x402C70, FreeStub);
  Jump(0x402B70, AbortedStub);
  Jump(0x402AB0, AbortStub);
  Jump(0x402A30, StartThreadStub);
  Jump(0x666950, SetTextureStub);
  Jump(0x566630, DrawSpriteStub);
  Put(0x59D7A0, {0xC3});                    // the viewer's button sound
  Put(0x408BA0, {0xC2, 0x08, 0x00});        // glow and aura of the new texture
  Put(0x407820, {0xC3});
  Put(0x4FDDB0, {0xC3});                    // FUN_00500990 first drops the unit and the draw objects
  Put(0x507590, {0xC2, 0x04, 0x00});
  Jump(0x4026A0, ReadFileStub);
  Put(0x403120, {0x33, 0xC0, 0xC3});        // the heap: arrays are ours, so freeing is nothing
  Put(0x402FA0, {0xC3});
  Put(0x50ADE0, {0xC2, 0x04, 0x00});        // FUN_004EEA10 drops the move sets first: not under test
  Put(0x40A5B2, {0xC3});                    // the end of the load call
  Jump(0x507785, DrawExit);                 // and of the lookup
  NewBank(0x14, 108);
  NewBank(0x28, 40);
  NewBank(0x48, 40);
  At<uint32_t>(Addr(g_banks) + 0x3C) = Addr(g_motion_object);
  At<uint32_t>(0x75C4D0) = Addr(g_preview_manager);
  At<uint32_t>(Addr(g_preview_manager) + 4) = Addr(g_banks);
  At<uint32_t>(Addr(g_preview_manager) + 8) = Addr(g_units.data());
  PreviewState() = 3;

  // What the installer checks must be the exe's own bytes: put them back where a stand-in begins.
  const auto real = [&](uint32_t at, uint32_t n) {
    for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
      if (at - 0x400000 >= sec[i].VirtualAddress && at - 0x400000 < sec[i].VirtualAddress + sec[i].SizeOfRawData)
        std::memcpy(reinterpret_cast<void*>(at), &exe[sec[i].PointerToRawData + at - 0x400000 - sec[i].VirtualAddress], n);
  };
  real(0x402C70, 6), real(0x402B70, 5);

  Settings().outfit_unlock = 2;
  const std::vector<uint8_t> stock = StockAnswers();

  // Off: nothing at all is done. Another build: nothing is written, one line in the log.
  const std::vector<uint8_t> untouched(kExe, kExe + kImage);
  g_log.clear();
  dw6::game::InstallExtraOutfits();
  CHECK(std::memcmp(kExe, untouched.data(), kImage) == 0 && g_log.empty());
  Settings().extra_outfits = 1;
  std::vector<uint32_t> bytes;
  for (const auto& c : dw6::game::kCode)
    for (uint32_t i = 0; i < c.size; ++i) bytes.push_back(c.at + i);
  for (const auto& c : dw6::game::kCalls)
    for (uint32_t i = 0; i < 5; ++i) bytes.push_back(c.at + i);
  for (const auto& p : dw6::game::kPatches)
    for (uint32_t i = 0; i < p.stock.size; ++i) bytes.push_back(p.stock.at + i);
  for (const auto& t : dw6::game::kLevelTests)
    for (uint32_t i = 0; i < t.size; ++i) bytes.push_back(t.at + i);
  for (uint32_t at : bytes) {
    At<uint8_t>(at) ^= 1;
    g_log.clear();
    dw6::game::InstallExtraOutfits();
    CHECK(g_log == "extra_outfits: unexpected game code, not installed\n");
    At<uint8_t>(at) ^= 1;
    if (g_fail) return std::printf("at %08X\n%s", at, g_log.c_str()), 1;
  }
  CHECK(std::memcmp(kExe, untouched.data(), kImage) == 0 && !fs::exists(ChoicePath()));

  g_log.clear();
  dw6::game::InstallExtraOutfits();
  std::printf("%s", g_log.c_str());
  CHECK(Logged("0 extra outfits for 0 officers") && Logged("installed (29 places") && Lines() == 2);
  std::set<uint32_t> allowed;
  for (uint32_t at : bytes) allowed.insert(at);
  for (uint32_t i = 0; i < kImage; ++i)
    if (kExe[i] != untouched[i]) CHECK(allowed.count(0x400000 + i));
  Jump(0x402C70, FreeStub);
  Jump(0x402B70, AbortedStub);

  // A real device for the diamonds' texture, behind the few fields of the game's own object that the loader uses.
  IDirect3D9* d3d = Direct3DCreate9(D3D_SDK_VERSION);
  const HWND window = CreateWindowW(L"STATIC", L"", WS_POPUP, 0, 0, 64, 64, nullptr, nullptr, nullptr, nullptr);
  D3DPRESENT_PARAMETERS pp = {};
  pp.Windowed = TRUE;
  pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
  pp.hDeviceWindow = window;
  IDirect3DDevice9* device = nullptr;
  for (D3DDEVTYPE type : {D3DDEVTYPE_HAL, D3DDEVTYPE_NULLREF})
    if (d3d && !device) d3d->CreateDevice(D3DADAPTER_DEFAULT, type, window, D3DCREATE_SOFTWARE_VERTEXPROCESSING | D3DCREATE_FPU_PRESERVE, &pp, &device);
  CHECK(device != nullptr);
  static void* heap[16];
  heap[0x1C / 4] = reinterpret_cast<void*>(HeapStub);
  static uint32_t context[0x100];
  context[0x28 / 4] = Addr(heap);
  context[0xF8 / 4] = Addr(device);
  At<uint32_t>(0x75C650) = Addr(context);

  Checks(models);
  CHECK(StockAnswers() == stock);       // option 2 without files, and with files of another officer
  WriteSlots(33, {3, 4});
  NextStart();
  CHECK(StockAnswers() == stock);
  WriteSlots(10, {3, 4});
  NextStart();
  dw6::game::g_choice[10] = 4;
  Settings().extra_outfits = 0;         // switched off while the game runs
  CHECK(StockAnswers() == stock && Lines() < 10);

  EnterMenus();
  Cycling();
  OnePanel();
  Picture();
  Rows();
  Unlocking();
  ChoiceFileTest();
  Haste(menghuo);
  LeaveMenus();
  Resume();
  Battles(menghuo);
  Transformations(menghuo);
  Mirages(menghuo);
  AddedOfficers(all);
  Horses(models, nullptr, 0), Horses(models, nullptr, 1);
  for (int i = 5; i < argc - 1; ++i) {
    if (argv[i][0] == L'-') FaultyFiles(argv[i] + 1);
    else if (argv[i][0] == L'+') Horses(models, argv[i] + 1, 0), Horses(models, argv[i] + 1, 1);
    else RealFiles(argv[i]);
  }
  std::printf("diamonds from the start of the screen's code: %d %d %d %d\n", g_early[0], g_early[1], g_early[2], g_early[3]);
  // With Meng Huo the first two take the record from his table, by code that is not in this test.
  for (int i = menghuo ? 2 : 0; i < 4; ++i) CHECK(g_early[i] > 100);
  std::printf("added officers: %s: %s\n", all ? "four" : menghuo ? "Meng Huo" : "none", g_fail ? "FAILED" : "all checks passed");
  if (g_fail) std::printf("%s", g_log.substr(0, 1500).c_str());
  return g_fail != 0;
}
