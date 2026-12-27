// Offline test of a battle's scene memory (game/battle_memory.cpp) with the game's own code: its main memory, the block of
// the scene, the scene's allocator and the reader of the motion clips (FUN_00509B60).
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DUNICODE /DNOMINMAX /I src /I include tests\battle_memory_test.cpp
//      src\game\battle_memory.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED                           (x86)
//   battle_memory_test.exe <DW6_WIN.exe> <list>
//
// The list (tools/motion_memory.py --list): a line per battle, `<name>|<motion set number> <file>|...`, in the order in
// which the game loads them. The first line is the battle that crashed on 2026-12-26: in the stock block it has to run
// full. No battle may lose a clip in the larger one.
#include "game_exe.h"

#include <cstdarg>
#include <map>

#include "core/hooks.h"
#include "core/log.h"
#include "game/battle_memory.h"

static int g_fail = 0, g_checks = 0;
static std::string g_said;

namespace dw6::log {
void Write(const char* format, ...) {
  char line[1024];
  va_list args;
  va_start(args, format);
  std::vsnprintf(line, sizeof(line), format, args);
  va_end(args);
  g_said += line;
  g_said += '\n';
}
}  // namespace dw6::log
namespace dw6::hooks {
bool WriteMemory(void* to, const void* data, size_t size) { return std::memcpy(to, data, size) != nullptr; }
bool Matches(uintptr_t at, const uint8_t* expected, size_t size) { return !std::memcmp(reinterpret_cast<void*>(at), expected, size); }
}  // namespace dw6::hooks

static void Check(bool ok, const char* what) {
  ++g_checks;
  if (!ok) std::printf("FAIL: %s\n", what), ++g_fail;
}

constexpr uint32_t kMega = 1u << 20;
// What stood in the scene's block before the motion sets and what comes after them. In the crash the block was full at
// clip 0x172 of the 21st set, so everything but the motion sets had taken 31 MB by then (the test checks that).
static uint32_t g_other = 0;

static uint8_t* g_memory;
static uint32_t g_view[16], g_arena[8], g_device[16], g_engine[64];

static void MakeArena(uint32_t megabytes) {
  auto* first = reinterpret_cast<uint32_t*>(g_memory);
  first[0] = first[1] = first[2] = 0;
  first[3] = megabytes * kMega - 0x10;
  g_arena[0] = g_arena[2] = g_arena[3] = reinterpret_cast<uint32_t>(first);
  g_arena[1] = megabytes * kMega;
  g_arena[4] = first[3];
  At<void*>(kExe, 0x35C3F0) = g_arena;
}

// 0x409988: the size as the game would hand it on
static uint32_t SceneBytes() {
  const uint8_t* at = kExe + 0x9988;
  if (*at == 0xB8) return At<uint32_t>(at, 1);
  const uint32_t target = 0x40998D + At<int32_t>(at, 1);
  uint32_t bytes, kept = 0;
  __asm {
    mov ecx, 0x1234567
    call target
    mov bytes, eax
    mov kept, ecx
  }
  Check(kept == 0x1234567, "the size hook keeps ecx");
  return bytes;
}

static void* TakeArena(uint32_t bytes) {  // FUN_00402F50
  void* block;
  void* arena = g_arena;
  __asm {
    push 0x10
    mov eax, bytes
    mov ecx, arena
    mov edx, 0x402F50
    call edx
    mov block, eax
  }
  return block;
}

// The part of FUN_0040D770 that makes the scene
static uint8_t* MakeScene(uint32_t bytes) {
  void* block = TakeArena(bytes);
  if (!block) return nullptr;
  g_view[0] = reinterpret_cast<uint32_t>(block);
  reinterpret_cast<void*(__thiscall*)(void*)>(0x67DE50)(&g_view[1]);
  reinterpret_cast<void(__thiscall*)(void*, void*, uint32_t, int, int, int)>(0x67E650)(&g_view[1], block, bytes, 4, 4, 0x10);
  void* scene = reinterpret_cast<void*(__cdecl*)(void*, uint32_t, void*)>(0x663EB0)(g_device, bytes - 0x800, &g_view[1]);
  g_view[12] = reinterpret_cast<uint32_t>(scene);
  At<void*>(kExe, 0x35C414) = g_view;
  return static_cast<uint8_t*>(scene);
}

