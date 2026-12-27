// Offline test of game/test_orochi.cpp: the game's own button code (triangle FUN_00510df0, square FUN_005108f0) before
// and after the hook, over made-up actors with the attack tables of all officers.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\test_orochi_test.cpp
//      src\game\test_orochi.cpp src\game\weapon_kinds.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   test_orochi_test.exe <game folder> <folder with the stock motion files> <old test file> <new test file>
//
// Maps the exe's sections at 0x400000. An actor is stock when every byte of it is the same after both runs.
#include <windows.h>

#include <algorithm>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/slot42_content.h"

static int g_fail = 0, g_checks = 0, g_writes = 0;
static std::string g_log;
static std::wstring g_dir;
#define CHECK(c) \
  do { \
    ++g_checks; \
    if (!(c)) { if (++g_fail < 20) std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);
constexpr size_t kImage = 0x3F4000;  // SizeOfImage rounded up

static bool g_guest = false;  // Orochi has his own slot: motion set 66
static uint64_t g_now = 1000;  // ms
namespace dw6::game {
extern uint64_t (*g_tap_clock)();
bool Slot42GuestActive(int officer) { return g_guest && officer == 42; }
static int g_set_of = -1;  // the motion set of who fights with a moveset set
bool AnyMoveset() { return g_set_of >= 0; }
uint32_t MovesetMoves(int set) { return set == g_set_of ? kMovesTriangleBranch | kMovesTriangleDropLast : 0; }
}
namespace dw6::config {
DW6OV_Settings& Get() {
  static DW6OV_Settings s = {};
  return s;
}
const std::wstring& GameDir() { return g_dir; }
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
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return std::memcmp(reinterpret_cast<void*>(a), e, n) == 0; }
bool WriteMemory(void* a, const void* d, size_t n) {
  ++g_writes;
  std::memcpy(a, d, n);
  return true;
}
}

template <typename T>
static T& Ref(uint8_t* p, uint32_t off) { return *reinterpret_cast<T*>(p + off); }

// One motion file, linked as far as the button code looks: action +0x08 -> object, object +0x0C -> clip, clip +0x10 =
// number of frames.
struct Set {
  std::wstring name;
  int id = 0;
  std::vector<uint8_t> file;
  uint8_t *act = nullptr, *att = nullptr;
  std::vector<uint32_t> objects;  // 512 x (object of 4 dwords, clip of 5 dwords)
  std::vector<uint32_t> anim;
  uint32_t data[16] = {};
  uint8_t* Attack(int s) { return att + (s - 0x140) * 0x40; }
};

static bool Load(Set& s, const std::filesystem::path& p, int id) {
  std::ifstream f(p, std::ios::binary);
  s.file.assign(std::istreambuf_iterator<char>(f), {});
  if (s.file.size() < 0x1000) return false;
  s.name = p.filename().wstring();
  s.id = id;
  uint8_t* d = s.file.data();
  s.act = d + 0x20;
  s.att = s.act + Ref<uint32_t>(d, 4);
  uint8_t* bank = s.att + Ref<uint32_t>(d, 8);
  s.objects.assign(512 * 9, 0);
  s.anim.assign(512, 0);
  uint8_t* blob = bank + 0x810;
  std::vector<float> frames(512, 1.0f);
  for (int i = 0; i < 512; ++i) {
    const uint32_t n = Ref<uint32_t>(bank, 4 + i * 4);
    if (n) frames[i] = Ref<float>(blob, 0x10) * 60.0f;
    blob += n;
  }
  for (int i = 0; i < 512; ++i) {
    uint32_t* o = &s.objects[i * 9];
    s.anim[i] = Ref<uint32_t>(s.act, i * 0x40 + 8);
    o[3] = reinterpret_cast<uint32_t>(o + 4);
    reinterpret_cast<float&>(o[8]) = frames[s.anim[i] & 511];
    Ref<uint32_t*>(s.act, i * 0x40 + 8) = o;
  }
  s.file.resize(0x20 + Ref<uint32_t>(d, 4) + Ref<uint32_t>(d, 8));  // the clips themselves are not needed
  s.data[5] = reinterpret_cast<uint32_t>(s.act);
  s.data[6] = reinterpret_cast<uint32_t>(s.att);
  return true;
}

