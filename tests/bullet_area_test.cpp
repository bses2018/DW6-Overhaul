// Which ground does a BulletData row hit?  Runs the game's own bullet code: spawn FUN_004fae90, movement FUN_004fa4d0,
// hit area FUN_004fb460 with the overlap test FUN_004d8670, against dummy enemies on a polar grid around the officer.
// The officer stands at 0,0 and looks along +z.  docs/re/import_orochi.md, "Test build".
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT tests\bullet_area_test.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED   (x86)
//   bullet_area_test.exe <game folder> <BulletData.bin> <round rows, e.g. 143,145,201> [other rows]
//
// Every round row must be a centred circle that never gets smaller.  Output: "row direction reach" for a drawing.
#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <sstream>
#include <string>
#include <vector>

constexpr size_t kImage = 0x3F4000;
constexpr int kDirs = 24, kStep = 5, kRings = 200;  // reach up to 1000 units
static int g_fail = 0;
static void Check(bool ok, int row, const char* what) {
  if (!ok) ++g_fail, std::printf("FAIL row %d: %s\n", row, what);
}

template <typename T>
static T& Ref(uint32_t a) { return *reinterpret_cast<T*>(a); }
template <typename T>
static T& Ref(uint8_t* p, uint32_t off) { return *reinterpret_cast<T*>(p + off); }

static bool MapExe(const std::string& folder) {
  std::ifstream f(folder + "\\DW6_WIN.exe", std::ios::binary);
  std::vector<char> d((std::istreambuf_iterator<char>(f)), {});
  auto* base = reinterpret_cast<uint8_t*>(0x400000);
  if (d.size() < 0x1000) return false;
  auto* nt = reinterpret_cast<IMAGE_NT_HEADERS32*>(d.data() + reinterpret_cast<IMAGE_DOS_HEADER*>(d.data())->e_lfanew);
  auto* s = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i, ++s) {
    if (s->VirtualAddress >= kImage) continue;
    std::memcpy(base + s->VirtualAddress, d.data() + s->PointerToRawData,
                std::min<size_t>({s->SizeOfRawData, kImage - s->VirtualAddress, d.size() - s->PointerToRawData}));
  }
  return true;
}

struct Enemy {
  uint32_t* vtable;
  uint8_t raw[0x300];
};
struct Node {
  uint8_t raw[0x74];
};
static Enemy* g_enemies;
static uint8_t* g_hit;  // one byte per enemy
static uint32_t g_vtable[0x80];

// vtable +0xF4: body cylinder {x, y, z, w, height, radius}; a thin one, so that only the area of the bullet counts
static void __fastcall Body(Enemy* e, void*, float* out) {
  std::memcpy(out, e->raw + 0x10, 16);  // position at +0x14
  out[4] = 180.0f;
  out[5] = 0.0f;
}

// in place of the `je` behind the overlap test: note the result, never go on to the reaction
static void __cdecl Note(Enemy* e, int hit) {
  if (hit & 0xFF) g_hit[e - g_enemies] = 1;
}
static const uint32_t kNext = 0x4FBB64;
__declspec(naked) static void Hook() {
  __asm {
    push eax
    push ebp
    call Note
    add esp, 8
    jmp dword ptr [kNext]
  }
}

static int Call1(uint32_t fn, void* a) { return reinterpret_cast<int(__stdcall*)(void*)>(fn)(a); }
static int Call4(uint32_t fn, void* a, void* b, void* c, void* d) {
  int r = 0;
  __asm {
    push ebx
    push esi
    push edi
    mov edi, esp
    push d
    push c
    push b
    push a
    mov eax, fn
    call eax
    mov esp, edi
    mov r, eax
    pop edi
    pop esi
    pop ebx
  }
  return r;
}

static uint8_t g_list[0x4100];

static uint8_t* Spawn(int row, float height) {
  std::memset(g_list, 0, sizeof g_list);
  static uint8_t joint = 0x3F, record[0x40] = {};
  uint32_t a[24] = {};
  a[0] = reinterpret_cast<uint32_t>(g_list);
  a[1] = row;
  a[2] = reinterpret_cast<uint32_t>(record);
  a[3] = 0x96;  // no officer: skips the lookup of the owner
  a[4] = 0xFF;
  a[5] = reinterpret_cast<uint32_t>(&joint);
  a[6] = 3;
  reinterpret_cast<float&>(a[13]) = height;
  reinterpret_cast<float&>(a[22]) = 1.0f;  // direction +z
  uint32_t* args = a;
  __asm {
    push ebx
    push esi
    push edi
    sub esp, 60h
    mov edi, esp
    mov esi, args
    mov ecx, 24
    cld
    rep movsd
    mov eax, 4FAE90h
    call eax
    pop edi
    pop esi
    pop ebx
  }
  return Ref<uint8_t*>(g_list, 0x3CF4);
}