static bool Take(uint8_t* scene, uint32_t bytes) {
  void* heap = scene + 0x10;
  return reinterpret_cast<void*(__thiscall*)(void*, uint32_t)>(At<void**>(heap, 0)[5])(heap, bytes) != nullptr;
}
static uint32_t FreeBytes(uint8_t* scene) {  // by taking megabytes until there are none (the scene is not used again)
  uint32_t n = 0;
  while (Take(scene, kMega / 4 - 0x20)) ++n;
  return n / 4;
}

struct Set {
  int number;
  std::string file;
};
struct Battle {
  std::string name;
  std::vector<Set> sets;
};

static const std::vector<uint8_t>& File(const std::string& path) {
  static std::map<std::string, std::vector<uint8_t>> files;
  auto& f = files[path];
  if (f.empty()) {
    std::ifstream s(path, std::ios::binary);
    f.assign(std::istreambuf_iterator<char>(s), {});
    if (f.empty()) std::printf("FAIL: cannot read %s\n", path.c_str()), ++g_fail, f.resize(64);
  }
  return f;
}

// FUN_0050AF60: the clips of parts 2, 3 and 4 of a set. Returns the first clip that got no memory: set << 16 | clip.
static int Load(const Battle& battle, int players, int* clips, int* lost) {
  int first = -1;
  *clips = *lost = 0;
  for (size_t n = 0; n < battle.sets.size(); ++n) {
    const auto& f = File(battle.sets[n].file);
    const auto word = [&](size_t at) { return At<const uint32_t>(f.data(), at); };
    const auto begin = [&](size_t at) { return at + ((word(at) + 4) & ~3u) * 4; };
    const uint32_t parts = word(0);
    size_t part = begin(0);
    const bool player = battle.sets[n].number > 0x28 || n + players >= battle.sets.size();
    for (uint32_t p = 0; p < parts && p < 5; part += word(4 + 4 * p), ++p) {
      if (p < 2) continue;
      size_t at = begin(part);
      for (uint32_t c = 0; c < word(part); ++c) {
        const uint32_t size = word(part + 4 + 4 * c);
        if (size && (p > 2 || player || !((c >= 0x3C && c <= 0x3F) || (c >= 0xE && c <= 0x11)))) {
          ++*clips;
          if (!reinterpret_cast<void*(__stdcall*)(const void*, uint32_t, int, int)>(0x509B60)(&f[at], size, 0, 0)) {
            if (!(*lost)++) first = static_cast<int>(n << 16 | c);
          }
        }
        at += size;
      }
    }
  }
  return first;
}

static std::vector<Battle> ReadList(const char* path) {
  std::vector<Battle> all;
  std::ifstream f(path);
  for (std::string line; std::getline(f, line);) {
    Battle b;
    size_t at = line.find('|');
    b.name = line.substr(0, at);
    while (at != std::string::npos) {
      const size_t next = line.find('|', at + 1);
      const std::string item = line.substr(at + 1, next == std::string::npos ? next : next - at - 1);
      const size_t space = item.find(' ');
      if (space != std::string::npos) b.sets.push_back({std::atoi(item.c_str()), item.substr(space + 1)});
      at = next;
    }
    if (!b.sets.empty()) all.push_back(b);
  }
  return all;
}