struct State {
  int slot, rank, who, buttons, buffered;  // who: 0 computer, 1, 2 players; buttons: actor +0x98; buffered: +0xE8
  float time;
  int special = 0;  // 1 Musou timer, 2 Swift Attack
};

constexpr uint32_t kSize = 0x300;
static uint32_t g_vtable[0x40];
static uint8_t g_actor[kSize];

static void Setup(Set& s, const State& t) {
  dw6::game::g_tap_clock = [] { return g_now; };
  g_now += 60000;  // a new try, long after the last one
  std::memset(g_actor, 0, kSize);
  Ref<uint32_t*>(g_actor, 0) = g_vtable;
  Ref<uint8_t>(g_actor, 0x0C) = static_cast<uint8_t>(s.id);
  Ref<uint32_t*>(g_actor, 0x44) = &s.objects[t.slot * 9];
  Ref<float>(g_actor, 0x48) = t.time;
  Ref<float>(g_actor, 0x50) = 1.0f;
  Ref<int16_t>(g_actor, 0x58) = static_cast<int16_t>(t.slot);
  Ref<uint32_t>(g_actor, 0x98) = t.buttons;
  Ref<uint32_t>(g_actor, 0xE8) = t.who | t.buffered;
  if (t.special == 2) Ref<float>(g_actor, 0xE0) = 5.0f, Ref<int32_t>(g_actor, 0x150) = 1;
  if (t.special == 1) Ref<float>(g_actor, 0xD8) = 5.0f;
  Ref<int8_t>(g_actor, 0x11D) = static_cast<int8_t>(t.rank);
  Ref<uint32_t*>(g_actor, 0x15C) = s.data;
  Ref<int16_t>(g_actor, 0x17C) = -1;
}

// eax = holder; ebx, esi, edi and esp must come back. Returns al.
static int Press(uint32_t fn) {
  uint32_t holder[2] = {0, reinterpret_cast<uint32_t>(g_actor)};
  uint32_t* h = holder;
  int result = 0, kept = 0;
  uint16_t fpu = 0;
  __asm {
    push ebx
    push esi
    push edi
    mov eax, h
    mov edx, fn
    mov ebx, 11223344h
    mov esi, 55667788h
    mov edi, esp
    call edx
    movzx eax, al
    mov result, eax
    cmp ebx, 11223344h
    jne bad
    cmp esi, 55667788h
    jne bad
    cmp edi, esp
    jne bad
    mov kept, 1
  bad:
    fnstsw ax
    mov fpu, ax
    mov esp, edi
    pop edi
    pop esi
    pop ebx
  }
  CHECK(kept == 1 && (fpu & 0x3800) == 0);
  return result;
}
constexpr uint32_t kTriangle = 0x510DF0, kSquare = 0x5108F0;

using Result = std::vector<uint8_t>;
static uint32_t g_fault = 0;
static LONG Fault(EXCEPTION_POINTERS* e) {
  g_fault = e->ContextRecord->Eip;
  return EXCEPTION_EXECUTE_HANDLER;
}
static int PressGuarded(uint32_t fn) {
  __try {
    return Press(fn);
  } __except (Fault(GetExceptionInformation())) {
    return 0xEE;
  }
}
static std::vector<std::pair<uint32_t, int>> g_faults;  // address, slot

static Result Run(Set& s, const State& t, uint32_t fn) {
  Setup(s, t);
  const int r = PressGuarded(fn);
  if (r == 0xEE) {
    const std::pair<uint32_t, int> f{g_fault, t.slot};
    if (std::find(g_faults.begin(), g_faults.end(), f) == g_faults.end()) g_faults.push_back(f);
  }
  Result out(g_actor, g_actor + kSize);
  out.push_back(static_cast<uint8_t>(r));
  return out;
}
static int Next(const Result& r) { return *reinterpret_cast<const int16_t*>(&r[0x17C]); }
static float Value(const Result& r, int off) { return *reinterpret_cast<const float*>(&r[off]); }
static uint32_t Value32(const Result& r, int off) { return *reinterpret_cast<const uint32_t*>(&r[off]); }

template <typename F>
static void Every(F&& f) {
  for (int slot = 0; slot < 0x1FF; slot += slot ? 1 : 0x140)  // idle and every attack
    for (int rank = 0; rank < 4; ++rank)
      for (int who = 0; who < 3; ++who)
        for (int press = 0; press < 4; ++press)  // nothing, pressed, held, an earlier press
          for (float time : {0.0f, 12.5f, 26.0f, 44.0f, 300.0f})
            for (int special = 0; special < 3; ++special)
              f(State{slot, rank, who, press == 1 ? 3 : press == 2 ? 0x300000 : 0, press == 3 ? 0x6000 : 0, time, special});
}

