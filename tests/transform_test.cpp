// Offline test of the transformation in battle ([Content] transform, game/extra_outfits.cpp; docs/re/more_outfits.md 13)
// with real bodies and the game's own code: the loader of body files, the place where a unit's draw object is asked for
// (0x506998-0x5069A0 in FUN_00506990), the exchange FUN_00501760 with everything it calls for cloth and strings, and the
// movement of the new cloth afterwards.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\transform_test.cpp
//      src\game\transform_clip.cpp src\game\outfit_diamonds.cpp src\game\outfit_files.cpp src\game\slot42_content.cpp src\game\guest_bullets.cpp
//      src\game\movesets.cpp src\game\weapon_kinds.cpp src\game\weapon_models.cpp
//      gdiplus.lib d3d9.lib user32.lib /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   transform_test.exe <DW6_WIN.exe> <extracted/pc> <game folder with mods\outfits>          (the folders are only read)
//
// Every block of memory that the game gives back is closed at once, so that a later use of it is a crash. The draw
// object's joint matrices lie in a closed page during the exchange: they are still those of the old body then.
// Stand-ins: textures, the actor's table of actions, the effects behind the texture's settings.
#include <cmath>
#include <cstdarg>
#include <filesystem>
#include <map>

#include "game/extra_outfits.cpp"
#include "game/slot42_content.h"
#include "game/slot42_voice.h"
#include "game_exe.h"