int main(int argc, char** argv) {
  if (argc < 3) return 2;
  if (std::strcmp(argv[argc - 1], "child") != 0) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (!MapExe(argv[1])) return 2;
  const std::vector<Battle> battles = ReadList(argv[2]);
  if (battles.empty()) return std::printf("no battles\n"), 2;
  InitializeCriticalSection(reinterpret_cast<CRITICAL_SECTION*>(&g_engine[0x48 / 4]));
  InitializeCriticalSection(reinterpret_cast<CRITICAL_SECTION*>(&g_engine[0x60 / 4]));
  At<void*>(kExe, 0x359ECC) = g_engine;
  g_memory = static_cast<uint8_t*>(VirtualAlloc(nullptr, 248 * kMega, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
  if (!g_memory) return std::printf("no memory\n"), 2;
  int clips, lost;

  // 1. How much of the block the crash's battle had left for other things. Then: with that much taken, the same clip.
  MakeArena(248);
  // the reader without the guard dies at the first clip it cannot store, so the guard goes in first, the size not
  uint8_t stock[5];
  std::memcpy(stock, kExe + 0x9988, 5);
  Check(dw6::game::InstallBattleMemory(), "installed");
  uint8_t ours[5];
  std::memcpy(ours, kExe + 0x9988, 5);
  std::memcpy(kExe + 0x9988, stock, 5);
  Check(SceneBytes() == 0x5F00000, "the stock size");
  for (g_other = 26; g_other < 40; ++g_other) {
    MakeArena(248);
    uint8_t* scene = MakeScene(SceneBytes());
    for (uint32_t m = 0; m < g_other; ++m) Take(scene, kMega - 0x10);
    const int at = Load(battles[0], 1, &clips, &lost);
    if (at >= 0 && at >> 16 <= 21) {
      std::printf("the crash: with %u MB of other things the stock block is full at set %d of %zu, clip %03X; %d of %d clips lost\n",
                  g_other, at >> 16, battles[0].sets.size(), at & 0xFFFF, lost, clips);
      break;
    }
  }
  Check(g_other > 26 && g_other < 40, "the crash's battle fills the stock block in its 21st set");
  Check(g_said.find("FULL") != std::string::npos, "a lost clip is logged");

  // 2. Every battle in the larger block.
  std::memcpy(kExe + 0x9988, ours, 5);
  uint32_t least = ~0u;
  for (const Battle& b : battles) {
    MakeArena(213);  // the least it can have been on the author's PC: 118 MB free in a battle, and the stock block
    const uint32_t bytes = SceneBytes();
    Check(bytes == 0x5F00000 + 64 * kMega, "64 MB more on this PC");
    uint8_t* scene = MakeScene(bytes);
    if (!scene) return std::printf("FAIL: no scene\n"), 1;
    Check(TakeArena(10 * kMega) && TakeArena(12 * kMega) && TakeArena(16 * kMega), "the main memory still has room for the rest");
    for (uint32_t m = 0; m < g_other; ++m) Take(scene, kMega - 0x10);
    Load(b, 2, &clips, &lost);
    const uint32_t left = lost ? 0 : FreeBytes(scene);
    if (left < least) least = left, std::printf("%s: %zu sets, %d clips, %d lost, %u MB left\n", b.name.c_str(), b.sets.size(), clips, lost, left);
    Check(!lost, b.name.c_str());
  }
  std::printf("%zu battles, at least %u MB left\n", battles.size(), least);
  Check(least >= 12, "12 MB to spare in every battle");

  // 3. Less memory: smaller steps, never below stock.
  for (uint32_t m = 96; m <= 248; m += 8) {
    MakeArena(m);
    const uint32_t bytes = SceneBytes();
    Check(bytes >= 0x5F00000 && bytes <= 0x5F00000 + 64 * kMega && (m <= 135 ? bytes == 0x5F00000 : bytes + 39 * kMega < m * kMega),
          "the size follows the free memory");
    Check(MakeScene(bytes) != nullptr, "the block fits");
  }
  std::printf("%d checks, %d failed\n", g_checks, g_fail);
  return g_fail != 0;
}