static int Expected(int slot, int rank) {  // the design: C2, C3, C4 after N1, N2, N3
  if (slot < 0x140 || slot > 0x142) return 0;
  return 0x1D4 + (slot - 0x140) * 5 + (rank ? 1 : 0);
}

static uint64_t Hash(const Result& r) {  // the results of all files do not fit in a 32-bit process
  uint64_t h = 0xCBF29CE484222325;
  for (uint8_t b : r) h = (h ^ b) * 0x100000001B3;
  return h;
}
static std::vector<uint64_t> Record(Set& s, uint32_t fn) {
  std::vector<uint64_t> out;
  Every([&](const State& t) { out.push_back(Hash(Run(s, t, fn))); });
  return out;
}
static bool Same(const std::vector<uint64_t>& stock, Set& s, uint32_t fn) { return Record(s, fn) == stock; }

// Is this a player's triangle in a triangle attack that has no follow-up now?  Read from the file, not from the code.
static bool Dropped(Set& s, const State& t) {
  if (s.id != 16 || !t.who || !((t.buttons & 2) || t.buffered)) return false;
  if (t.slot < 0x140 || t.slot > 0x1FE || t.slot == 0x167) return false;
  uint8_t* a = s.Attack(t.slot);
  if (!(Ref<uint32_t>(s.act, t.slot * 0x40) & 1) || (Ref<uint32_t>(a, 0) & 0xC0) != 0x40) return false;
  if ((t.buttons & 2) && a[11] != 0xFF && t.time >= a[11]) return false;  // a new press when it can be cancelled is meant
  if (!(Ref<uint32_t>(a, 0) & 0x100) || a[10] == 0xFF || t.time > a[10]) return true;
  const int rank = t.special ? 3 : t.rank;
  for (int c = 0x140; c < 0x1FF; ++c)
    if (Ref<uint16_t>(s.Attack(c), 8) == t.slot && (Ref<uint32_t>(s.Attack(c), 0) >> rank & 1)) return false;
  return true;
}
// Nothing happens and nothing is remembered; all that was booked before stays.
static void CheckDropped(Set& s, const State& t, const Result& now) {
  Setup(s, t);
  Ref<uint32_t>(g_actor, 0xE8) &= ~0x4000u;
  CHECK(now.back() == 0 && std::memcmp(now.data(), g_actor, kSize) == 0);
}
static int SameButDropped(const std::vector<uint64_t>& stock, Set& s) {
  size_t i = 0;
  int dropped = 0;
  Every([&](const State& t) {
    const Result now = Run(s, t, kTriangle);
    if (Dropped(s, t)) ++dropped, CheckDropped(s, t, now);
    else CHECK(Hash(now) == stock[i]);
    ++i;
  });
  return dropped;
}

