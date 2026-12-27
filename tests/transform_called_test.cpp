// Offline test of the transformation that the player calls up ([Content] transform = 3, game/extra_outfits.cpp and
// game/transform_clip.cpp; docs/re/more_outfits.md 13.13) with the game's own code: the linking of a motion set's clips
// (FUN_0050A960), the Musou button on foot (FUN_00510880, FUN_00511FB0) and the change of an action (FUN_004E21A0).
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\transform_called_test.cpp
//      src\game\transform_clip.cpp src\game\outfit_diamonds.cpp src\game\outfit_files.cpp src\game\slot42_content.cpp
//      src\game\guest_bullets.cpp src\game\movesets.cpp src\game\weapon_kinds.cpp src\game\weapon_models.cpp
//      gdiplus.lib d3d9.lib user32.lib /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   transform_called_test.exe <DW6_WIN.exe> <motion file> [more]          whole motion files (tools/newchars/shared_moves.py)
//
// Stand-ins: the pool's maker of clips (it keeps the bytes), the flash of the attack, the moment when time stands still.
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
static int g_fail = 0, g_checks = 0;
#define CHECK(c) \
  do { \
    ++g_checks; \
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
using game::Transformation;
template <typename T>
static T& Mem(uintptr_t a) { return *reinterpret_cast<T*>(a); }
static uint32_t Addr(const void* p) { return reinterpret_cast<uint32_t>(p); }

// ---- the battle -----------------------------------------------------------------------------------------------------
constexpr int kUnits = 3;  // both players, and a computer officer
static uint8_t g_manager[0x100], g_state[0x40], g_effects[0x2F84 + 0x30 * 151], g_arena[0x20];
static std::vector<uint8_t> g_units(0xE30 + kUnits * 0x2F0);
static uint32_t g_vtable[0x100 / 4], g_model[0x20];
static uint32_t UnitOf(int i) { return Addr(g_units.data()) + 0xE30 + i * 0x2F0; }

struct Clip {
  uint32_t unused[3];
  const uint8_t* data;
};
static std::vector<std::vector<uint8_t>> g_bytes;  // of the clips made
static std::vector<Clip*> g_clips;
static Clip* __fastcall MakeClip(void*, void*, const uint8_t* data, uint32_t size, uint32_t, uint32_t) {
  g_bytes.emplace_back(data, data + size);
  g_clips.push_back(new Clip{{}, g_bytes.back().data()});
  return g_clips.back();
}
static uint32_t g_pool_table[4] = {0, Addr(reinterpret_cast<void*>(MakeClip))};

struct Pool {
  uint32_t* vtable;
  int32_t capacity, used;
  uint32_t (*entries)[3];
};
struct Set {
  Pool pool = {};
  uint32_t busy = 1;
  uint8_t* actions;
  uint8_t* attacks;
  Pool* weapon_parts[2] = {};
  std::vector<uint8_t> file;
  uint32_t entries[512][3];
};
static_assert(offsetof(Set, actions) == 0x14 && offsetof(Set, attacks) == 0x18);

static std::vector<std::pair<uint8_t*, uint32_t>> Parts(uint8_t* p) {
  const uint32_t n = Mem<uint32_t>(Addr(p));
  uint8_t* at = p + ((n + 4) & ~3u) * 4;
  std::vector<std::pair<uint8_t*, uint32_t>> out;
  for (uint32_t i = 0; i < n; ++i) {
    const uint32_t size = Mem<uint32_t>(Addr(p) + 4 + 4 * i);
    out.push_back({at, size});
    at += size;
  }
  return out;
}

// As FUN_0050AF60 fills a set, up to its last call; that call is made at its place, with our hook in it.
static uint32_t g_call_args[4], g_call_esp;
static const uint32_t kBack = 0x50B22F;
__declspec(naked) static void LinkReturned() {
  __asm {
    mov esp, g_call_esp
    popad
    ret
  }
}
__declspec(naked) static void LinkPlace() {
  __asm {
    pushad
    mov g_call_esp, esp
    push g_call_args[12]
    push g_call_args[8]
    push g_call_args[4]
    push g_call_args[0]
    mov eax, 0x50B22A
    jmp eax
  }
}
static bool Load(Set& s, const wchar_t* path) {
  std::ifstream f(std::filesystem::path(path), std::ios::binary);
  s.file.assign(std::istreambuf_iterator<char>(f), {});
  if (s.file.size() < 0x8000) return false;
  const auto parts = Parts(s.file.data());
  if (parts.size() < 3 || parts[0].second != 0x8000) return false;
  s.actions = parts[0].first, s.attacks = parts[1].first;
  for (auto& e : s.entries) e[0] = 0, e[1] = ~0u, e[2] = 0;
  s.pool = {g_pool_table, 512, 0, s.entries};
  const auto clips = Parts(parts[2].first);
  for (uint32_t i = 0; i < clips.size(); ++i)
    if (clips[i].second) game::AddClip(reinterpret_cast<game::MotionSet*>(&s), i, clips[i].first, clips[i].second);
  g_call_args[0] = Addr(&s), g_call_args[1] = 0, g_call_args[2] = 5, g_call_args[3] = 0;
  LinkPlace();
  return true;
}

// ---- one player ------------------------------------------------------------------------------------------------------
static void FreeEffects() {  // the game closes them when they are over
  for (uint32_t i = 0; i < 150; ++i) Mem<uint32_t>(Addr(g_effects) + 0x2F88 + i * 0x30) = 0x38;
}
static uint32_t g_holders[kUnits][2];
static int g_stops = 0, g_bursts = 0;
static uint32_t __stdcall Burst(uint32_t unit, uint32_t slot) {
  CHECK(unit == UnitOf(0) || unit == UnitOf(1));
  CHECK(Mem<uint32_t>(slot) >= 0x38);
  ++g_bursts;
  return 1;
}
static void __stdcall Stop() { ++g_stops; }
static void __fastcall Shake(void*, void*, uint32_t, uint32_t, uint32_t) {}

static bool PressCode(uint32_t holder, uint32_t join, uint32_t place) {
  uint8_t result;
  __asm {
    push ebx
    push esi
    push edi
    mov edx, holder
    cmp place, 0x511B40
    je riding
    push join
    riding:
    call place
    mov result, al
    pop edi
    pop esi
    pop ebx
  }
  return result != 0;
}
static float ClipLength(uint32_t clip) { return Mem<float>(Mem<uint32_t>(clip + 0xC) + 0x10); }
struct Player {
  int i;
  Set* set;
  uint32_t unit = UnitOf(i);
  int action() const { return Mem<int16_t>(unit + 0x58); }
  void Go(int action) {
    Mem<int16_t>(unit + 0x58) = static_cast<int16_t>(action);
    Mem<uint32_t>(unit + 0x44) = Mem<uint32_t>(Addr(set->actions) + action * 0x40 + 8);
    Mem<float>(unit + 0x48) = 0;
    Mem<float>(unit + 0x4C) = ClipLength(Mem<uint32_t>(unit + 0x44));
    Mem<int16_t>(unit + 0x17C) = -1;
  }
  void Reset(uint32_t horse = 0) {
    std::memset(reinterpret_cast<void*>(unit), 0, 0x2F0);
    Mem<uint32_t>(unit) = Addr(g_vtable);
    Mem<uint32_t>(unit + 0x34) = Addr(g_model);
    Mem<uint32_t>(unit + 0xE8) = i < 2 ? i + 1 : 0;
    Mem<uint32_t>(unit + 0x15C) = Addr(set);
    Mem<float>(unit + 0x50) = 1.0f / 60;
    Mem<float>(unit + 0x104) = Mem<float>(unit + 0x108) = 100;
    Mem<float>(unit + 0x10C) = Mem<float>(unit + 0x110) = 200;
    Mem<int16_t>(unit + 0x178) = -1;
    Mem<uint32_t>(unit + 0x26C) = horse;
    g_holders[i][0] = 0, g_holders[i][1] = unit;
    if (i < 2) game::g_transform[i] = {.ready = true};
    Go(horse ? 0x44 : 0);
    FreeEffects();
  }
  Transformation& t() const { return game::g_transform[i]; }
  float gauge() const { return Mem<float>(unit + 0x110); }
  // One sixtieth: the button code while the action lets it, the clock, the next action, and the look.
  bool Tick(bool button, bool join = false, uint32_t place = 0x510880) {
    Mem<uint32_t>(unit + 0x98) = button ? 8 : 0;
    const bool took = PressCode(Addr(g_holders[i]), join, place);
    float& time = Mem<float>(unit + 0x48);
    const int wanted = Mem<int16_t>(unit + 0x17C);
    if (wanted >= 0) Go(wanted);
    else if ((time += 1.0f / 60) >= Mem<float>(unit + 0x4C)) Go(Mem<int16_t>(Addr(set->actions) + action() * 0x40 + 0xC));
    if (i < 2) game::Decide(t(), unit);
    return took;
  }
  void Wait(int ticks, bool button = false) { while (ticks-- > 0) Tick(button); }
};

static void Play(Set& s, bool animated) {
  auto& c = dw6::config::Get();
  c.transform = 3;
  for (int i = 0; i < 2; ++i) {
    Player p{i, &s}, other{1 - i, &s}, cpu{2, &s};
    p.Reset(), other.Reset(), cpu.Reset();
    p.Wait(5);
    CHECK(p.action() == 0 && !p.t().on && g_bursts == 0);
    // A gauge that is not full: nothing, as in the game.
    Mem<float>(p.unit + 0x110) = 199;
    CHECK(!p.Tick(true) && p.action() == 0 && p.t().stage == Transformation::kWaiting);
    Mem<float>(p.unit + 0x110) = 200;
    // The first press, and the button stays down.
    CHECK(p.Tick(true) && p.action() == (animated ? game::kTurnAction : 0));
    CHECK(p.gauge() == 200 && g_stops == 0);
    int ticks = 1;
    if (animated) {
      CHECK(std::fabs(Mem<float>(p.unit + 0x4C) - 1.5f) < 1e-4f && Mem<int16_t>(p.unit + 0x178) == -1);
      while (!p.t().on && ticks < 200) p.Tick(true), ++ticks;
      CHECK(ticks >= game::kTransformChangeFrame && ticks <= game::kTransformChangeFrame + 2);
      CHECK(p.action() == game::kTurnAction && !game::CalledTransformation(reinterpret_cast<void*>(other.unit)));
      while (p.action() == game::kTurnAction && ticks < 200) p.Tick(true), ++ticks;
      CHECK(ticks >= 90 && ticks <= 92);
    }
    CHECK(p.action() == 0 && p.t().on && g_bursts == 1 && game::CalledTransformation(reinterpret_cast<void*>(p.unit)));
    p.Wait(300, true);  // still the same press
    CHECK(p.action() == 0 && p.t().on && p.gauge() == 200 && g_stops == 0);
    p.Wait(600);  // he stays as long as he likes, whatever he does
    p.Go(0x140), p.Wait(20);
    CHECK(p.t().on && g_bursts == 1);
    p.Go(0);
    // The second press: the attack of the game with all that it does.
    CHECK(p.Tick(true) && p.action() == 0x185 && g_stops == 1);
    CHECK(std::fabs(p.gauge() - 120) < 0.01f && p.t().on);
    for (const int a : {0x186, 0x187, 0x191, 0x194, 0x1C7}) {
      p.Go(a);
      for (int k = 0; k < 8; ++k) game::Decide(p.t(), p.unit);
      CHECK(p.t().on);
    }
    p.Go(0);
    for (int k = 1; k < game::kStay; ++k) game::Decide(p.t(), p.unit);
    CHECK(p.t().on);
    game::Decide(p.t(), p.unit);
    CHECK(!p.t().on && p.t().stage == Transformation::kWaiting && !game::CalledTransformation(reinterpret_cast<void*>(p.unit)));
    CHECK(!other.t().on && other.action() == 0);
    // And again, with the gauge full once more.
    Mem<float>(p.unit + 0x110) = 200;
    CHECK(p.Tick(true) && p.action() == (animated ? game::kTurnAction : 0) && p.gauge() == 200);
    g_bursts = g_stops = 0;

    // A blow throws him out of the animation: the press is not lost.
    p.Reset(), p.Tick(true), p.Wait(4), p.Go(0x100), p.Wait(12);
    CHECK(p.t().on && g_bursts == 1 && p.gauge() == 200);
    g_bursts = 0;
    // No evolved look, an outfit of ours, the setting at 1 or 2, a computer officer: the attack at once.
    p.Reset(), p.t().ready = false, p.Tick(true);
    CHECK(p.action() == 0x185 && !p.t().on);
    for (const uint32_t mode : {1u, 2u}) {
      c.transform = mode, p.Reset(), p.Tick(true);
      CHECK(p.action() == 0x185 && p.t().on);
    }
    c.transform = 3;
    cpu.Reset(), cpu.Tick(true);
    CHECK(cpu.action() == 0x1A4);
    // Joining the other player's attack: no change comes in between.
    p.Reset(), p.Tick(true, true);
    CHECK(game::MusouAttack(p.action()) && p.t().stage == Transformation::kWaiting);
    // On a horse: the attack at once, and if he was changed before, he is it until he stands on his feet.
    static uint8_t horse[0x400];
    p.Reset(Addr(horse));
    CHECK(p.Tick(true, false, 0x511B40) && p.action() == 0x198 && !p.t().on);
    p.Reset(), p.Tick(true), p.Wait(100);
    CHECK(p.t().on);
    Mem<uint32_t>(p.unit + 0x26C) = Addr(horse);
    p.Go(0x198), game::Decide(p.t(), p.unit), p.Go(0x44);
    for (int k = 0; k < 200; ++k) game::Decide(p.t(), p.unit);
    CHECK(p.t().on);
    Mem<uint32_t>(p.unit + 0x26C) = 0;
    game::Decide(p.t(), p.unit);
    CHECK(!p.t().on && p.t().ready);
    // A scene takes it from him, also in the animation; dead he keeps it; the setting off ends it.
    for (const int when : {10, 100}) {
      p.Reset(), p.Tick(true), p.Wait(when);
      Mem<uint32_t>(Addr(g_state)) = 1u << 21, game::Decide(p.t(), p.unit), Mem<uint32_t>(Addr(g_state)) = 0;
      CHECK(!p.t().on && p.t().stage == Transformation::kWaiting && p.t().ready);
      p.Wait(5);
      CHECK(!p.t().on);
    }
    p.Reset(), p.Tick(true), p.Wait(100), Mem<float>(p.unit + 0x104) = 0, p.Wait(100);
    CHECK(p.t().on);
    Mem<float>(p.unit + 0x104) = 100, c.transform = 0, game::Decide(p.t(), p.unit);
    CHECK(!p.t().on);
    c.transform = 3;
    // Both at the same time, with one motion set.
    p.Reset(), other.Reset(), p.Tick(true), p.Wait(10), other.Tick(true), other.Wait(100), p.Wait(100);
    CHECK(p.t().on && other.t().on);
    g_bursts = g_stops = 0;
  }
}

int wmain(int argc, wchar_t** argv) {
  if (argc < 4) return 2;
  if (std::wcscmp(argv[argc - 1], L"child") != 0) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (!MapExe(std::filesystem::path(argv[1]).string().c_str())) return 2;
  Mem<uint32_t>(0x75C4BC) = Addr(g_manager);
  Mem<uint32_t>(0x75C4DC) = Addr(g_state);
  Mem<uint32_t>(0x75C594) = Addr(g_effects);
  Mem<uint32_t>(0x75C3F0) = Addr(g_arena);
  Mem<uint32_t>(Addr(g_arena) + 0x10) = 64 << 20;
  Mem<uint8_t*>(Addr(g_manager) + 8) = g_units.data();
  Mem<float>(0x75C4CC) = 1.0f / 60;
  g_vtable[0xB0 / 4] = 0x4E21A0;
  g_vtable[0xA8 / 4] = Addr(reinterpret_cast<void*>(Shake));

  auto& s = dw6::config::Get();
  s.extra_outfits = 1;
  const std::vector<uint8_t> untouched(kExe, kExe + kImage);
  // Other game code at one of the new places: the change during an attack still works, the button is left alone.
  s.transform = 3;
  for (const uint32_t at : {0x50B22Bu, 0x50B361u, 0x5120B7u, 0x5120B9u, 0x5120BEu, 0x51249Cu}) {
    Mem<uint8_t>(at) ^= 1;
    g_log.clear();
    game::InstallTransformation();
    CHECK(game::g_transform_hook && g_log.find("setting 3 does nothing") != std::string::npos);
    Mem<uint8_t>(at) ^= 1;
    for (uint32_t i = 0; i < kImage; ++i) CHECK(kExe[i] == untouched[i] || (i >= 0x10699C && i < 0x1069A0));
    std::memcpy(kExe, untouched.data(), kImage);
  }
  s.transform = 0;
  game::InstallTransformation();
  CHECK(std::memcmp(kExe, untouched.data(), kImage) == 0);
  s.transform = 3;
  game::InstallTransformation();
  for (uint32_t i = 0; i < kImage; ++i)
    CHECK(kExe[i] == untouched[i] || (i >= 0x10699C && i < 0x1069A0) || (i >= 0x10B22B && i < 0x10B22F) || (i >= 0x1120B9 && i < 0x1120BD));
  // Stand-ins, and the way back out of the place where a set is linked.
  const auto jump = [](uint32_t at, const void* to) { Mem<uint8_t>(at) = 0xE9, Mem<uint32_t>(at + 1) = Addr(to) - (at + 5); };
  jump(0x4E7CA0, reinterpret_cast<void*>(Stop));
  jump(0x57ABD0, reinterpret_cast<void*>(Burst));
  jump(kBack, reinterpret_cast<void*>(LinkReturned));
  const uint8_t none[] = {0x33, 0xC0, 0xC3};
  std::memcpy(reinterpret_cast<void*>(0x574120), none, sizeof none);  // the game's own search for a free effect

  int sets = 0;
  for (int i = 2; i < argc - 1; ++i) {
    static Set set;
    set = {};
    g_bytes.clear(), g_clips.clear(), g_bytes.reserve(600);
    s.transform = 3;
    if (!Load(set, argv[i])) { std::printf("FAIL: %ls\n", argv[i]), ++g_fail; continue; }
    const auto* action = reinterpret_cast<const game::Action*>(set.actions) + game::kTurnAction;
    CHECK(action->flags == game::kUnstoppable && action->next == 0 && action->clip == Addr(g_clips.back()));
    CHECK(g_bytes.back().size() == Mem<uint32_t>(Addr(g_bytes.back().data()) + 8) * 16u);
    CHECK(set.entries[set.pool.used - 1][1] == game::kTurnAction && set.pool.used == static_cast<int>(g_clips.size()));
    Play(set, true);
    // Without room for it, and with the setting at 1 when the battle is loaded: no clip, and he changes at once.
    set = {}, s.transform = 1;
    CHECK(Load(set, argv[i]) && !(reinterpret_cast<const game::Action*>(set.actions)[game::kTurnAction].flags));
    Play(set, false);
    ++sets;
    if (g_fail) return std::printf("%ls: FAILED\n", argv[i]), 1;
  }
  std::printf("%d motion sets, %d checks\n", sets, g_checks);
  std::printf("transformation by the button: %s\n", g_fail ? "FAILED" : "all checks passed");
  return g_fail != 0;
}