// 0x400000 is only free before the process has started: a suspended copy of this program gets the memory first.
static int RunChild() {
  char self[MAX_PATH];
  GetModuleFileNameA(nullptr, self, MAX_PATH);
  SetEnvironmentVariableA("BULLET_AREA_CHILD", "1");
  for (int attempt = 0; attempt < 20; ++attempt) {
    std::string cmd = GetCommandLineA();
    STARTUPINFOA si = {sizeof(si)};
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessA(self, cmd.data(), nullptr, nullptr, TRUE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) return 2;
    const bool ok = VirtualAllocEx(pi.hProcess, reinterpret_cast<void*>(0x400000), kImage, MEM_RESERVE | MEM_COMMIT,
                                   PAGE_EXECUTE_READWRITE) != nullptr;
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

int main(int argc, char** argv) {
  if (!GetEnvironmentVariableA("BULLET_AREA_CHILD", nullptr, 0)) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 4 || !MapExe(argv[1])) return std::printf("arguments, or no exe\n"), 2;
  std::ifstream f(argv[2], std::ios::binary);
  std::vector<uint8_t> table((std::istreambuf_iterator<char>(f)), {});
  if (table.size() < 256 * 0x60) return std::printf("no BulletData\n"), 2;
  static uint32_t manager[4], files[0x40];
  manager[1] = reinterpret_cast<uint32_t>(files);
  files[0xA0 / 4] = reinterpret_cast<uint32_t>(table.data());
  Ref<uint32_t>(0x75C4BC) = reinterpret_cast<uint32_t>(manager);
  Ref<float>(0x75C4CC) = 1.0f;             // frames per tick
  Ref<uint8_t>(0x4FC1B0) = 0xC3;           // no picture
  const uint8_t old[6] = {0x0F, 0x84, 0x7E, 0x02, 0x00, 0x00};
  if (std::memcmp(reinterpret_cast<void*>(0x4FB8E0), old, 6)) return std::printf("other exe\n"), 2;
  Ref<uint8_t>(0x4FB8E0) = 0xE9;
  Ref<uint32_t>(0x4FB8E1) = reinterpret_cast<uint32_t>(&Hook) - 0x4FB8E5;

  constexpr int n = kDirs * kRings;
  std::vector<Enemy> enemies(n);
  std::vector<Node> nodes(n + 1);
  std::vector<uint8_t> hit(n);
  g_enemies = enemies.data();
  g_hit = hit.data();
  g_vtable[0xF4 / 4] = reinterpret_cast<uint32_t>(&Body);
  static uint8_t actions[0x40 * 4];
  static uint32_t motion[16];
  motion[5] = reinterpret_cast<uint32_t>(actions);
  for (int i = 0; i < n; ++i) {
    Enemy& e = enemies[i];
    std::memset(&e, 0, sizeof e);
    e.vtable = g_vtable;
    auto* p = reinterpret_cast<uint8_t*>(&e);
    const double a = (i / kRings) * 2 * 3.14159265358979 / kDirs, d = (i % kRings + 1) * kStep;
    Ref<float>(p, 0x14) = static_cast<float>(std::sin(a) * d);
    Ref<float>(p, 0x1C) = static_cast<float>(std::cos(a) * d);
    Ref<int16_t>(p, 0x38) = 1;
    Ref<uint32_t*>(p, 0x15C) = motion;
    Ref<void*>(nodes[i].raw, 0x70) = &e;
    Ref<void*>(nodes[i].raw, 0x6C) = &nodes[i + 1];
  }

  for (int group = 3; group < argc && group < 5; ++group) {
    std::stringstream list(argv[group]);
    for (std::string item; std::getline(list, item, ',');) {
      const int row = std::stoi(item);
      const bool round = group == 3;
      std::fill(hit.begin(), hit.end(), uint8_t{0});
      uint8_t* b = Spawn(row, 110.0f);
      if (!b) { Check(false, row, "does not appear"); continue; }
      const float ground = Ref<float>(b, 4);
      int ticks = 0, last = 0;
      std::string growth;
      std::vector<int> reach(kDirs);
      for (; ticks < 300 && !(Call1(0x4FA4D0, b) & 0xFF); ++ticks) {
        std::fill(hit.begin(), hit.end(), uint8_t{0});
        Call4(0x4FB460, g_list, b, nodes.data(), &nodes[n]);
        int lo = 9999, hi = 0;
        for (int k = 0; k < kDirs; ++k) {
          int r = 0;
          for (int i = 0; i < kRings; ++i)
            if (hit[k * kRings + i]) r = (i + 1) * kStep;
          lo = (std::min)(lo, r);
          hi = (std::max)(hi, r);
          reach[k] = (std::max)(reach[k], r);
          if (round)
            for (int i = 0; i * kStep < r - kStep; ++i) Check(hit[k * kRings + i], row, "hole in the circle");
        }
        if (round) {
          Check(hi - lo <= kStep, row, "not a circle around the officer");
          Check(hi >= last, row, "gets smaller");
          Check(Ref<float>(b, 0) == 0.0f && Ref<float>(b, 8) == 0.0f, row, "moves");
        }
        last = hi;
        growth += (ticks ? " " : "") + std::to_string(hi);
      }
      std::printf("row %d: %d ticks, base at height %.0f, reach front %d right %d back %d left %d; per tick %s\n", row,
                  ticks, ground, reach[0], reach[kDirs / 4], reach[kDirs / 2], reach[kDirs * 3 / 4], growth.c_str());
      for (int k = 0; k < kDirs; ++k) std::printf("%d %d %d\n", row, k * 360 / kDirs, reach[k]);
    }
  }
  std::printf("%s\n", g_fail ? "FAILED" : "all checks passed");
  return g_fail != 0;
}