// Plays frame by frame as FUN_00510730 does: triangle first, then square; one of them done clears what is remembered.
// `line`: s and t, each pressed 3 frames before the cut (square) or the follow-up frame (triangle).  Then `extra`
// triangles, the first at frame `first` of the attack that the line ended in, one every 6 frames.
struct Played {
  std::string line;
  int last = 0;       // the attack that the line ended in
  int after = 0;      // what came after it (0 idle)
  bool free = false;  // a press came when the last attack was over
  int over = -1, again = -1;  // the frames at which the last attack ended and at which the next one began
};
static Played PlayFrames(Set& s, int rank, const char* line, int first, int extra, char button = 't', int late = 0) {
  // late: one more press, this many frames after the last extra one
  Played out;
  char b[16];
  int slot = 0, frame = 0;
  const size_t presses = std::strlen(line);
  size_t done = 0;
  Setup(s, {0, rank, 1, 0, 0, 0.0f});
  const uint64_t began = g_now;
  int step = 0;
  const auto length = [&](int x) { return *reinterpret_cast<float*>(&s.objects[x * 9 + 8]); };
  const auto start = [&](int next, float from) {
    slot = next, frame = static_cast<int>(from);
    Ref<int16_t>(g_actor, 0x58) = static_cast<int16_t>(slot);
    Ref<uint32_t*>(g_actor, 0x44) = &s.objects[slot * 9];
    Ref<int16_t>(g_actor, 0x17C) = -1;
    Ref<float>(g_actor, 0x4C) = length(slot);
    if (slot < 0x140) Ref<uint32_t>(g_actor, 0xE8) &= 0xFFFE1FFF;
    std::snprintf(b, sizeof b, slot ? " %X" : " idle", slot);
    if (done >= presses && out.last && !out.after) out.after = slot ? slot : -1;
    if (out.last && !slot && out.over < 0) out.over = step;
    if (out.over >= 0 && slot && out.again < 0) out.again = step;
    out.line += b;
  };
  int spam = 0, base = 0;
  for (step = 0; step < 900; ++step, ++frame) {
    g_now = began + step * 50 / 3;  // 60 frames a second
    uint32_t press = 0;
    const uint8_t* a = slot >= 0x140 ? s.Attack(slot) : nullptr;
    if (done < presses) {
      const bool square = line[done] == 's';
      const int cut = !a ? 3 : square || (a[0] & 0x10) ? a[11] : a[10];
      if (a && !square && slot != 0x153 && !(a[0] & 0x10) && cut == 0xFF) done = presses, out.last = slot;  // the rank ends it
      else if (slot != 0x153 && frame == std::max(cut - 3, 0)) press = square ? 1 : 2, ++done;
    }
    if (done >= presses && !press && (Ref<int16_t>(g_actor, 0x17C) == -1 || out.last)) {
      if (!out.last && slot >= 0x140 && slot != 0x153) out.last = slot;
      if (out.last && spam < extra) {
        if (!spam && slot == out.last && frame == first) base = step, press = button == 's' ? 1 : 2, ++spam;
        else if (spam && step == base + 6 * spam) press = 2, ++spam;
        if (press == 2 && slot != out.last) out.free = true;
      }
    }
    if (late && spam == extra && step == base + 6 * (extra - 1) + late) press = 2;
    Ref<float>(g_actor, 0x48) = static_cast<float>(frame);
    Ref<uint32_t>(g_actor, 0x98) = press;
    int r = PressGuarded(kTriangle);
    CHECK(r != 0xEE);
    if (!r) {
      r = PressGuarded(kSquare);
      CHECK(r != 0xEE);
    }
    if (r) Ref<uint32_t>(g_actor, 0xE8) &= 0xFFFE1FFF;
    const int next = Ref<int16_t>(g_actor, 0x17C);
    if (next != -1 && frame >= Ref<float>(g_actor, 0x4C)) start(next, Ref<float>(g_actor, 0x160));
    else if (slot && frame >= length(slot)) start(slot == 0x153 ? 0x154 : 0, 0.0f);
    if (!slot && out.last && spam >= extra && (!late || step > base + 6 * (extra - 1) + late + 20)) break;
  }
  return out;
}

// Plays a line of buttons from a slot; each press comes 3 frames before the cut.
static std::string Play(Set& s, int slot, int rank, const char* buttons) {
  std::string line;
  char b[32];
  for (const char* p = buttons; *p; ++p) {
    const bool square = *p == 's';
    const uint8_t* a = slot >= 0x140 ? s.Attack(slot) : nullptr;
    const uint8_t cut = !a ? 3 : (a[0] & 0x40) ? a[10] : a[11];
    State t{slot, rank, 1, square ? 1 : *p == 'h' ? 0x100002 : 2, 0, cut == 0xFF ? 20.0f : cut - 3.0f};
    int next = Next(Run(s, t, square ? kSquare : kTriangle));
    if (next == 0x153) {  // the windup, then the button is up (t) or still down (h)
      t = {0x153, rank, 1, *p == 'h' ? 0x100000 : 0, 0, 5.0f};
      next = Next(Run(s, t, kTriangle));
    }
    if (next < 0) {
      line += " -";
      break;
    }
    std::snprintf(b, sizeof b, " %X", next);
    line += b;
    slot = next;
  }
  return line;
}