static std::wstring g_dir;
static std::string g_log;
static int g_fail = 0;
#define CHECK(c) \
  do { \
    if (!(c)) { if (++g_fail < 40) std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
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
bool Detour(void*, void*, void**, const char*) { return false; }
}
namespace dw6::game {
int RegisterVirtualFile(const std::wstring&) { return 0; }
bool VirtualFileRange(int, uint32_t*, uint32_t*) { return false; }
void OnArchiveOpened(void (*)()) {}
bool InstallSlot42Voice(uint32_t) { return false; }
int32_t Slot42VoiceGroup(int, int32_t (*)[18], int, int32_t stand_in) { return stand_in; }
const uint8_t* Slot42Records() { return nullptr; }
std::wstring SaveFolderFile(const wchar_t*) { return {}; }
uint32_t SaveCrc32(const void*, size_t) { return 0; }
}

namespace game = dw6::game;
template <typename T>
static T& Mem(uintptr_t a) { return *reinterpret_cast<T*>(a); }
static uint32_t Addr(const void* p) { return reinterpret_cast<uint32_t>(p); }

// ---- memory that notices a use after it was given back -------------------------------------------------------------
static std::map<void*, uint32_t> g_live;
static uint32_t g_given = 0, g_bytes = 0, g_most = 0;
static void* __fastcall Take(void*, void*, uint32_t size) {
  const uint32_t whole = (size + 15) & ~15u;  // the end of the block is the end of the page, to 16 bytes
  const uint32_t pages = (whole + 0xFFF) & ~0xFFFu;
  auto* p = static_cast<uint8_t*>(VirtualAlloc(nullptr, pages + 0x1000, MEM_RESERVE, PAGE_NOACCESS));
  if (!p || !VirtualAlloc(p, pages, MEM_COMMIT, PAGE_READWRITE)) {
    std::printf("FAIL: the test is out of memory\n");
    std::exit(1);
  }
  uint8_t* at = p + pages - whole;
  std::memset(at, kFill, whole);
  g_live[at] = size;
  g_most = std::max(g_most, g_bytes += size);
  return at;
}
static void __fastcall Give(void*, void*, void* at) {
  CHECK(g_live.count(at) == 1);
  g_bytes -= g_live[at];
  g_live.erase(at);
  MEMORY_BASIC_INFORMATION m;
  VirtualQuery(at, &m, sizeof m);
  VirtualFree(m.AllocationBase, 0, MEM_RELEASE);
  ++g_given;
}

static HeapObject* Watched() {  // Heap() of game_exe.h sets its own functions again at each call
  static void* table[12] = {};
  table[5] = reinterpret_cast<void*>(Take);
  table[10] = reinterpret_cast<void*>(Give);
  static HeapObject heap{table};
  return &heap;
}

// ---- banks ----------------------------------------------------------------------------------------------------------
static void* LoadFrom(const uint8_t* data, uint32_t size) {  // as LoadBody of game_exe.h, from memory
  static void* read_table[8] = {};
  read_table[2] = reinterpret_cast<void*>(Skip);
  read_table[4] = reinterpret_cast<void*>(Read);
  static Loader loader = {};
  loader.heap = *Watched();
  int n = 0;
  for (const char* name : {"STD", "SHADOW", "CSTD", "SDCTH"}) {
    char field[16] = {};
    std::memcpy(field, name, std::strlen(name));
    loader.shaders[n++] = reinterpret_cast<int32_t(__cdecl*)(const char*)>(0x663B20)(field);
  }
  Reader reader{read_table, data, size, 0};
  void* model = reinterpret_cast<void*(__thiscall*)(Loader*, Reader*, uint32_t)>(0x665F00)(&loader, &reader, 0);
  return reader.at == reader.size ? model : nullptr;
}
struct Texture { void* vtable; int refs; int parts; uint32_t pad; void** list; };
static void* __fastcall Body(void*, void*, const uint8_t* file, uint32_t size, uint32_t, uint32_t) { return LoadFrom(file, size); }
static void* __fastcall Page(void*, void*, const uint8_t*, uint32_t, uint32_t, uint32_t) { return new Texture{nullptr, 1, 0, 0, nullptr}; }
static void* g_body_table[3] = {nullptr, reinterpret_cast<void*>(Body)};
static void* g_page_table[3] = {nullptr, reinterpret_cast<void*>(Page)};
static int& Refs(void* resource) { return At<int>(resource, 4); }

// ---- the battle -----------------------------------------------------------------------------------------------------
static game::Banks g_banks;
static uint8_t g_manager[0x200], g_camera[0x40], g_heap_owner[0x40], g_state[0x40];
static std::vector<uint8_t> g_units(0x2000), g_scene(0xFB000), g_pools(0x2F000);
alignas(16) static uint8_t g_objects[4][0x580];  // player 1, player 2, a mirage, somebody else
static void* g_closed = nullptr;     // a page that cannot be read
static uint32_t g_run_esp, g_run_eax, g_run_unit, g_run_scene;
static uint8_t g_run_good;

static uint32_t UnitOf(int i) {
  return i < 2 ? Addr(g_units.data()) + 0xE30 + i * 0x2F0 : i == 2 ? Addr(g_pools.data()) : Addr(g_units.data()) + 0x1410;
}
__declspec(naked) static void RunExit() {
  __asm {
    mov g_run_eax, eax
    cmp esp, g_run_esp
    sete g_run_good
    mov esp, g_run_esp
    popad
    ret
  }
}
__declspec(naked) static void RunPlace() {  // push edi / mov eax, esi / call
  __asm {
    pushad
    mov g_run_esp, esp
    mov esi, g_run_scene
    mov edi, g_run_unit
    mov eax, 0x506998
    jmp eax
  }
}
static void Tick(int i) {  // the draw object of one unit, as FUN_00506990 gets it
  uint8_t* object = g_objects[i];
  At<void*>(object, 0x40) = g_closed;
  g_run_unit = UnitOf(i), g_run_scene = Addr(g_scene.data());
  RunPlace();
  CHECK(g_run_good && g_run_eax == Addr(object));
}
static void NewObject(int i, void* body, void* texture, uint32_t model) {
  uint8_t* o = g_objects[i];
  std::memset(o, 0, 0x574);
  At<uint32_t>(o, 0x30) = 0x6F4F04;  // the model object's functions
  At<uint32_t>(o, 0x70) = UnitOf(i);
  At<uint16_t>(o, 0x560) = static_cast<uint16_t>(0x48 - model);
  At<uint32_t>(o, 0x7C) = ((0x48 - model) & 0x1FF) * 4;
  At<uint8_t>(o, 0x56F) = 1;
  At<uint16_t>(o, 0x564) = 1;
  Mem<uint32_t>(UnitOf(i) + 0x34) = Addr(o);
  game::Exchange(Addr(o), Addr(g_scene.data()), body, texture);
}
struct Matrix { float m[16]; };
// The cloth and strings of the present body move for some ticks, all joints at one place, as the pose jobs call them.
static int Move(int i, int ticks) {
  uint8_t* o = g_objects[i];
  void* model = At<void*>(o, 0x3C);
  const uint8_t* skeleton = *At<const uint8_t**>(At<uint8_t*>(At<uint8_t*>(model, 0x30), 0xC), 0);
  const int joints = At<int16_t>(skeleton, 4);
  std::vector<Matrix> matrices(joints + 1);
  for (Matrix& m : matrices)
    for (int k = 0; k < 4; ++k) m.m[5 * k] = 1;
  void* all = At<void*>(o, 0x64);
  if (!all) return 0;
  At<Matrix*>(o, 0x40) = matrices.data() + 1;
  const uint32_t cloths = At<uint32_t>(all, 0xC), strings = At<uint32_t>(all, 0x10);
  for (int t = 0; t < ticks; ++t) {
    reinterpret_cast<void(__thiscall*)(void*, uint32_t)>(0x654820)(all, 1);
    for (uint32_t p = 0; p < cloths + strings; ++p)
      reinterpret_cast<void(__thiscall*)(void*, void*)>(0x653340)(
          p < cloths ? At<void**>(all, 0x14)[p] : At<void**>(all, 0x18)[p - cloths], o + 0x34);
    reinterpret_cast<void(__thiscall*)(void*, uint32_t, float)>(0x654C70)(all, 0, 1.0f / 60);
  }
  bool good = true;
  for (uint32_t p = 0; p < cloths; ++p) {
    void* cloth = At<void**>(all, 0x14)[p];
    CHECK(At<float>(cloth, 0xE0) == 1.5f && At<float>(cloth, 0xE8) == -2.5f);  // the wind of the scene
    const float* at = At<const float*>(cloth, 0x158);
    for (uint32_t v = 0; v < 4 * At<uint32_t>(At<void*>(cloth, 0x140), 4); ++v) good &= std::isfinite(at[v]) != 0;
  }
  for (const Matrix& m : matrices)
    for (const float x : m.m) good &= std::isfinite(x) != 0;
  CHECK(good);
  At<void*>(o, 0x40) = g_closed;
  return static_cast<int>(cloths + strings);
}

static DW6OV_Settings& Settings() { return dw6::config::Get(); }
static void Act(int i, int action, float tome = 0, uint32_t horse = 0) {
  Mem<int16_t>(UnitOf(i) + 0x58) = static_cast<int16_t>(action);
  Mem<float>(UnitOf(i) + 0xE0) = tome;
  Mem<uint32_t>(UnitOf(i) + 0x26C) = horse;
}
static void* Shown(int i) { return At<void*>(g_objects[i], 0x3C); }
static int Outfit(int i) {
  int officer = -1, outfit = -1;
  CHECK(game::PlayerOutfit(reinterpret_cast<void*>(UnitOf(i)), officer, outfit) == i);
  return outfit;
}

static std::vector<uint8_t> File(const std::filesystem::path& p) {
  std::ifstream f(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}

int wmain(int argc, wchar_t** argv) {
  if (argc < 4) return 2;
  if (std::wcscmp(argv[argc - 1], L"child") != 0) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (!MapExe(std::filesystem::path(argv[1]).string().c_str())) return 2;
  g_dir = std::wstring(argv[3]) + L"\\";
  g_closed = VirtualAlloc(nullptr, 0x10000, MEM_RESERVE, PAGE_NOACCESS);

  // The game's objects.
  Mem<uint32_t>(0x759DC4) |= 1;  // scratch memory of the cloth code: set up, no atexit
  Mem<uint32_t>(0x75C414) = Addr(g_camera);
  At<uint32_t>(g_camera, 0x30) = Addr(g_heap_owner);
  At<void*>(g_heap_owner, 0x10) = Watched()->vtable;
  Mem<uint32_t>(0x75C408) = Addr(g_state);  // FUN_00407820 only hands it on
  Mem<uint32_t>(0x75C4BC) = Addr(g_manager);
  Mem<uint32_t>(0x75C4DC) = Addr(g_state);
  At<game::Banks*>(g_manager, 4) = &g_banks;
  At<uint8_t*>(g_manager, 8) = g_units.data();
  At<uint8_t*>(g_manager, 0xC) = g_scene.data();
  At<uint8_t*>(g_manager, 0x34) = g_pools.data();
  At<float>(g_scene.data(), 0xFA8AC) = 1.5f, At<float>(g_scene.data(), 0xFA8B4) = -2.5f;
  const uint8_t no[] = {0x33, 0xC0, 0xC2, 0x08, 0x00};
  std::memcpy(reinterpret_cast<void*>(0x413C40), no, sizeof no);  // "is this action one of these?": no

  static game::Entry bodies[41], pages[108];
  const auto empty = [] {
    for (game::Entry& e : bodies) e = {nullptr, ~0u, 0};
    for (game::Entry& e : pages) e = {nullptr, ~0u, 0};
    g_banks.body = {g_body_table, 41, 0, bodies, 0};
    g_banks.texture = {g_page_table, 108, 0, pages, 0};
  };

  // Off, or other game code: nothing is written. On: three calls (the draw object; the clips and the Musou button for setting 3).
  auto& s = Settings();
  s.extra_outfits = 1;
  const std::vector<uint8_t> untouched(kExe, kExe + kImage);
  game::InstallTransformation();
  CHECK(std::memcmp(kExe, untouched.data(), kImage) == 0 && !game::g_transform_hook);
  s.transform = 1;
  for (const uint32_t at : {0x501760u, 0x5078C6u, 0x654874u, 0x50699Au, 0x50699Cu, 0x50783Fu}) {
    Mem<uint8_t>(at) ^= 1;
    game::InstallTransformation();
    CHECK(!game::g_transform_hook && g_log.find("unexpected game code") != std::string::npos);
    Mem<uint8_t>(at) ^= 1;
  }
  CHECK(std::memcmp(kExe, untouched.data(), kImage) == 0);
  game::InstallTransformation();
  CHECK(game::g_transform_hook);
  for (uint32_t i = 0; i < kImage; ++i)
    if (kExe[i] != untouched[i])
      CHECK((i >= 0x10699C && i < 0x1069A0) || (i >= 0x10B22B && i < 0x10B22F) || (i >= 0x1120B9 && i < 0x1120BD));
  Mem<uint8_t>(0x5069A0) = 0xE9;
  Mem<uint32_t>(0x5069A1) = Addr(reinterpret_cast<void*>(RunExit)) - 0x5069A5;
  game::FindFiles();

  std::map<int, std::filesystem::path> stock;
  for (const auto& e : std::filesystem::directory_iterator(std::filesystem::path(argv[2]) / L"action/unit/model")) {
    const std::wstring n = e.path().filename().wstring();
    if (n.size() > 4 && n[3] == L'_' && n.ends_with(L".g1m") && std::wcschr(L"PN", n[0])) stock[_wtoi(n.c_str() + 1)] = e.path();
  }
  int officers = 0, changes = 0, moved = 0;
  uint32_t size_low = ~0u, size_high = 0;
  for (int o = 0; o < 41; ++o) {
    if (!stock.count(o) || !(game::g_there[o] >> game::kEvolvedSlot & 1)) {
      std::printf("officer %d: no stock body or no evolved look\n", o);
      continue;
    }
    ++officers;
    // The battle: the stock body in the bank, then the evolved one beside it, for both players.
    empty();
    const std::vector<uint8_t> file = File(stock[o]);
    void* const body = LoadFrom(file.data(), static_cast<uint32_t>(file.size()));
    auto* const page = new Texture{nullptr, 1, 0, 0, nullptr};
    if (!body) return std::printf("FAIL: stock body of %d\n", o), 1;
    bodies[0] = {body, static_cast<uint32_t>(o), 0x80000001};
    pages[0] = {page, static_cast<uint32_t>(2 * o + 1), 0x80000001};
    g_banks.body.count = g_banks.texture.count = 1;
    s.transform = 1, s.transform_level = 0;
    game::g_transform[0] = game::g_transform[1] = {};
    game::g_battle[0] = game::g_battle[1] = 0;
    game::LoadTransformation(g_banks, 0, o, 0), game::LoadTransformation(g_banks, 1, o, 0);
    CHECK(game::g_transform[0].ready && game::g_transform[1].ready);
    CHECK(g_banks.body.count == 2 && g_banks.texture.count == 2);
    void* const evolved = bodies[1].resource;
    void* const evolved_page = pages[1].resource;
    if (!evolved || !evolved_page) return std::printf("FAIL: evolved look of %d\n%s", o, g_log.c_str()), 1;
    const uint32_t size = (bodies[1].size & 0x7FFFFFFF) + (pages[1].size & 0x7FFFFFFF);
    size_low = std::min(size_low, size), size_high = std::max(size_high, size);
    CHECK(Refs(body) == 1 && Refs(evolved) == 1);
    const size_t in_banks = g_live.size();

    for (int i = 0; i < 4; ++i) {
      uint8_t* u = reinterpret_cast<uint8_t*>(UnitOf(i));
      std::memset(u, 0, 0x2D8);
      At<uint8_t>(u, 0xA) = static_cast<uint8_t>(o), At<uint8_t>(u, 0xB) = static_cast<uint8_t>(2 * o + 1);
      At<uint32_t>(u, 0xE8) = i < 2 ? i + 1 : i == 2 ? 1 : 0;
      At<uint32_t>(u, 0x158) = i == 2 ? 0x10 : 0;
      At<float>(u, 0x104) = 100;
      NewObject(i, body, page, o);
    }
    uint8_t* trail = g_pools.data() + 0x2D2A8;  // a trail of player 1 with one image
    At<uint32_t>(trail, 0) = UnitOf(2), At<uint8_t>(trail, 0x300) = 1, At<uint8_t>(trail, 0x301) = 1;
    At<uint32_t>(g_pools.data(), 0x2D5B4) = UnitOf(0);
    At<uint32_t>(g_state, 0) = 0;
    const size_t usual = g_live.size();
    const int each = (Refs(body) - 1) / 4;  // a draw object counts once and each of its cloths and strings once
    CHECK(usual > 2 && Refs(body) == 1 + 4 * each);
    moved += Move(0, 3);

    const auto all = [&] { for (int i = 0; i < 4; ++i) Tick(i); };
    const auto is = [&](int i, bool on) {
      return Shown(i) == (on ? evolved : body) && At<void*>(g_objects[i], 0x4C) == (on ? evolved_page : page);
    };
    all();
    CHECK(is(0, false) && is(1, false) && is(2, false) && is(3, false) && Outfit(0) == 0);
    // Player 1 attacks: he and his mirage change in the same tick, nobody else does.
    Act(0, 0x1A4), all();
    CHECK(is(0, true) && is(1, false) && is(2, true) && is(3, false));
    CHECK(Outfit(0) == game::kEvolvedSlot && Outfit(1) == 0);
    const int own = (Refs(evolved) - 1) / 2;
    CHECK(own >= 1 && Refs(evolved) == 1 + 2 * own && Refs(body) == 1 + 2 * each);
    CHECK(Move(0, 30) == own - 1);
    void* const cloth = At<void*>(g_objects[0], 0x64);
    // Gaps between the parts of the attack do not change him back, and he is not changed again.
    for (const int a : {0x185, 0, 0x186, 0x191, 0, 0, 0x194}) {
      Act(0, a), all();
      CHECK(is(0, true));
    }
    CHECK(At<void*>(g_objects[0], 0x64) == cloth);
    // The last blow of a moveset set lies in a free place behind the attack: he stays for all of it.
    for (const int a : {0x1CA, 0x1CB})
      for (int i = 0; i < 100; ++i) {
        Act(0, a), all();
        CHECK(is(0, true));
      }
    // Back 45 ticks after the end.
    Act(0, 0);
    for (int i = 1; i < game::kStay; ++i) all();
    CHECK(is(0, true));
    all();
    CHECK(is(0, false) && is(2, false) && Outfit(0) == 0 && Refs(evolved) == 1 && Refs(body) == 1 + 4 * each);
    moved += Move(0, 30);
    // The same place without the attack before it: another move.
    for (int i = 0; i < 100; ++i) Act(0, 0x1CA), all();
    CHECK(is(0, false));
    // A Tome: only with 2.
    Act(0, 0, 300), all();
    CHECK(is(0, false));
    s.transform = 2, all();
    CHECK(is(0, true));
    for (int i = 0; i < 100; ++i) all();
    CHECK(is(0, true));
    // Scenes, but not the moment when time stands still.
    At<uint32_t>(g_state, 0) = 0x100000, all();
    CHECK(is(0, true));
    for (const uint32_t bit : {3u, 21u, 22u, 10u}) {
      At<uint32_t>(g_state, 0) = 1u << bit, all();
      CHECK(is(0, false) && Outfit(0) == 0);
      At<uint32_t>(g_state, 0) = 0, all();
      CHECK(is(0, true));
    }
    // On a horse nothing changes, neither way; off it he is at once what he should be.
    uint8_t horse[0x40] = {};
    Act(0, 0x198, 0, Addr(horse));
    for (int i = 0; i < 100; ++i) all();
    CHECK(is(0, true));
    Act(0, 0, 0, Addr(horse));
    for (int i = 0; i < 100; ++i) all();
    CHECK(is(0, true));
    Act(0, 0), all();
    CHECK(is(0, false));
    Act(0, 0x198, 5, Addr(horse)), all();
    CHECK(is(0, false) && Outfit(0) == 0);
    Act(0, 0), all();
    CHECK(is(0, false));
    // Called up with the Musou button (tests/transform_called_test.cpp has the button itself): no attack before the
    // second press changes him, he stays as long as he likes, and is back after the attack. His mirage goes with him.
    s.transform = 3;
    uint32_t holder[2] = {0, UnitOf(0)};
    for (int round = 0; round < 3; ++round) {
      Act(0, 0), all();
      CHECK(is(0, false) && game::OnMusouButton(Addr(holder), false));
      all();
      CHECK(is(0, true) && is(1, false) && is(2, true) && is(3, false) && Outfit(0) == game::kEvolvedSlot);
      for (int i = 0; i < 200; ++i) Act(0, i % 3 ? 0x140 : 0), all();
      CHECK(is(0, true) && !game::OnMusouButton(Addr(holder), false));
      moved += Move(0, 3);
      Act(0, 0x185), all(), Act(0, 0x1C7), all(), Act(0, 0);
      for (int i = 1; i < game::kStay; ++i) all();
      CHECK(is(0, true));
      all();
      CHECK(is(0, false) && is(2, false) && Outfit(0) == 0 && Refs(evolved) == 1 && Refs(body) == 1 + 4 * each);
    }
    s.transform = 2;
    // Dead: he stays as he is. The setting off: back, and never again.
    Act(0, 0x185), all();
    Mem<float>(UnitOf(0) + 0x104) = 0;
    Act(0, 0);
    for (int i = 0; i < 100; ++i) all();
    CHECK(is(0, true));
    Mem<float>(UnitOf(0) + 0x104) = 100;
    s.transform = 0, all();
    CHECK(is(0, false));
    Act(0, 0x185, 50), Act(1, 0x185, 50), all();
    CHECK(is(0, false) && is(1, false));
    // Both players, again and again: no memory is lost, and no count of the bodies.
    s.transform = 2;
    for (int i = 0; i < 40; ++i) {
      Act(0, i & 1 ? 0x185 : 0), Act(1, i & 2 ? 0x1C1 : 0);
      game::g_transform[0].left = game::g_transform[1].left = 0;
      all();
      CHECK(is(0, i & 1) && is(2, i & 1) && is(1, (i & 2) != 0) && is(3, false));
      ++changes;
      moved += Move(0, 1) + Move(1, 1);
    }
    s.transform = 0, all();
    CHECK(g_live.size() == usual && Refs(evolved) == 1 && Refs(body) == 1 + 4 * each && Refs(evolved_page) == 1);
    // A texture that the bank has lost: he stays as he is.
    s.transform = 2;
    pages[1].key = ~0u;
    all();
    CHECK(is(0, false));
    // The end: with the last cloth the game also gives back the work space that all cloth shares (0x759DAC).
    for (int i = 0; i < 4; ++i) game::Exchange(Addr(g_objects[i]), Addr(g_scene.data()), nullptr, nullptr);
    CHECK(g_live.size() == in_banks && Refs(body) == 1 && Refs(evolved) == 1 && Mem<uint32_t>(0x759DB0) == 0);
    const std::map<void*, uint32_t> rest = g_live;
    for (const auto& block : rest) Give(nullptr, nullptr, block.first);
    if (g_fail) return std::printf("officer %d: FAILED\n%s", o, g_log.substr(0, 1500).c_str()), 1;
  }
  std::printf("%d officers, %d changes in turn, %d steps of cloth parts, %u blocks given back, most at once %u KB\n", officers,
              changes, moved, g_given, g_most >> 10);
  std::printf("evolved pair on disc: %u to %u KB\n", size_low >> 10, size_high >> 10);
  std::printf("transformation: %s\n", g_fail ? "FAILED" : officers == 41 ? "all checks passed" : "passed, but not for all officers");
  return g_fail != 0;
}