static void Test(const std::filesystem::path& stock_dir, const wchar_t* old_file, const wchar_t* new_file) {
  g_vtable[0xB0 / 4] = 0x4E21A0;  // the game's own "start this action"
  std::vector<Set> sets(64);
  size_t n = 0;
  for (const auto& e : std::filesystem::directory_iterator(stock_dir)) {
    const std::wstring f = e.path().filename().wstring();
    if (f.size() > 6 && iswdigit(f[0]) && iswdigit(f[1]) && f.ends_with(L".bin"))
      CHECK(Load(sets[n++], e.path(), _wtoi(f.substr(0, 2).c_str())));
  }
  CHECK(n >= 41);
  Set older, newer, other;
  CHECK(Load(older, old_file, 16) && Load(newer, new_file, 16) && Load(other, new_file, 10));
  Set* stock16 = nullptr;
  for (size_t i = 0; i < n; ++i)
    if (sets[i].id == 16) stock16 = &sets[i];
  CHECK(stock16 != nullptr);

  // Before the hook
  std::vector<std::vector<uint64_t>> before;
  for (size_t i = 0; i < n; ++i) before.push_back(Record(sets[i], kTriangle));
  const auto b_old = Record(older, kTriangle), b_other = Record(other, kTriangle);
  const auto sq_old = Record(older, kSquare), sq_new = Record(newer, kSquare);
  std::vector<Result> b_new;
  Every([&](const State& t) { b_new.push_back(Run(newer, t, kTriangle)); });

  // Not installed: switch off, no file, other bytes
  auto& on = dw6::config::Get().test_orochi_chain;
  const std::vector<uint8_t> image(kExe, kExe + kImage);
  const auto untouched = [&] { return g_writes == 0 && std::memcmp(kExe, image.data(), kImage) == 0; };
  std::filesystem::path root = std::filesystem::temp_directory_path() / L"dw6_test_orochi";
  std::filesystem::create_directories(root / L"mods\\tests\\orochi_chain\\action\\unit\\motion");
  const auto file = root / L"mods\\tests\\orochi_chain\\action\\unit\\motion\\16Ryofu.bin";
  std::filesystem::remove(file);
  g_dir = root.wstring() + L"\\";
  on = 1;
  dw6::game::InstallTestOrochi();
  CHECK(untouched() && g_log.empty());
  std::ofstream(file) << "x";
  on = 0;
  dw6::game::InstallTestOrochi();
  CHECK(untouched() && g_log.empty());
  on = 1;
  for (uint32_t a : {0x511163u, 0x511170u, 0x5111A4u, 0x5111B2u, 0x4E1D46u}) {
    *reinterpret_cast<uint8_t*>(a) ^= 1;
    g_log.clear();
    dw6::game::InstallTestOrochi();
    CHECK(g_writes == 0 && g_log.find("not the expected") != std::string::npos);
    *reinterpret_cast<uint8_t*>(a) ^= 1;
  }
  g_log.clear();
  dw6::game::InstallTestOrochi();
  std::filesystem::path test_root = root;
  CHECK(g_writes == 3);
  CHECK(std::count(g_log.begin(), g_log.end(), '\n') == 3);
  int bytes = 0;
  for (size_t i = 0; i < kImage; ++i) bytes += kExe[i] != image[i];
  CHECK(bytes > 0 && bytes <= 14);

  // Every stock officer, the older test file, and another officer with the new data: every byte as before.  Motion
  // set 16 with other files: only the dropped presses differ.
  int others = 0;
  for (size_t i = 0; i < n; ++i) {
    const int dropped = SameButDropped(before[i], sets[i]);
    CHECK((dropped > 0) == (sets[i].id == 16));
    others += sets[i].id != 16;
  }
  CHECK(SameButDropped(b_old, older) > 0);
  CHECK(Same(b_other, other, kTriangle));
  std::printf("%d stock files, %zu states each: as stock\n", others, before[0].size());

  // The new data: only a player's triangle in N1-N3, and in a triangle attack without a follow-up, changes
  size_t i = 0;
  int branches = 0, same = 0, dropped = 0;
  Every([&](const State& t) {
    const Result &a = b_new[i++], c = Run(newer, t, kTriangle);
    const int want = t.who && (t.buttons & 2 || t.buffered) ? Expected(t.slot, t.special ? 3 : t.rank) : 0;
    if (Dropped(newer, t)) {
      CHECK(!want);
      CheckDropped(newer, t, c);
      ++dropped;
      return;
    }
    if (!want) {
      CHECK(a == c);
      ++same;
      return;
    }
    ++branches;
    const float cut = newer.Attack(t.slot)[11];
    const float end = *reinterpret_cast<float*>(&newer.objects[t.slot * 9 + 8]);
    CHECK(Next(a) == 0x153 && Next(c) == want && c.back() == 1);
    CHECK(Value(c, 0x4C) == std::min(std::max(cut, t.time), end) && Value(c, 0x4C) == Value(a, 0x4C));
    CHECK(Value(c, 0x160) == 0.0f && Value(c, 0x16C) == (t.time <= cut ? 0.0f : -1.0f));
    Result d = c;  // nothing else differs from the stock way to 0x153
    std::memcpy(&d[0x17C], &a[0x17C], 2);
    std::memcpy(&d[0x160], &a[0x160], 4);
    std::memcpy(&d[0x16C], &a[0x16C], 4);
    CHECK(d == a);
  });
  std::printf("new file: %d states give a branch, %d presses are dropped, %d as before\n", branches, dropped, same);

  // Extra presses after a row of attacks, frame by frame
  // `before`: with the game's own call back in place, as in the build the author played
  struct Extra { const char* line; int rank, first, presses; char button; Played before; };
  std::vector<Extra> extras;
  auto& call = *reinterpret_cast<uint32_t*>(0x510FD0);
  const uint32_t hook = std::exchange(call, 0x3Cu);
  for (const char* line : {"st", "stt", "sttt", "sst", "sstt", "ssttt", "ssst", "ssstt", "sssttt", "ttttt"})
    for (int rank = 0; rank < 4; ++rank)
      for (char button : {'t', 's'})  // s: a square first, then the triangles
        for (int first : {2, 20, 40, 60, 70, 80})
          for (int presses : {0, 1, 2, 5})
            extras.push_back({line, rank, first, presses, button, PlayFrames(newer, rank, line, first, presses, button)});
  call = hook;
  int stopped = 0, kept = 0, late = 0, meant = 0;
  for (const Extra& e : extras) {
    const Played now = PlayFrames(newer, e.rank, e.line, e.first, e.presses, e.button), &old = e.before;
    CHECK(now.last && now.last == old.last);
    const uint8_t* a = newer.Attack(now.last);
    const float end = *reinterpret_cast<float*>(&newer.objects[now.last * 9 + 8]);
    const bool follow = (a[1] & 1) && a[10] != 0xFF && e.presses > (e.button == 's' ? 1 : 0) &&
                        e.first + (e.button == 's' ? 6 : 0) <= a[10];
    if (follow || !e.presses) {
      CHECK(now.after == old.after);  // the follow-up of the source, or nothing pressed
      ++kept;
    } else if (e.first >= end) {
      ++late;
    } else if (e.button == 's') {
      const bool can = Ref<uint32_t>(newer.act, now.last * 0x40) & 1;
      CHECK(now.after == (can ? 0x140 : -1));  // square still cancels, and extra triangles do not take it away
      ++kept;
    } else if (a[11] != 0xFF && e.first >= std::max<int>(a[11], 13)) {  // the first of them comes after a pause of 250 ms
      CHECK(now.after == old.after);
      ++meant;
    } else {
      CHECK(now.after == -1);  // idle first; then only a press that came later starts something
      CHECK(now.free || now.line.ends_with(" idle"));
      stopped += old.after == 0x153;
    }
  }
  std::printf("extra presses: %zu lines played; %d no longer start the strong chain, %d as before, %d meant, %d after the end\n", extras.size(), stopped, kept, meant, late);
  for (const Extra& e : extras)
    if (!std::strcmp(e.line, "sssttt") && e.button == 't' && e.presses != 2 && e.presses && e.first == 40)
      std::printf("  %s rank %d, %d more from frame %d:\n    before%s\n    after %s\n", e.line, e.rank + 1, e.presses, e.first,
                  e.before.line.c_str(), PlayFrames(newer, e.rank, e.line, e.first, e.presses).line.c_str());

  // Orochi in a slot of his own: motion set 66 plays as Lu Bu's set with the same file, while the test is on ...
  Set guest;
  CHECK(Load(guest, new_file, 66));
  const auto as_newer = [&](const State& t, uint32_t fn) {
    Result a = Run(guest, t, fn), b = Run(newer, t, fn);
    const auto points = [&](const Result& r, const Set& s) {  // the clip: the same place in each one's own objects
      return Value32(r, 0x44) - reinterpret_cast<uint32_t>(s.objects.data());
    };
    CHECK(points(a, guest) == points(b, newer) && a[0x0C] == 66 && b[0x0C] == 16);
    a[0x0C] = b[0x0C] = 0;
    for (Result* r : {&a, &b}) std::memset(&(*r)[0x44], 0, 4), std::memset(&(*r)[0x15C], 0, 4);
    return a == b;
  };
  Every([&](const State& t) { CHECK(as_newer(t, kTriangle) && as_newer(t, kSquare)); });
  // ... and without it, where Lu Bu is stock again.
  std::vector<Result> with;
  Every([&](const State& t) { with.push_back(Run(guest, t, kTriangle)); });
  std::memcpy(kExe, image.data(), kImage);
  g_writes = 0, on = 0, g_guest = true;
  dw6::game::InstallTestOrochi();
  CHECK(g_writes == 3);
  i = 0;
  Every([&](const State& t) { CHECK(Run(guest, t, kTriangle) == with[i++]); });
  i = 0;
  Every([&](const State& t) { CHECK(Run(newer, t, kTriangle) == b_new[i++]); });
  // A moveset set for Lu Bu himself: the same hooks, and only his motion set.
  std::vector<Result> tested;
  std::memcpy(kExe, image.data(), kImage);
  g_writes = 0, on = 1, g_guest = false;
  dw6::game::InstallTestOrochi();
  Every([&](const State& t) { tested.push_back(Run(newer, t, kTriangle)); });
  std::memcpy(kExe, image.data(), kImage);
  g_writes = 0, on = 0, dw6::game::g_set_of = 16;
  dw6::game::InstallTestOrochi();
  CHECK(g_writes == 3);
  i = 0;
  Every([&](const State& t) { CHECK(Run(newer, t, kTriangle) == tested[i++]); });
  Set someone;  // the same file under another number
  CHECK(Load(someone, new_file, 17));
  std::vector<Result> elsewhere;
  Every([&](const State& t) { elsewhere.push_back(Run(someone, t, kTriangle)); });
  std::memcpy(kExe, image.data(), kImage);
  i = 0;
  Every([&](const State& t) { CHECK(Run(someone, t, kTriangle) == elsewhere[i++]); });
  dw6::game::g_set_of = -1;
  std::printf("a moveset set for Lu Bu: as with the test, and nobody else\n");
  std::memcpy(kExe, image.data(), kImage);
  g_writes = 0, on = 1, g_guest = false;
  dw6::game::InstallTestOrochi();
  std::filesystem::remove_all(test_root);
  std::printf("motion set 66: as Lu Bu's with the same file, with and without the test\n");

  // Square: no change by the hook, and the chain of the new file is that of the older one
  CHECK(Same(sq_new, newer, kSquare) && Same(sq_old, older, kSquare));
  Every([&](const State& t) {
    if (t.slot <= 0x152) CHECK(Next(Run(newer, t, kSquare)) == Next(Run(older, t, kSquare)));
  });

  std::printf("%-28s %-26s %-26s %-26s %s\n", "buttons (s, t, h = held)", "rank 1", "rank 2", "rank 3", "rank 4");
  for (const char* line : {"ttttt", "httt", "sttt", "ssttt", "sssttt", "sssstttt", "ssttts"}) {
    std::printf("%-28s", line);
    for (int rank = 0; rank < 4; ++rank) std::printf(" %-26s", Play(newer, 0, rank, line).c_str());
    std::printf("\n");
  }
  std::printf("computer officer, triangle in N1, N2, N3:");
  for (int slot = 0x140; slot < 0x143; ++slot) std::printf(" %X", Next(Run(newer, {slot, 3, 0, 2, 0, 5.0f}, kTriangle)));
  std::printf("\n%s", g_log.c_str());
  std::printf("states that need more of the game than this test has (address, slot):");
  for (const auto& f : g_faults) std::printf(" %X,%X", f.first, f.second);
  std::printf("\n");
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
  if (argc == 5) return RunChild();
  if (argc != 6) return 2;
  setvbuf(stdout, nullptr, _IONBF, 0);
  std::ifstream ef(std::wstring(argv[1]) + L"\\DW6_WIN.exe", std::ios::binary);
  const std::vector<uint8_t> exe{std::istreambuf_iterator<char>(ef), {}};
  if (exe.size() < 0x1000) return std::printf("no exe\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  Test(argv[2], argv[3], argv[4]);
  std::printf("%d checks, %s\n", g_checks, g_fail ? "FAILED" : "all passed");
  return g_fail != 0;
}
